import getpass
import io
import os
import secrets
import sqlite3
import time
import warnings
from zipfile import ZIP_DEFLATED, ZipFile
from pathlib import Path

from catalog import CATALOG
from cryptography.fernet import Fernet
from flask import Flask, Response, abort, g, jsonify, request, session
from markdown_it import MarkdownIt
from PIL import Image, ImageOps
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

ROOT = Path(__file__).resolve().parent
SESSION_AGE = 30 * 86400
IMAGE_LIMIT = 6 * 1024 * 1024
MODES = {"open", "key", "time", "either", "both"}
KEY_MODES = {"key", "either", "both"}
TIME_MODES = {"time", "either", "both"}
MARKDOWN = MarkdownIt("commonmark", {"html": False}).disable(["image", "link", "autolink"])
Image.MAX_IMAGE_PIXELS = 24_000_000


def now():
    return int(time.time())


def connect(path):
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def load_secret(path, generate):
    if not path.exists():
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as output:
                output.write(generate())
    return path.read_bytes()


def migrate_entries(conn):
    # Rebuild the original CHECK constraint without changing entry IDs or child tables.
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("BEGIN IMMEDIATE")
    try:
        definition = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='entries'"
        ).fetchone()["sql"]
        if "'both'" not in definition:
            old_modes = "'open','key','time','either'"
            if old_modes not in definition:
                raise RuntimeError("无法自动升级未知的日记表结构。")
            columns = definition.split("(", 1)[1]
            conn.execute("CREATE TABLE entries_next (" + columns.replace(old_modes, old_modes + ",'both'", 1))
            conn.execute("INSERT INTO entries_next SELECT * FROM entries")
            conn.execute("DROP TABLE entries")
            conn.execute("ALTER TABLE entries_next RENAME TO entries")
            if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise RuntimeError("升级后发现无效的日记引用。")
        for table, column, definition in (
            ("entries", "cover", "TEXT NOT NULL DEFAULT ''"),
            ("photos", "original", "BLOB"),
            ("photos", "extension", "TEXT"),
        ):
            if column not in {field["name"] for field in conn.execute(f"PRAGMA table_info({table})")}:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        conn.execute("PRAGMA user_version=2")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys=ON")


