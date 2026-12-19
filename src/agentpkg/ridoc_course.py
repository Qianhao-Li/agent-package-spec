"""Validate the portable archive and references of a RIDOC 3.x course."""

from __future__ import annotations

import re
import zipfile
from collections import defaultdict, deque
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from agentpkg.board_bindings import inspect_board_bindings, requires_structured_bindings
from agentpkg.document_layout import inspect_document_layout
from agentpkg.errors import AgentPackageError, ArchiveSafetyError, IntegrityError
from agentpkg.ridoc_reader import (
    RIDOC_LIMITS,
    RIDOC_MEDIA_TYPE,
    _content_hash,
    _read_json,
    _sha256_stream,
    file_sha256,
)
from agentpkg.safety import checked_regular_members

COURSE_VERSIONS = frozenset({"3.0", "3.1", "3.2", "3.3", "3.4", "3.5", "3.6", "3.7", "3.8"})
RANGE_VERSIONS = frozenset({"3.5", "3.6", "3.7", "3.8"})
INDEPENDENT_VERSIONS = {"3.4", *RANGE_VERSIONS}
COURSE_PROFILE = "learning.course-package"
COURSE_LIMITS = replace(RIDOC_LIMITS, max_members=8192)
_DIGEST = r"[0-9a-f]{64}"
_ID = r"[^/]+"
_CORE = {"manifest.json", "package.json", "evidence/index.json", "integrity/checksums.json"}
_NODE = re.compile(rf"nodes/({_ID})/({_ID})\.json")
_OBJECT = re.compile(rf"(documents|states|range-proofs|range-traces)/({_DIGEST})\.json")
_ASSET = re.compile(rf"assets/({_DIGEST})")


@dataclass(frozen=True)
class LearningScript:
    branch: str
    node_ids: tuple[str, ...]
    withdrawn: tuple[str, ...]
    document: str


@dataclass(frozen=True)
class CourseArchive:
    path: Path
    source_sha256: str
    member_names: tuple[str, ...]
    manifest: dict[str, Any]
    revision: str
    package: dict[str, Any]
    nodes: dict[str, dict[str, dict[str, Any]]]
    current_documents: dict[str, str]
    board_bindings: dict[str, int]
    scripts: dict[str, LearningScript]
    document_layout: dict[str, int]


def _open_archive(path: Path) -> zipfile.ZipFile:
    if not path.is_file():
        raise AgentPackageError(f"RIDOC file does not exist: {path}")
    if path.stat().st_size > COURSE_LIMITS.max_archive_bytes:
        raise ArchiveSafetyError("RIDOC archive exceeds the compressed size limit.")
    try:
        return zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise AgentPackageError("RIDOC file is not a valid ZIP archive.") from exc


def ridoc_version(path: Path) -> str:
    with _open_archive(path) as archive:
        entries = {info.filename for info in checked_regular_members(archive, limits=COURSE_LIMITS)}
        if "manifest.json" not in entries:
            raise IntegrityError("RIDOC does not contain a manifest.")
        version = _read_json(archive, "manifest.json").get("spec_version")
    if not isinstance(version, str):
        raise IntegrityError("RIDOC manifest is missing a specification version.")
    return version


def read_ridoc_course(path: Path) -> CourseArchive:
    try:
        with _open_archive(path) as archive:
            return _read_course_archive(path, archive)
    except (AttributeError, KeyError, RecursionError, TypeError, zipfile.BadZipFile) as exc:
        raise IntegrityError("RIDOC course contains a malformed archive member.") from exc


