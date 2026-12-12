"""Check the optional course index against the event stream and retained RIDOC history."""

import json

from agentpkg.errors import IntegrityError
from agentpkg.package_view import PackageView

_TYPES = {"M": "openclass.turn", "C": "openclass.document", "E": "openclass.merge"}


def validate_scripts(package: PackageView, descriptor: dict) -> None:
    if "learning_scripts" not in descriptor:
        return
    try:
        _validate_scripts(package, descriptor)
    except (TypeError, KeyError, AttributeError, ValueError, IndexError, RecursionError) as exc:
        raise IntegrityError("Invalid OpenClass script references.") from exc


def _validate_scripts(package: PackageView, descriptor: dict) -> None:
    scripts = descriptor["learning_scripts"]
    ids = [lesson["id"] for lesson in descriptor["course"]["lessons"]]
    artifacts = {a["id"]: a for a in package.manifest["artifacts"]}
    history = artifacts[descriptor["artifact_refs"]["history"]]
    graph = package.read_json(history["path"])
    if [s["lesson_id"] for s in scripts] != ids or graph["lesson_order"] != ids:
        raise IntegrityError("Teaching scripts must follow the retained lesson order.")
    log = package.manifest["event_log"]["path"]
    events = {}
    for raw in package.read_bytes(log).decode("utf-8").splitlines():
        if not raw.strip():
            continue
        event = json.loads(raw)
        d = event["details"]
        lid, nid = d["lesson_id"], d["node_id"]
        if (lid, nid) in events or event["type"] != _TYPES[d["kind"]]:
            raise IntegrityError("Duplicate or mistyped teaching event.")
        artifact = artifacts[d["artifact_id"]]
        if artifact["metadata"]["ridoc_original_path"] != f"nodes/{lid}/{nid}.json":
            raise IntegrityError("Teaching event points to the wrong artifact.")
        node = package.read_json(artifact["path"])
        if (node["lesson_id"], node["id"], node["kind"]) != (lid, nid, d["kind"]):
            raise IntegrityError("Teaching event identity does not match its node.")
        events[lid, nid] = (event["id"], node)

    expected = []
    for script in scripts:
        lid = script["lesson_id"]
        lesson = graph["lessons"][lid]
        expected.extend((lid, nid) for nid in lesson["node_order"])
        if script["branch"] != lesson["current_branch"]:
            raise IntegrityError("Teaching script selects the wrong branch.")
        branch = lesson["branches"][script["branch"]]
        order = branch.get("learning_node_ids")
        if not order:
            pending = [branch["head_node_id"]]
            seen = set()
            while pending:
                nid = pending.pop()
                if nid in seen:
                    continue
                seen.add(nid)
                node = events[lid, nid][1]
                pending.extend(node.get("parent_ids", []))
                pending.extend(node.get("learning_context_node_ids", []))
            order = [nid for nid in lesson["node_order"] if nid in seen]
        if script["event_ids"] != [events[lid, nid][0] for nid in order]:
            raise IntegrityError("Teaching script disagrees with the branch learning order.")
        first = events[lid, order[0]][1]
        if first["kind"] != "C" or first.get("initial") is not True:
            raise IntegrityError("The first teaching event must be C0.")
        changes = [nid for nid in order if events[lid, nid][1]["kind"] == "C"]
        cursor = branch.get("document_cursor_node_id")
        withdrawn = changes[changes.index(cursor) + 1 :] if cursor is not None else []
        if script["withdrawn_event_ids"] != [events[lid, nid][0] for nid in withdrawn]:
            raise IntegrityError("Teaching script disagrees with the document cursor.")
    if list(events) != expected:
        raise IntegrityError("Course event log differs from retained history order.")
