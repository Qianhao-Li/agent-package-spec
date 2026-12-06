"""Inspect optional board data edges without interpreting course code or changing snapshots."""

from collections import Counter
from typing import Any


def _nodes(root):
    pending = [root]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            yield node
            children = node.get("content")
            if isinstance(children, list):
                pending.extend(children)


def _identities(nodes):
    result = {}
    for node in nodes:
        attrs = node.get("attrs") or {}
        key = attrs.get("blockId") if isinstance(attrs, dict) else None
        if isinstance(key, str) and key:
            result[key] = None if key in result else node
    return result


def inspect_board_bindings(document: dict[str, Any]) -> Counter[str]:
    """Count uniquely resolvable references in one document revision."""
    counts: Counter[str] = Counter()
    nodes = list(_nodes(document.get("content_json")))
    all_ids = _identities(nodes)
    tables = {
        k: _identities(_nodes(v)) for k, v in all_ids.items() if v and v.get("type") == "table"
    }
    cell_kinds = {"tableCell", "tableHeader"}
    for node in nodes:
        attrs = node.get("attrs")
        if not isinstance(attrs, dict):
            continue
        for field in ("tableBinding", "dataFormula", "dataReview"):
            rule = attrs.get(field)
            if rule is None:
                continue
            version = rule.get("version") if isinstance(rule, dict) else None
            record = field == "tableBinding" and version == 2
            if type(version) is not int or (version != 1 and not record):
                counts["unresolved"] += 1
                continue
            if field == "dataReview":
                index = all_ids
                refs = rule.get("inputs")
            else:
                table = rule.get("table")
                index = tables.get(table, {}) if isinstance(table, str) else {}
                if field == "tableBinding":
                    points = rule.get("points")
                    refs = [rule.get("field")]
                    if not isinstance(points, list) or not 2 <= len(points) <= 100:
                        counts["unresolved"] += 1
                        continue
                    for point in points:
                        if isinstance(point, dict):
                            refs.extend((point.get("label"), point.get("value")))
                        else:
                            refs.append(None)
                else:
                    refs = rule.get("inputs")
            valid = (
                isinstance(refs, list)
                and bool(refs)
                and all(
                    isinstance(key, str) and index.get(key) and index[key]["type"] in cell_kinds
                    for key in refs
                )
            )
            if field == "dataFormula":
                valid = (
                    valid and len(refs) == 2 and rule.get("op") in {"difference", "percent_change"}
                )
            if field == "tableBinding":
                valid = (
                    valid
                    and node.get("type") == "interactiveVisualBlock"
                    and len(refs) == len(set(refs))
                )
            if record:
                target = rule.get("record")
                valid = (
                    valid
                    and rule.get("orientation") == "rows"
                    and isinstance(target, dict)
                    and target.keys() == {"array", "label", "value"}
                    and all(
                        isinstance(value, str) and 0 < len(value) <= 200
                        for value in target.values()
                    )
                    and target["label"] != target["value"]
                )
            counts[field if valid else "unresolved"] += 1
    return counts
