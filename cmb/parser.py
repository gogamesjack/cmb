"""Small line-oriented CMB parser. Braces only delimit sections and value maps."""

import re

from .model import CMBError, Location, Macro, Program, Section, Statement


IDENT = r"[A-Za-z_][A-Za-z_0-9]*"
SECTION = re.compile(rf"^({IDENT})\s*\{{\s*$")
MARKER = re.compile(r"^([RAUCI]):\s*(.*)$")


def _without_comment(line: str) -> str:
    """Strip // outside quoted strings; leave command selectors and coordinates intact."""
    quote = None
    escaped = False
    for index, char in enumerate(line):
        if escaped:
            escaped = False
        elif char == "\\" and quote:
            escaped = True
        elif char in "\"'":
            quote = None if quote == char else char if quote is None else quote
        elif char == "/" and line[index : index + 2] == "//" and quote is None:
            return line[:index]
    return line


def parse(source: str) -> Program:
    program = Program()
    section: Section | None = None
    pending = ""
    pending_at = Location(1)
    pending_marker: str | None = None
    map_depth = 0
    for line_number, raw in enumerate(source.splitlines(), 1):
        clean = _without_comment(raw).strip()
        if not clean:
            continue
        location = Location(line_number, len(raw) - len(raw.lstrip()) + 1)
        if section is None:
            found = SECTION.fullmatch(clean)
            if found:
                name = found.group(1)
                if name in program.sections:
                    raise CMBError(f"duplicate section '{name}'", location)
                if name in ("preload",):
                    raise CMBError("preload is not a section", location)
                section = Section(name, location)
                program.sections[name] = section
                continue
            preload = re.fullmatch(r"preload\s*=\s*(true|false)\s*;", clean)
            if preload:
                program.preload = preload.group(1) == "true"
                continue
            alias = re.fullmatch(rf"([A-Z][A-Z_0-9]*)\s*=\s*(.+?)\s*;", clean)
            if alias:
                if alias.group(1) in program.aliases or alias.group(1) in program.macros:
                    raise CMBError(f"duplicate alias '{alias.group(1)}'", location)
                program.aliases[alias.group(1)] = alias.group(2)
                continue
            macro = re.fullmatch(rf"([A-Z][A-Z_0-9]*(?:\s+[A-Z][A-Z_0-9]*)+)\s*=\s*(.+?)\s*;", clean)
            if macro:
                name, *parameters = macro.group(1).split()
                if name in program.aliases or name in program.macros:
                    raise CMBError(f"duplicate shorthand '{name}'", location)
                if len(parameters) != len(set(parameters)) or name in parameters:
                    raise CMBError("shorthand parameter names must be distinct", location)
                program.macros[name] = Macro(name, parameters, macro.group(2), location)
                continue
            raise CMBError("expected preload, an uppercase alias, or a section", location)
        if not pending and clean == "}":
            section = None
            continue
        if not pending:
            pending_at = location
            marker = MARKER.match(clean)
            if marker:
                pending_marker = marker.group(1)
                clean = marker.group(2)
            else:
                pending_marker = None
        pending = f"{pending} {clean}".strip()
        map_depth += clean.count("{") - clean.count("}")
        if map_depth < 0:
            raise CMBError("unexpected closing brace", location)
        if map_depth == 0 and pending.endswith(";"):
            section.statements.append(Statement(pending[:-1].strip(), pending_at, pending_marker))
            pending = ""
            pending_marker = None
        elif map_depth == 0 and ";" in pending:
            raise CMBError("put each statement on its own line", location)
    if pending:
        raise CMBError("unterminated statement; expected ';'", pending_at)
    if section is not None:
        raise CMBError(f"unclosed section '{section.name}'", section.location)
    return program
