import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from agentpkg import convert_ridoc, inspect_ridoc, pack_directory, unpack_package
from agentpkg.cli import main
from agentpkg.errors import IntegrityError
from agentpkg.profiles import default_registry
from agentpkg.ridoc_course import read_ridoc_course

FIXTURES = Path(__file__).parent / "fixtures"


def rewrite(tmp_path, members):
    def encode(data):
        return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

    payload = {k: encode(v) for k, v in members.items()}
    files = {k: hashlib.sha256(v).hexdigest() for k, v in payload.items()}
    payload["integrity/checksums.json"] = encode(
        {
            "algorithm": "sha256",
            "files": files,
            "revision": hashlib.sha256(encode(files)).hexdigest(),
        }
    )
    path = tmp_path / "changed.ridoc"
    with zipfile.ZipFile(path, "w") as z:
        for k, v in payload.items():
            z.writestr(k, v)
    return path


@pytest.fixture
def members():
    with zipfile.ZipFile(FIXTURES / "script38.ridoc") as z:
        return {k: json.loads(z.read(k)) for k in z.namelist() if k != "integrity/checksums.json"}


@pytest.mark.parametrize("minor", [0, 2, 4, 8])
def test_script_excludes_side_branch_and_preserves_order(tmp_path, minor):
    source = FIXTURES / f"script3{minor}.ridoc"
    summary = inspect_ridoc(source)["lessons"][0]
    assert (summary["stored_count"], summary["script_count"]) == (5, 4)
    assert "steps" not in summary
    view = inspect_ridoc(source, lesson="reading")["lessons"][0]
    assert "board_text" not in view and all("question" not in s for s in view["steps"])
    detail = inspect_ridoc(source, lesson="reading", include_text=True)["lessons"][0]
    ids = ["start", "board", "unit", "change"] if minor else ["start", "board", "change", "unit"]
    assert [s["node_id"] for s in detail["steps"]] == ids
    assert detail["steps"][0]["initial"]
    assert detail["steps"][2]["user_message_origin"] == "authored_learning_prompt"
    assert detail["withdrawn_changes"] == (["board"] if minor >= 4 else [])
    assert bool(detail["board_text"]) == (minor < 4)
    assert detail["steps"][2]["answer"] == (
        "One hour." if minor else "Subtract 2 from 5 to obtain 3."
    )
    output = tmp_path / "script.agentpkg"
    convert_ridoc(source, output)
    with zipfile.ZipFile(output) as z:
        profile = json.loads(z.read("profiles/openclass.lesson/profile.json"))
        events = [json.loads(line) for line in z.read("events/events.jsonl").splitlines()]
    assert [e["details"]["node_id"] for e in events] == [
        "start",
        "board",
        "change",
        "other",
        "unit",
    ]
    mapping = {e["id"]: e["details"]["node_id"] for e in events}
    script = profile["learning_scripts"][0]
    assert [mapping[k] for k in script["event_ids"]] == ids
    assert [mapping[k] for k in script["withdrawn_event_ids"]] == detail["withdrawn_changes"]


def test_current_board_uses_branch_occurrence_over_original_output(tmp_path, members):
    # Replay can apply a C over a new input. The original C remains immutable.
    b = members["package.json"]["lessons"]["reading"]["branches"]["main"]
    b["document_cursor_node_id"] = "board"
    b["document_occurrences"]["board"]["after_state_ref"] = b["current_state_ref"]
    course = read_ridoc_course(rewrite(tmp_path, members))
    assert (
        course.current_documents["reading"]
        == course.nodes["reading"]["start"]["after_document_ref"]
    )


@pytest.mark.parametrize(
    "case",
    ["blank", "bad_cursor", "repeated", "foreign", "wrong_state", "missing_ref", "bad_start"],
)
def test_rehashed_invalid_script_rejected(case, tmp_path, members):
    branch = members["package.json"]["lessons"]["reading"]["branches"]["main"]
    if case == "blank":
        members["nodes/reading/unit.json"]["assistant_message"] = "   "
    if case == "bad_cursor":
        branch["document_cursor_node_id"] = "change"
    if case == "repeated":
        branch["learning_node_ids"].append("change")
    if case == "foreign":
        branch["learning_node_ids"][-1] = "unknown"
    if case == "wrong_state":
        members["nodes/reading/unit.json"]["input_state_ref"] = branch["current_state_ref"]
    if case == "missing_ref":
        del members["references/index.json"]["reading/change"]
    if case == "bad_start":
        branch["learning_node_ids"].pop(0)
    with pytest.raises(IntegrityError):
        read_ridoc_course(rewrite(tmp_path, members))


def test_deleted_head_stays_a_reference(tmp_path, members):
    b = members["package.json"]["lessons"]["reading"]["branches"]["main"]
    b["head_node_id"] = "retired"
    members["references/index.json"]["reading/retired"] = {
        "lesson_id": "reading",
        "node_id": "retired",
        "kind": "M",
        "status": "deleted",
    }
    course = read_ridoc_course(rewrite(tmp_path, members))
    assert "retired" not in course.scripts["reading"].node_ids


@pytest.mark.parametrize("change", ["reverse", "cursor", "branch", "unknown", "omit_index"])
def test_profile_detects_disagreement_but_accepts_old_descriptor(tmp_path, change):
    path = tmp_path / "script.agentpkg"
    convert_ridoc(FIXTURES / "script38.ridoc", path)
    tree = tmp_path / "tree"
    unpack_package(path, tree)
    (tree / "checksums.sha256").unlink()
    profile = tree / "profiles/openclass.lesson/profile.json"
    info = json.loads(profile.read_text())
    script = info["learning_scripts"][0]
    if change == "reverse":
        script["event_ids"].reverse()
    if change == "cursor":
        script["withdrawn_event_ids"] = []
    if change == "branch":
        script["branch"] = "example"
    if change == "unknown":
        script["event_ids"][-1] = "foreign_event"
    if change == "omit_index":
        del info["learning_scripts"]
    profile.write_text(json.dumps(info))
    output = tmp_path / "repacked.agentpkg"
    pack_directory(tree, output)
    status = default_registry().validate_declared_profiles(output)[0].status
    assert status == ("valid" if change == "omit_index" else "invalid")


def test_cli_requires_specific_lesson_to_print_text(capsys):
    args = ["inspect-ridoc", str(FIXTURES / "script32.ridoc"), "--include-text"]
    assert main(args) == 2
    assert not capsys.readouterr().out
    assert main([*args, "--lesson", "reading"]) == 0
    assert json.loads(capsys.readouterr().out)["lessons"][0]["board_text"]


def test_bundled_profile_and_published_schema_agree():
    root = Path(__file__).parents[1]
    assert json.loads(
        (root / "src/agentpkg/schemas/openclass.lesson.schema.json").read_text()
    ) == json.loads((root / "profiles/openclass.lesson/profile.schema.json").read_text())