def _read_course_archive(path: Path, archive: zipfile.ZipFile) -> CourseArchive:
    source_hash = file_sha256(path)
    names = {info.filename for info in checked_regular_members(archive, limits=COURSE_LIMITS)}
    if missing := _CORE - names:
        raise IntegrityError(f"RIDOC course is missing files: {sorted(missing)}")
    checksums = {}
    for name in sorted(names - {"integrity/checksums.json"}):
        with archive.open(name) as member:
            checksums[name] = _sha256_stream(member)
    revision = _content_hash(checksums)
    if _read_json(archive, "integrity/checksums.json") != {
        "algorithm": "sha256",
        "revision": revision,
        "files": checksums,
    }:
        raise IntegrityError("RIDOC course checksum or revision mismatch.")

    manifest = _read_json(archive, "manifest.json")
    version = manifest.get("spec_version")
    if version not in COURSE_VERSIONS:
        raise IntegrityError(f"Unsupported RIDOC specification version: {version}")
    if manifest.get("profile") != COURSE_PROFILE or manifest.get("media_type") != RIDOC_MEDIA_TYPE:
        raise IntegrityError("RIDOC course profile or media type is invalid.")

    has_states = version in INDEPENDENT_VERSIONS
    has_ranges = version in RANGE_VERSIONS
    if has_states != ("references/index.json" in names):
        raise IntegrityError("RIDOC node references do not match the specification version.")
    nodes = defaultdict(dict)
    documents, states = {}, {}
    assets = {}
    for name in sorted(names - _CORE - {"references/index.json"}):
        if node_match := _NODE.fullmatch(name):
            lesson_id, node_id = node_match.groups()
            node = _read_json(archive, name)
            if (node.get("id"), node.get("lesson_id")) != (node_id, lesson_id):
                raise IntegrityError(f"RIDOC node identity does not match its path: {name}")
            nodes[lesson_id][node_id] = node
        elif object_match := _OBJECT.fullmatch(name):
            folder, digest = object_match.groups()
            if (folder == "states" and not has_states) or (
                folder.startswith("range-") and not has_ranges
            ):
                raise IntegrityError(f"RIDOC object is unavailable in version {version}: {name}")
            value = _read_json(archive, name)
            if _content_hash(value) != digest:
                raise IntegrityError(f"RIDOC content address does not match: {name}")
            if folder == "documents":
                documents[digest] = value
            if folder == "states":
                states[digest] = value
        elif asset_match := _ASSET.fullmatch(name):
            digest = asset_match[1]
            if checksums[name] != digest:
                raise IntegrityError(f"RIDOC asset hash does not match: {name}")
            assets[digest] = name
        else:
            raise IntegrityError(f"Unexpected RIDOC course entry: {name}")

    evidence = _read_json(archive, "evidence/index.json")
    package = _read_json(archive, "package.json")
    references = _read_json(archive, "references/index.json") if has_states else {}
    if has_states and manifest.get("replay_mode") != "independent_document_states":
        raise IntegrityError("Missing RIDOC independent replay mode.")
    _validate_references(nodes, documents, states, assets, evidence, references, has_states)
    if version != "3.8" and any(requires_structured_bindings(doc) for doc in documents.values()):
        raise IntegrityError("Structured data bindings require RIDOC 3.8.")
    _validate_visuals(archive, version, documents, assets)
    scripts = _course_scripts(package, nodes, documents, states, references, version)
    current = {lesson: script.document for lesson, script in scripts.items()}
    if file_sha256(path) != source_hash:
        raise IntegrityError("RIDOC source changed during validation.")
    bindings: dict[str, int] = {}
    layout: dict[str, int] = {}
    for digest in set(current.values()):
        for name, count in inspect_document_layout(documents[digest]).items():
            layout[name] = layout.get(name, 0) + count
        for name, count in inspect_board_bindings(documents[digest]).items():
            bindings[name] = bindings.get(name, 0) + count
    return CourseArchive(
        path,
        source_hash,
        tuple(sorted(names)),
        manifest,
        revision,
        package,
        nodes,
        current,
        bindings,
        scripts,
        layout,
    )


