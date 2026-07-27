"""ZIP safety policy shared by validation and extraction."""

from __future__ import annotations

import re
import stat
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from agentpkg.errors import ArchiveSafetyError


@dataclass(frozen=True)
class ArchiveLimits:
    max_archive_bytes: int = 512 * 1024 * 1024
    max_members: int = 10_000
    max_member_bytes: int = 512 * 1024 * 1024
    max_total_uncompressed_bytes: int = 2 * 1024 * 1024 * 1024
    max_compression_ratio: int = 200
    compression_ratio_floor_bytes: int = 1024 * 1024
    max_metadata_bytes: int = 16 * 1024 * 1024


DEFAULT_LIMITS = ArchiveLimits()
_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")


def validate_member_path(value: str) -> str:
    if not value or "\x00" in value:
        raise ArchiveSafetyError("Archive member path is empty or contains NUL.")
    if "\\" in value:
        raise ArchiveSafetyError(f"Archive member path uses a backslash: {value!r}")
    if value.startswith("/") or _DRIVE_PREFIX_RE.match(value):
        raise ArchiveSafetyError(f"Archive member path is absolute or drive-qualified: {value!r}")
    if value != unicodedata.normalize("NFC", value):
        raise ArchiveSafetyError(f"Archive member path is not NFC-normalized: {value!r}")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ArchiveSafetyError(f"Archive member path contains a control character: {value!r}")
    if "//" in value:
        raise ArchiveSafetyError(f"Archive member path contains an empty segment: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ArchiveSafetyError(f"Archive member path is not a canonical relative path: {value!r}")
    return path.as_posix()


def checked_regular_members(
    archive: zipfile.ZipFile,
    *,
    limits: ArchiveLimits = DEFAULT_LIMITS,
) -> list[zipfile.ZipInfo]:
    infos = archive.infolist()
    if len(infos) > limits.max_members:
        raise ArchiveSafetyError("Archive contains too many members.")

    names: set[str] = set()
    total_uncompressed = 0
    regular: list[zipfile.ZipInfo] = []
    for info in infos:
        name = validate_member_path(info.filename.rstrip("/"))
        if name in names:
            raise ArchiveSafetyError(f"Archive contains duplicate member path: {name}")
        names.add(name)
        if info.flag_bits & 0x1:
            raise ArchiveSafetyError(f"Archive contains encrypted member: {name}")

        mode = (info.external_attr >> 16) & 0xFFFF
        file_type = stat.S_IFMT(mode)
        if file_type and file_type not in {stat.S_IFREG, stat.S_IFDIR}:
            raise ArchiveSafetyError(f"Archive contains a non-regular member: {name}")
        if info.is_dir():
            continue
        if info.file_size > limits.max_member_bytes:
            raise ArchiveSafetyError(f"Archive member exceeds the size limit: {name}")
        total_uncompressed += info.file_size
        if total_uncompressed > limits.max_total_uncompressed_bytes:
            raise ArchiveSafetyError("Archive exceeds the total uncompressed size limit.")
        if (
            info.file_size >= limits.compression_ratio_floor_bytes
            and info.compress_size > 0
            and info.file_size > info.compress_size * limits.max_compression_ratio
        ):
            raise ArchiveSafetyError(f"Archive member has a suspicious compression ratio: {name}")
        regular.append(info)
    return regular
