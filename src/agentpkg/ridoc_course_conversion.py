"""Map a validated course archive into the existing OpenClass lesson profile."""

from __future__ import annotations

import json
import os
import tempfile
import zipfile
from pathlib import Path

from agentpkg.course_references import inspect_course_references
from agentpkg.errors import AgentPackageError, IntegrityError
from agentpkg.learning_script import event_ids, script_index, teaching_fields
from agentpkg.package import pack_directory
from agentpkg.profiles import default_registry
from agentpkg.ridoc_converter import (
    RidocConversionReport,
    _copy_member,
    _is_rfc3339_timestamp,
    _write_json,
)
from agentpkg.ridoc_course import CourseArchive, read_ridoc_course
from agentpkg.ridoc_reader import file_sha256

_PROFILE_PATH = "profiles/openclass.lesson/profile.json"
_PROFILE_VERSION = "0.1-draft"
_EVIDENCE = "evidence/index.json"
_CAPABILITIES = {
    "continue": ("continue", "continuation.supported"),
    "fork": ("fork", "state.branch"),
    "merge": ("merge", "state.merge"),
}
_EVENT_TYPES = {"M": "openclass.turn", "C": "openclass.document", "E": "openclass.merge"}


def convert_ridoc_course(
    source: Path, output: Path, *, overwrite: bool = False
) -> RidocConversionReport:
    if source.resolve() == output.resolve():
        raise AgentPackageError("The source RIDOC and output Agent Package must be separate files.")
    if output.exists() and not overwrite:
        raise AgentPackageError(f"Output already exists; pass --force to replace it: {output}")
    course = read_ridoc_course(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".agentpkg-ridoc-", dir=output.parent) as directory:
        temporary = Path(directory)
        staging = temporary / "source"
        staging.mkdir()
        _stage_course(course, staging)
        if file_sha256(source) != course.source_sha256:
            raise IntegrityError("RIDOC source changed during conversion.")
        candidate = temporary / "candidate.agentpkg"
        package_report = pack_directory(staging, candidate)
        profiles = default_registry().validate_declared_profiles(candidate)
        if len(profiles) != 1 or profiles[0].status != "valid":
            raise IntegrityError("The converted OpenClass course profile is invalid.")
        if overwrite:
            os.replace(candidate, output)
        else:
            try:
                os.link(candidate, output)
            except FileExistsError as exc:
                raise AgentPackageError(f"Output already exists: {output}") from exc
    return RidocConversionReport(
        source_sha256=course.source_sha256,
        source_document_id=course.package["id"],
        mapped_member_count=len(course.member_names),
        board_bindings=course.board_bindings,
        document_layout=course.document_layout,
        package=package_report,
    )


