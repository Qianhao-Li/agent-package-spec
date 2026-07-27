"""Independent, inert reader for the OpenClass RIDOC v1 archive contract."""

from __future__ import annotations

import hashlib
import json
import stat
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

from agentpkg.errors import AgentPackageError, ArchiveSafetyError, IntegrityError
from agentpkg.safety import ArchiveLimits, checked_regular_members

RIDOC_SPEC_VERSION = "1.0"
RIDOC_PROFILE = "learning.lesson"
RIDOC_MEDIA_TYPE = "application/vnd.openclass.ridoc+zip"
RIDOC_LIMITS = ArchiveLimits(
    max_archive_bytes=256 * 1024 * 1024,
    max_members=4096,
    max_member_bytes=1024 * 1024 * 1024,
    max_total_uncompressed_bytes=1024 * 1024 * 1024,
    max_compression_ratio=200,
    compression_ratio_floor_bytes=1024 * 1024,
    max_metadata_bytes=64 * 1024 * 1024,
)
RIDOC_REQUIRED_PATHS = {
    "manifest.json",
    "history/graph.json",
    "timeline/events.jsonl",
    "evidence/index.json",
    "integrity/checksums.json",
}
RIDOC_EXECUTABLE_SUFFIXES = {
    ".app",
    ".bat",
    ".bin",
    ".cmd",
    ".com",
    ".dll",
    ".dmg",
    ".exe",
    ".js",
    ".msi",
    ".ps1",
    ".scr",
    ".sh",
}


@dataclass(frozen=True)
class RidocData:
    path: Path
    source_sha256: str
    manifest: dict[str, Any]
    graph: dict[str, Any]
    events: tuple[dict[str, Any], ...]
    evidence: dict[str, Any]
    snapshots: dict[str, dict[str, Any]]
    checksums: dict[str, str]
    member_names: tuple[str, ...]


