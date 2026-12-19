"""Report editable RIDOC layout features without altering canonical source bytes."""

from collections import Counter
from typing import Any


def inspect_document_layout(document: dict[str, Any]) -> Counter[str]:
    counts: Counter[str] = Counter()
    page = document.get("page_settings")
    if isinstance(page, dict):
        if page.get("column_gap_mm") is not None:
            counts["column_gap"] += 1
        templates = page.get("style_templates")
        if isinstance(templates, list) and templates:
            counts["style_templates"] += len(templates)
    tree = document.get("content_json")
    blocks = tree.get("content") if isinstance(tree, dict) else None
    if isinstance(blocks, list):
        for block in blocks:
            attrs = block.get("attrs") if isinstance(block, dict) else None
            if not isinstance(attrs, dict):
                continue
            if attrs.get("sectionColumns") in (1, 2):
                counts["sections"] += 1
            if attrs.get("spanColumns") is True:
                counts["spanning_blocks"] += 1
            if attrs.get("breakBefore") in ("page", "column"):
                counts["flow_breaks"] += 1
            if attrs.get("guardLines") is True:
                counts["widow_control"] += 1
    return counts