def create_app(directory=None, initial_passwords=None):
    data = Path(directory or os.environ.get("CAPSULE_DATA") or ROOT / "data")
    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    db_path = data / "diary.sqlite3"
    encryption_path = data / "content.key"
    if db_path.exists() and not encryption_path.exists():
        raise RuntimeError("缺少 content.key，请从备份恢复原密钥。")
    cipher = Fernet(load_secret(encryption_path, Fernet.generate_key))
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=load_secret(data / "session.key", lambda: secrets.token_bytes(32)),
        SESSION_COOKIE_NAME="capsule_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Strict",
        SESSION_COOKIE_SECURE=os.environ.get("CAPSULE_SECURE_COOKIE") == "1",
        PERMANENT_SESSION_LIFETIME=SESSION_AGE,
        SESSION_REFRESH_EACH_REQUEST=False,
        MAX_CONTENT_LENGTH=39 * 1024 * 1024,
        MAX_FORM_MEMORY_SIZE=512 * 1024,
        MAX_FORM_PARTS=24,
    )

    conn = connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        migrate_entries(conn)
        if conn.execute("SELECT 1 FROM settings").fetchone() is None:
            gate, admin = initial_passwords or setup_passwords()
            conn.execute(
                "INSERT OR IGNORE INTO settings (id, gate_hash, admin_hash) VALUES (1,?,?)",
                (generate_password_hash(gate), generate_password_hash(admin)),
            )
    finally:
        conn.close()

    def db():
        return g.db

    def encrypt(text):
        return cipher.encrypt(text.encode())

    def decrypt(token):
        return cipher.decrypt(token).decode()

    def fail(message, status=400):
        abort(status, description=message)

    @app.before_request
    def guard():
        if not request.path.startswith("/api/"):
            return
        g.db = connect(db_path)
        writing = request.method not in {"GET", "HEAD", "OPTIONS"}
        if writing and request.headers.get("X-Capsule-Request") != "1":
            fail("请求验证失败。", 403)
        g.db.execute("BEGIN IMMEDIATE" if writing else "BEGIN")
        g.request_time = now()
        g.settings = db().execute("SELECT * FROM settings").fetchone()
        active = db().execute(
            "SELECT admin_token FROM visits WHERE browser=? AND expires>?",
            (session.get("browser"), now()),
        ).fetchone()
        g.gate = active is not None and session.get("gate_version") == g.settings["gate_version"]
        g.admin = (
            g.gate and bool(active["admin_token"])
            and session.get("admin_token") == active["admin_token"]
            and session.get("admin_version") == g.settings["admin_version"]
        )
        if request.endpoint not in {"status", "enter", "leave"} and not g.gate:
            fail("请先输入全局访问密码。", 401)

    @app.after_request
    def finish(response):
        if "db" in g and g.db.in_transaction:
            if response.status_code < 400 or (
                getattr(g, "keep_attempt", False) and response.status_code in {403, 429}
            ):
                g.db.commit()
            else:
                g.db.rollback()
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'; img-src 'self'; "
            "script-src 'self'; style-src 'self'; connect-src 'self'"
        )
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, private"
        return response

    @app.teardown_request
    def close(_error):
        if "db" in g:
            g.db.close()

    @app.errorhandler(HTTPException)
    def http_error(error):
        if request.path.startswith("/api/"):
            return jsonify(error=error.description), error.code
        return error

    def require_admin():
        if not g.admin:
            fail("请先验证创作者密码。", 403)

    def field(data, name, limit, required=True):
        value = data.get(name, "")
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            fail("请检查输入内容和长度。")
        return value

    def payload():
        data = request.get_json()
        if not isinstance(data, dict):
            fail("请求格式无效。")
        return data

    def prove(scope, password, expected):
        window = now() // 600
        address = request.remote_addr or ""
        db().execute("DELETE FROM attempts WHERE window < ?", (window - 1,))
        count = db().execute(
            "SELECT count FROM attempts WHERE scope=? AND address=? AND window=?",
            (scope, address, window),
        ).fetchone()
        if count and count["count"] >= 8:
            fail("尝试次数过多，请稍后再试。", 429)
        if not check_password_hash(expected, password):
            db().execute(
                "INSERT INTO attempts VALUES (?,?,?,1) "
                "ON CONFLICT(scope,address,window) DO UPDATE SET count=count+1",
                (scope, address, window),
            )
            g.keep_attempt = True
            fail("密码或密钥不正确。", 403)
        db().execute("DELETE FROM attempts WHERE scope=? AND address=?", (scope, address))

    def entry(entry_id):
        row = db().execute("SELECT * FROM entries WHERE id=?", (entry_id,)).fetchone()
        if row is None or not (row["published"] or g.admin):
            fail("找不到这篇日记。", 404)
        return row

    def time_reached(row):
        return row["opens"] is not None and row["opens"] <= g.request_time

    def key_ready(row):
        return row["mode"] in KEY_MODES and (row["mode"] != "both" or time_reached(row))

    def unlocked(row):
        if row["mode"] == "open" or (row["mode"] in {"time", "either"} and time_reached(row)):
            return True
        return key_ready(row) and db().execute(
            "SELECT 1 FROM grants WHERE entry=? AND browser=? AND version=? AND expires>?",
            (row["id"], session.get("browser"), row["key_version"], now()),
        ).fetchone() is not None

    def readable(row):
        if not (g.admin or unlocked(row)):
            fail("这封信仍在密封。", 403)

    def summary(row):
        locked = not (g.admin or unlocked(row))
        data = {
            "id": row["id"], "title": (row["cover"] or row["title"]) if locked else row["title"],
            "created": row["created"],
            "published": bool(row["published"]), "mode": row["mode"],
            "opens": row["opens"], "locked": locked,
            "key_ready": key_ready(row),
        }
        if g.admin:
            data["cover"] = row["cover"]
        return data

    @app.get("/catalog.js")
    def locale_catalog():
        public = {code: {key: value for key, value in data.items() if key != "cli"}
                  for code, data in CATALOG.items()}
        return Response("const CapsuleCatalog = " + app.json.dumps(public) + ";",
                        mimetype="application/javascript")

    @app.get("/")
    def home():
        return app.send_static_file("index.html")

    @app.get("/api/status")
    def status():
        return jsonify(gate=g.gate, admin=g.admin, now=now())

    @app.post("/api/enter")
    def enter():
        prove("gate", field(payload(), "password", 256), g.settings["gate_hash"])
        session.clear()
        session.permanent = True
        session["gate_version"] = g.settings["gate_version"]
        session["browser"] = secrets.token_urlsafe(24)
        db().execute("DELETE FROM grants WHERE expires<=?", (now(),))
        db().execute("DELETE FROM visits WHERE expires<=?", (now(),))
        db().execute("INSERT INTO visits(browser,expires) VALUES (?,?)",
                     (session["browser"], now() + SESSION_AGE))
        return jsonify(ok=True)

    @app.post("/api/leave")
    def leave():
        if g.gate:
            db().execute("DELETE FROM grants WHERE browser=?", (session.get("browser"),))
            db().execute("DELETE FROM visits WHERE browser=?", (session["browser"],))
        session.clear()
        return jsonify(ok=True)

    @app.post("/api/admin")
    def admin_login():
        prove("admin", field(payload(), "password", 256), g.settings["admin_hash"])
        session["admin_version"] = g.settings["admin_version"]
        session["admin_token"] = secrets.token_urlsafe(24)
        db().execute("UPDATE visits SET admin_token=? WHERE browser=?",
                     (session["admin_token"], session["browser"]))
        return jsonify(ok=True)

    @app.post("/api/admin/leave")
    def admin_leave():
        db().execute("UPDATE visits SET admin_token=NULL WHERE browser=?", (session["browser"],))
        session.pop("admin_version", None)
        session.pop("admin_token", None)
        return jsonify(ok=True)

    @app.post("/api/password")
    def change_password():
        require_admin()
        data = payload()
        target = data.get("target")
        if target not in ("gate", "admin"):
            fail("请选择密码类型。")
        current = field(data, "current", 256)
        replacement = field(data, "replacement", 256)
        if len(replacement) < 12:
            fail("新密码至少需要 12 个字符。")
        prove("admin", current, g.settings["admin_hash"])
        other = "admin" if target == "gate" else "gate"
        if check_password_hash(g.settings[f"{other}_hash"], replacement):
            fail("门禁密码和创作者密码必须不同。")
        db().execute(
            f"UPDATE settings SET {target}_hash=?, {target}_version={target}_version+1 WHERE id=1",
            (generate_password_hash(replacement),),
        )
        if target == "gate":
            db().execute("DELETE FROM grants")
            db().execute("DELETE FROM visits")
            session.clear()
        else:
            db().execute("UPDATE visits SET admin_token=NULL")
            session.pop("admin_version", None)
            session.pop("admin_token", None)
        return jsonify(ok=True)

    @app.get("/api/entries")
    def timeline():
        rows = db().execute(
            "SELECT id,title,created,published,mode,opens,key_version,cover FROM entries "
            "WHERE published=1 OR ? ORDER BY created DESC, id DESC", (g.admin,)
        )
        return jsonify(entries=[summary(row) for row in rows], now=g.request_time)

    @app.get("/api/entries/<entry_id>")
    def detail(entry_id):
        row = entry(entry_id)
        readable(row)
        body = decrypt(row["body"])
        data = summary(row)
        data.update(
            html=MARKDOWN.render(body),
            photos=[photo["id"] for photo in db().execute(
                "SELECT id FROM photos WHERE entry=? ORDER BY rowid", (entry_id,)
            )],
            comments=[dict(id=item["id"], author=item["author"], body=decrypt(item["body"]),
                           created=item["created"]) for item in db().execute(
                "SELECT * FROM comments WHERE entry=? ORDER BY id", (entry_id,)
            )],
            heart=db().execute("SELECT 1 FROM hearts WHERE entry=?", (entry_id,)).fetchone()
            is not None,
        )
        if g.admin:
            data["markdown"] = body
        return jsonify(data)

    @app.get("/api/entries/<entry_id>/photos/<photo_id>")
    def photo(entry_id, photo_id):
        readable(entry(entry_id))
        row = db().execute(
            "SELECT content FROM photos WHERE entry=? AND id=?", (entry_id, photo_id)
        ).fetchone()
        if row is None:
            fail("找不到这张照片。", 404)
        return Response(cipher.decrypt(row["content"]), mimetype="image/webp")

    @app.post("/api/entries/<entry_id>/unlock")
    def unlock(entry_id):
        row = entry(entry_id)
        if not unlocked(row):
            if not key_ready(row):
                fail("请等待预定开启时间。", 403)
            prove("entry", field(payload(), "key", 256), row["key_hash"])
            db().execute(
                "INSERT INTO grants VALUES (?,?,?,?) "
                "ON CONFLICT(entry,browser) DO UPDATE SET version=excluded.version, "
                "expires=excluded.expires",
                (entry_id, session["browser"], row["key_version"], now() + SESSION_AGE),
            )
        return jsonify(ok=True)

    @app.post("/api/entries/<entry_id>/comments")
    def comment(entry_id):
        row = entry(entry_id)
        readable(row)
        if not row["published"]:
            fail("请先发布这篇日记。", 409)
        body = field(payload(), "body", 2000).strip()
        db().execute(
            "INSERT INTO comments(entry,author,body,created) VALUES (?,?,?,?)",
            (entry_id, "创作者" if g.admin else "伴侣", encrypt(body), now()),
        )
        return jsonify(ok=True), 201

    @app.put("/api/entries/<entry_id>/heart")
    def heart(entry_id):
        row = entry(entry_id)
        readable(row)
        if g.admin or not row["published"]:
            fail("请在伴侣阅读端进行爱心互动。", 403)
        active = payload().get("active")
        if not isinstance(active, bool):
            fail("爱心状态无效。")
        if active:
            db().execute("INSERT OR IGNORE INTO hearts VALUES (?)", (entry_id,))
        else:
            db().execute("DELETE FROM hearts WHERE entry=?", (entry_id,))
        return jsonify(ok=True)

    def process_image(file):
        raw = file.stream.read(IMAGE_LIMIT + 1)
        if len(raw) > IMAGE_LIMIT:
            fail("每张照片最多 6 MB。", 413)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
                    if source.is_animated:
                        fail("请上传静态照片。")
                    extension = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[source.format]
                    source.load()
                    image = ImageOps.exif_transpose(source).convert("RGBA")
                    image.thumbnail((2000, 2000))
                    image.info.clear()
                    output = io.BytesIO()
                    image.save(output, "WEBP", quality=88)
        except (OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            fail("无法读取照片，请选择 JPEG、PNG 或 WebP。")
        return cipher.encrypt(output.getvalue()), cipher.encrypt(raw), extension

    @app.route("/api/admin/drafts/<slot>", methods=["GET", "PUT", "DELETE"])
    def draft(slot):
        require_admin()
        if slot != "new":
            entry(slot)
        if request.method == "DELETE":
            db().execute("DELETE FROM drafts WHERE slot=?", (slot,))
            return jsonify(ok=True)
        if request.method == "PUT":
            data = payload()
            saved = {name: field(data, name, limit, required=False) for name, limit in (
                ("title", 100), ("body", 40000), ("cover", 100), ("mode", 10), ("opens", 32),
            )}
            if saved["mode"] not in MODES or not isinstance(data.get("published"), bool):
                fail("请求格式无效。")
            saved["published"] = data["published"]
            db().execute(
                "INSERT INTO drafts VALUES (?,?) ON CONFLICT(slot) DO UPDATE SET content=excluded.content",
                (slot, cipher.encrypt(app.json.dumps(saved).encode())),
            )
            return jsonify(ok=True)
        row = db().execute("SELECT content FROM drafts WHERE slot=?", (slot,)).fetchone()
        return jsonify(draft=app.json.loads(cipher.decrypt(row["content"])) if row else None)

    @app.post("/api/admin/preview")
    def preview():
        require_admin()
        return jsonify(html=MARKDOWN.render(field(payload(), "body", 40000, required=False)))

    @app.get("/api/admin/entries/<entry_id>/export")
    def export_entry(entry_id):
        require_admin()
        row = entry(entry_id)
        output = io.BytesIO()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as package:
            package.writestr("letter.md", "# " + row["title"] + "\n\n" + decrypt(row["body"]) + "\n")
            for index, photo in enumerate(db().execute(
                "SELECT content,original,extension FROM photos WHERE entry=? ORDER BY rowid", (entry_id,)
            ), 1):
                content = photo["original"] if photo["original"] is not None else photo["content"]
                extension = photo["extension"] or "webp"
                package.writestr(f"photos/{index:02}.{extension}", cipher.decrypt(content))
        return Response(output.getvalue(), mimetype="application/zip", headers={
            "Content-Disposition": f'attachment; filename="letter-{entry_id}.zip"',
        })

    @app.post("/api/admin/entries", defaults={"entry_id": None})
    @app.post("/api/admin/entries/<entry_id>")
    def save_entry(entry_id):
        require_admin()
        previous = entry(entry_id) if entry_id else None
        form = request.form
        title = field(form, "title", 100).strip()
        body = field(form, "body", 40000)
        cover = field(form, "cover", 100, required=False).strip()
        mode = form.get("mode")
        if mode not in MODES:
            fail("请选择解锁方式。")
        opens = None
        if mode in TIME_MODES:
            try:
                opens = int(form.get("opens", ""))
                if not 0 < opens <= 253402300799:
                    raise ValueError
            except ValueError:
                fail("请设置有效的开启时间。")
        key_hash = None
        if mode in KEY_MODES:
            key = field(form, "key", 256, required=False).strip()
            if key:
                if len(key) < 12:
                    fail("单篇密钥至少需要 12 个字符。")
                if any(check_password_hash(g.settings[name], key) for name in ("gate_hash", "admin_hash")):
                    fail("单篇密钥必须独立于站点和创作者密码。")
                key_hash = generate_password_hash(key)
            elif previous and previous["key_hash"]:
                key_hash = previous["key_hash"]
            else:
                fail("请生成或填写这篇日记的专属密钥。")
        published = int(form.get("published") == "1")
        files = [file for file in request.files.getlist("photos") if file.filename]
        remove = set(form.getlist("remove"))
        if previous:
            photos = {item["id"] for item in db().execute(
                "SELECT id FROM photos WHERE entry=?", (entry_id,)
            )}
        else:
            photos = set()
        if not remove <= photos or len(photos - remove) + len(files) > 6:
            fail("每篇日记最多保留 6 张照片。")
        images = [process_image(file) for file in files]
        if previous:
            invalidate = (key_hash, mode, opens, published) != (
                previous["key_hash"], previous["mode"], previous["opens"], previous["published"]
            )
            db().execute(
                "UPDATE entries SET title=?,body=?,published=?,mode=?,opens=?,key_hash=?,cover=?,"
                "key_version=key_version+? WHERE id=?",
                (title, encrypt(body), published, mode, opens, key_hash, cover, int(invalidate), entry_id),
            )
            if invalidate:
                db().execute("DELETE FROM grants WHERE entry=?", (entry_id,))
        else:
            entry_id = secrets.token_hex(12)
            db().execute(
                "INSERT INTO entries(id,title,body,created,published,mode,opens,key_hash,cover) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (entry_id, title, encrypt(body), now(), published, mode, opens, key_hash, cover),
            )
        db().executemany("DELETE FROM photos WHERE entry=? AND id=?",
                         [(entry_id, photo_id) for photo_id in remove])
        db().executemany("INSERT INTO photos(id,entry,content,original,extension) VALUES (?,?,?,?,?)",
                         [(secrets.token_hex(12), entry_id, *image) for image in images])
        db().execute("DELETE FROM drafts WHERE slot=?", (previous["id"] if previous else "new",))
        return jsonify(id=entry_id)

    return app


def setup_passwords():
    print("首次启动，请设置两组不同的密码（至少 12 个字符）。")
    passwords = []
    for label in ("全局访问密码", "创作者密码"):
        while True:
            password = getpass.getpass(label + "：")
            if len(password) < 12 or len(password) > 256 or not password.strip() or password in passwords:
                print("请输入 12 至 256 个字符，且两组密码必须不同。")
                continue
            if password != getpass.getpass("再次输入确认："):
                print("两次输入不同，请重试。")
                continue
            passwords.append(password)
            break
    return passwords


if __name__ == "__main__":
    import sys

    from capsule import main

    raise SystemExit(main(["launch" if len(sys.argv) == 1 else "serve", *sys.argv[1:]]))

