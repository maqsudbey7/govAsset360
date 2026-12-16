"""File storage abstraction. Local disk now; an object store can implement the same three calls."""

import uuid
from pathlib import Path
from typing import Protocol

from config import get_settings

SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg", "photo"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "photo"),
    (b"%PDF-", "application/pdf", "document"),
)


def detect(content: bytes) -> tuple[str, str] | None:
    """Type from the file's own bytes; the client's name and Content-Type are not trusted."""
    for magic, content_type, kind in SIGNATURES:
        if content.startswith(magic):
            return content_type, kind
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp", "photo"
    return None


class Storage(Protocol):
    def save(self, organization_id: uuid.UUID, content: bytes) -> str: ...
    def read(self, key: str) -> bytes: ...


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root

    def save(self, organization_id: uuid.UUID, content: bytes) -> str:
        key = f"{organization_id}/{uuid.uuid4().hex}"  # never derived from user input
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return key

    def read(self, key: str) -> bytes:
        return (self.root / key).read_bytes()


def get_storage() -> Storage:
    return LocalStorage(Path(get_settings().upload_dir))
