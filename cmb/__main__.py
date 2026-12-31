"""Command-line entry point: python -m cmb demoNavi.cmb."""

import argparse
import json
import sys
from pathlib import Path

from .compiler import compile_file, compile_source
from .model import CMBError


def main(*, towers_only: bool = False) -> int:
    parser = argparse.ArgumentParser(description="Compile CMB to a Bedrock .mcstructure")
    parser.add_argument("source", type=Path, help=".cmb file, or - to read stdin")
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--palette", type=Path, help="JSON RAM palette")
    parser.add_argument("--check", action="store_true", help="check without writing output")
    parser.add_argument("--json", action="store_true", help="machine-readable result for editors")
    parser.add_argument("--towers-only", action="store_true", help="pack only user towers, without bootstrap, RAM, controls, or floor")
    arguments = parser.parse_args()
    towers_only = towers_only or arguments.towers_only
    try:
        if arguments.check:
            source = sys.stdin.read() if str(arguments.source) == "-" else arguments.source.read_text()
            build = compile_source(source, palette_path=arguments.palette, towers_only=towers_only)
            output = None
        else:
            build, output = compile_file(arguments.source, arguments.output, palette_path=arguments.palette, towers_only=towers_only)
        if arguments.json:
            print(json.dumps({"ok": True, "output": str(output) if output else None, "report": build.report()}))
        else:
            print(build.report())
            if output:
                print(f"Saved: {output}")
        return 0
    except (CMBError, ValueError, OSError) as error:
        if isinstance(error, CMBError):
            line, column, message = error.location.line, error.location.column, error.message
        else:
            line, column, message = 1, 1, str(error)
        if arguments.json:
            print(json.dumps({"ok": False, "diagnostics": [{"line": line, "column": column, "message": message}]}))
        else:
            print(f"{arguments.source}:{line}:{column}: {message}", file=sys.stderr)
        return 1


def towers_main() -> int:
    return main(towers_only=True)


if __name__ == "__main__":
    raise SystemExit(main())
