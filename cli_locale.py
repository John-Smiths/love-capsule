"""Language selection for the installer and terminal management commands."""
import ctypes
import locale
import os

from catalog import CATALOG

LOCALES = tuple(CATALOG)
LANGUAGE_NAMES = tuple(locale["name"] for locale in CATALOG.values())
TEXT = {
    key: tuple(catalog["cli"].get(key, fallback) for catalog in CATALOG.values())
    for key, fallback in CATALOG["en"]["cli"].items()
}


def detect_language():
    candidates = [os.environ.get("LC_ALL"), os.environ.get("LC_MESSAGES"), os.environ.get("LANG")]
    if os.name == "nt":
        name = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(name, len(name)):
            candidates.append(name.value)
    candidates.append(locale.getlocale()[0])
    bases = {code.split("-")[0]: code for code in reversed(LOCALES)}
    for candidate in filter(None, candidates):
        parts = candidate.lower().replace("_", "-").split(".")[0].split("-")
        base = parts[0]
        if base in {"c", "posix"}:
            continue
        if base in {"zh", "chinese"}:
            return "zh-TW" if set(parts[1:]) & {"hant", "tw", "hk", "mo", "taiwan"} else "zh-CN"
        return bases.get(base, "en")
    return "en"


class Language:
    def __init__(self, code):
        self.code = code

    def __call__(self, key):
        return TEXT[key][LOCALES.index(self.code)]