def _validate_references(
    nodes, documents, states, assets, evidence, references, independent
) -> None:
    needed_assets, needed_evidence = set(), set()
    deleted = defaultdict(set)
    for key, ref in references.items():
        if not isinstance(ref, dict):
            raise IntegrityError("RIDOC history reference is invalid.")
        lesson, node_id = ref.get("lesson_id"), ref.get("node_id")
        if (
            not isinstance(lesson, str)
            or lesson not in nodes
            or not isinstance(node_id, str)
            or not node_id
            or key != f"{lesson}/{node_id}"
            or ref.get("kind") not in {"C", "M", "E"}
        ):
            raise IntegrityError("RIDOC history reference identity is invalid.")
        if ref.get("status") == "deleted" and node_id not in nodes[lesson]:
            deleted[lesson].add(node_id)
        elif (
            ref.get("status") != "live" or nodes[lesson].get(node_id, {}).get("kind") != ref["kind"]
        ):
            raise IntegrityError("RIDOC history reference disagrees with its saved event.")
    for lesson_id, lesson_nodes in nodes.items():
        _validate_node_graph(lesson_nodes, deleted[lesson_id])
        for node in lesson_nodes.values():
            kind = node.get("kind")
            if kind not in {"M", "C", "E"}:
                raise IntegrityError("RIDOC contains an unknown history node kind.")
            if independent and f"{lesson_id}/{node['id']}" not in references:
                raise IntegrityError("RIDOC event is missing a live reference.")
            if kind == "M" and (
                len(node.get("parent_ids", [])) != 1
                or any(
                    not isinstance(node.get(k), str) or not node[k].strip()
                    for k in ("user_message", "assistant_message")
                )
            ):
                raise IntegrityError("RIDOC M needs a complete question and answer and one parent.")
            if kind == "C":
                if node.get("initial") is True:
                    if node.get("parent_ids") or node.get("before_document_ref") is not None:
                        raise IntegrityError("RIDOC C0 cannot have an earlier board.")
                elif (
                    not node.get("parent_ids")
                    or not node.get("before_document_ref")
                    or node["before_document_ref"] == node.get("after_document_ref")
                ):
                    raise IntegrityError("RIDOC C needs distinct before and after boards.")
            key = "after_document_ref" if kind == "C" else "document_ref"
            if node.get(key) not in documents:
                raise IntegrityError("RIDOC history references a missing board document.")
            if node.get("before_document_ref") and node["before_document_ref"] not in documents:
                raise IntegrityError("RIDOC history references a missing previous board document.")
            if independent:
                result = _state_document(states, node.get("output_state_ref"), lesson_id)
                if result != node[key]:
                    raise IntegrityError("RIDOC event output disagrees with its saved document.")
                if not (kind == "C" and node.get("initial") is True):
                    source = _state_document(states, node.get("input_state_ref"), lesson_id)
                    if kind == "C" and source != node["before_document_ref"]:
                        raise IntegrityError("RIDOC input disagrees with the original board.")
                    if kind == "M" and node["input_state_ref"] != node["output_state_ref"]:
                        raise IntegrityError("RIDOC M cannot change the board.")
            elif node.get("input_state_ref") or node.get("output_state_ref"):
                raise IntegrityError("Independent event states require RIDOC 3.4 or newer.")
            needed_assets.update(_string_list(node.get("resource_refs", [])))
            needed_evidence.update(_string_list(node.get("evidence_ids", [])))
    for state in states.values():
        if state.get("document_ref") not in documents or state.get("lesson_id") not in nodes:
            raise IntegrityError("RIDOC independent state references a missing document.")
        needed_assets.update(_string_list(state.get("resource_refs", [])))
        needed_evidence.update(_string_list(state.get("evidence_ids", [])))
    if needed_assets - assets.keys() or needed_evidence - evidence.keys():
        raise IntegrityError("RIDOC history references a missing resource or evidence record.")


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise IntegrityError("RIDOC contains an invalid list of identities.")
    return value


