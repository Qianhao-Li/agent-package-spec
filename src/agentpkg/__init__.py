"""Agent Package reference implementation."""

from agentpkg.adapters import ProfileAdapterRegistry, ProfileValidationResult
from agentpkg.package import inspect_package, pack_directory, unpack_package, validate_package
from agentpkg.ridoc_converter import RidocConversionReport, convert_ridoc_v1

__all__ = [
    "ProfileAdapterRegistry",
    "ProfileValidationResult",
    "RidocConversionReport",
    "convert_ridoc_v1",
    "inspect_package",
    "pack_directory",
    "unpack_package",
    "validate_package",
]
__version__ = "0.1.0a2"
