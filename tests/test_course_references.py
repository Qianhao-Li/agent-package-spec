import json
import zipfile
from pathlib import Path

from agentpkg.course_references import inspect_course_references
from agentpkg.ridoc_converter import convert_ridoc
from agentpkg.ridoc_course import read_ridoc_course


def test_convert_scoped_course_reference_and_preserve_original_members(tmp_path):
    path = Path(__file__).parent / "fixtures/course-context.ridoc"
    course = read_ridoc_course(path)
    members = course.nodes[course.package["lesson_order"][0]]
    derived = next(n for n in members.values() if n["transaction_id"] == "derived")
    source = next(n for n in members.values() if n["transaction_id"] == "premise-a")
    output = tmp_path / "portable.agentpkg"
    convert_ridoc(path, output)
    with zipfile.ZipFile(output) as archive:
        events = [json.loads(line) for line in archive.read("events/events.jsonl").splitlines()]
        event = next(e for e in events if e["details"]["node_id"] == derived["id"])
        assert event["details"]["course_references"] == [
            {"node_id": source["id"], "part": "answer", "relation": "uses", "available": True}
        ]
    assert not inspect_course_references(derived, {})[0]["available"]
    assert not inspect_course_references(
        derived, {source["id"]: {**source, "assistant_message": "changed"}}
    )[0]["available"]
