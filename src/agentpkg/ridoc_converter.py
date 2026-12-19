"""Loss-aware conversion from RIDOC into the openclass.lesson profile."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import re
import shutil
import tempfile
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from agentpkg.errors import AgentPackageError, IntegrityError
from agentpkg.package import ValidationReport, pack_directory
from agentpkg.profiles import default_registry
from agentpkg.ridoc_reader import RidocData, current_document, file_sha256, read_ridoc_v1

_NAMESPACED_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")


@dataclass(frozen=True)
class RidocConversionReport:
    source_sha256: str
    source_document_id: str
    mapped_member_count: int
    package: ValidationReport
    board_bindings: dict[str, int] | None = None
    document_layout: dict[str, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        if not self.document_layout:
            value.pop("document_layout", None)
        if not self.board_bindings:
            value.pop("board_bindings", None)
        value["package"] = self.package.to_dict()
        return value


def convert_ridoc(
    source_path: str | Path, output_path: str | Path, *, overwrite: bool = False
) -> RidocConversionReport:
    from agentpkg.ridoc_course import COURSE_VERSIONS, ridoc_version

    source = Path(source_path)
    output = Path(output_path)
    version = ridoc_version(source)
    if version == "1.0":
        return convert_ridoc_v1(source, output, overwrite=overwrite)
    if version in COURSE_VERSIONS:
        from agentpkg.ridoc_course_conversion import convert_ridoc_course

        return convert_ridoc_course(source, output, overwrite=overwrite)
    raise IntegrityError(f"Unsupported RIDOC specification version: {version}")


def convert_ridoc_v1(
    source_path: str | Path,
    output_path: str | Path,
    *,
    overwrite: bool = False,
) -> RidocConversionReport:
    source = Path(source_path)
    output = Path(output_path)
    if output.exists() and not overwrite:
        raise AgentPackageError(
            f"Output already exists; pass overwrite=True to replace it: {output}"
        )
    ridoc = read_ridoc_v1(source)

    with tempfile.TemporaryDirectory(prefix="agentpkg-ridoc-") as temporary_name:
        staging = Path(temporary_name)
        artifacts, profile_descriptor, mapped_count = _stage_conversion(ridoc, staging)
        manifest = _agent_manifest(ridoc, artifacts)
        _write_json(staging / "agent-package.json", manifest)
        _write_json(
            staging / "profiles" / "openclass.lesson" / "profile.json",
            profile_descriptor,
        )
        if file_sha256(source) != ridoc.source_sha256:
            raise IntegrityError("RIDOC source changed during conversion.")
        package_report = pack_directory(staging, output, overwrite=overwrite)

    profile_results = default_registry().validate_declared_profiles(output)
    if len(profile_results) != 1 or profile_results[0].status != "valid":
        if output.exists():
            output.unlink()
        details = profile_results[0].messages if profile_results else ("Profile is missing.",)
        raise IntegrityError(f"Converted OpenClass lesson profile is invalid: {details}")
    return RidocConversionReport(
        source_sha256=ridoc.source_sha256,
        source_document_id=ridoc.manifest["document_id"],
        mapped_member_count=mapped_count,
        package=package_report,
    )


def _stage_conversion(
    ridoc: RidocData,
    staging: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any], int]:
    artifacts: list[dict[str, Any]] = []
    handled_paths: set[str] = set()
    snapshot_artifact_ids: dict[str, str] = {}

    with zipfile.ZipFile(ridoc.path, "r") as archive:
        def copy_artifact(
            *,
            artifact_id: str,
            role: str,
            source_member: str,
            destination: str,
            media_type: str,
            metadata: dict[str, Any] | None = None,
            source_artifact_ids: list[str] | None = None,
        ) -> str:
            _copy_member(archive, source_member, staging / destination)
            handled_paths.add(source_member)
            artifact: dict[str, Any] = {
                "id": artifact_id,
                "role": role,
                "path": destination,
                "media_type": media_type,
                "metadata": {
                    "ridoc_original_path": source_member,
                    **(metadata or {}),
                },
            }
            if source_artifact_ids:
                artifact["source_artifact_ids"] = source_artifact_ids
            artifacts.append(artifact)
            return artifact_id

        history_id = copy_artifact(
            artifact_id="artifact_lesson_history",
            role="snapshot",
            source_member="history/graph.json",
            destination="artifacts/lesson/history.json",
            media_type="application/json",
        )
        evidence_id = copy_artifact(
            artifact_id="artifact_evidence_index",
            role="source",
            source_member="evidence/index.json",
            destination="sources/evidence/index.json",
            media_type="application/json",
        )
        copy_artifact(
            artifact_id="artifact_ridoc_manifest",
            role="report",
            source_member="manifest.json",
            destination="artifacts/legacy/ridoc-manifest.json",
            media_type="application/json",
        )
        copy_artifact(
            artifact_id="artifact_ridoc_event_log",
            role="log",
            source_member="timeline/events.jsonl",
            destination="artifacts/legacy/ridoc-events.jsonl",
            media_type="application/x-ndjson",
        )
        copy_artifact(
            artifact_id="artifact_ridoc_integrity",
            role="report",
            source_member="integrity/checksums.json",
            destination="verification/ridoc-checksums.json",
            media_type="application/json",
        )

        for digest in sorted(ridoc.snapshots):
            source_member = f"state/snapshots/{digest}.json"
            artifact_id = f"artifact_snapshot_{digest[:24]}"
            snapshot_artifact_ids[digest] = copy_artifact(
                artifact_id=artifact_id,
                role="snapshot",
                source_member=source_member,
                destination=f"artifacts/lesson/snapshots/{digest}.json",
                media_type="application/json",
                metadata={"ridoc_snapshot_ref": digest},
            )

        document, current_snapshot_ref = current_document(ridoc)
        document_id = "artifact_lesson_document"
        document_path = staging / "artifacts" / "lesson" / "board-document.json"
        _write_json(document_path, document)
        artifacts.append(
            {
                "id": document_id,
                "role": "final",
                "path": "artifacts/lesson/board-document.json",
                "media_type": "application/json",
                "source_artifact_ids": [snapshot_artifact_ids[current_snapshot_ref]],
                "metadata": {
                    "ridoc_current_branch": ridoc.graph["current_branch"],
                    "ridoc_snapshot_ref": current_snapshot_ref,
                },
            }
        )

        source_page_by_path = {
            item["path"]: item
            for item in ridoc.manifest.get("source_page_index") or []
            if isinstance(item, dict) and isinstance(item.get("path"), str)
        }
        asset_items_by_path: dict[str, list[dict[str, Any]]] = {}
        for item in ridoc.manifest.get("asset_index") or []:
            if isinstance(item, dict) and isinstance(item.get("path"), str):
                asset_items_by_path.setdefault(item["path"], []).append(item)

        cited_page_ids: list[str] = []
        asset_ids: list[str] = []
        asset_members = sorted(
            name for name in ridoc.member_names if name.startswith("assets/")
        )
        for source_member in asset_members:
            suffix = source_member.removeprefix("assets/")
            stable_key = hashlib.sha256(source_member.encode("utf-8")).hexdigest()[:20]
            source_page = source_page_by_path.get(source_member)
            if source_page is not None:
                artifact_id = f"artifact_cited_page_{stable_key}"
                destination = f"sources/cited-pages/{suffix}"
                role = "source"
                metadata = {"ridoc_source_page": source_page}
                cited_page_ids.append(artifact_id)
                media_type = str(source_page.get("mime_type") or "application/octet-stream")
            else:
                artifact_id = f"artifact_openclass_asset_{stable_key}"
                destination = f"artifacts/openclass/assets/{suffix}"
                role = "openclass.asset"
                indexed_items = asset_items_by_path.get(source_member, [])
                metadata = {"ridoc_asset_index_items": indexed_items}
                asset_ids.append(artifact_id)
                media_type = _asset_media_type(indexed_items, destination)
            copy_artifact(
                artifact_id=artifact_id,
                role=role,
                source_member=source_member,
                destination=destination,
                media_type=media_type,
                metadata=metadata,
            )

        ignored_for_extras = {
            "manifest.json",
            "history/graph.json",
            "timeline/events.jsonl",
            "evidence/index.json",
            "integrity/checksums.json",
        }
        for source_member in sorted(set(ridoc.member_names) - handled_paths - ignored_for_extras):
            stable_key = hashlib.sha256(source_member.encode("utf-8")).hexdigest()[:20]
            destination = f"artifacts/legacy/extra/{source_member}"
            copy_artifact(
                artifact_id=f"artifact_ridoc_extra_{stable_key}",
                role="ridoc.extra",
                source_member=source_member,
                destination=destination,
                media_type=mimetypes.guess_type(destination)[0] or "application/octet-stream",
            )

    transformed_events = [_convert_event(event) for event in ridoc.events]
    event_path = staging / "events" / "events.jsonl"
    event_path.parent.mkdir(parents=True, exist_ok=True)
    event_path.write_text(
        "".join(
            json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
            for event in transformed_events
        ),
        encoding="utf-8",
    )

    profile_capabilities = _profile_capabilities(ridoc)
    profile_descriptor = {
        "profile": "openclass.lesson",
        "version": "0.1-draft",
        "lesson": {
            "id": str(ridoc.graph.get("lesson", {}).get("id") or ridoc.manifest["document_id"]),
            "title": ridoc.manifest["lesson"]["title"],
            "origin_ridoc_document_id": ridoc.manifest["document_id"],
        },
        "artifact_refs": {
            "document": document_id,
            "history": history_id,
            "checkpoints": list(snapshot_artifact_ids.values()),
            "evidence": [evidence_id],
            "cited_pages": cited_page_ids,
            "assets": asset_ids,
        },
        "capabilities": profile_capabilities,
        "ridoc_origin": {
            "source_sha256": ridoc.source_sha256,
            "spec_version": ridoc.manifest["spec_version"],
            "profile": ridoc.manifest["profile"],
            "source_mode": ridoc.manifest.get("source_mode"),
            "playback_branch": ridoc.manifest.get("playback_branch"),
        },
    }
    return artifacts, profile_descriptor, len(ridoc.member_names)


def _agent_manifest(ridoc: RidocData, artifacts: list[dict[str, Any]]) -> dict[str, Any]:
    created_at = str(ridoc.manifest.get("exported_at") or "")
    invalid_timestamp = not _is_rfc3339_timestamp(created_at)
    if invalid_timestamp:
        created_at = "1970-01-01T00:00:00Z"
    lesson = ridoc.manifest["lesson"]
    capabilities = _package_capabilities(ridoc)
    omissions: list[dict[str, Any]] = [
        {
            "kind": "execution.full_history",
            "reason": (
                "RIDOC v1 contains normalized lesson replay events, not a complete agent tool and "
                "workspace execution history."
            ),
            "affects_capabilities": ["reproduction.full"],
        },
        {
            "kind": "environment.runtime",
            "reason": "RIDOC v1 does not carry a complete runtime environment snapshot.",
            "affects_capabilities": ["reproduction.full"],
        },
    ]
    ridoc_capabilities = ridoc.manifest.get("capabilities") or {}
    if ridoc_capabilities.get("original_sources_embedded") is not True:
        omissions.append(
            {
                "kind": "source.original_file",
                "reason": "RIDOC v1 does not embed complete original source files.",
                "affects_capabilities": [],
            }
        )
    if invalid_timestamp:
        omissions.append(
            {
                "kind": "ridoc.invalid_timestamp",
                "reason": "The RIDOC export timestamp was invalid; the conversion uses Unix epoch.",
                "affects_capabilities": [],
            }
        )
    for warning in ridoc.manifest.get("warnings") or []:
        if isinstance(warning, str) and warning.strip():
            omissions.append(
                {
                    "kind": "ridoc.warning",
                    "reason": warning.strip(),
                    "affects_capabilities": [],
                }
            )

    package_key = hashlib.sha256(ridoc.source_sha256.encode("ascii")).hexdigest()[:24]
    lesson_id = str(ridoc.graph.get("lesson", {}).get("id") or ridoc.manifest["document_id"])
    return {
        "format": "agentpkg",
        "spec_version": "0.1-draft",
        "package_id": f"pkg_ridoc_{package_key}",
        "created_at": created_at,
        "producer": {
            "name": "agentpkg RIDOC v1 converter",
            "version": "0.1.0a2",
        },
        "profiles": [
            {
                "id": "openclass.lesson",
                "version": "0.1-draft",
                "descriptor": "profiles/openclass.lesson/profile.json",
            }
        ],
        "capabilities": capabilities,
        "task": {
            "id": f"task_{_safe_identifier(lesson_id)}",
            "title": str(lesson.get("title") or "Converted OpenClass lesson"),
            "status": "completed",
        },
        "event_log": {"path": "events/events.jsonl"},
        "entrypoints": ["artifact_lesson_document"],
        "artifacts": artifacts,
        "disclosure": {"level": "redacted", "omissions": omissions},
        "integrity": {"algorithm": "sha256", "manifest": "checksums.sha256"},
        "extensions": {
            "ridoc_v1": {
                "source_document_id": ridoc.manifest["document_id"],
                "source_sha256": ridoc.source_sha256,
                "source_spec_version": ridoc.manifest["spec_version"],
                "source_profile": ridoc.manifest["profile"],
            }
        },
    }


def _package_capabilities(ridoc: RidocData) -> list[str]:
    source = ridoc.manifest.get("capabilities") or {}
    capabilities = {
        "events.observable",
        "openclass.lesson.document",
        "openclass.lesson.history",
        "openclass.lesson.replay",
    }
    if source.get("continue") is True:
        capabilities.add("continuation.supported")
    if source.get("fork") is True:
        capabilities.add("state.branch")
    if source.get("merge_history") is True:
        capabilities.add("state.merge")
    if ridoc.evidence.get("bundles") or ridoc.manifest.get("source_page_index"):
        capabilities.add("source.evidence")
    return sorted(capabilities)


def _profile_capabilities(ridoc: RidocData) -> list[str]:
    source = ridoc.manifest.get("capabilities") or {}
    capabilities = {"replay", "edit"}
    if source.get("continue") is True:
        capabilities.add("continue")
    if source.get("fork") is True:
        capabilities.add("fork")
    if source.get("merge_history") is True:
        capabilities.add("merge")
    if ridoc.evidence.get("bundles") or ridoc.manifest.get("source_page_index"):
        capabilities.add("source_evidence")
    return sorted(capabilities)


def _convert_event(event: dict[str, Any]) -> dict[str, Any]:
    seq = event["seq"]
    event_type = str(event.get("type") or "ridoc.event")
    if not _NAMESPACED_NAME_RE.fullmatch(event_type):
        event_type = "ridoc.event"
    actor = _safe_identifier(str(event.get("actor") or "ridoc_actor"))
    converted: dict[str, Any] = {
        "seq": seq,
        "id": f"ridoc_event_{seq:08d}",
        "type": event_type,
        "actor": actor,
        "status": "observed",
        "details": {
            "ridoc_event_id": event.get("event_id"),
            "ridoc_original_type": event.get("type"),
            "commit_id": event.get("commit_id"),
            "turn_id": event.get("turn_id"),
            "checkpoint_commit_id": event.get("checkpoint_commit_id"),
            "timing": event.get("timing"),
            "payload": event.get("payload") or {},
        },
    }
    occurred_at = event.get("occurred_at")
    if isinstance(occurred_at, str) and _is_rfc3339_timestamp(occurred_at):
        converted["timestamp"] = occurred_at
    payload = event.get("payload")
    if isinstance(payload, dict) and isinstance(payload.get("content"), str):
        converted["message"] = payload["content"]
    return converted


def _copy_member(archive: zipfile.ZipFile, source_member: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with archive.open(source_member, "r") as source_handle, target.open("xb") as target_handle:
        shutil.copyfileobj(source_handle, target_handle, length=1024 * 1024)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _asset_media_type(indexed_items: list[dict[str, Any]], destination: str) -> str:
    for item in indexed_items:
        media_type = item.get("mime_type")
        if isinstance(media_type, str) and media_type:
            return media_type
    return mimetypes.guess_type(destination)[0] or "application/octet-stream"


def _safe_identifier(value: str) -> str:
    normalized = re.sub(r"[^A-Za-z0-9._:-]+", "_", value).strip("_.:-")
    if not normalized or not normalized[0].isalnum():
        normalized = f"id_{normalized}"
    return normalized[:180]


def _is_rfc3339_timestamp(value: str) -> bool:
    if not value:
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None
