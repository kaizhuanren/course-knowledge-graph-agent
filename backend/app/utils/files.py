import hashlib
import re
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def safe_extension(filename: str) -> str:
    name = filename.rsplit(".", 1)
    return name[-1].lower() if len(name) == 2 else ""


def normalize_term(text: str) -> str:
    return re.sub(r"\s+", "", text.strip().lower())
