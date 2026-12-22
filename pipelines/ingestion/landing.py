"""Landing zones: where source files arrive. Local folder for development, GCS in the cloud."""
from __future__ import annotations

import re
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from core.config import Settings

SUPPORTED = (".csv", ".xlsx")


class Landing(Protocol):
    def list(self) -> list[str]: ...
    def read(self, name: str) -> bytes: ...
    def write(self, name: str, data: bytes) -> str: ...


def safe_name(filename: str) -> str:
    """Keep only the final path component and a conservative character set."""
    base = PurePosixPath(filename.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).lstrip(".")
    if not cleaned.lower().endswith(SUPPORTED):
        raise ValueError("only .csv and .xlsx files are accepted")
    return cleaned[-120:]


class LocalLanding:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def list(self) -> list[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.suffix.lower() in SUPPORTED)

    def read(self, name: str) -> bytes:
        return (self.root / name).read_bytes()

    def write(self, name: str, data: bytes) -> str:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return name


class GCSLanding:
    def __init__(self, bucket: str, client: Any = None) -> None:
        from google.cloud import storage

        self.bucket = (client or storage.Client()).bucket(bucket)

    def list(self) -> list[str]:
        return sorted(b.name for b in self.bucket.list_blobs() if b.name.lower().endswith(SUPPORTED))

    def read(self, name: str) -> bytes:
        return self.bucket.blob(name).download_as_bytes()

    def write(self, name: str, data: bytes) -> str:
        self.bucket.blob(name).upload_from_string(data, if_generation_match=0)  # never overwrite an object
        return name


def make_landing(s: Settings) -> Landing:
    return GCSLanding(s.landing_bucket) if s.landing_bucket else LocalLanding(s.landing_dir)
