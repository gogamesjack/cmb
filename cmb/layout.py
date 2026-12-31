"""Deterministic tower and RAM placement, with a one-block horizontal moat."""

from dataclasses import dataclass
from math import ceil, isqrt

from commandBlock import CommandBlock, CommandBlockType
from structureblock import StructureBlock, add_barrier_floor


@dataclass
class Layout:
    towers: dict[str, tuple[int, int, int]]
    ram: dict[str, tuple[int, int, int]]
    width: int
    depth: int


def plan(tower_names: list[str], variable_names: list[str]) -> Layout:
    count = len(tower_names)
    # A pitch of four leaves room for a side-mounted control and one empty cell.
    def score(columns: int) -> tuple[int, int, int]:
        width = 4 * columns + 1 + len(variable_names)
        depth = 4 * ceil(count / columns)
        return (max(width, depth), width * depth, columns)

    columns = min(range(1, count + 1), key=score)
    rows = ceil(count / columns)
    towers = {
        name: (1 + 4 * (index % columns), 2, 1 + 4 * (index // columns))
        for index, name in enumerate(tower_names)
    }
    ram_start = 4 * columns + 1
    ram = {name: (ram_start + index, 2, 1) for index, name in enumerate(variable_names)}
    return Layout(towers, ram, max(4 * columns, ram_start + len(ram)), 4 * rows)


def plan_towers_only(tower_names: list[str], variable_names: list[str]) -> Layout:
    """Pack user towers into a near-square grid of adjacent vertical columns.

    RAM locations remain virtual so RAM-related commands can still be lowered,
    but no RAM blocks are included in the tower-only structure.
    """
    if not tower_names:
        raise ValueError("tower-only output needs at least one user tower")
    count = len(tower_names)
    columns = isqrt(count)
    if columns * columns < count:
        columns += 1
    rows = ceil(count / columns)
    towers = {
        name: (index % columns, 0, index // columns)
        for index, name in enumerate(tower_names)
    }
    ram = {name: (columns + index, 0, 0) for index, name in enumerate(variable_names)}
    return Layout(towers, ram, min(columns, count), rows)


def ordinary_blocks(layout: Layout, command_blocks: list[CommandBlock], preload: bool, initial_palette: dict[str, str], initially_on: set[str]) -> list[StructureBlock]:
    blocks: list[StructureBlock] = []
    # Change these inclusive corners to extend or shrink the transparent floor.
    add_barrier_floor(blocks, (0, 0, 0), (layout.width - 1, 0, layout.depth - 1))
    root_by_name = {block.name: block for block in command_blocks if block.name in layout.towers and block.position == layout.towers[block.name]}
    for name, (x, y, z) in layout.towers.items():
        root = root_by_name[name]
        bootstrap = name.startswith("cmb_")
        enabled = preload and name in ("cmb_add_area", "cmb_initialize")
        if not bootstrap and root.blockType == CommandBlockType.REPEATING:
            enabled = name in initially_on
        blocks.append(StructureBlock("minecraft:redstone_block" if enabled else "minecraft:nether_wart_block", (x, y - 1, z)))
        if bootstrap or root.blockType == CommandBlockType.IMPULSE:
            blocks.append(StructureBlock("minecraft:cherry_button", (x + 1, y, z), {"button_pressed_bit": False, "facing_direction": 5}))
        else:
            # The lever attaches to the east face of the root command block.
            blocks.append(StructureBlock("minecraft:lever", (x + 1, y, z), {"lever_direction": "east", "open_bit": enabled}))
            blocks.append(StructureBlock("minecraft:green_concrete" if enabled else "minecraft:red_concrete", (x + 1, y - 1, z)))
    for name, position in layout.ram.items():
        blocks.append(StructureBlock(initial_palette[name], position))
    return blocks
