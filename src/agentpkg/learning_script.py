"""Read a course as teaching steps without running the classroom or any visual."""

from __future__ import annotations

import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from agentpkg.errors import AgentPackageError, IntegrityError
from agentpkg.ridoc_course import CourseArchive, read_ridoc_course
from agentpkg.ridoc_reader import _read_json, file_sha256


def event_ids(course: CourseArchive) -> dict[tuple[str, str], str]:
    """Each stored event appears once, even if shared by multiple branches."""
    pairs = (
        (lid, nid)
        for lid in course.package["lesson_order"]
        for nid in course.package["lessons"][lid]["node_order"]
    )
    return {pair: f"ridoc_event_{i:08d}" for i, pair in enumerate(pairs, 1)}


def script_index(course: CourseArchive) -> list[dict[str, Any]]:
    ids = event_ids(course)
    return [
        {
            "lesson_id": lid,
            "branch": script.branch,
            "event_ids": [ids[lid, key] for key in script.node_ids],
            "withdrawn_event_ids": [ids[lid, key] for key in script.withdrawn],
        }
        for lid, script in course.scripts.items()
    ]


def teaching_fields(node: dict[str, Any]) -> dict[str, Any]:
    if node["kind"] == "C":
        return {"initial": node.get("initial") is True}
    if node["kind"] != "M":
        return {}
    data = node.get("decision_metadata")
    if not isinstance(data, dict):
        return {}
    fields = {}
    for key in ("dialogue_kind", "user_message_origin"):
        value = data.get(key)
        if isinstance(value, str) and 0 < len(value) <= 80:
            fields[key] = value
    return fields


def inspect_ridoc(
    source: str | Path, *, lesson: str | None = None, include_text: bool = False
) -> dict[str, Any]:
    """List lessons or return one selected script. Text is always explicit."""
    if include_text and not lesson:
        raise AgentPackageError("--include-text requires --lesson LESSON_ID.")
    path = Path(source)
    course = read_ridoc_course(path)
    if lesson is not None and lesson not in course.scripts:
        raise AgentPackageError(f"Unknown lesson: {lesson}")
    results = []
    for lid, script in course.scripts.items():
        if lesson is not None and lid != lesson:
            continue
        nodes = course.nodes[lid]
        graph = course.package["lessons"][lid]
        counts = Counter(nodes[k]["kind"] for k in script.node_ids)
        row = {
            "id": lid,
            "title": graph.get("title", lid),
            "branch": script.branch,
            "stored_count": len(nodes),
            "script_count": len(script.node_ids),
            "by_kind": dict(counts),
            "withdrawn_changes": list(script.withdrawn),
            "current_document": script.document,
        }
        if lesson is not None:
            steps = []
            hidden = set(script.withdrawn)
            for i, nid in enumerate(script.node_ids, 1):
                node = nodes[nid]
                step = {
                    "position": i,
                    "node_id": nid,
                    "kind": node["kind"],
                    "withdrawn": nid in hidden,
                    **teaching_fields(node),
                }
                if include_text and node["kind"] == "M":
                    step.update(question=node["user_message"], answer=node["assistant_message"])
                steps.append(step)
            row["steps"] = steps
            if include_text:
                with zipfile.ZipFile(path) as archive:
                    doc = _read_json(archive, f"documents/{script.document}.json")
                if file_sha256(path) != course.source_sha256:
                    raise IntegrityError("RIDOC source changed while reading the Board.")
                row["board_text"] = doc.get("content_text", "")
        results.append(row)
    return {
        "id": course.package["id"],
        "title": course.package["title"],
        "ridoc_version": course.manifest["spec_version"],
        "revision": course.revision,
        "lessons": results,
    }
