import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from agentpkg.errors import IntegrityError
from agentpkg.profiles import default_registry
from agentpkg.ridoc_converter import convert_ridoc
from agentpkg.ridoc_course import read_ridoc_course

FIXTURE = Path(__file__).parent / "fixtures" / "ridoc37-energy-course.ridoc"


def test_current_course_conversion_preserves_every_original_member(tmp_path):
    course = read_ridoc_course(FIXTURE)
    output = tmp_path / "energy.agentpkg"
    report = convert_ridoc(FIXTURE, output)
    assert report.mapped_member_count == len(course.member_names)
    assert report.package.event_count == 4
    assert default_registry().validate_declared_profiles(output)[0].status == "valid"
    with zipfile.ZipFile(FIXTURE) as source, zipfile.ZipFile(output) as converted:
        descriptor = json.loads(converted.read("profiles/openclass.lesson/profile.json"))
        assert descriptor["course"]["ridoc_version"] == "3.7"
        assert descriptor["course"]["revision"] == course.revision
        assert [item["title"] for item in descriptor["course"]["lessons"]] == [
            "Regional readings",
            "Reading notes",
        ]
        manifest = json.loads(converted.read("agent-package.json"))
        originals = {
            item["metadata"]["ridoc_original_path"]: item["path"] for item in manifest["artifacts"]
        }
        assert set(originals) == set(source.namelist())
        for original, staged in originals.items():
            assert converted.read(staged) == source.read(original)


def test_refuses_a_missing_visual_dependency_even_after_rehashing(tmp_path):
    def canonical(data):
        return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

    with zipfile.ZipFile(FIXTURE) as original:
        members = {
            name: original.read(name)
            for name in original.namelist()
            if name != "integrity/checksums.json"
        }
    root = next(
        json.loads(value)
        for name, value in members.items()
        if name.startswith("assets/") and value.startswith(b"{")
    )
    members.pop("assets/" + root["dependencies"]["script"])
    for name, value in tuple(members.items()):
        if name.startswith(("nodes/", "states/")):
            payload = json.loads(value)
            if "resource_refs" in payload:
                payload["resource_refs"] = [
                    value
                    for value in payload["resource_refs"]
                    if value != root["dependencies"]["script"]
                ]
                members[name] = canonical(payload)
    checksums = {name: hashlib.sha256(data).hexdigest() for name, data in members.items()}
    members["integrity/checksums.json"] = canonical(
        {
            "algorithm": "sha256",
            "revision": hashlib.sha256(canonical(checksums)).hexdigest(),
            "files": checksums,
        }
    )
    tampered = tmp_path / "tampered.ridoc"
    with zipfile.ZipFile(tampered, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    output = tmp_path / "blocked.agentpkg"
    with pytest.raises(IntegrityError):
        convert_ridoc(tampered, output)
    assert not output.exists()
