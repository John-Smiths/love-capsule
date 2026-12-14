"""Installer, management CLI and HTTP server entry point."""

import argparse
from contextlib import ExitStack, closing, contextmanager
from dataclasses import asdict, dataclass, replace
from getpass import getpass
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from cryptography.fernet import Fernet
from waitress import create_server
from werkzeug.security import check_password_hash, generate_password_hash

from app import ROOT, connect, create_app
from cli_locale import LANGUAGE_NAMES, LOCALES, Language, detect_language

CONFIG = "server.json"
INSTANCE = ROOT / ".capsule-instance"
DATABASE = "diary.sqlite3"
KEY_FILES = {"content.key", "session.key"}
REQUIRED_BACKUP = KEY_FILES | {DATABASE}
FAMILIES = ("ipv4", "ipv6", "dual")
SCOPES = ("local", "network")


@dataclass(frozen=True)
class ServerConfig:
    port: int = 520
    family: str = "ipv4"
    scope: str = "local"
    language: str = "en"

    def __post_init__(self):
        if type(self.port) is not int or not 1 <= self.port <= 65535:
            raise ValueError("invalid_port")
        if self.family not in FAMILIES or self.scope not in SCOPES or self.language not in LOCALES:
            raise ValueError("invalid_config")

    def addresses(self):
        hosts = []
        if self.family != "ipv6":
            hosts.append((socket.AF_INET, "127.0.0.1" if self.scope == "local" else "0.0.0.0"))
        if self.family != "ipv4":
            hosts.append((socket.AF_INET6, "::1" if self.scope == "local" else "::"))
        return hosts


def address_label(host, port):
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def config_for(data):
    source = data / CONFIG
    if source.is_file():
        try:
            return ServerConfig(**json.loads(source.read_text(encoding="utf-8")))
        except (TypeError, ValueError) as error:
            raise ValueError("invalid_config") from error
    return ServerConfig(
        scope="network" if (data / DATABASE).exists() else "local",
        language=detect_language(),
    )


def write_config(data, config):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=data, delete=False) as temp:
        temp_path = Path(temp.name)
        json.dump(asdict(config), temp, indent=2)
        temp.write("\n")
    try:
        temp_path.replace(data / CONFIG)
    finally:
        temp_path.unlink(missing_ok=True)


@contextmanager
def bound_sockets(config):
    with ExitStack() as stack:
        sockets = []
        for family, address in config.addresses():
            sock = stack.enter_context(socket.socket(family, socket.SOCK_STREAM))
            if os.name == "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if family == socket.AF_INET6:
                sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock.bind((address, config.port))
            sockets.append(sock)
        yield sockets


def choose(t, label, options, default):
    print(t(label))
    for index, (_, caption) in enumerate(options, start=1):
        print(f"  {index}. {caption}")
    default_number = [value for value, _ in options].index(default) + 1
    while True:
        answer = input(f"[{default_number}] > ").strip()
        if not answer:
            return default
        if answer.isascii() and answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1][0]
        print(t("choice"))


def password(t, label, conflicts):
    while True:
        value = getpass(t(label) + " > ")
        if not 12 <= len(value) <= 256 or not value.strip():
            print(t("length"))
        elif conflicts(value):
            print(t("distinct"))
        elif value != getpass(t("confirm") + " > "):
            print(t("mismatch"))
        else:
            return value


def configure(data, config, t, choose_directory=False):
    language = choose(t, "language", list(zip(LOCALES, LANGUAGE_NAMES)), t.code)
    t.code = language
    print(t("title"))
    if choose_directory:
        destination = input(f"{t('data')} [{data}] > ").strip()
        if destination:
            data = Path(destination).expanduser().resolve()
            saved = config_for(data)
            config = replace(saved, language=t.code)
    print(f"{t('data')}  {data}")
    while True:
        family = choose(t, "family", [("ipv4", "IPv4"), ("ipv6", "IPv6"), ("dual", "IPv4 + IPv6")], config.family)
        scope = choose(t, "scope", [(value, t(value)) for value in SCOPES], config.scope)
        while True:
            try:
                port = int(input(f"{t('port')} [{config.port}] > ").strip() or config.port)
                selected = ServerConfig(port, family, scope, language)
                break
            except ValueError:
                print(t("invalid_port"))
        try:
            with bound_sockets(selected):
                break
        except OSError as error:
            print(t("bind"), error)
            print(t("retry"))
            config = selected

    data.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_config(data, selected)
    initialize(data, t)
    print(t("setup_ok"))
    return data, selected


def initialize(data, t, initial=None):
    if initial is None and not (data / DATABASE).exists():
        gate = password(t, "gate", lambda _value: False)
        admin = password(t, "admin", lambda value: value == gate)
        initial = (gate, admin)
    return create_app(data, initial_passwords=initial)


