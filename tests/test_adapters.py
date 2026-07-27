from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from agentpkg.adapters import ProfileAdapterRegistry
from agentpkg.package import pack_directory
from agentpkg.package_view import PackageView
from agentpkg.profiles import OpenClassLessonAdapter, default_registry

ROOT = Path(__file__).resolve().parents[1]
OPENCLASS_EXAMPLE = ROOT / "examples" / "openclass-lesson"
ALGORITHM_EXAMPLE = ROOT / "examples" / "algorithm-task"


class _ExampleAdapter:
    profile_id = "example.profile"
    supported_versions = frozenset({"1"})

    def validate(
        self,
        package: PackageView,
        declaration: dict[str, Any],
    ) -> tuple[str, ...]:
        del package, declaration
        return ()


def test_default_registry_validates_openclass_profile(tmp_path: Path) -> None:
    package = tmp_path / "lesson.agentpkg"
    pack_directory(OPENCLASS_EXAMPLE, package)

    results = default_registry().validate_declared_profiles(package)
    assert len(results) == 1
    assert results[0].profile_id == "openclass.lesson"
    assert results[0].status == "valid"


def test_registry_reports_unknown_profile_without_invalidating_core(tmp_path: Path) -> None:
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
    pack_directory(source, package)

    results = ProfileAdapterRegistry().validate_declared_profiles(package)
    assert results[0].status == "unknown"


def test_registry_rejects_duplicate_registration() -> None:
    registry = ProfileAdapterRegistry()
    registry.register(_ExampleAdapter())
    with pytest.raises(ValueError, match="already registered"):
        registry.register(_ExampleAdapter())


def test_registry_reports_unsupported_version(tmp_path: Path) -> None:
    source = tmp_path / "source"
    shutil.copytree(ALGORITHM_EXAMPLE, source)
    descriptor = source / "profiles" / "example.profile" / "profile.json"
    descriptor.parent.mkdir(parents=True)
    descriptor.write_text('{"profile":"example.profile","version":"2"}\n')
    manifest_path = source / "agent-package.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["profiles"] = [
        {
            "id": "example.profile",
            "version": "2",
            "descriptor": "profiles/example.profile/profile.json",
        }
    ]
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    package = tmp_path / "unsupported.agentpkg"
    pack_directory(source, package)
    registry = ProfileAdapterRegistry()
    registry.register(_ExampleAdapter())

    assert registry.validate_declared_profiles(package)[0].status == "unsupported"


def test_openclass_adapter_rejects_unknown_artifact_reference(tmp_path: Path) -> None:
    source = tmp_path / "source"
    shutil.copytree(OPENCLASS_EXAMPLE, source)
    descriptor_path = source / "profiles" / "openclass.lesson" / "profile.json"
    descriptor = json.loads(descriptor_path.read_text())
    descriptor["artifact_refs"]["document"] = "artifact_missing"
    descriptor_path.write_text(json.dumps(descriptor, indent=2) + "\n")
    package = tmp_path / "invalid-profile.agentpkg"
    pack_directory(source, package)
    registry = ProfileAdapterRegistry()
    registry.register(OpenClassLessonAdapter())

    result = registry.validate_declared_profiles(package)[0]
    assert result.status == "invalid"
    assert "artifact_missing" in result.messages[0]


def test_packaged_openclass_schema_matches_public_profile_schema() -> None:
    public_schema = ROOT / "profiles" / "openclass.lesson" / "profile.schema.json"
    packaged_schema = ROOT / "src" / "agentpkg" / "schemas" / "openclass.lesson.schema.json"
    assert json.loads(public_schema.read_text()) == json.loads(packaged_schema.read_text())
