"""Pack, validate, inspect, and safely unpack Agent Package archives."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import stat
import tempfile
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, BinaryIO

from agentpkg.errors import AgentPackageError, ArchiveSafetyError, IntegrityError
from agentpkg.safety import (
    DEFAULT_LIMITS,
    ArchiveLimits,
    checked_regular_members,
    validate_member_path,
)
from agentpkg.schemas import validate_event_schema, validate_manifest_schema

MANIFEST_PATH = "agent-package.json"
CHECKSUM_PATH = "checksums.sha256"
FIXED_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
IGNORED_SOURCE_PARTS = {".git", ".pytest_cache", ".ruff_cache", "__pycache__"}
IGNORED_SOURCE_NAMES = {".DS_Store"}


@dataclass(frozen=True)
class ValidationReport:
    validation_level: str
    package_id: str
    spec_version: str
    task_title: str
    profiles: tuple[str, ...]
    capabilities: tuple[str, ...]
    artifact_count: int
    embedded_artifact_count: int
    event_count: int
    disclosure_level: str
    member_count: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _sha256_stream(handle: BinaryIO) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: handle.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _load_json_bytes(content: bytes, *, label: str, limit: int) -> Any:
    if len(content) > limit:
        raise ArchiveSafetyError(f"{label} exceeds the metadata size limit.")
    try:
        return json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AgentPackageError(f"{label} is not valid UTF-8 JSON.") from exc


def _parse_events(content: bytes, *, limits: ArchiveLimits) -> list[dict[str, Any]]:
    if len(content) > limits.max_member_bytes:
        raise ArchiveSafetyError("Event log exceeds the member size limit.")
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AgentPackageError("Event log is not valid UTF-8.") from exc

    events: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    expected_seq = 1
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            event = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise AgentPackageError(f"Event line {line_number} is not valid JSON.") from exc
        validate_event_schema(event, line_number=line_number)
        if event["seq"] != expected_seq:
            raise IntegrityError(
                f"Event sequence must be contiguous: expected {expected_seq}, got {event['seq']}."
            )
        if event["id"] in seen_ids:
            raise IntegrityError(f"Event id is duplicated: {event['id']}")
        seen_ids.add(event["id"])
        events.append(event)
        expected_seq += 1
    return events


def _validate_manifest_relationships(
    manifest: dict[str, Any],
    *,
    member_names: set[str],
    member_bytes: dict[str, bytes] | None,
    member_paths: dict[str, Path] | None,
    archive: zipfile.ZipFile | None,
    limits: ArchiveLimits,
) -> tuple[int, int]:
    artifacts = manifest.get("artifacts") or []
    artifact_ids: set[str] = set()
    artifact_paths: set[str] = set()
    embedded_count = 0
    for artifact in artifacts:
        artifact_id = artifact["id"]
        if artifact_id in artifact_ids:
            raise IntegrityError(f"Artifact id is duplicated: {artifact_id}")
        artifact_ids.add(artifact_id)
        path = artifact.get("path")
        if not path:
            continue
        path = validate_member_path(path)
        if path in {MANIFEST_PATH, CHECKSUM_PATH}:
            raise IntegrityError(f"Reserved path cannot be declared as an artifact: {path}")
        if path in artifact_paths:
            raise IntegrityError(f"Artifact path is duplicated: {path}")
        artifact_paths.add(path)
        if path not in member_names:
            raise IntegrityError(f"Embedded artifact is missing: {path}")
        actual_hash, actual_size = _member_digest_and_size(
            path,
            member_bytes=member_bytes,
            member_paths=member_paths,
            archive=archive,
        )
        expected_hash = artifact.get("sha256")
        expected_size = artifact.get("size_bytes")
        if expected_hash != actual_hash or expected_size != actual_size:
            raise IntegrityError(f"Artifact metadata does not match embedded bytes: {path}")
        embedded_count += 1

    for artifact in artifacts:
        for source_id in artifact.get("source_artifact_ids") or []:
            if source_id not in artifact_ids:
                raise IntegrityError(
                    f"Artifact {artifact['id']} references unknown source artifact {source_id}."
                )
    for entrypoint in manifest.get("entrypoints") or []:
        if entrypoint not in artifact_ids:
            raise IntegrityError(f"Entrypoint references unknown artifact: {entrypoint}")

    event_count = 0
    event_log = manifest.get("event_log")
    if event_log:
        path = validate_member_path(event_log["path"])
        if path not in member_names:
            raise IntegrityError(f"Declared event log is missing: {path}")
        content = _member_content(
            path,
            member_bytes=member_bytes,
            member_paths=member_paths,
            archive=archive,
        )
        events = _parse_events(content, limits=limits)
        if event_log.get("sha256") != _sha256_bytes(content):
            raise IntegrityError("Event log hash does not match embedded bytes.")
        if event_log.get("size_bytes") != len(content):
            raise IntegrityError("Event log size does not match embedded bytes.")
        if event_log.get("event_count") != len(events):
            raise IntegrityError("Event log count does not match embedded events.")
        event_ids = {event["id"] for event in events}
        for artifact in artifacts:
            generated_by = artifact.get("generated_by")
            if generated_by and generated_by not in event_ids:
                raise IntegrityError(
                    f"Artifact {artifact['id']} references unknown generating event {generated_by}."
                )
        event_count = len(events)

    profile_ids: set[str] = set()
    for profile in manifest.get("profiles") or []:
        profile_id = profile["id"]
        if profile_id in profile_ids:
            raise IntegrityError(f"Profile is declared more than once: {profile_id}")
        profile_ids.add(profile_id)
        descriptor = profile.get("descriptor")
        if descriptor:
            descriptor = validate_member_path(descriptor)
            if descriptor not in member_names:
                raise IntegrityError(f"Profile descriptor is missing: {descriptor}")
    return embedded_count, event_count


def _member_content(
    path: str,
    *,
    member_bytes: dict[str, bytes] | None,
    member_paths: dict[str, Path] | None,
    archive: zipfile.ZipFile | None,
) -> bytes:
    if member_bytes is not None and path in member_bytes:
        return member_bytes[path]
    if member_paths is not None and path in member_paths:
        return member_paths[path].read_bytes()
    if archive is None:
        raise RuntimeError("No package content source was provided.")
    with archive.open(path, "r") as handle:
        return handle.read()


def _member_digest_and_size(
    path: str,
    *,
    member_bytes: dict[str, bytes] | None,
    member_paths: dict[str, Path] | None,
    archive: zipfile.ZipFile | None,
) -> tuple[str, int]:
    if member_bytes is not None and path in member_bytes:
        content = member_bytes[path]
        return _sha256_bytes(content), len(content)
    if member_paths is not None and path in member_paths:
        source_path = member_paths[path]
        return _file_sha256(source_path), source_path.stat().st_size
    if archive is None:
        raise RuntimeError("No package content source was provided.")
    with archive.open(path, "r") as handle:
        return _sha256_stream(handle), archive.getinfo(path).file_size


def _parse_checksums(content: bytes, *, limit: int) -> dict[str, str]:
    if len(content) > limit:
        raise ArchiveSafetyError("Checksum manifest exceeds the metadata size limit.")
    try:
        lines = content.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise IntegrityError("Checksum manifest is not valid UTF-8.") from exc
    result: dict[str, str] = {}
    for line_number, line in enumerate(lines, start=1):
        if not line:
            continue
        if len(line) < 67 or line[64:66] != "  ":
            raise IntegrityError(f"Checksum line {line_number} has an invalid format.")
        digest = line[:64]
        path = validate_member_path(line[66:])
        if any(character not in "0123456789abcdef" for character in digest):
            raise IntegrityError(f"Checksum line {line_number} has an invalid SHA-256 value.")
        if path == CHECKSUM_PATH or path in result:
            raise IntegrityError(f"Checksum path is reserved or duplicated: {path}")
        result[path] = digest
    return result


def validate_package(
    package_path: str | Path,
    *,
    limits: ArchiveLimits = DEFAULT_LIMITS,
) -> ValidationReport:
    path = Path(package_path)
    if not path.is_file():
        raise AgentPackageError(f"Package does not exist: {path}")
    if path.stat().st_size > limits.max_archive_bytes:
        raise ArchiveSafetyError("Archive exceeds the compressed size limit.")

    try:
        archive = zipfile.ZipFile(path, "r")
    except zipfile.BadZipFile as exc:
        raise AgentPackageError("Package is not a valid ZIP archive.") from exc

    with archive:
        report, _, _ = _validate_open_archive(archive, limits=limits)
    return report


def _validate_open_archive(
    archive: zipfile.ZipFile,
    *,
    limits: ArchiveLimits,
) -> tuple[ValidationReport, dict[str, Any], frozenset[str]]:
    regular = checked_regular_members(archive, limits=limits)
    member_names = {info.filename for info in regular}
    if MANIFEST_PATH not in member_names or CHECKSUM_PATH not in member_names:
        raise IntegrityError("Package is missing agent-package.json or checksums.sha256.")

    manifest_content = _read_limited_member(
        archive, MANIFEST_PATH, limit=limits.max_metadata_bytes
    )
    manifest = _load_json_bytes(
        manifest_content,
        label=MANIFEST_PATH,
        limit=limits.max_metadata_bytes,
    )
    validate_manifest_schema(manifest)

    checksum_content = _read_limited_member(
        archive, CHECKSUM_PATH, limit=limits.max_metadata_bytes
    )
    checksums = _parse_checksums(checksum_content, limit=limits.max_metadata_bytes)
    expected_paths = member_names - {CHECKSUM_PATH}
    if set(checksums) != expected_paths:
        missing = sorted(expected_paths - set(checksums))
        extra = sorted(set(checksums) - expected_paths)
        raise IntegrityError(f"Checksum file set mismatch; missing={missing}, extra={extra}.")
    for member_path, expected_hash in checksums.items():
        with archive.open(member_path, "r") as handle:
            if _sha256_stream(handle) != expected_hash:
                raise IntegrityError(f"Checksum mismatch: {member_path}")

    embedded_count, event_count = _validate_manifest_relationships(
        manifest,
        member_names=member_names,
        member_bytes=None,
        member_paths=None,
        archive=archive,
        limits=limits,
    )

    report = ValidationReport(
        validation_level="core",
        package_id=manifest["package_id"],
        spec_version=manifest["spec_version"],
        task_title=manifest["task"]["title"],
        profiles=tuple(profile["id"] for profile in manifest["profiles"]),
        capabilities=tuple(manifest["capabilities"]),
        artifact_count=len(manifest["artifacts"]),
        embedded_artifact_count=embedded_count,
        event_count=event_count,
        disclosure_level=manifest["disclosure"]["level"],
        member_count=len(member_names),
    )
    return report, manifest, frozenset(member_names)


def _read_limited_member(archive: zipfile.ZipFile, path: str, *, limit: int) -> bytes:
    info = archive.getinfo(path)
    if info.file_size > limit:
        raise ArchiveSafetyError(f"Metadata member exceeds the size limit: {path}")
    with archive.open(info, "r") as handle:
        content = handle.read(limit + 1)
    if len(content) > limit:
        raise ArchiveSafetyError(f"Metadata member exceeds the size limit: {path}")
    return content


def _source_file_map(source: Path) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for candidate in source.rglob("*"):
        relative = candidate.relative_to(source)
        if (
            any(part in IGNORED_SOURCE_PARTS for part in relative.parts)
            or candidate.name in IGNORED_SOURCE_NAMES
            or candidate.suffix in {".pyc", ".pyo"}
        ):
            continue
        if candidate.is_symlink():
            raise ArchiveSafetyError(f"Source directory contains a symbolic link: {relative}")
        if candidate.is_dir():
            continue
        if not candidate.is_file():
            raise ArchiveSafetyError(f"Source directory contains a non-regular file: {relative}")
        archive_path = validate_member_path(relative.as_posix())
        if archive_path == CHECKSUM_PATH:
            continue
        result[archive_path] = candidate
    return result


def _hydrate_manifest(
    manifest: dict[str, Any],
    *,
    source_files: dict[str, Path],
    limits: ArchiveLimits,
) -> tuple[dict[str, Any], set[str]]:
    hydrated = copy.deepcopy(manifest)
    allowed_paths = {MANIFEST_PATH}

    for artifact in hydrated.get("artifacts") or []:
        path = artifact.get("path")
        if not path:
            continue
        path = validate_member_path(path)
        source_path = source_files.get(path)
        if source_path is None:
            raise IntegrityError(f"Embedded artifact source is missing: {path}")
        artifact["sha256"] = _file_sha256(source_path)
        artifact["size_bytes"] = source_path.stat().st_size
        allowed_paths.add(path)

    event_log = hydrated.get("event_log")
    if event_log:
        path = validate_member_path(event_log["path"])
        source_path = source_files.get(path)
        if source_path is None:
            raise IntegrityError(f"Event log source is missing: {path}")
        content = source_path.read_bytes()
        events = _parse_events(content, limits=limits)
        event_log["sha256"] = _sha256_bytes(content)
        event_log["size_bytes"] = len(content)
        event_log["event_count"] = len(events)
        allowed_paths.add(path)

    for profile in hydrated.get("profiles") or []:
        descriptor = profile.get("descriptor")
        if descriptor:
            descriptor = validate_member_path(descriptor)
            if descriptor not in source_files:
                raise IntegrityError(f"Profile descriptor source is missing: {descriptor}")
            allowed_paths.add(descriptor)

    validate_manifest_schema(hydrated)
    member_bytes = {MANIFEST_PATH: _canonical_json(hydrated)}
    _validate_manifest_relationships(
        hydrated,
        member_names=allowed_paths,
        member_bytes=member_bytes,
        member_paths=source_files,
        archive=None,
        limits=limits,
    )
    return hydrated, allowed_paths


def _file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return _sha256_stream(handle)


def pack_directory(
    source_directory: str | Path,
    output_path: str | Path,
    *,
    limits: ArchiveLimits = DEFAULT_LIMITS,
    overwrite: bool = False,
) -> ValidationReport:
    source = Path(source_directory)
    output = Path(output_path)
    if not source.is_dir():
        raise AgentPackageError(f"Source directory does not exist: {source}")
    if output.exists() and not output.is_file():
        raise AgentPackageError(f"Output path exists and is not a regular file: {output}")
    if output.exists() and not overwrite:
        raise AgentPackageError(
            f"Output already exists; pass overwrite=True to replace it: {output}"
        )
    if output.resolve().is_relative_to(source.resolve()):
        raise AgentPackageError("Output package must be outside the source directory.")
    source_files = _source_file_map(source)
    manifest_path = source_files.get(MANIFEST_PATH)
    if manifest_path is None:
        raise IntegrityError("Source directory is missing agent-package.json.")
    manifest = _load_json_bytes(
        manifest_path.read_bytes(),
        label=MANIFEST_PATH,
        limit=limits.max_metadata_bytes,
    )
    hydrated, allowed_paths = _hydrate_manifest(
        manifest,
        source_files=source_files,
        limits=limits,
    )
    extra_paths = sorted(set(source_files) - allowed_paths)
    if extra_paths:
        raise IntegrityError(
            "Source directory contains unreferenced files; declare them as artifacts or profile "
            f"descriptors: {extra_paths}"
        )

    manifest_content = _canonical_json(hydrated)
    member_hashes = {MANIFEST_PATH: _sha256_bytes(manifest_content)}
    total_uncompressed = len(manifest_content)
    for archive_path in sorted(allowed_paths - {MANIFEST_PATH}):
        source_path = source_files[archive_path]
        size = source_path.stat().st_size
        if size > limits.max_member_bytes:
            raise ArchiveSafetyError(f"Source member exceeds the size limit: {archive_path}")
        total_uncompressed += size
        if total_uncompressed > limits.max_total_uncompressed_bytes:
            raise ArchiveSafetyError("Source directory exceeds the total uncompressed size limit.")
        member_hashes[archive_path] = _file_sha256(source_path)
    if len(member_hashes) + 1 > limits.max_members:
        raise ArchiveSafetyError("Source directory contains too many package members.")
    checksum_content = "".join(
        f"{digest}  {archive_path}\n"
        for archive_path, digest in sorted(member_hashes.items())
    ).encode("utf-8")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        prefix=f".{output.name}.",
        suffix=".tmp",
        dir=output.parent,
        delete=False,
    ) as temporary_handle:
        temporary = Path(temporary_handle.name)
    try:
        with zipfile.ZipFile(
            temporary,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=9,
            allowZip64=True,
        ) as archive:
            _write_zip_bytes(archive, MANIFEST_PATH, manifest_content)
            for archive_path in sorted(allowed_paths - {MANIFEST_PATH}):
                info = zipfile.ZipInfo(archive_path, date_time=FIXED_ZIP_TIMESTAMP)
                info.create_system = 3
                info.external_attr = (stat.S_IFREG | 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with (
                    source_files[archive_path].open("rb") as source_handle,
                    archive.open(info, "w", force_zip64=True) as target_handle,
                ):
                    shutil.copyfileobj(source_handle, target_handle, length=1024 * 1024)
            _write_zip_bytes(archive, CHECKSUM_PATH, checksum_content)
        if temporary.stat().st_size > limits.max_archive_bytes:
            raise ArchiveSafetyError("Created archive exceeds the compressed size limit.")
        os.replace(temporary, output)
    finally:
        if temporary.exists():
            temporary.unlink()
    return validate_package(output, limits=limits)


def _write_zip_bytes(archive: zipfile.ZipFile, archive_path: str, content: bytes) -> None:
    info = zipfile.ZipInfo(archive_path, date_time=FIXED_ZIP_TIMESTAMP)
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    archive.writestr(info, content)


def inspect_package(
    package_path: str | Path,
    *,
    limits: ArchiveLimits = DEFAULT_LIMITS,
) -> dict[str, Any]:
    return validate_package(package_path, limits=limits).to_dict()


def unpack_package(
    package_path: str | Path,
    output_directory: str | Path,
    *,
    limits: ArchiveLimits = DEFAULT_LIMITS,
) -> ValidationReport:
    report = validate_package(package_path, limits=limits)
    destination = Path(output_directory)
    if destination.exists():
        if not destination.is_dir():
            raise ArchiveSafetyError(f"Output path is not a directory: {destination}")
        if any(destination.iterdir()):
            raise ArchiveSafetyError(f"Output directory is not empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(package_path, "r") as archive:
        regular = checked_regular_members(archive, limits=limits)
        for info in regular:
            relative = validate_member_path(info.filename)
            target = destination.joinpath(*relative.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info, "r") as source_handle, target.open("xb") as target_handle:
                shutil.copyfileobj(source_handle, target_handle, length=1024 * 1024)
    return report