def serve(data, config, t):
    with bound_sockets(config) as sockets:
        app = create_app(data)
        server = create_server(app, sockets=sockets, max_request_body_size=app.config["MAX_CONTENT_LENGTH"])
        labels = ", ".join(address_label(host, config.port) for _, host in config.addresses())
        print(f"{t('running')}  {labels}", flush=True)
        print(f"{t('data')}  {data}")
        for family, _ in config.addresses():
            host = "127.0.0.1" if family == socket.AF_INET else "::1"
            print(f"{t('open')}  http://{address_label(host, config.port)}")
        if config.scope == "network":
            print(t("lan"))
        print(t("stop"), flush=True)
        server.run()


def check_storage(data):
    try:
        Fernet((data / "content.key").read_bytes())
        if len((data / "session.key").read_bytes()) != 32:
            raise ValueError
        uri = (data / DATABASE).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError
            if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError
            if db.execute("SELECT 1 FROM settings WHERE id=1").fetchone() is None:
                raise ValueError
    except (OSError, sqlite3.Error, ValueError) as error:
        raise ValueError("bad_database") from error


def reset_password(data, target, t):
    create_app(data)
    other = "admin_hash" if target == "gate" else "gate_hash"
    with closing(connect(data / DATABASE)) as db:
        expected = db.execute(f"SELECT {other} FROM settings WHERE id=1").fetchone()[0]
    new = password(t, target, lambda value: check_password_hash(expected, value))
    password_hash = generate_password_hash(new)
    with closing(connect(data / DATABASE)) as db:
        db.execute("BEGIN IMMEDIATE")
        expected = db.execute(f"SELECT {other} FROM settings WHERE id=1").fetchone()[0]
        if check_password_hash(expected, new):
            raise ValueError("distinct")
        db.execute(
            f"UPDATE settings SET {target}_hash=?, {target}_version={target}_version+1 WHERE id=1",
            (password_hash,),
        )
        if target == "gate":
            db.execute("DELETE FROM visits")
            db.execute("DELETE FROM grants")
        else:
            db.execute("UPDATE visits SET admin_token=NULL")
        db.execute("DELETE FROM attempts WHERE scope=?", (target,))
        db.commit()


def backup(data, archive):
    check_storage(data)
    with tempfile.TemporaryDirectory() as scratch:
        snapshot = Path(scratch) / DATABASE
        uri = (data / DATABASE).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as original, closing(sqlite3.connect(snapshot)) as copy:
            original.backup(copy)
        with tempfile.NamedTemporaryFile(dir=archive.parent, delete=False) as temp:
            staged = Path(temp.name)
        try:
            with ZipFile(staged, "w", compression=ZIP_DEFLATED) as package:
                package.write(snapshot, DATABASE)
                for filename in sorted(KEY_FILES | {CONFIG}):
                    source = data / filename
                    if source.is_file():
                        package.write(source, filename)
            # Claim the destination exclusively; a failed publication removes only our own file.
            with open(archive, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as destination:
                try:
                    with staged.open("rb") as source:
                        shutil.copyfileobj(source, destination)
                except BaseException:
                    destination.close()
                    archive.unlink(missing_ok=True)
                    raise
        finally:
            staged.unlink(missing_ok=True)


def restore(archive, data):
    if data.exists() and (not data.is_dir() or any(data.iterdir())):
        raise ValueError("restore_exists")
    data.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=data.parent) as scratch:
        staged = Path(scratch) / "instance"
        staged.mkdir(mode=0o700)
        try:
            with ZipFile(archive) as package:
                names = package.namelist()
                if len(set(names)) != len(names) or not REQUIRED_BACKUP <= set(names) <= REQUIRED_BACKUP | {CONFIG}:
                    raise ValueError("bad_backup")
                for filename in names:
                    with package.open(filename) as source, (staged / filename).open("xb") as file:
                        shutil.copyfileobj(source, file)
            check_storage(staged)
            if CONFIG in names:
                config_for(staged)
        except (BadZipFile, NotImplementedError) as error:
            raise ValueError("bad_backup") from error
        # A restored copy starts with fresh sessions even if backed-up browsers are still active.
        (staged / "session.key").write_bytes(os.urandom(32))
        with closing(connect(staged / DATABASE)) as db:
            for table in ("visits", "grants", "attempts"):
                if db.execute("SELECT 1 FROM sqlite_master WHERE name=? AND type='table'", (table,)).fetchone():
                    db.execute(f"DELETE FROM {table}")
        if data.exists():
            data.rmdir()
        staged.rename(data)