def _validate_node_graph(nodes: dict[str, dict[str, Any]], deleted: set[str]) -> None:
    children = defaultdict(list)
    remaining = {}
    for identity, node in nodes.items():
        parents = _string_list(node.get("parent_ids", []))
        if len(parents) != len(set(parents)) or any(
            parent not in nodes and parent not in deleted for parent in parents
        ):
            raise IntegrityError("RIDOC course history has invalid parents.")
        live_parents = [parent for parent in parents if parent in nodes]
        remaining[identity] = len(live_parents)
        for parent in live_parents:
            children[parent].append(identity)
    pending = deque(identity for identity, count in remaining.items() if count == 0)
    visited = 0
    while pending:
        visited += 1
        for child in children[pending.popleft()]:
            remaining[child] -= 1
            if remaining[child] == 0:
                pending.append(child)
    if visited != len(nodes):
        raise IntegrityError("RIDOC course history contains a cycle.")


def _state_document(states, digest, lesson_id):
    state = states.get(digest)
    if state is None or state.get("lesson_id") != lesson_id:
        raise IntegrityError("RIDOC state is missing or belongs to another lesson.")
    return state["document_ref"]


def _branch_script(lesson, branch, history, documents, states, version, initial):
    lid = lesson["id"]
    independent = version in INDEPENDENT_VERSIONS
    ids = _string_list(branch.get("learning_node_ids", []))
    if not ids:
        if independent or branch.get("replay_document_refs"):
            raise IntegrityError("RIDOC branch is missing its learning order.")
        # Earlier files store causal links. A different branch's events stay out.
        pending, found = [branch["head_node_id"]], set()
        while pending:
            key = pending.pop()
            if key in found:
                continue
            found.add(key)
            pending.extend(history[key].get("parent_ids", []))
            pending.extend(history[key].get("learning_context_node_ids", []))
        ids = [k for k in lesson["node_order"] if k in found]
    elif version in {"3.0", "3.1"}:
        raise IntegrityError("Explicit learning order requires RIDOC 3.2 or newer.")
    if not ids or ids[0] != initial or len(ids) != len(set(ids)) or not set(ids) <= history.keys():
        raise IntegrityError("A branch script must start at C0 and contain unique live nodes.")
    cursor = branch.get("document_cursor_node_id")
    changes = [k for k in ids if history[k]["kind"] == "C"]
    withdrawn = []
    if cursor is not None:
        if version in {"3.0", "3.1", "3.2"} or cursor not in changes:
            raise IntegrityError("Invalid cursor: expected a C on this branch in RIDOC 3.3+.")
        withdrawn = changes[changes.index(cursor) + 1 :]
    if independent:
        occurrences = branch.get("document_occurrences")
        applied = [k for k in ids if history[k]["kind"] != "M"]
        if (
            not isinstance(occurrences, dict)
            or set(occurrences) != set(applied)
            or branch.get("replay_document_refs")
        ):
            raise IntegrityError("RIDOC script and document occurrences disagree.")
        for k in applied:
            occurrence = occurrences[k]
            _state_document(states, occurrence["after_state_ref"], lid)
            if k != initial:
                _state_document(states, occurrence["before_state_ref"], lid)
            elif occurrence["after_state_ref"] != history[k]["output_state_ref"]:
                raise IntegrityError("RIDOC branch initial state differs from C0.")
        selected = occurrences[cursor or applied[-1]]["after_state_ref"]
        if version in RANGE_VERSIONS:
            current = branch.get("current_state_ref")
            _state_document(states, current, lid)
            if cursor is None:
                selected = current
        document = _state_document(states, selected, lid)
    else:
        replay = branch.get("replay_document_refs", {})
        if branch.get("learning_node_ids") and (
            set(replay) != set(ids) or any(ref not in documents for ref in replay.values())
        ):
            raise IntegrityError("RIDOC learning script has invalid replay documents.")
        target = cursor or ids[-1]
        node = history[target]
        document = replay.get(target) or node.get("after_document_ref") or node.get("document_ref")
    if document not in documents:
        raise IntegrityError("RIDOC branch has no current document.")
    return LearningScript(branch["name"], tuple(ids), tuple(withdrawn), document)


