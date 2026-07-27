"""Command-line interface for the reference implementation."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from agentpkg.errors import AgentPackageError
from agentpkg.package import inspect_package, pack_directory, unpack_package, validate_package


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
        elif args.command == "unpack":
            report = unpack_package(args.package, args.output)
            print(f"unpacked valid agentpkg: {report.package_id}")
        return 0
    except AgentPackageError as exc:
        print(f"agentpkg: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