def read_ridoc_v1(source_path: str | Path) -> RidocData:
    path = Path(source_path)
    if not path.is_file():
        raise AgentPackageError(f"RIDOC file does not exist: {path}")
    if path.stat().st_size > RIDOC_LIMITS.max_archive_bytes:
        raise ArchiveSafetyError("RIDOC archive exceeds the compressed size limit.")

    try:
        archive = zipfile.ZipFile(path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise AgentPackageError("RIDOC file is not a valid ZIP archive.") from exc

    with archive:
        regular = checked_regular_members(archive, limits=RIDOC_LIMITS)
        info_by_name = {info.filename: info for info in regular}
        member_names = set(info_by_name)
        missing = sorted(RIDOC_REQUIRED_PATHS - member_names)
        if missing:
            raise IntegrityError(f"RIDOC archive is missing required entries: {missing}")
        for name, info in info_by_name.items():
            if PurePosixPath(name).suffix.lower() in RIDOC_EXECUTABLE_SUFFIXES:
                raise ArchiveSafetyError(f"RIDOC archive contains executable content: {name}")
            mode = (info.external_attr >> 16) & 0xFFFF
            if mode and stat.S_ISLNK(mode):
                raise ArchiveSafetyError(f"RIDOC archive contains a symbolic link: {name}")

        integrity = _read_json(archive, "integrity/checksums.json")
        checksums = integrity.get("files") if isinstance(integrity, dict) else None
        if integrity.get("algorithm") != "sha256" or not isinstance(checksums, dict):
            raise IntegrityError("RIDOC integrity manifest is invalid.")
        normalized_checksums: dict[str, str] = {}
        for name, digest in checksums.items():
            if not isinstance(name, str) or not isinstance(digest, str):
                raise IntegrityError("RIDOC integrity manifest contains an invalid entry.")
            if len(digest) != 64 or any(value not in "0123456789abcdef" for value in digest):
                raise IntegrityError(f"RIDOC integrity manifest has an invalid digest: {name}")
            normalized_checksums[name] = digest
        expected_paths = member_names - {"integrity/checksums.json"}
        if set(normalized_checksums) != expected_paths:
            missing_checksums = sorted(expected_paths - set(normalized_checksums))
            extra_checksums = sorted(set(normalized_checksums) - expected_paths)
            raise IntegrityError(
                "RIDOC checksum file set mismatch; "
                f"missing={missing_checksums}, extra={extra_checksums}."
            )
        for name, expected in normalized_checksums.items():
            with archive.open(name, "r") as handle:
                if _sha256_stream(handle) != expected:
                    raise IntegrityError(f"RIDOC checksum mismatch: {name}")

        manifest = _read_json(archive, "manifest.json")
        graph = _read_json(archive, "history/graph.json")
        evidence = _read_json(archive, "evidence/index.json")
        events = _read_events(archive, "timeline/events.jsonl")
        _validate_manifest(manifest)

        snapshots: dict[str, dict[str, Any]] = {}
        for name in sorted(member_names):
            if not name.startswith("state/snapshots/") or not name.endswith(".json"):
                continue
            digest = PurePosixPath(name).stem
            snapshot = _read_json(archive, name)
            if _content_hash(snapshot) != digest:
                raise IntegrityError(f"RIDOC snapshot content hash is invalid: {name}")
            snapshots[digest] = snapshot
        _validate_graph(graph, snapshots)
        _validate_events(events, graph)
        _validate_asset_indexes(manifest, normalized_checksums)

    return RidocData(
        path=path,
        source_sha256=_file_sha256(path),
        manifest=manifest,
        graph=graph,
        events=tuple(events),
        evidence=evidence,
        snapshots=snapshots,
        checksums=normalized_checksums,
        member_names=tuple(sorted(member_names)),
    )


def current_document(ridoc: RidocData) -> tuple[dict[str, Any], str]:
    current_branch = ridoc.graph["current_branch"]
    branch = ridoc.graph["branches"][current_branch]
    head_id = branch["head_commit_id"]
    commit = next(item for item in ridoc.graph["commits"] if item["id"] == head_id)
    snapshot_ref = commit["snapshot_ref"]
    snapshot = ridoc.snapshots[snapshot_ref]
    document = snapshot.get("document")
    if not isinstance(document, dict):
        raise IntegrityError("RIDOC current snapshot does not contain a document object.")
    return document, snapshot_ref


def file_sha256(path: str | Path) -> str:
    return _file_sha256(Path(path))


def _validate_manifest(manifest: Mapping[str, Any]) -> None:
    if manifest.get("spec_version") != RIDOC_SPEC_VERSION:
        raise IntegrityError("Unsupported RIDOC specification version.")
    if manifest.get("profile") != RIDOC_PROFILE:
        raise IntegrityError("Unsupported RIDOC profile.")
    if manifest.get("media_type") != RIDOC_MEDIA_TYPE:
        raise IntegrityError("Unsupported RIDOC media type.")
    if not isinstance(manifest.get("document_id"), str) or not manifest["document_id"]:
        raise IntegrityError("RIDOC manifest is missing document_id.")
    lesson = manifest.get("lesson")
    if not isinstance(lesson, dict) or not isinstance(lesson.get("title"), str):
        raise IntegrityError("RIDOC manifest is missing lesson metadata.")


def _validate_graph(
    graph: Mapping[str, Any],
    snapshots: Mapping[str, Mapping[str, Any]],
) -> None:
    commits = graph.get("commits")
    branches = graph.get("branches")
    if not isinstance(commits, list) or not commits:
        raise IntegrityError("RIDOC history requires at least one commit.")
    if not isinstance(branches, dict) or not branches:
        raise IntegrityError("RIDOC history requires at least one branch.")

    commit_by_id: dict[str, Mapping[str, Any]] = {}
    for commit in commits:
        if not isinstance(commit, dict) or not isinstance(commit.get("id"), str):
            raise IntegrityError("RIDOC history contains an invalid commit.")
        commit_id = commit["id"]
        if commit_id in commit_by_id:
            raise IntegrityError("RIDOC history contains duplicate commit ids.")
        snapshot_ref = commit.get("snapshot_ref")
        if not isinstance(snapshot_ref, str) or snapshot_ref not in snapshots:
            raise IntegrityError("RIDOC commit references an unavailable snapshot.")
        commit_by_id[commit_id] = commit

    for commit in commits:
        for parent_id in commit.get("parent_ids") or []:
            if parent_id not in commit_by_id:
                raise IntegrityError("RIDOC history contains a dangling parent commit.")

    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(commit_id: str) -> None:
        if commit_id in visiting:
            raise IntegrityError("RIDOC history contains a commit cycle.")
        if commit_id in visited:
            return
        visiting.add(commit_id)
        for parent_id in commit_by_id[commit_id].get("parent_ids") or []:
            visit(parent_id)
        visiting.remove(commit_id)
        visited.add(commit_id)

    for commit_id in commit_by_id:
        visit(commit_id)

    for name, branch in branches.items():
        if not isinstance(name, str) or not isinstance(branch, dict):
            raise IntegrityError("RIDOC history contains an invalid branch.")
        if (
            branch.get("head_commit_id") not in commit_by_id
            or branch.get("base_commit_id") not in commit_by_id
        ):
            raise IntegrityError("RIDOC branch references an unknown commit.")
    if graph.get("current_branch") not in branches:
        raise IntegrityError("RIDOC current branch does not exist.")


def _validate_events(events: list[dict[str, Any]], graph: Mapping[str, Any]) -> None:
    commit_ids = {commit["id"] for commit in graph["commits"]}
    for expected_seq, event in enumerate(events, start=1):
        if event.get("seq") != expected_seq:
            raise IntegrityError("RIDOC event sequence must be contiguous and start at one.")
        if event.get("commit_id") not in commit_ids:
            raise IntegrityError("RIDOC event references an unknown commit.")
        checkpoint = event.get("checkpoint_commit_id")
        if checkpoint is not None and checkpoint not in commit_ids:
            raise IntegrityError("RIDOC event checkpoint references an unknown commit.")


def _validate_asset_indexes(manifest: Mapping[str, Any], checksums: Mapping[str, str]) -> None:
    for item in manifest.get("asset_index") or []:
        if not isinstance(item, dict):
            raise IntegrityError("RIDOC asset index contains an invalid item.")
        path = item.get("path")
        if not isinstance(path, str) or checksums.get(path) != item.get("content_hash"):
            raise IntegrityError("RIDOC asset index does not match embedded bytes.")

    seen_pages: set[tuple[str, int]] = set()
    for item in manifest.get("source_page_index") or []:
        if not isinstance(item, dict):
            raise IntegrityError("RIDOC source page index contains an invalid item.")
        source_id = item.get("source_ingestion_id")
        page_number = item.get("page_number")
        path = item.get("path")
        identity = (source_id, page_number)
        if (
            not isinstance(source_id, str)
            or not isinstance(page_number, int)
            or isinstance(page_number, bool)
            or page_number < 1
            or identity in seen_pages
            or not isinstance(path, str)
            or not path.startswith("assets/source-pages/")
            or checksums.get(path) != item.get("content_hash")
        ):
            raise IntegrityError("RIDOC source page index does not match embedded bytes.")
        seen_pages.add(identity)


def _read_json(archive: zipfile.ZipFile, path: str) -> dict[str, Any]:
    content = _read_limited(archive, path)
    try:
        value = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AgentPackageError(f"RIDOC JSON entry is invalid: {path}") from exc
    if not isinstance(value, dict):
        raise AgentPackageError(f"RIDOC JSON entry must contain an object: {path}")
    return value


def _read_events(archive: zipfile.ZipFile, path: str) -> list[dict[str, Any]]:
    try:
        lines = _read_limited(archive, path).decode("utf-8").splitlines()
        events = [json.loads(line) for line in lines if line.strip()]
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AgentPackageError("RIDOC event timeline is invalid.") from exc
    if not all(isinstance(event, dict) for event in events):
        raise AgentPackageError("RIDOC event timeline must contain JSON objects.")
    return events


def _read_limited(archive: zipfile.ZipFile, path: str) -> bytes:
    info = archive.getinfo(path)
    if info.file_size > RIDOC_LIMITS.max_metadata_bytes:
        raise ArchiveSafetyError(f"RIDOC metadata entry exceeds the size limit: {path}")
    with archive.open(info, "r") as handle:
        content = handle.read(RIDOC_LIMITS.max_metadata_bytes + 1)
    if len(content) > RIDOC_LIMITS.max_metadata_bytes:
        raise ArchiveSafetyError(f"RIDOC metadata entry exceeds the size limit: {path}")
    return content


def _content_hash(value: Any) -> str:
    content = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def _sha256_stream(handle: BinaryIO) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: handle.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def _file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return _sha256_stream(handle)
