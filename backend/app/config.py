from os import environ
from pathlib import Path

from dotenv import dotenv_values

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def get_setting(name: str) -> str | None:
    if name in environ:
        return environ[name]
    return dotenv_values(PROJECT_ROOT / ".env", interpolate=False).get(name)
