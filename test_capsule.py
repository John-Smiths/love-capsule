import io
import os
from contextlib import redirect_stdout
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app import create_app
from capsule import ServerConfig, backup, bound_sockets, config_for, main, restore, write_config
from cli_locale import LOCALES, TEXT, detect_language


GATE = "installer-test-shared"
ADMIN = "installer-test-author"
NEXT_ADMIN = "another-author-password"
HEADERS = {"X-Capsule-Request": "1"}


class ManagementTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.data = self.root / "original"

    def free_port(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            return sock.getsockname()[1]

    def test_wizard_creates_localized_config_and_passwords(self):
        port = self.free_port()
        answers = ["6", "1", "1", "70000", str(port)]
        passwords = [GATE, GATE, ADMIN, ADMIN]
        with patch("builtins.input", side_effect=answers), patch("capsule.getpass", side_effect=passwords):
            with redirect_stdout(io.StringIO()) as output:
                result = main(["--data", str(self.data), "--language", "en", "manage", "setup"])
        self.assertEqual(result, 0, output.getvalue())
        self.assertIn("Configuration enregistrée.", output.getvalue())
        self.assertEqual(config_for(self.data), ServerConfig(port, "ipv4", "local", "fr"))
        client = create_app(self.data).test_client()
        self.assertEqual(client.post("/api/enter", json={"password": GATE}, headers=HEADERS).status_code, 200)

    def test_scripted_setup_and_all_locales_cover_english_keys(self):
        port = self.free_port()
        with patch.dict(os.environ, {"CAPSULE_SETUP_GATE": GATE, "CAPSULE_SETUP_ADMIN": ADMIN}):
            with redirect_stdout(io.StringIO()) as output:
                result = main(["--data", str(self.data), "--language", "ar", "manage",
                               "setup", "--non-interactive", "--port", str(port)])
        self.assertEqual(result, 0, output.getvalue())
        self.assertEqual(config_for(self.data), ServerConfig(port=port, language="ar"))
        from catalog import CATALOG

        self.assertEqual(len(CATALOG), 15)
        for language, catalog in CATALOG.items():
            for group in ("cli", "ui"):
                self.assertEqual(set(catalog[group]), set(CATALOG["en"][group]), language)
        self.assertEqual(CATALOG["ar"]["dir"], "rtl")

    def test_default_settings_and_legacy_listener(self):
        defaults = config_for(self.data)
        self.assertEqual(defaults.port, 520)
        self.assertEqual(defaults.addresses(), [(socket.AF_INET, "127.0.0.1")])
        create_app(self.data, (GATE, ADMIN))
        self.assertEqual(config_for(self.data).addresses(), [(socket.AF_INET, "0.0.0.0")])

    def test_bind_releases_sockets_after_failure(self):
        port = self.free_port()
        config = ServerConfig(port=port)
        with bound_sockets(config) as sockets:
            sockets[0].listen()
            with self.assertRaises(OSError):
                with bound_sockets(config):
                    self.fail("port should be occupied")
        with bound_sockets(config):
            pass

    def test_reset_and_backup_restore(self):
        live = create_app(self.data, (GATE, ADMIN)).test_client()
        write_config(self.data, ServerConfig(port=5252, family="dual", language="ja"))
        self.assertEqual(live.post("/api/enter", json={"password": GATE}, headers=HEADERS).status_code, 200)
        self.assertEqual(live.post("/api/admin", json={"password": ADMIN}, headers=HEADERS).status_code, 200)
        letter = live.post(
            "/api/admin/entries",
            data={"title": "测试", "body": "备份正文", "mode": "open", "published": "1"},
            headers=HEADERS,
        )
        self.assertEqual(letter.status_code, 200)
        url = "/api/entries/" + letter.json["id"]
        with patch("capsule.getpass", side_effect=[NEXT_ADMIN, NEXT_ADMIN]), redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--data", str(self.data), "manage", "password", "reset", "admin"]), 0)
        self.assertFalse(live.get("/api/status").json["admin"])
        self.assertTrue(live.get("/api/status").json["gate"])
        self.assertEqual(live.post("/api/admin", json={"password": NEXT_ADMIN}, headers=HEADERS).status_code, 200)

        archive = self.root / "snapshot.capsule-backup"
        backup(self.data, archive)
        with self.assertRaises(FileExistsError):
            backup(self.data, archive)
        recovered = self.root / "recovered"
        restore(archive, recovered)
        self.assertEqual(config_for(recovered), config_for(self.data))
        self.assertEqual((recovered / "content.key").read_bytes(), (self.data / "content.key").read_bytes())
        self.assertNotEqual((recovered / "session.key").read_bytes(), (self.data / "session.key").read_bytes())
        client = create_app(recovered).test_client()
        client.set_cookie("capsule_session", live.get_cookie("capsule_session").value)
        self.assertEqual(client.get(url).status_code, 401)
        self.assertEqual(client.post("/api/enter", json={"password": GATE}, headers=HEADERS).status_code, 200)
        self.assertIn("备份正文", client.get(url).json["html"])
        with self.assertRaisesRegex(ValueError, "restore_exists"):
            restore(archive, recovered)

    def test_installer_language_detection(self):
        for system_value, language in [("zh_TW.UTF-8", "zh-TW"), ("zh_CN", "zh-CN"), ("fr_CA", "fr"), ("es_MX", "es")]:
            with patch.dict(os.environ, {"LC_ALL": system_value}):
                self.assertEqual(detect_language(), language)
        self.assertTrue(all(len(row) == len(LOCALES) for row in TEXT.values()))


if __name__ == "__main__":
    unittest.main()

