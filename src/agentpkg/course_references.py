"""Describe optional course references using only the validated Lesson members."""

import re
from hashlib import sha256


def _digest(text):
    return sha256(text.encode()).hexdigest()


def inspect_course_references(node, members):
    metadata = node.get("decision_metadata", {})
    value = metadata.get("course_references") if isinstance(metadata, dict) else None
    if (
        not isinstance(value, dict)
        or type(value.get("version")) is not int
        or value["version"] != 1
    ):
        return []
    items = value.get("items")
    if not isinstance(items, list) or not 1 <= len(items) <= 12:
        return []
    result = []
    for ref in items:
        if not isinstance(ref, dict) or set(ref) - {
            "part",
            "node_id",
            "digest",
            "relation",
            "start",
            "end",
        }:
            return []
        part, identity, digest = (ref.get(k) for k in ("part", "node_id", "digest"))
        relation = ref.get("relation", "quotes")
        start, end = ref.get("start", 0), ref.get("end", 0)
        if (
            not isinstance(identity, str)
            or not 1 <= len(identity) <= 256
            or not isinstance(digest, str)
            or not re.fullmatch("[0-9a-f]{64}", digest)
            or relation not in ("quotes", "uses", "replaces", "recalled")
            or part not in ("exchange", "question", "answer", "document")
            or type(start) is not int
            or type(end) is not int
            or (
                not 0 <= start < end if part in ("question", "answer") else (start != 0 or end != 0)
            )
        ):
            return []
        target = members.get(identity, {})
        matches = False
        if part == "document":
            matches = target.get("kind") == "C" and target.get("after_document_ref") == digest
        elif target.get("kind") == "M":
            q, a = target["user_message"], target["assistant_message"]
            if part == "exchange":
                matches = _digest(_digest(q) + _digest(a)) == digest
            else:
                text = q if part == "question" else a
                matches = end <= len(text) and _digest(text) == digest
        result.append(
            {"node_id": identity, "part": part, "relation": relation, "available": matches}
        )
    return result
