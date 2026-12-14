"""Shared locale metadata and independent web/CLI translations."""
import json
from pathlib import Path

ORDER = ("zh-CN", "zh-TW", "en", "ja", "es", "fr", "de", "pt-BR", "ko", "id", "vi", "it", "ar", "hi", "uk")
DIRECTORY = Path(__file__).resolve().parent / "static" / "locales"
CATALOG = {
    code: json.loads((DIRECTORY / f"{code}.json").read_text(encoding="utf-8"))
    for code in ORDER if (DIRECTORY / f"{code}.json").exists()
}