def _course_scripts(package, nodes, documents, states, references, version):
    lessons = package.get("lessons")
    order = _string_list(package.get("lesson_order"))
    if (
        not package.get("id")
        or not isinstance(package.get("id"), str)
        or not isinstance(package.get("title"), str)
        or package.get("kind") not in {"course", "standalone"}
        or not order
        or len(set(order)) != len(order)
        or not isinstance(lessons, dict)
        or set(order) != set(lessons)
        or set(order) != set(nodes)
    ):
        raise IntegrityError("RIDOC course lesson list is invalid.")
    current = {}
    for lesson_id in order:
        lesson = lessons[lesson_id]
        history = nodes[lesson_id]
        if not isinstance(lesson, dict) or lesson.get("id") != lesson_id:
            raise IntegrityError("RIDOC lesson identity is invalid.")
        node_order = _string_list(lesson.get("node_order"))
        if len(set(node_order)) != len(node_order) or set(node_order) != set(history):
            raise IntegrityError("RIDOC lesson history order is invalid.")
        initial = [
            k for k in node_order if history[k]["kind"] == "C" and history[k].get("initial") is True
        ]
        if len(initial) != 1:
            raise IntegrityError("RIDOC lesson must have exactly one C0.")
        seen = set()
        for key in node_order:
            for dep in _string_list(history[key].get("learning_context_node_ids", [])):
                tombstone = references.get(f"{lesson_id}/{dep}", {}).get("status") == "deleted"
                if dep not in seen and not tombstone:
                    raise IntegrityError("Invalid learning context reference.")
            seen.add(key)
        branches = lesson.get("branches")
        if not isinstance(branches, dict) or lesson.get("current_branch") not in branches:
            raise IntegrityError("RIDOC lesson has no current branch.")
        for name, branch in branches.items():
            if not isinstance(branch, dict) or branch.get("name") != name:
                raise IntegrityError("RIDOC lesson branch identity is invalid.")
            for key in ("head_node_id", "base_node_id"):
                value = branch.get(key)
                tombstone = references.get(f"{lesson_id}/{value}", {}).get("status") == "deleted"
                if not isinstance(value, str) or (value not in history and not tombstone):
                    raise IntegrityError("RIDOC branch references an unknown history node.")
            script = _branch_script(lesson, branch, history, documents, states, version, initial[0])
            if name == lesson["current_branch"]:
                current[lesson_id] = script
    return current


def _validate_visuals(archive, version, documents, assets) -> None:
    pending = [document.get("content_json") for document in documents.values()]
    roots = set()
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            if node.get("type") == "interactiveVisualBlock":
                root = (node.get("attrs") or {}).get("artifactHash")
                if not isinstance(root, str) or root not in assets:
                    raise IntegrityError("RIDOC board references a missing visual resource.")
                roots.add(root)
            pending.append(node.get("content"))
    for root in sorted(roots):
        visual = _read_json(archive, assets[root])
        visual_version = visual.get("version")
        if version not in {"3.6", "3.7", "3.8"} or visual_version not in {
            "1.0",
            "1.1",
            "1.2",
            "1.3",
        }:
            raise IntegrityError("RIDOC board visual version is unsupported.")
        if visual_version != "1.2":
            continue
        if version not in {"3.7", "3.8"}:
            raise IntegrityError("RIDOC declarative board components require version 3.7 or later.")
        dependencies = visual.get("dependencies")
        media = visual.get("media_refs", {})
        datasets = visual.get("dataset_refs", {})
        if not isinstance(dependencies, dict) or "script" not in dependencies:
            raise IntegrityError("RIDOC component has no declared script resource.")
        if not isinstance(media, dict) or not isinstance(datasets, dict):
            raise IntegrityError("RIDOC component has invalid resource references.")
        if any(not isinstance(item, list) or len(item) != 3 for item in media.values()):
            raise IntegrityError("RIDOC component has invalid media references.")
        refs = [*dependencies.values(), *datasets.values(), *(item[0] for item in media.values())]
        if any(not isinstance(ref, str) or ref not in assets for ref in refs):
            raise IntegrityError("RIDOC component references a missing bundled dependency.")
