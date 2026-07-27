from __future__ import annotations

import json
import shutil
import stat
import zipfile
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from agentpkg.errors import AgentPackageError, ArchiveSafetyError, IntegrityError
from agentpkg.package import inspect_package, pack_directory, unpack_package, validate_package

ROOT = Path(__file__).resolve().parents[1]
ALGORITHM_EXAMPLE = ROOT / "examples" / "algorithm-task"
OPENCLASS_EXAMPLE = ROOT / "examples" / "openclass-lesson"


def test_algorithm_package_round_trip_and_inspection(tmp_path: Path) -> None:
    package = tmp_path / "algorithm.agentpkg"
    report = pack_directory(ALGORITHM_EXAMPLE, package)

    assert report.package_id == "pkg_algorithm_example"
    assert report.artifact_count == 3
    assert report.embedded_artifact_count == 3
    assert report.event_count == 6
    assert report.disclosure_level == "full"
    assert inspect_package(package)["task_title"] == "Implement and verify binary search"

    output = tmp_path / "unpacked"
    unpack_package(package, output)
    assert (output / "artifacts" / "final" / "solution.py").is_file()
    assert (output / "checksums.sha256").is_file()


def test_reference_packer_is_deterministic(tmp_path: Path) -> None:
    first = tmp_path / "first.agentpkg"
    second = tmp_path / "second.agentpkg"
    pack_directory(ALGORITHM_EXAMPLE, first)
    pack_directory(ALGORITHM_EXAMPLE, second)
    assert first.read_bytes() == second.read_bytes()


def test_openclass_profile_example_is_core_valid_and_profile_valid(tmp_path: Path) -> None:
    package = tmp_path / "lesson.agentpkg"
    report = pack_directory(OPENCLASS_EXAMPLE, package)
    assert report.profiles == ("openclass.lesson",)
    assert report.event_count == 5
    assert report.disclosure_level == "redacted"

    profile_schema = json.loads(
        (ROOT / "profiles" / "openclass.lesson" / "profile.schema.json").read_text()
    )
    profile_value = json.loads(
        (
            OPENCLASS_EXAMPLE
            / "profiles"
            / "openclass.lesson"
            / "profile.json"
        ).read_text()
    )
    Draft202012Validator(profile_schema).validate(profile_value)

    manifest = json.loads(OPENCLASS_EXAMPLE.joinpath("agent-package.json").read_text())
    artifact_ids = {artifact["id"] for artifact in manifest["artifacts"]}
    refs = profile_value["artifact_refs"]
    assert refs["document"] in artifact_ids
    assert refs["history"] in artifact_ids
    assert set(refs["evidence"]).issubset(artifact_ids)


def test_checksum_tampering_is_rejected(tmp_path: Path) -> None:
    original = tmp_path / "original.agentpkg"
    tampered = tmp_path / "tampered.agentpkg"
    pack_directory(ALGORITHM_EXAMPLE, original)

    with zipfile.ZipFile(original, "r") as source, zipfile.ZipFile(tampered, "w") as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == "artifacts/final/solution.py":
                content += b"\n# tampered\n"
            target.writestr(info, content)

    with pytest.raises(IntegrityError, match="Checksum mismatch"):
        validate_package(tampered)


def test_path_traversal_is_rejected_before_metadata_processing(tmp_path: Path) -> None:
    unsafe = tmp_path / "unsafe.agentpkg"
    with zipfile.ZipFile(unsafe, "w") as archive:
        info = zipfile.ZipInfo("../outside.txt")
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | 0o644) << 16
        archive.writestr(info, b"unsafe")

    with pytest.raises(ArchiveSafetyError, match="canonical relative path"):
        validate_package(unsafe)


def test_duplicate_archive_member_is_rejected(tmp_path: Path) -> None:
    duplicate = tmp_path / "duplicate.agentpkg"
    with (
        pytest.warns(UserWarning, match="Duplicate name"),
        zipfile.ZipFile(duplicate, "w") as archive,
    ):
        archive.writestr("agent-package.json", b"{}")
        archive.writestr("agent-package.json", b"{}")

    with pytest.raises(ArchiveSafetyError, match="duplicate member"):
        validate_package(duplicate)


def test_unreferenced_source_file_is_not_silently_packaged(tmp_path: Path) -> None:
    source = tmp_path / "source"
    shutil.copytree(ALGORITHM_EXAMPLE, source)
    source.joinpath("secret.txt").write_text("must not be included silently")

    with pytest.raises(IntegrityError, match="unreferenced files"):
        pack_directory(source, tmp_path / "invalid.agentpkg")


def test_non_contiguous_event_sequence_is_rejected(tmp_path: Path) -> None:
    source = tmp_path / "source"
    shutil.copytree(ALGORITHM_EXAMPLE, source)
    event_path = source / "events" / "events.jsonl"
    events = event_path.read_text().replace('"seq":2', '"seq":9', 1)
    event_path.write_text(events)

    with pytest.raises(IntegrityError, match="Event sequence must be contiguous"):
        pack_directory(source, tmp_path / "invalid.agentpkg")


def test_unknown_profile_is_preserved_as_inert_metadata(tmp_path: Path) -> None:
    source = tmp_path / "source"
    shutil.copytree(ALGORITHM_EXAMPLE, source)
    descriptor = source / "profiles" / "example.unknown" / "profile.json"
    descriptor.parent.mkdir(parents=True)
    descriptor.write_text('{"profile":"example.unknown","version":"1"}\n')
    manifest_path = source / "agent-package.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["profiles"] = [
        {
            "id": "example.unknown",
            "version": "1",
            "descriptor": "profiles/example.unknown/profile.json",
        }
    ]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

    package = tmp_path / "unknown.agentpkg"
    report = pack_directory(source, package)
    assert report.profiles == ("example.unknown",)


def test_unpack_refuses_to_overwrite_non_empty_directory(tmp_path: Path) -> None:
    package = tmp_path / "algorithm.agentpkg"
    pack_directory(ALGORITHM_EXAMPLE, package)
    output = tmp_path / "output"
    output.mkdir()
    output.joinpath("existing.txt").write_text("keep")

    with pytest.raises(ArchiveSafetyError, match="not empty"):
        unpack_package(package, output)
    assert output.joinpath("existing.txt").read_text() == "keep"


def test_pack_refuses_to_overwrite_without_explicit_permission(tmp_path: Path) -> None:
    package = tmp_path / "algorithm.agentpkg"
    package.write_bytes(b"keep")

    with pytest.raises(AgentPackageError, match="Output already exists"):
        pack_directory(ALGORITHM_EXAMPLE, package)
    assert package.read_bytes() == b"keep"
