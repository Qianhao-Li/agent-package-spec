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


def _structured(field, version):
    return type(version) is int and (
        (field == "tableBinding" and version == 3)
        or (field in {"dataFormula", "dataReview"} and version == 2)
    )


def requires_structured_bindings(document):
    for node in _nodes(document.get("content_json")):
        attrs = node.get("attrs")
        if not isinstance(attrs, dict):
            continue
        for field in ("tableBinding", "dataFormula", "dataReview"):
            rule = attrs.get(field)
            if isinstance(rule, dict) and _structured(field, rule.get("version")):
                return True
    return False


def _key(value):
    return isinstance(value, str) and 0 < len(value) <= 200


def _scoped_cell(tables, ref):
    if not isinstance(ref, dict) or not _key(ref.get("table")) or not _key(ref.get("cell")):
        return None
    node = tables.get(ref["table"], {}).get(ref["cell"])
    if not node or node.get("type") not in {"tableCell", "tableHeader"}:
        return None
    return node


def _series(tables, source):
    if (
        not isinstance(source, dict)
        or type(source.get("version")) is not int
        or source["version"] != 1
    ):
        return False
    points = source.get("points")
    if (
        source.get("orientation") not in ("rows", "columns")
        or not isinstance(points, list)
        or not 2 <= len(points) <= 100
    ):
        return False
    refs = [source.get("field")]
    for point in points:
        if not isinstance(point, dict):
            return False
        refs.extend([point.get("label"), point.get("value")])
    return (
        all(
            _key(k) and _scoped_cell(tables, {"table": source.get("table"), "cell": k}) is not None
            for k in refs
        )
        and len(set(refs)) == len(refs)
        and isinstance(source.get("unit"), str)
    )


def _check_structured(node, field, rule, tables, counts):
    if field == "tableBinding":
        active, frozen = rule.get("series"), rule.get("snapshots", [])
        if (
            node.get("type") != "interactiveVisualBlock"
            or not isinstance(active, list)
            or not isinstance(frozen, list)
            or not active
            or not 2 <= len(active) + len(frozen) <= 32
        ):
            return False
        if not all(
            isinstance(v, dict) and _key(v.get("id")) and _series(tables, v.get("source"))
            for v in active
        ) or not all(_key(k) for k in frozen):
            return False
        keys = [v["id"] for v in active] + frozen
        if len(set(keys)) != len(keys):
            return False
        counts["boundSeries"] += len(active)
        if frozen:
            counts["snapshotSeries"] += len(frozen)
        return True
    if field == "dataFormula":
        refs, op, places = rule.get("inputs"), rule.get("op"), rule.get("places")
        if (
            not isinstance(refs, list)
            or not 2 <= len(refs) <= 32
            or type(places) is not int
            or not 0 <= places <= 30
            or op not in ("sum", "product", "mean", "difference", "ratio", "percent_change")
            or (op in ("difference", "ratio", "percent_change") and len(refs) != 2)
        ):
            return False
        cell_id = node.get("attrs", {}).get("blockId")
        return _scoped_cell(tables, {"table": rule.get("table"), "cell": cell_id}) is node and all(
            _scoped_cell(tables, ref) is not None and _scoped_cell(tables, ref) is not node
            for ref in refs
        )
    entries = rule.get("entries")
    if not isinstance(entries, list) or not 1 <= len(entries) <= 128:
        return False
    ids = set()
    for e in entries:
        if not isinstance(e, dict) or not _key(e.get("id")) or e["id"] in ids:
            return False
        refs = e.get("inputs")
        if (
            not isinstance(refs, list)
            or not 1 <= len(refs) <= 128
            or not all(_scoped_cell(tables, ref) is not None for ref in refs)
        ):
            return False
        ids.add(e["id"])
    pending = sum(1 for e in entries if e.get("pending"))
    if pending:
        counts["pendingReviews"] += pending
    return True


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
            if _structured(field, version):
                valid = _check_structured(node, field, rule, tables, counts)
                counts[field if valid else "unresolved"] += 1
                continue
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