def _stage_course(course: CourseArchive, staging: Path) -> None:
    artifacts = []
    ids = {}
    with zipfile.ZipFile(course.path) as archive:
        for index, member in enumerate(course.member_names, 1):
            identity = f"ridoc_member_{index:06d}"
            prefix = "sources/ridoc" if member == _EVIDENCE else "artifacts/ridoc"
            target = f"{prefix}/{member}"
            _copy_member(archive, member, staging / target)
            ids[member] = identity
            artifacts.append(
                {
                    "id": identity,
                    "path": target,
                    "role": "source" if member == _EVIDENCE else "snapshot",
                    "media_type": "application/json"
                    if member.endswith(".json")
                    else "application/octet-stream",
                    "metadata": {"ridoc_original_path": member},
                }
            )
    lesson_order = course.package["lesson_order"]
    lessons = course.package["lessons"]
    entries = [
        {
            "id": lesson_id,
            "title": lessons[lesson_id].get("title") or lesson_id,
            "document": ids[f"documents/{course.current_documents[lesson_id]}.json"],
        }
        for lesson_id in lesson_order
    ]
    title = course.package["title"] or entries[0]["title"]
    profile_capabilities, package_capabilities = _capabilities(course)
    _write_json(
        staging / _PROFILE_PATH,
        {
            "profile": "openclass.lesson",
            "version": _PROFILE_VERSION,
            "lesson": {"id": entries[0]["id"], "title": entries[0]["title"]},
            "course": {
                "id": course.package["id"],
                "title": title,
                "ridoc_version": course.manifest["spec_version"],
                "revision": course.revision,
                "lessons": entries,
            },
            "learning_scripts": script_index(course),
            "artifact_refs": {
                "document": entries[0]["document"],
                "history": ids["package.json"],
                "checkpoints": [
                    identity for member, identity in ids.items() if member.startswith("states/")
                ],
                "evidence": [ids[_EVIDENCE]],
                "assets": [
                    identity for member, identity in ids.items() if member.startswith("assets/")
                ],
            },
            "capabilities": profile_capabilities,
        },
    )

    events = staging / "events/events.jsonl"
    events.parent.mkdir()
    event_map = event_ids(course)
    created_at = ""
    with events.open("w", encoding="utf-8") as stream:
        sequence = 0
        for lesson_id in lesson_order:
            for node_id in lessons[lesson_id]["node_order"]:
                sequence += 1
                node = course.nodes[lesson_id][node_id]
                kind = node["kind"]
                event = {
                    "seq": sequence,
                    "id": event_map[lesson_id, node_id],
                    "type": _EVENT_TYPES[kind],
                    "actor": "openclass",
                    "status": "observed",
                    "details": {
                        "lesson_id": lesson_id,
                        "node_id": node_id,
                        "kind": kind,
                        **teaching_fields(node),
                        "parent_ids": node.get("parent_ids", []),
                        "branch_name": node.get("branch_name"),
                        "artifact_id": ids[f"nodes/{lesson_id}/{node_id}.json"],
                    },
                }
                references = inspect_course_references(node, course.nodes[lesson_id])
                if references:
                    event["details"]["course_references"] = references
                timestamp = node.get("created_at")
                if isinstance(timestamp, str) and _is_rfc3339_timestamp(timestamp):
                    event["timestamp"] = timestamp
                    if not created_at:
                        created_at = timestamp
                stream.write(json.dumps(event, ensure_ascii=False) + "\n")

    key = course.source_sha256[:24]
    _write_json(
        staging / "agent-package.json",
        {
            "format": "agentpkg",
            "spec_version": _PROFILE_VERSION,
            "package_id": f"pkg_ridoc_{key}",
            "created_at": created_at or "1970-01-01T00:00:00Z",
            "producer": {"name": "agentpkg RIDOC course converter"},
            "profiles": [
                {"id": "openclass.lesson", "version": _PROFILE_VERSION, "descriptor": _PROFILE_PATH}
            ],
            "capabilities": package_capabilities,
            "task": {"id": f"task_ridoc_{key}", "title": title[:500], "status": "completed"},
            "event_log": {"path": "events/events.jsonl"},
            "entrypoints": list(dict.fromkeys(entry["document"] for entry in entries)),
            "artifacts": artifacts,
            "disclosure": {
                "level": "redacted",
                "omissions": [
                    {
                        "kind": "ridoc.runtime_state",
                        "reason": "Provider sessions and credentials are outside the course.",
                        "affects_capabilities": [],
                    },
                ],
            },
            "integrity": {"algorithm": "sha256", "manifest": "checksums.sha256"},
            "extensions": {
                "ridoc_course": {
                    "source_package_id": course.package["id"],
                    "source_sha256": course.source_sha256,
                    "source_spec_version": course.manifest["spec_version"],
                    "source_revision": course.revision,
                }
            },
        },
    )


def _capabilities(course: CourseArchive) -> tuple[list[str], list[str]]:
    source = course.manifest.get("capabilities") or {}
    profile = ["replay", "edit", "source_evidence"]
    package = [
        "events.observable",
        "openclass.lesson.document",
        "openclass.lesson.history",
        "openclass.lesson.replay",
        "source.evidence",
    ]
    for key, (profile_capability, package_capability) in _CAPABILITIES.items():
        if source.get(key) is True:
            profile.append(profile_capability)
            package.append(package_capability)
    return sorted(profile), sorted(package)
