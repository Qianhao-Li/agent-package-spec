"""Validation adapter for the OpenClass lesson profile."""

from __future__ import annotations

from typing import Any

from agentpkg.package_view import PackageView
from agentpkg.profiles.lesson_scripts import validate_scripts
from agentpkg.schemas import validate_named_schema


class OpenClassLessonAdapter:
    profile_id = "openclass.lesson"
    supported_versions = frozenset({"0.1-draft"})

    _required_capabilities = {
        "events.observable",
        "openclass.lesson.document",
        "openclass.lesson.history",
        "openclass.lesson.replay",
    }
    _profile_capability_map = {
        "replay": "openclass.lesson.replay",
        "edit": "openclass.lesson.document",
        "continue": "continuation.supported",
        "fork": "state.branch",
        "merge": "state.merge",
        "source_evidence": "source.evidence",
    }

    def validate(
        self,
        package: PackageView,
        declaration: dict[str, Any],
    ) -> tuple[str, ...]:
        descriptor_path = declaration.get("descriptor")
        if not isinstance(descriptor_path, str) or not descriptor_path:
            return ("openclass.lesson requires a profile descriptor.",)
        descriptor = package.read_json(descriptor_path)
        validate_named_schema(
            descriptor,
            "openclass.lesson.schema.json",
            label="openclass.lesson descriptor",
        )

        messages: list[str] = []
        if descriptor.get("profile") != declaration.get("id"):
            messages.append("Profile descriptor id does not match the declaration.")
        if descriptor.get("version") != declaration.get("version"):
            messages.append("Profile descriptor version does not match the declaration.")

        capabilities = set(package.manifest.get("capabilities") or [])
        missing = sorted(self._required_capabilities - capabilities)
        if missing:
            messages.append(f"Required package capabilities are missing: {missing}")
        for profile_capability in descriptor.get("capabilities") or []:
            package_capability = self._profile_capability_map.get(profile_capability)
            if package_capability and package_capability not in capabilities:
                messages.append(
                    f"Profile capability {profile_capability!r} requires "
                    f"package capability {package_capability!r}."
                )

        artifact_ids = {
            artifact.get("id")
            for artifact in package.manifest.get("artifacts") or []
            if isinstance(artifact, dict)
        }
        refs = descriptor.get("artifact_refs") or {}
        referenced_ids: list[str] = [refs.get("document"), refs.get("history")]
        for key in ("checkpoints", "evidence", "cited_pages", "assets"):
            referenced_ids.extend(refs.get(key) or [])
        if course := descriptor.get("course"):
            lessons = course["lessons"]
            lesson_ids = [entry["id"] for entry in lessons]
            referenced_ids.extend(entry["document"] for entry in lessons)
            if len(set(lesson_ids)) != len(lesson_ids):
                messages.append("Course lessons must have unique identities.")
            if (
                lesson_ids[0] != descriptor["lesson"]["id"]
                or lessons[0]["document"] != refs["document"]
            ):
                messages.append("The primary lesson and board must match the first course lesson.")
        missing_refs = sorted(
            {value for value in referenced_ids if isinstance(value, str)} - artifact_ids
        )
        if missing_refs:
            messages.append(f"Profile references unknown artifacts: {missing_refs}")
        if not messages:
            validate_scripts(package, descriptor)
        return tuple(messages)
