import io
import sqlite3
import tempfile
import unittest
from zipfile import ZipFile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from app import ROOT, create_app


GATE = "test-only-gate-password"
ADMIN = "test-only-admin-password"
KEY = "test-only-entry-key"
NEXT_KEY = "replacement-entry-key"
SECRET_BODY = "**Sealed text** <script>unsafe()</script>"
NOW = 1890000000
HEADERS = {"X-Capsule-Request": "1"}


class CapsuleTest(unittest.TestCase):
    def setUp(self):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.data = Path(data.name)
        self.clock = patch("app.now", return_value=NOW)
        self.time = self.clock.start()
        self.addCleanup(self.clock.stop)
        self.app = create_app(self.data, (GATE, ADMIN))
        self.app.testing = True
        self.author = self.app.test_client()
        self.reader = self.app.test_client()
        self.guest = self.app.test_client()
        self.assertEqual(self.post(self.author, "/enter", password=GATE).status_code, 200)
        self.assertEqual(self.post(self.author, "/admin", password=ADMIN).status_code, 200)
        self.assertEqual(self.post(self.reader, "/enter", password=GATE).status_code, 200)

    def post(self, client, path, **data):
        return client.post("/api" + path, headers=HEADERS, json=data)

    def save(self, id=None, **overrides):
        data = {"title": "一封信", "body": SECRET_BODY, "mode": "key", "published": "1"}
        if id is None:
            data["key"] = KEY
        data.update(overrides)
        url = "/api/admin/entries" + ("/" + id if id else "")
        response = self.author.post(url, headers=HEADERS, data=data)
        self.assertEqual(response.status_code, 200, response.get_json())
        return "/api/entries/" + response.get_json()["id"]

    def sample_photo(self):
        blob = io.BytesIO()
        Image.new("RGB", (16, 12), "#ffd0dc").save(blob, "PNG")
        blob.seek(0)
        return blob, "photo.png"

    def test_gate_and_locked_resources(self):
        url = self.save(photos=self.sample_photo())
        photo_id = self.author.get(url).json["photos"][0]
        photo = url + "/photos/" + photo_id
        self.assertEqual(self.guest.get("/api/entries").status_code, 401)
        self.assertEqual(self.guest.get(photo).status_code, 401)
        self.assertEqual(self.reader.get(url).status_code, 403)
        self.assertEqual(self.reader.get(photo).status_code, 403)
        self.assertEqual(self.post(self.reader, url[4:] + "/comments", body="早到的留言").status_code, 403)
        self.assertEqual(self.reader.put(url + "/heart", json={"active": True}, headers=HEADERS).status_code, 403)
        self.assertEqual(self.reader.post("/api/admin/entries", headers=HEADERS).status_code, 403)
        card = self.reader.get("/api/entries").json["entries"][0]
        self.assertTrue(card["locked"])
        self.assertEqual(set(card), {"id", "title", "created", "published", "locked", "mode", "opens", "key_ready"})
        self.assertEqual(self.post(self.reader, url[4:] + "/unlock", key="wrong").status_code, 403)
        self.assertEqual(self.post(self.reader, url[4:] + "/unlock", key=KEY).status_code, 200)
        content = self.reader.get(url)
        self.assertIn("<strong>Sealed text</strong>", content.json["html"])
        self.assertNotIn("<script>", content.json["html"])
        self.assertNotIn("markdown", content.json)
        self.assertIn("no-store", content.headers["Cache-Control"])
        opened = self.reader.get(photo)
        self.assertEqual(opened.mimetype, "image/webp")
        self.assertEqual(Image.open(io.BytesIO(opened.data)).size, (16, 12))
        self.assertEqual(self.guest.get(photo).status_code, 401)

        self.assertEqual(self.post(self.reader, url[4:] + "/comments", body="甜蜜留言").status_code, 201)
        self.assertEqual(self.post(self.author, url[4:] + "/comments", body="给你回信").status_code, 201)
        self.assertEqual(self.reader.put(url + "/heart", json={"active": True}, headers=HEADERS).status_code, 200)
        self.assertEqual([c["author"] for c in self.author.get(url).json["comments"]], ["伴侣", "创作者"])
        self.assertTrue(self.author.get(url).json["heart"])
        with closing(sqlite3.connect(self.data / "diary.sqlite3")) as db:
            body, key_hash = db.execute("SELECT body,key_hash FROM entries").fetchone()
            comment, = db.execute("SELECT body FROM comments LIMIT 1").fetchone()
            self.assertNotIn(b"Sealed text", body)
            self.assertNotIn("甜蜜留言".encode(), comment)
            self.assertNotEqual(key_hash, KEY)

        cookie = self.reader.get_cookie("capsule_session").value
        restarted = create_app(self.data).test_client()
        restarted.set_cookie("capsule_session", cookie)
        self.assertTrue(restarted.get(url).json["heart"])
        self.assertEqual(restarted.get(photo).status_code, 200)

        entry_id = url.rsplit("/", 1)[-1]
        self.save(id=entry_id, key=NEXT_KEY)
        self.assertEqual(restarted.get(photo).status_code, 403)
        self.assertEqual(self.post(restarted, url[4:] + "/unlock", key=KEY).status_code, 403)
        self.assertEqual(self.post(restarted, url[4:] + "/unlock", key=NEXT_KEY).status_code, 200)
        self.save(id=entry_id, published="0")
        self.assertEqual(restarted.get(url).status_code, 404)
        self.assertEqual(restarted.get(photo).status_code, 404)
        self.assertEqual(restarted.get("/api/entries").json["entries"], [])
        self.assertEqual(self.author.get(url).status_code, 200)

    def test_time_boundary_and_either(self):
        automatic = self.save(mode="time", opens=str(NOW + 30))
        by_key = self.save(mode="either", opens=str(NOW + 30))
        by_time = self.save(mode="either", opens=str(NOW + 30))
        open_entry = self.save(mode="open")
        self.assertEqual(self.reader.get(open_entry).status_code, 200)
        self.assertEqual(self.reader.get(automatic).status_code, 403)
        self.assertEqual(self.post(self.reader, automatic[4:] + "/unlock", key=KEY).status_code, 403)
        self.assertEqual(self.post(self.reader, by_key[4:] + "/unlock", key=KEY).status_code, 200)
        self.assertEqual(self.reader.get(by_key).status_code, 200)
        self.assertEqual(self.reader.get(by_time).status_code, 403)
        self.time.return_value = NOW + 30
        self.assertEqual(self.reader.get(automatic).status_code, 200)
        self.assertEqual(self.reader.get(by_time).status_code, 200)

    def test_scheduled_time_and_key_are_both_required(self):
        url = self.save(mode="both", opens=str(NOW + 30), photos=self.sample_photo())
        photo = url + "/photos/" + self.author.get(url).json["photos"][0]
        self.assertFalse(self.reader.get("/api/entries").json["entries"][0]["key_ready"])
        self.assertEqual(self.post(self.reader, url[4:] + "/unlock", key=KEY).status_code, 403)
        self.assertEqual(self.reader.get(url).status_code, 403)
        self.assertEqual(self.reader.get(photo).status_code, 403)

        self.time.return_value = NOW + 30
        card = self.reader.get("/api/entries").json["entries"][0]
        self.assertTrue(card["key_ready"])
        self.assertTrue(card["locked"])
        self.assertEqual(self.reader.get(url).status_code, 403)
        self.assertEqual(self.reader.get(photo).status_code, 403)
        self.assertEqual(self.post(self.reader, url[4:] + "/comments", body="等待钥匙").status_code, 403)
        self.assertEqual(self.post(self.reader, url[4:] + "/unlock", key="wrong").status_code, 403)
        self.assertEqual(self.post(self.reader, url[4:] + "/unlock", key=KEY).status_code, 200)
        self.assertEqual(self.reader.get(url).status_code, 200)
        self.assertEqual(self.reader.get(photo).status_code, 200)

        self.save(id=url.rsplit("/", 1)[-1], mode="both", opens=str(NOW + 45))
        self.assertEqual(self.reader.get(url).status_code, 403)
        self.time.return_value = NOW + 45
        self.assertEqual(self.reader.get(url).status_code, 403)
        self.assertEqual(self.post(self.reader, url[4:] + "/unlock", key=KEY).status_code, 200)

    def test_upgrade_preserves_old_entries_and_relationships(self):
        url = self.save(mode="open", photos=self.sample_photo())
        self.assertEqual(self.post(self.reader, url[4:] + "/comments", body="升级前的留言").status_code, 201)
        self.assertEqual(self.reader.put(url + "/heart", json={"active": True}, headers=HEADERS).status_code, 200)
        protected = self.save(mode="key")
        self.assertEqual(self.post(self.reader, protected[4:] + "/unlock", key=KEY).status_code, 200)

        with closing(sqlite3.connect(self.data / "diary.sqlite3")) as db:
            # Recreate the exact entries definition shipped before the fifth mode.
            schema = (ROOT / "schema.sql").read_text(encoding="utf-8")
            definition = schema.split("CREATE TABLE IF NOT EXISTS entries ", 1)[1].split(";", 1)[0]
            db.execute("CREATE TABLE entries_old " + definition.replace(",'both'", ""))
            db.execute("INSERT INTO entries_old SELECT id,title,body,created,published,mode,opens,key_hash,key_version FROM entries")
            db.execute("DROP TABLE entries")
            db.execute("ALTER TABLE entries_old RENAME TO entries")
            db.commit()
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE entries SET mode='both'")

        upgraded = create_app(self.data)
        old_reader = self.reader
        self.reader = upgraded.test_client()
        self.reader.set_cookie("capsule_session", old_reader.get_cookie("capsule_session").value)
        letter = self.reader.get(url).json
        self.assertEqual(letter["comments"][0]["body"], "升级前的留言")
        self.assertTrue(letter["heart"])
        self.assertEqual(self.reader.get(url + "/photos/" + letter["photos"][0]).status_code, 200)
        self.assertEqual(self.reader.get(protected).status_code, 200)
        self.author = upgraded.test_client()
        self.post(self.author, "/enter", password=GATE)
        self.post(self.author, "/admin", password=ADMIN)
        both = self.save(mode="both", opens=str(NOW + 30))
        self.assertEqual(self.reader.get(both).status_code, 403)

    def test_private_cover_encrypted_draft_and_original_export(self):
        upload = self.sample_photo()
        original = upload[0].getvalue()
        letter = self.save(cover="请到生日再打开", photos=upload)
        entry_id = letter.rsplit("/", 1)[-1]
        card = self.reader.get("/api/entries").json["entries"][0]
        self.assertEqual(card["title"], "请到生日再打开")
        self.assertNotIn("一封信", str(card))
        self.assertEqual(self.author.get(letter).json["title"], "一封信")
        draft_url = "/api/admin/drafts/" + entry_id
        draft = {"title": "未发布修改", "body": "草稿机密", "cover": "", "mode": "key", "published": True}
        self.assertEqual(self.reader.put(draft_url, json=draft, headers=HEADERS).status_code, 403)
        self.assertEqual(self.author.put(draft_url, json=draft, headers=HEADERS).status_code, 200)
        self.assertEqual(self.author.get(draft_url).json["draft"]["body"], "草稿机密")
        self.assertEqual(self.reader.get(draft_url).status_code, 403)
        with closing(sqlite3.connect(self.data / "diary.sqlite3")) as db:
            self.assertNotIn("草稿机密".encode(), db.execute("SELECT content FROM drafts").fetchone()[0])

        export = "/api/admin/entries/" + entry_id + "/export"
        self.assertEqual(self.reader.get(export).status_code, 403)
        with ZipFile(io.BytesIO(self.author.get(export).data)) as package:
            self.assertIn("Sealed text", package.read("letter.md").decode())
            self.assertEqual(package.read("photos/01.png"), original)

        self.save(id=entry_id, cover="新封面")
        self.assertIsNone(self.author.get(draft_url).json["draft"])
        self.assertEqual(self.post(self.reader, letter[4:] + "/unlock", key=KEY).status_code, 200)
        self.assertEqual(self.reader.get(letter).json["title"], "一封信")

    def test_password_rotation_csrf_and_revocation(self):
        self.assertEqual(self.reader.post("/api/leave").status_code, 403)
        saved_admin = self.author.get_cookie("capsule_session").value
        self.assertEqual(self.post(self.author, "/admin/leave").status_code, 200)
        replay = self.app.test_client()
        replay.set_cookie("capsule_session", saved_admin)
        self.assertFalse(replay.get("/api/status").json["admin"])
        self.assertEqual(self.post(self.author, "/admin", password=ADMIN).status_code, 200)
        next_admin = "new-controller-password"
        response = self.post(self.author, "/password", target="admin", current=ADMIN, replacement=next_admin)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.author.get("/api/status").json["gate"], True)
        self.assertEqual(self.post(self.author, "/admin", password=ADMIN).status_code, 403)
        self.assertEqual(self.post(self.author, "/admin", password=next_admin).status_code, 200)
        next_gate = "new-global-password"
        response = self.post(self.author, "/password", target="gate", current=next_admin, replacement=next_gate)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.reader.get("/api/entries").status_code, 401)
        self.assertEqual(self.post(self.reader, "/enter", password=GATE).status_code, 403)
        self.assertEqual(self.post(self.reader, "/enter", password=next_gate).status_code, 200)
        token = self.reader.get_cookie("capsule_session").value
        self.assertEqual(self.post(self.reader, "/leave").status_code, 200)
        replay.set_cookie("capsule_session", token)
        self.assertEqual(replay.get("/api/entries").status_code, 401)

    def test_password_attempt_limit_persists(self):
        for _ in range(8):
            self.assertEqual(self.post(self.guest, "/enter", password="invalid").status_code, 403)
        self.assertEqual(self.post(self.guest, "/enter", password=GATE).status_code, 429)
        self.time.return_value = NOW + 600
        self.assertEqual(self.post(self.guest, "/enter", password=GATE).status_code, 200)


if __name__ == "__main__":
    unittest.main()