def parse(argv):
    parser = argparse.ArgumentParser(prog="capsule", description="Love Time Capsule")
    parser.add_argument("--data", type=Path)
    parser.add_argument("--language", choices=LOCALES)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("launch", "serve"):
        server = commands.add_parser(name, help=f"{name.capitalize()} the web application")
        server.add_argument("--port", type=int, help="default: 520")
        server.add_argument("--family", choices=FAMILIES)
        server.add_argument("--scope", choices=SCOPES)
    manage = commands.add_parser("manage", help="Manage an instance")
    operations = manage.add_subparsers(dest="operation", required=True)
    setup = operations.add_parser("setup", help="Run the setup wizard or configure a scripted installation")
    setup.add_argument("--non-interactive", action="store_true")
    setup.add_argument("--port", type=int)
    setup.add_argument("--family", choices=FAMILIES)
    setup.add_argument("--scope", choices=SCOPES)
    operations.add_parser("doctor", help="Check the database and configured addresses")
    operations.add_parser("upgrade", help="Apply database migrations")
    passwords = operations.add_parser("password", help="Manage passwords").add_subparsers(dest="action", required=True)
    reset = passwords.add_parser("reset", help="Reset a password locally")
    reset.add_argument("target", choices=("gate", "admin"))
    for name in ("backup", "restore"):
        operation = operations.add_parser(name, help=f"{name.capitalize()} an instance")
        operation.add_argument("archive", type=Path)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse(argv)
    t = Language(args.language or detect_language())
    try:
        explicit_data = args.data or os.environ.get("CAPSULE_DATA")
        remembered = INSTANCE.read_text(encoding="utf-8").strip() if not explicit_data and INSTANCE.is_file() else None
        data = Path(explicit_data or remembered or ROOT / "data").expanduser().resolve()
        if args.command == "manage" and args.operation == "restore":
            restore(args.archive.resolve(), data)
            print(f"{t('restore_ok')}  {data}")
            return 0

        config = config_for(data)
        t.code = args.language or config.language
        if args.command in ("launch", "serve"):
            overrides = {key: getattr(args, key) for key in ("port", "family", "scope") if getattr(args, key) is not None}
            config = replace(config, **overrides)
            if args.command == "launch" and not (data / DATABASE).exists():
                default = data
                data, config = configure(data, config, t, choose_directory=not explicit_data)
                if not explicit_data and data != default:
                    INSTANCE.write_text(str(data), encoding="utf-8")
            elif args.command == "serve" and not (data / DATABASE).exists():
                raise ValueError("needs_setup")
            elif args.command == "launch" and not overrides and os.isatty(0) and os.isatty(1):
                action = choose(t, "title", [("serve", t("open")), ("setup", t("setup_ok").rstrip("。."))], "serve")
                if action == "setup":
                    data, config = configure(data, config, t)
            serve(data, config, t)
        elif args.operation == "setup":
            if args.non_interactive:
                changed = {key: getattr(args, key) for key in ("port", "family", "scope") if getattr(args, key) is not None}
                config = replace(config, language=t.code, **changed)
                initial = None
                if not (data / DATABASE).exists():
                    initial = tuple(os.environ.get(key, "") for key in ("CAPSULE_SETUP_GATE", "CAPSULE_SETUP_ADMIN"))
                    if any(not 12 <= len(value) <= 256 or not value.strip() for value in initial):
                        raise ValueError("length")
                    if initial[0] == initial[1]:
                        raise ValueError("distinct")
                with bound_sockets(config):
                    data.mkdir(mode=0o700, parents=True, exist_ok=True)
                    write_config(data, config)
                    initialize(data, t, initial)
                print(t("setup_ok"))
            else:
                configure(data, config, t)
        elif args.operation == "doctor":
            print(f"{t('data')}  {data}")
            check_storage(data)
            with tempfile.TemporaryFile(dir=data):
                pass
            print(f"{t('db_check')}  {t('ok')}")
            with bound_sockets(config):
                labels = ", ".join(address_label(host, config.port) for _, host in config.addresses())
                print(f"{t('port_check')}  {labels}  {t('ok')}")
        else:
            if not (data / DATABASE).is_file():
                raise ValueError("needs_setup")
            if args.operation == "password":
                reset_password(data, args.target, t)
                print(t("reset_ok"))
            elif args.operation == "backup":
                backup(data, args.archive.resolve())
                print(f"{t('backup_ok')}  {args.archive.resolve()}")
            elif args.operation == "upgrade":
                check_storage(data)
                with closing(connect(data / DATABASE)) as db:
                    before = db.execute("PRAGMA user_version").fetchone()[0]
                create_app(data)
                with closing(connect(data / DATABASE)) as db:
                    after = db.execute("PRAGMA user_version").fetchone()[0]
                print(f"{t('upgrade_ok')}  SQLite schema {before} → {after}")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\n" + t("cancelled"))
        return 130
    except ValueError as error:
        message = str(error)
        try:
            message = t(message)
        except KeyError:
            pass
        print(message)
        return 1
    except OSError as error:
        if args.command in ("launch", "serve") or args.operation == "doctor":
            print(t("bind"))
        print(error)
        return 1
    except (RuntimeError, sqlite3.Error) as error:
        print(error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

