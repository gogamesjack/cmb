"""Translate concise CMB commands without rewriting explicit Minecraft coordinates."""

import re

from .model import CMBError, Location, Variable
from .semantics import CHECK


COORD_RUN = re.compile(r"(?<![\w~^])(?:[~^](?:-?\d+(?:\.\d+)?)?){2,}(?![\w~^])")
COORD_PART = re.compile(r"[~^](?:-?\d+(?:\.\d+)?)?")
WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


def relative(from_position: tuple[int, int, int], to_position: tuple[int, int, int]) -> str:
    return " ".join("~" if delta == 0 else f"~{delta}" for delta in (
        to_position[0] - from_position[0],
        to_position[1] - from_position[1],
        to_position[2] - from_position[2],
    ))


def substitute_tokens(text: str, replacements: dict[str, str]) -> str:
    """Replace whole unquoted words, leaving quoted names/messages alone."""
    parts = re.split(r'(\"(?:\\.|[^\"\\])*\"|\'(?:\\.|[^\'\\])*\')', text)
    for index in range(0, len(parts), 2):
        parts[index] = WORD.sub(lambda match: replacements.get(match.group(), match.group()), parts[index])
    return "".join(parts)


def aliases_and_self(text: str, aliases: dict[str, str]) -> str:
    # Single pass prevents accidental recursive expansion and substring replacement.
    text = substitute_tokens(text, aliases)
    parts = re.split(r'(\"(?:\\.|[^\"\\])*\"|\'(?:\\.|[^\'\\])*\')', text)
    for index in range(0, len(parts), 2):
        item = re.sub(r"(?<![\w])self(?![\w])", "@s", parts[index])
        parts[index] = COORD_RUN.sub(lambda match: " ".join(COORD_PART.findall(match.group())), item)
    return "".join(parts)


def render_command(
    source: str,
    location: Location,
    position: tuple[int, int, int],
    variables: dict[str, Variable],
    ram_positions: dict[str, tuple[int, int, int]],
    palette: list[str],
    aliases: dict[str, str],
) -> str:
    remaining = re.sub(r"\s+(?:&&|and)\s+", " and ", source.strip())
    # Multi-hand definitions may use the long form shown in source examples.
    if re.match(r"^/?execute\s+asat\s+", remaining):
        remaining = re.sub(r"^/?execute\s+", "", remaining, count=1)
    execute_parts: list[str] = []
    ram_checks: list[str] = []
    while remaining:
        condition = CHECK.match(remaining)
        if condition and condition.group(2) in variables:
            _, name, operator, value = condition.groups()
            variable = variables[name]
            number = variable.values.get(value, int(value) if value.isdecimal() else -1)
            if number < 0:
                raise CMBError(f"unknown value '{value}' for {name}", location)
            check = "if" if operator == "==" else "unless"
            ram_checks.append(f"{check} block {relative(position, ram_positions[name])} {palette[number]}")
            remaining = remaining[condition.end() :].lstrip()
        elif remaining.startswith("asat "):
            match = re.match(r"asat\s+(\S+)", remaining)
            selector = aliases_and_self(match.group(1), aliases)
            execute_parts.extend((f"as {selector}", "at @s"))
            remaining = remaining[match.end() :].lstrip()
        elif remaining.startswith("as ") or remaining.startswith("at "):
            match = re.match(r"(as|at)\s+(\S+)", remaining)
            execute_parts.append(f"{match.group(1)} {aliases_and_self(match.group(2), aliases)}")
            remaining = remaining[match.end() :].lstrip()
        elif remaining.startswith("and "):
            remaining = "if " + remaining[4:].lstrip()
        elif re.match(r"^(?:if|unless)\s+[a-z][A-Za-z_0-9]*\s*(?:==|!=)", remaining):
            raise CMBError("condition refers to an undeclared RAM variable", location)
        else:
            break
    if not remaining:
        raise CMBError("expected a Minecraft command after execute arguments", location)
    if execute_parts and remaining.startswith("run "):
        remaining = remaining[4:]
    elif execute_parts and re.match(r"^(?:if|unless)\s+(?:block|entity)\b", remaining) and " run " in remaining:
        return "execute " + " ".join(ram_checks + execute_parts) + " " + aliases_and_self(remaining, aliases)
    command = aliases_and_self(remaining.lstrip("/"), aliases)
    # CMB accepts an omitted target for the simple teleport-self form.
    if re.match(r"^tp\s+[~^]", command):
        command = "tp @s " + command[3:]
    if ram_checks or execute_parts:
        return "execute " + " ".join(ram_checks + execute_parts) + " run " + command
    return command
