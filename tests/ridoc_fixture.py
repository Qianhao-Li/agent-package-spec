from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def build_ridoc_fixture(path: Path, *, spec_version: str = "1.0") -> Path:
    document = {
        "id": "document_1",
        "title": "Converted lesson",
        "content_text": "# Converted lesson\n\nGrounded content",
    }
    snapshot = {"document": document, "runtime_snapshot": None}
    snapshot_ref = hashlib.sha256(canonical_json(snapshot)).hexdigest()
    graph = {
        "lesson": {
            "id": "lesson_1",
            "title": "Converted lesson",
            "slug": "converted-lesson",
            "summary": "Synthetic RIDOC fixture",
            "tags": [],
            "document_id": "document_1",
            "created_at": "2026-07-27T09:00:00+00:00",
            "updated_at": "2026-07-27T09:01:00+00:00",
        },
        "current_branch": "main",
        "branches": {
            "main": {
                "name": "main",
                "head_commit_id": "commit_1",
                "base_commit_id": "commit_1",
                "created_at": "2026-07-27T09:00:00+00:00",
            }
        },
        "commits": [
            {
                "id": "commit_1",
                "label": "Conversation",
                "message": "Completed a turn",
                "branch_name": "main",
                "created_at": "2026-07-27T09:01:00+00:00",
                "parent_ids": [],
                "operations": [],
                "snapshot_ref": snapshot_ref,
                "metadata": {},
            }
        ],
    }
    events = [
        {
            "seq": 1,
            "event_id": "event_00000001",
            "type": "turn.user_message",
            "actor": "user",
            "commit_id": "commit_1",
            "turn_id": "turn_1",
            "checkpoint_commit_id": None,
            "occurred_at": "2026-07-27T09:00:30+00:00",
            "timing": "normalized",
            "payload": {"content": "Teach from page 7."},
        },
        {
            "seq": 2,
            "event_id": "event_00000002",
            "type": "board.changed",
            "actor": "board_editor",
            "commit_id": "commit_1",
            "turn_id": "turn_1",
            "checkpoint_commit_id": "commit_1",
            "occurred_at": "2026-07-27T09:01:00+00:00",
            "timing": "normalized",
            "payload": {"after_snapshot_ref": snapshot_ref},
        },
        {
            "seq": 3,
            "event_id": "event_00000003",
            "type": "turn.completed",
            "actor": "system",
            "commit_id": "commit_1",
            "turn_id": "turn_1",
            "checkpoint_commit_id": "commit_1",
            "occurred_at": "2026-07-27T09:01:00+00:00",
            "timing": "normalized",
            "payload": {"label": "Conversation"},
        },
    ]
    evidence = {
        "source_mode": "evidence",
        "bundles": [
            {
                "id": "bundle_1",
                "evidence_items": [
                    {
                        "id": "evidence_1",
                        "source_ingestion_id": "source_1",
                        "page_range": "7",
                        "excerpt": "Frozen evidence",
                    }
                ],
            }
        ],
        "missing_bundle_ids": [],
    }
    board_asset = b"synthetic-board-asset"
    board_asset_hash = hashlib.sha256(board_asset).hexdigest()
    source_page = b"synthetic-rendered-page-7"
    source_page_hash = hashlib.sha256(source_page).hexdigest()
    source_hash = "a" * 64
    board_asset_path = f"assets/{board_asset_hash}"
    source_page_path = f"assets/source-pages/{source_hash}/page-000007.png"
    manifest = {
        "document_id": "ridoc_fixture_1",
        "spec_version": spec_version,
        "profile": "learning.lesson",
        "media_type": "application/vnd.openclass.ridoc+zip",
        "exported_at": "2026-07-27T09:02:00+00:00",
        "source_mode": "evidence",
        "playback_branch": "main",
        "lesson": {
            "title": "Converted lesson",
            "slug": "converted-lesson",
            "summary": "Synthetic RIDOC fixture",
        },
        "capabilities": {
            "playback": True,
            "continue": True,
            "fork": True,
            "merge_history": True,
            "board_assets_embedded": True,
            "source_evidence_embedded": True,
            "cited_source_pages_embedded": True,
            "cited_source_pages_complete": True,
            "original_sources_embedded": False,
            "grounded_continuation": "cited_pages",
        },
        "asset_index": [
            {
                "original_id": "asset_1",
                "path": board_asset_path,
                "content_hash": board_asset_hash,
                "mime_type": "image/png",
                "file_name": "figure.png",
                "size_bytes": len(board_asset),
            }
        ],
        "source_page_index": [
            {
                "source_ingestion_id": "source_1",
                "source_title": "Synthetic source",
                "source_file_name": "source.pdf",
                "source_mime_type": "application/pdf",
                "source_content_hash": source_hash,
                "page_number": 7,
                "page_number_basis": "physical_1_based",
                "representation": "rendered_full_page",
                "path": source_page_path,
                "content_hash": source_page_hash,
                "mime_type": "image/png",
                "size_bytes": len(source_page),
                "width": 1200,
                "height": 1600,
                "reference_ids": ["evidence_1"],
            }
        ],
        "lineage": {},
        "warnings": [],
    }

    entries = {
        "manifest.json": canonical_json(manifest),
        "history/graph.json": canonical_json(graph),
        "timeline/events.jsonl": b"\n".join(canonical_json(event) for event in events) + b"\n",
        "evidence/index.json": canonical_json(evidence),
        f"state/snapshots/{snapshot_ref}.json": canonical_json(snapshot),
        board_asset_path: board_asset,
        source_page_path: source_page,
    }
    checksums = {
        name: hashlib.sha256(content).hexdigest() for name, content in entries.items()
    }
    entries["integrity/checksums.json"] = canonical_json(
        {"algorithm": "sha256", "files": checksums}
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(entries.items()):
            archive.writestr(name, content)
    return path
