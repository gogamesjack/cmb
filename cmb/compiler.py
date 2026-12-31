"""Lower checked CMB into command blocks and ordinary Bedrock blocks."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from commandBlock import CommandBlock, CommandBlockType
from structureblock import StructureBlock, save_structure

from .commands import relative, render_command, substitute_tokens
from .layout import Layout, ordinary_blocks, plan, plan_towers_only
from .model import CMBError, CheckedProgram, Location, Statement
from .parser import parse
from .semantics import ASSIGN, DECL, MAP, check, resolve_value


BOOTSTRAP = ["cmb_add_area", "cmb_remove_area", "cmb_initialize", "cmb_cleanup"]
MARKERS = {
    "R": (CommandBlockType.REPEATING, False, False),
    # A starts powered, but uses Needs Redstone internally so ON/OFF can
    # actually switch it. The adjacent lever and redstone cell start on.
    "A": (CommandBlockType.REPEATING, False, False),
    "U": (CommandBlockType.CHAIN, False, True),
    "C": (CommandBlockType.CHAIN, True, True),
    "I": (CommandBlockType.IMPULSE, False, False),
}


@dataclass
class Build:
    checked: CheckedProgram
    layout: Layout
    commands: list[CommandBlock]
    blocks: list[StructureBlock]
    towers_only: bool = False

    def report(self) -> str:
        lines = [f"Structure: {self.layout.width} x {max(p[1] for p in [b.position for b in self.commands + self.blocks]) + 1} x {self.layout.depth}",
                 f"Command blocks: {len(self.commands)}; ordinary blocks: {len(self.blocks)}",
                 f"Layout: {'towers only' if self.towers_only else 'full'}"]
        if not self.towers_only:
            lines.extend((f"Preload: {'on' if self.checked.program.preload else 'off'}", "RAM:"))
            for variable in self.checked.variables.values():
                lines.append(f"  {variable.name}: 0x{variable.address:02X} int{variable.width}, initial {variable.initial}, block {self.layout.ram[variable.name]}")
        lines.append("Towers:")
        for name, position in self.layout.towers.items():
            lines.append(f"  {name}: {position}")
        return "\n".join(lines)


def _palette(path: str | Path | None) -> list[str]:
    source = Path(path) if path else Path(__file__).with_name("ram_palette.json")
    data = json.loads(source.read_text())
    blocks = data["int2"]
    if len(blocks) != 4 or len(set(blocks)) != 4 or not all(re.fullmatch(r"minecraft:[a-z_0-9]+", item) for item in blocks):
        raise ValueError("int2 palette needs four distinct namespaced block names")
    return blocks


def _commands_for_statement(
    statement: Statement, position: tuple[int, int, int], checked: CheckedProgram,
    layout: Layout, palette: list[str], *, include_lever: bool = True,
) -> list[str]:
    text = statement.text
    call = re.match(r"^([A-Z][A-Z_0-9]*)\b(?:\s+(.*))?$", text)
    if call and call.group(1) in checked.program.macros:
        macro = checked.program.macros[call.group(1)]
        arguments = (call.group(2) or "").split()
        if len(arguments) != len(macro.parameters):
            raise CMBError(f"{macro.name} expects {len(macro.parameters)} argument(s)", statement.location)
        text = substitute_tokens(macro.body, dict(zip(macro.parameters, arguments)))
    assignment = ASSIGN.fullmatch(text)
    if assignment and assignment.group(1) in checked.variables:
        name, value = assignment.groups()
        number = resolve_value(checked.variables[name], value, statement.location)
        return [f"setblock {relative(position, layout.ram[name])} {palette[number]}"]
    control = re.fullmatch(r"(ON|OFF|TOGGLE)\s+([A-Za-z_][A-Za-z_0-9]*)", text)
    if control:
        operation, name = control.groups()
        if name not in layout.towers:
            raise CMBError(f"unknown tower '{name}'", statement.location)
        target = (layout.towers[name][0], layout.towers[name][1] - 1, layout.towers[name][2])
        cell = relative(position, target)
        section = checked.program.sections.get(name)
        has_lever = bool(include_lever and section and section.statements and section.statements[0].marker in ("R", "A"))
        lever_position = (target[0] + 1, target[1] + 1, target[2])
        lever = relative(position, lever_position)
        lever_on = f'setblock {lever} minecraft:lever ["lever_direction"="east","open_bit"=true]'
        lever_off = f'setblock {lever} minecraft:lever ["lever_direction"="east","open_bit"=false]'
        if operation == "ON":
            return [f"setblock {cell} minecraft:redstone_block"] + ([lever_on] if has_lever else [])
        if operation == "OFF":
            return [f"setblock {cell} minecraft:nether_wart_block"] + ([lever_off] if has_lever else [])
        result = [
            f"execute if block {cell} minecraft:redstone_block run setblock {cell} minecraft:gold_block",
            f"execute if block {cell} minecraft:nether_wart_block run setblock {cell} minecraft:redstone_block",
            f"execute if block {cell} minecraft:gold_block run setblock {cell} minecraft:nether_wart_block",
        ]
        if has_lever:
            result.extend((
                f"execute if block {cell} minecraft:redstone_block run {lever_on}",
                f"execute if block {cell} minecraft:nether_wart_block run {lever_off}",
            ))
        return result
    if re.search(r"\s+(?:or|\|\|)\s+", text):
        raise CMBError("'or' conditions are not supported yet", statement.location)
    return [render_command(text, statement.location, position, checked.variables, layout.ram, palette, checked.program.aliases)]


def compile_source(source: str, *, palette_path: str | Path | None = None, towers_only: bool = False) -> Build:
    checked = check(parse(source))
    palette = _palette(palette_path)
    program = checked.program
    user_towers = [name for name in program.sections if name not in ("first", "last")]
    if any(name.startswith("cmb_") for name in user_towers):
        raise CMBError("tower names starting 'cmb_' are reserved", program.sections[next(n for n in user_towers if n.startswith('cmb_'))].location)
    layout = (plan_towers_only(user_towers, list(checked.variables)) if towers_only
              else plan(BOOTSTRAP + user_towers, list(checked.variables)))
    commands: list[CommandBlock] = []
    initially_on = {name for name in user_towers if program.sections[name].statements and program.sections[name].statements[0].marker == "A"}

    def append(name: str, text: str, marker: str = "U") -> None:
        root = layout.towers[name]
        level = sum(block.name == name for block in commands)
        if level == 0 and marker in ("U", "C"):
            raise CMBError("tower root needs R, A, or I", program.sections[name].location)
        if level > 0 and marker not in ("U", "C"):
            raise CMBError("after the root, use U or C chain blocks", program.sections[name].location)
        kind, conditional, auto = MARKERS[marker]
        commands.append(CommandBlock(kind, text, (root[0], root[1] + level, root[2]), conditional=conditional, auto=auto, name=name))

    def emit(name: str, statement: Statement, marker: str = "U") -> None:
        pending_position = (layout.towers[name][0], layout.towers[name][1] + sum(b.name == name for b in commands), layout.towers[name][2])
        rendered = _commands_for_statement(statement, pending_position, checked, layout, palette,
                                           include_lever=not towers_only)
        for index, command in enumerate(rendered):
            # Relative coordinates must be computed separately for each emitted block.
            if index:
                position = (pending_position[0], pending_position[1] + index, pending_position[2])
                command = _commands_for_statement(statement, position, checked, layout, palette,
                                                  include_lever=not towers_only)[index]
            append(name, command, marker if index == 0 else "U")

    def emit_user_towers() -> None:
        for name in user_towers:
            section = program.sections[name]
            for statement in section.statements:
                if statement.marker is None:
                    raise CMBError("tower command needs R:, A:, I:, U:, or C:", statement.location)
                emit(name, statement, statement.marker)
            if not section.statements:
                raise CMBError("tower cannot be empty", section.location)

    if towers_only:
        emit_user_towers()
        return Build(checked, layout, commands, [], towers_only=True)

    add_root = layout.towers[BOOTSTRAP[0]]
    max_x, max_z = layout.width - 1, layout.depth - 1
    append(BOOTSTRAP[0], "setblock ~ ~-1 ~ minecraft:nether_wart_block", "I")
    area_command_position = (add_root[0], add_root[1] + 1, add_root[2])
    append(BOOTSTRAP[0], f"tickingarea add {relative(area_command_position, (0, 0, 0))} {relative(area_command_position, (max_x, 0, max_z))} cmb_area")
    append(BOOTSTRAP[1], "tickingarea remove cmb_area", "I")
    append(BOOTSTRAP[2], "setblock ~ ~-1 ~ minecraft:nether_wart_block", "I")
    for name, variable in checked.variables.items():
        position = (layout.towers[BOOTSTRAP[2]][0], layout.towers[BOOTSTRAP[2]][1] + sum(b.name == BOOTSTRAP[2] for b in commands), layout.towers[BOOTSTRAP[2]][2])
        append(BOOTSTRAP[2], f"setblock {relative(position, layout.ram[name])} {palette[variable.initial]}")
    first_section = program.sections.get("first")
    for statement in first_section.statements if first_section else []:
        if DECL.fullmatch(statement.text) or MAP.fullmatch(statement.text):
            continue
        emit(BOOTSTRAP[2], statement)
    append(BOOTSTRAP[3], "setblock ~ ~-1 ~ minecraft:nether_wart_block", "I")
    last_section = program.sections.get("last")
    for statement in last_section.statements if last_section else []:
        emit(BOOTSTRAP[3], statement)
    for name in checked.variables:
        position = (layout.towers[BOOTSTRAP[3]][0], layout.towers[BOOTSTRAP[3]][1] + sum(b.name == BOOTSTRAP[3] for b in commands), layout.towers[BOOTSTRAP[3]][2])
        append(BOOTSTRAP[3], f"setblock {relative(position, layout.ram[name])} minecraft:air")
    emit_user_towers()
    initial_palette = {name: palette[variable.initial] for name, variable in checked.variables.items()}
    blocks = ordinary_blocks(layout, commands, program.preload, initial_palette, initially_on)
    return Build(checked, layout, commands, blocks)


def compile_file(source_path: str | Path, output_path: str | Path | None = None, *, palette_path: str | Path | None = None, towers_only: bool = False) -> tuple[Build, Path]:
    source_path = Path(source_path)
    build = compile_source(source_path.read_text(encoding="utf-8"), palette_path=palette_path, towers_only=towers_only)
    default_name = source_path.stem + ("_towers" if towers_only else "") + ".mcstructure"
    destination = output_path or source_path.parent / "build" / default_name
    # A repeat CLI build should replace its own generated artifact.
    return build, save_structure(build.commands, destination, blocks=build.blocks, avoid_overwrite=False)


def compile_both_file(source_path: str | Path, output_dir: str | Path | None = None) -> tuple[Path, Path]:
    """Compile both layouts before writing either output file."""
    source_path = Path(source_path)
    source = source_path.read_text(encoding="utf-8")
    full = compile_source(source)
    towers = compile_source(source, towers_only=True)
    folder = Path(output_dir) if output_dir is not None else source_path.parent / "build"
    full_path = save_structure(full.commands, folder / f"{source_path.stem}.mcstructure",
                               blocks=full.blocks, avoid_overwrite=False)
    towers_path = save_structure(towers.commands, folder / f"{source_path.stem}_towers.mcstructure",
                                 avoid_overwrite=False)
    return full_path, towers_path
