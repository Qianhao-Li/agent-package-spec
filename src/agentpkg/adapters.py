"""Generic registry for installed, inert profile validators and adapters."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from agentpkg.errors import AgentPackageError
from agentpkg.package_view import PackageView


@dataclass(frozen=True)
class ProfileValidationResult:
    profile_id: str
    version: str
    status: str
    messages: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ProfileAdapter(Protocol):
    """Contract implemented by adapters installed by the consumer."""

    profile_id: str
    supported_versions: frozenset[str]

    def validate(
        self,
        package: PackageView,
        declaration: dict[str, Any],
    ) -> tuple[str, ...]:
        """Return validation messages; an empty tuple means profile-valid."""


class ProfileAdapterRegistry:
    """Resolves profile declarations without loading code from an archive."""

    def __init__(self) -> None:
        self._adapters: dict[str, ProfileAdapter] = {}

    @property
    def profile_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))

    def register(self, adapter: ProfileAdapter, *, replace: bool = False) -> None:
        profile_id = adapter.profile_id
        if not profile_id:
            raise ValueError("Profile adapter id cannot be empty.")
        if profile_id in self._adapters and not replace:
            raise ValueError(f"Profile adapter is already registered: {profile_id}")
        self._adapters[profile_id] = adapter

    def unregister(self, profile_id: str) -> None:
        self._adapters.pop(profile_id, None)

    def get(self, profile_id: str) -> ProfileAdapter | None:
        return self._adapters.get(profile_id)

    def validate_declared_profiles(
        self,
        package_path: str | Path,
    ) -> tuple[ProfileValidationResult, ...]:
        results: list[ProfileValidationResult] = []
        with PackageView(package_path) as package:
            for declaration in package.manifest.get("profiles") or []:
                profile_id = str(declaration.get("id") or "")
                version = str(declaration.get("version") or "")
                adapter = self.get(profile_id)
                if adapter is None:
                    results.append(
                        ProfileValidationResult(
                            profile_id=profile_id,
                            version=version,
                            status="unknown",
                            messages=("No installed adapter recognizes this profile.",),
                        )
                    )
                    continue
                if version not in adapter.supported_versions:
                    results.append(
                        ProfileValidationResult(
                            profile_id=profile_id,
                            version=version,
                            status="unsupported",
                            messages=(
                                "The installed adapter does not support this profile version.",
                            ),
                        )
                    )
                    continue
                try:
                    messages = adapter.validate(package, declaration)
                except AgentPackageError as exc:
                    messages = (str(exc),)
                results.append(
                    ProfileValidationResult(
                        profile_id=profile_id,
                        version=version,
                        status="valid" if not messages else "invalid",
                        messages=tuple(messages),
                    )
                )
        return tuple(results)
