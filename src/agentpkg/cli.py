"""Command-line interface for the reference implementation."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from agentpkg.errors import AgentPackageError
from agentpkg.learning_script import inspect_ridoc
from agentpkg.package import inspect_package, pack_directory, unpack_package, validate_package
from agentpkg.profiles import default_registry
from agentpkg.ridoc_converter import convert_ridoc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agentpkg",
        description="Pack, validate, inspect, and safely unpack Agent Package archives.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    pack = subparsers.add_parser("pack", help="Build an .agentpkg from a source directory.")
    pack.add_argument("source")
    pack.add_argument("-o", "--output", required=True)
    pack.add_argument("--force", action="store_true", help="Replace an existing output file.")

    validate = subparsers.add_parser("validate", help="Validate archive safety and integrity.")
    validate.add_argument("package")
    validate.add_argument("--json", action="store_true", dest="as_json")

    inspect = subparsers.add_parser("inspect", help="Print a validated package summary.")
    inspect.add_argument("package")

    ridoc = subparsers.add_parser("inspect-ridoc", help="Read RIDOC 3.x lesson order and scripts.")
    ridoc.add_argument("source")
    ridoc.add_argument("--lesson", help="Show the current branch steps of one lesson ID.")
    ridoc.add_argument(
        "--include-text",
        action="store_true",
        help="Include the selected lesson's Board text and messages.",
    )

    profiles = subparsers.add_parser(
        "profiles",
        help="Validate declared profiles using installed adapters.",
    )
    profiles.add_argument("package")

    convert_ridoc = subparsers.add_parser(
        "convert-ridoc",
        help="Convert a validated RIDOC 1.0 or 3.x archive to .agentpkg.",
    )
    convert_ridoc.add_argument("source")
    convert_ridoc.add_argument("-o", "--output", required=True)
    convert_ridoc.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing output file.",
    )

    unpack = subparsers.add_parser("unpack", help="Safely unpack a validated archive.")
    unpack.add_argument("package")
    unpack.add_argument("-o", "--output", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "pack":
            report = pack_directory(args.source, args.output, overwrite=args.force)
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        elif args.command == "validate":
            report = validate_package(args.package)
            if args.as_json:
                print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
            else:
                print(
                    f"Core-valid agentpkg: {report.package_id} "
                    f"({report.artifact_count} artifacts, {report.event_count} events)"
                )
        elif args.command == "inspect":
            print(json.dumps(inspect_package(args.package), ensure_ascii=False, indent=2))
        elif args.command == "inspect-ridoc":
            data = inspect_ridoc(args.source, lesson=args.lesson, include_text=args.include_text)
            print(json.dumps(data, ensure_ascii=False, indent=2))
        elif args.command == "profiles":
            results = default_registry().validate_declared_profiles(args.package)
            print(
                json.dumps(
                    [result.to_dict() for result in results],
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0 if all(result.status == "valid" for result in results) else 3
        elif args.command == "convert-ridoc":
            report = convert_ridoc(args.source, args.output, overwrite=args.force)
            print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
        elif args.command == "unpack":
            report = unpack_package(args.package, args.output)
            print(f"unpacked valid agentpkg: {report.package_id}")
        return 0
    except AgentPackageError as exc:
        print(f"agentpkg: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
