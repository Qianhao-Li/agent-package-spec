from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from agentpkg.errors import IntegrityError
from agentpkg.package import validate_package
from agentpkg.profiles import default_registry
from agentpkg.ridoc_converter import convert_ridoc_v1
from agentpkg.ridoc_reader import read_ridoc_v1
from tests.ridoc_fixture import build_ridoc_fixture


def test_converts_ridoc_v1_without_losing_lesson_history_or_cited_page(
    tmp_path: Path,
) -> None:
    ridoc_path = build_ridoc_fixture(tmp_path / "lesson.ridoc")
    output = tmp_path / "lesson.agentpkg"

    conversion = convert_ridoc_v1(ridoc_path, output)
    report = validate_package(output)
    profile_result = default_registry().validate_declared_profiles(output)[0]

    assert conversion.source_document_id == "ridoc_fixture_1"
    assert conversion.mapped_member_count == 8
    assert report.profiles == ("openclass.lesson",)
    assert report.event_count == 3
    assert profile_result.status == "valid"

    with zipfile.ZipFile(output, "r") as archive:
        manifest = json.loads(archive.read("agent-package.json"))
        descriptor = json.loads(
            archive.read("profiles/openclass.lesson/profile.json")
        )
        history_artifact = next(
            item for item in manifest["artifacts"] if item["id"] == "artifact_lesson_history"
        )
        history = json.loads(archive.read(history_artifact["path"]))
        page_artifact = next(
            item
            for item in manifest["artifacts"]
            if item["id"] in descriptor["artifact_refs"]["cited_pages"]
        )
        converted_events = [
            json.loads(line)
            for line in archive.read("events/events.jsonl").decode().splitlines()
        ]

        assert history["current_branch"] == "main"
        assert history["commits"][0]["id"] == "commit_1"
        assert archive.read(page_artifact["path"]) == b"synthetic-rendered-page-7"
        assert page_artifact["metadata"]["ridoc_source_page"]["page_number"] == 7
        assert converted_events[0]["details"]["ridoc_event_id"] == "event_00000001"
        assert converted_events[0]["message"] == "Teach from page 7."
        assert manifest["disclosure"]["level"] == "redacted"
        assert any(
            item["kind"] == "execution.full_history"
            for item in manifest["disclosure"]["omissions"]
        )
        assert archive.read("artifacts/legacy/ridoc-events.jsonl").startswith(b'{"actor"')
        assert archive.read("verification/ridoc-checksums.json")


def test_converter_rejects_ridoc_checksum_tampering(tmp_path: Path) -> None:
    original = build_ridoc_fixture(tmp_path / "original.ridoc")
    tampered = tmp_path / "tampered.ridoc"
    with zipfile.ZipFile(original, "r") as source, zipfile.ZipFile(tampered, "w") as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == "manifest.json":
                content += b" "
            target.writestr(info, content)

    with pytest.raises(IntegrityError, match="checksum mismatch"):
        convert_ridoc_v1(tampered, tmp_path / "invalid.agentpkg")


def test_converter_rejects_unsupported_ridoc_version(tmp_path: Path) -> None:
    ridoc_path = build_ridoc_fixture(tmp_path / "future.ridoc", spec_version="2.0")
    with pytest.raises(IntegrityError, match="Unsupported RIDOC specification version"):
        read_ridoc_v1(ridoc_path)
