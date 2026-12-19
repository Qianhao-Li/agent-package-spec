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


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("bound-measurements.ridoc", {"tableBinding": 1, "dataFormula": 2}),
        ("bound-records.ridoc", {"tableBinding": 1, "dataReview": 1}),
    ],
)
def test_bound_measurements_keep_both_revisions_and_report_scoped_links(
    tmp_path, filename, expected
):
    fixture = FIXTURE.with_name(filename)
    out = tmp_path / "bound.agentpkg"
    converted = convert_ridoc(fixture, out)
    assert converted.to_dict()["board_bindings"] == expected
    course = read_ridoc_course(fixture)
    assert len(next(iter(course.nodes.values()))) == 4
    with zipfile.ZipFile(fixture) as source, zipfile.ZipFile(out) as packed:
        manifest = json.loads(packed.read("agent-package.json"))
        mappings = {a["metadata"]["ridoc_original_path"]: a["path"] for a in manifest["artifacts"]}
        assert set(mappings) == set(source.namelist())
        for member, projected in mappings.items():
            assert packed.read(projected) == source.read(member)


def test_same_number_in_another_table_does_not_resolve_a_missing_cell():
    from agentpkg.board_bindings import inspect_board_bindings

    cell = {"type": "tableCell", "attrs": {"blockId": "outside"}}
    table = {"type": "table", "attrs": {"blockId": "source"}, "content": []}
    other = {"type": "table", "attrs": {"blockId": "other"}, "content": [cell]}
    formula = {
        "type": "tableCell",
        "attrs": {
            "dataFormula": {
                "version": 1,
                "table": "source",
                "op": "difference",
                "inputs": ["outside", "missing"],
            }
        },
    }
    result = inspect_board_bindings(
        {"content_json": {"type": "doc", "content": [table, other, formula]}}
    )
    assert result == {"unresolved": 1}


@pytest.mark.parametrize(
    "target",
    [
        None,
        {},
        {"array": "d", "label": "k", "value": "k"},
        {"array": "d", "label": 7, "value": "v"},
    ],
)
def test_incomplete_record_selectors_stay_unresolved(target):
    from agentpkg.board_bindings import inspect_board_bindings

    ids = ["field", "a", "av", "b", "bv"]
    table = {
        "type": "table",
        "attrs": {"blockId": "t"},
        "content": [
            {
                "type": "tableRow",
                "content": [{"type": "tableCell", "attrs": {"blockId": k}} for k in ids],
            }
        ],
    }
    view = {
        "type": "interactiveVisualBlock",
        "attrs": {
            "tableBinding": {
                "table": "t",
                "version": 2,
                "orientation": "rows",
                "unit": "",
                "field": "field",
                "record": target,
                "points": [{"label": "a", "value": "av"}, {"label": "b", "value": "bv"}],
            }
        },
    }
    assert inspect_board_bindings({"content_json": {"type": "doc", "content": [table, view]}}) == {
        "unresolved": 1
    }


def test_structured_history_keeps_deleted_parent_reference_and_all_source_members(tmp_path):
    fixture = FIXTURE.with_name("structured-history.ridoc")
    output = tmp_path / "structured.agentpkg"
    converted = convert_ridoc(fixture, output)
    assert converted.to_dict()["board_bindings"]["tableBinding"] == 1
    assert default_registry().validate_declared_profiles(output)[0].status == "valid"
    with zipfile.ZipFile(fixture) as original, zipfile.ZipFile(output) as package:
        refs = json.loads(original.read("references/index.json"))
        removed = [key for key, ref in refs.items() if ref["status"] == "deleted"]
        assert len(removed) == 1 and "nodes/" + removed[0] + ".json" not in original.namelist()
        m = json.loads(package.read("agent-package.json"))
        members = {i["metadata"]["ridoc_original_path"]: i["path"] for i in m["artifacts"]}
        assert set(members) == set(original.namelist())
        assert all(package.read(dest) == original.read(src) for src, dest in members.items())


def test_complex_bindings_convert_with_scoped_series_and_formula_counts(tmp_path):
    fixture = FIXTURE.with_name("complex-data.ridoc")
    out = tmp_path / "complex.agentpkg"
    result = convert_ridoc(fixture, out)
    assert result.to_dict()["board_bindings"] == {
        "tableBinding": 1,
        "boundSeries": 3,
        "dataFormula": 4,
        "dataReview": 2,
    }
    assert default_registry().validate_declared_profiles(out)[0].status == "valid"
    with zipfile.ZipFile(fixture) as source, zipfile.ZipFile(out) as packed:
        manifest = json.loads(packed.read("agent-package.json"))
        mapping = {a["metadata"]["ridoc_original_path"]: a["path"] for a in manifest["artifacts"]}
        assert set(mapping) == set(source.namelist())
        assert all(packed.read(dest) == source.read(name) for name, dest in mapping.items())


def test_formula_requires_operands_from_the_declared_table():
    from agentpkg.board_bindings import inspect_board_bindings

    a = {"type": "tableCell", "attrs": {"blockId": "a"}}
    b = {"type": "tableCell", "attrs": {"blockId": "b"}}
    c = {
        "type": "tableCell",
        "attrs": {
            "blockId": "out",
            "dataFormula": {
                "version": 2,
                "table": "one",
                "places": 0,
                "op": "sum",
                "inputs": [{"table": "one", "cell": "a"}, {"table": "one", "cell": "b"}],
            },
        },
    }
    board = {
        "content_json": {
            "type": "doc",
            "content": [
                {
                    "type": "table",
                    "attrs": {"blockId": "one"},
                    "content": [{"type": "tableRow", "content": [a, c]}],
                },
                {
                    "type": "table",
                    "attrs": {"blockId": "two"},
                    "content": [{"type": "tableRow", "content": [b]}],
                },
            ],
        }
    }
    assert inspect_board_bindings(board) == {"unresolved": 1}
    c["attrs"]["dataFormula"]["inputs"][1]["table"] = "two"
    assert inspect_board_bindings(board) == {"dataFormula": 1}


def test_layout_feature_report_keeps_positions_and_ignores_inactive_defaults():
    from agentpkg.document_layout import inspect_document_layout

    doc = {
        "page_settings": {"style_templates": [{"name": "Lecture"}], "column_gap_mm": 7},
        "content_json": {
            "type": "doc",
            "content": [
                {"type": "heading", "attrs": {"sectionColumns": 2}},
                {"type": "paragraph", "attrs": {"spanColumns": None, "guardLines": True}},
                {"type": "table", "attrs": {"spanColumns": True}},
                {"type": "heading", "attrs": {"sectionColumns": 1, "breakBefore": "page"}},
            ],
        },
    }
    assert inspect_document_layout(doc) == {
        "sections": 2,
        "spanning_blocks": 1,
        "flow_breaks": 1,
        "widow_control": 1,
        "style_templates": 1,
        "column_gap": 1,
    }
    assert not inspect_document_layout({})
