"""Read-only access to a Core-validated Agent Package."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from agentpkg.errors import AgentPackageError, ArchiveSafetyError
from agentpkg.package import ValidationReport, _validate_open_archive
from agentpkg.safety import DEFAULT_LIMITS, ArchiveLimits, validate_member_path


class PackageView:
    """An inert, bounded reader passed to installed profile adapters."""

    def __init__(
        self,
        package_path: str | Path,
        *,
        limits: ArchiveLimits = DEFAULT_LIMITS,
    ) -> None:
        self.path = Path(package_path)
        self.limits = limits
        self.report: ValidationReport | None = None
        self.manifest: dict[str, Any] = {}
        self._archive: zipfile.ZipFile | None = None
        self._member_names: frozenset[str] = frozenset()

    def __enter__(self) -> PackageView:
        if not self.path.is_file():
            raise AgentPackageError(f"Package does not exist: {self.path}")
        if self.path.stat().st_size > self.limits.max_archive_bytes:
            raise ArchiveSafetyError("Archive exceeds the compressed size limit.")
        try:
            self._archive = zipfile.ZipFile(self.path, "r")
            self.report, self.manifest, self._member_names = _validate_open_archive(
                self._archive,
                limits=self.limits,
            )
        except zipfile.BadZipFile as exc:
            self.close()
            raise AgentPackageError("Package is not a valid ZIP archive.") from exc
        except Exception:
            self.close()
            raise
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    @property
    def member_names(self) -> frozenset[str]:
        return self._member_names

    def has_member(self, path: str) -> bool:
        return validate_member_path(path) in self._member_names

    def read_bytes(self, path: str, *, max_bytes: int | None = None) -> bytes:
        archive_path = validate_member_path(path)
        archive = self._require_open()
        if archive_path not in self._member_names:
            raise AgentPackageError(f"Package member does not exist: {archive_path}")
        limit = max_bytes if max_bytes is not None else self.limits.max_metadata_bytes
        info = archive.getinfo(archive_path)
        if info.file_size > limit:
            raise ArchiveSafetyError(
                f"Package member exceeds the adapter read limit: {archive_path}"
            )
        with archive.open(info, "r") as handle:
            content = handle.read(limit + 1)
        if len(content) > limit:
            raise ArchiveSafetyError(
                f"Package member exceeds the adapter read limit: {archive_path}"
            )
        return content

    def read_json(self, path: str, *, max_bytes: int | None = None) -> Any:
        try:
            return json.loads(self.read_bytes(path, max_bytes=max_bytes).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise AgentPackageError(f"Package member is not valid UTF-8 JSON: {path}") from exc

    def close(self) -> None:
        if self._archive is not None:
            self._archive.close()
            self._archive = None

    def _require_open(self) -> zipfile.ZipFile:
        if self._archive is None:
            raise RuntimeError("PackageView must be used as a context manager.")
        return self._archive
