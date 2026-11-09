import os
from pathlib import Path

from dotenv import load_dotenv


ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def get_openai_api_key() -> str:
    """Load local configuration without exposing credentials."""
    load_dotenv(ENV_PATH, override=False, encoding="utf-8-sig")
    key = os.getenv("OPENAI_API_KEY", "").strip()
    normalized = key.lower().replace("-", "_").replace(" ", "_")
    if (
        not key
        or normalized in {"sk_...", "sk_xxx", "sk_test", "test", "changeme", "none"}
        or any(marker in normalized for marker in (
            "placeholder", "your_", "replace_", "insert_", "api_key", "tvoj_", "vas_",
        ))
        or set(key) <= {"x", "X", ".", "*"}
    ):
        raise ValueError("V datoteki .env nastavite veljaven OPENAI_API_KEY.")
    return key
