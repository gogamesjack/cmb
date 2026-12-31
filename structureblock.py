"""Write command blocks and ordinary blocks to a Bedrock .mcstructure file.

CommandBlockType, Direction, and CommandBlock live in commandBlock.py.
This file handles the structure layout and NBT serialization.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import nbtlib
from nbtlib import tag

from commandBlock import CommandBlock, CommandBlockType


# Bedrock structure format version used by the original compiler.
BLOCK_VERSION = 17959425


@dataclass
class StructureBlock:
    """An ordinary block to include in the structure.

    Use a namespaced block name, such as ``minecraft:barrier``. State values
    are the Bedrock block states for the target game version.
    """

    name: str
    position: tuple[int, int, int]
    states: dict[str, str | int | float | bool] = field(default_factory=dict)


def add_barrier_floor(
    blocks: list[StructureBlock],
    minimum: tuple[int, int, int],
    maximum: tuple[int, int, int],
) -> None:
    """Append a solid barrier floor covering inclusive x/z bounds.

    ``minimum`` and ``maximum`` are (x, y, z) corners. The floor is placed at
    minimum's y coordinate. For example, (0, 0, 0) to (5, 0, 3) makes a 6x4
    floor at y=0.
    """

    min_x, floor_y, min_z = minimum
    max_x, _, max_z = maximum
    if max_x < min_x or max_z < min_z:
        raise ValueError("maximum floor x/z must be >= minimum floor x/z")

    for x in range(min_x, max_x + 1):
        for z in range(min_z, max_z + 1):
            blocks.append(
                StructureBlock(
                    name="minecraft:barrier",
                    position=(x, floor_y, z),
                )
            )


def _as_nbt_value(value: str | int | float | bool) -> Any:
    """Convert a Python block-state value to the matching NBT tag."""

    if isinstance(value, bool):
        return tag.Byte(1 if value else 0)
    if isinstance(value, int):
        return tag.Int(value)
    if isinstance(value, float):
        return tag.Float(value)
    return tag.String(value)


def _command_block_name(block_type: CommandBlockType) -> str:
    names = {
        CommandBlockType.IMPULSE: "minecraft:command_block",
        CommandBlockType.CHAIN: "minecraft:chain_command_block",
        CommandBlockType.REPEATING: "minecraft:repeating_command_block",
    }
    return names[block_type]


def _command_block_entity(block: CommandBlock) -> nbtlib.Compound:
    x, y, z = block.position
    return nbtlib.Compound(
        {
            "id": tag.String("CommandBlock"),
            "Command": tag.String(block.command),
            "CustomName": tag.String(block.name),
            "TrackOutput": tag.Byte(1),
            # Impulse blocks are not always active. Other block types use the
            # CommandBlock.auto setting from commandBlock.py.
            "auto": tag.Byte(
                0
                if block.blockType == CommandBlockType.IMPULSE or not block.auto
                else 1
            ),
            "conditionMet": tag.Byte(1 if block.conditional else 0),
            "conditionalMode": tag.Byte(1 if block.conditional else 0),
            "powered": tag.Byte(0),
            "SuccessCount": tag.Int(0),
            "TickDelay": tag.Int(block.waitTicks),
            "x": tag.Int(x),
            "y": tag.Int(y),
            "z": tag.Int(z),
        }
    )


def save_structure(
    command_blocks: list[CommandBlock],
    output_path: str | Path = "commandBlocks.mcstructure",
    *,
    blocks: list[StructureBlock] | None = None,
    avoid_overwrite: bool = True,
) -> Path:
    """Save command blocks and optional ordinary blocks as a .mcstructure.

    Positions may be negative. The saved structure is shifted so its minimum
    x/y/z is (0, 0, 0), while all blocks keep their relative arrangement.
    Duplicate positions are rejected because one block cannot occupy two
    palette entries at once.
    """

    ordinary_blocks = blocks or []
    all_positions = [block.position for block in command_blocks]
    all_positions.extend(block.position for block in ordinary_blocks)
    if not all_positions:
        raise ValueError("Cannot save an empty structure")

    minimum = tuple(
        min(position[axis] for position in all_positions) for axis in range(3)
    )
    maximum = tuple(
        max(position[axis] for position in all_positions) for axis in range(3)
    )
    size_x = maximum[0] - minimum[0] + 1
    size_y = maximum[1] - minimum[1] + 1
    size_z = maximum[2] - minimum[2] + 1
    volume = size_x * size_y * size_z

    def local_position(position: tuple[int, int, int]) -> tuple[int, int, int]:
        return tuple(position[axis] - minimum[axis] for axis in range(3))

    def linear_index(position: tuple[int, int, int]) -> int:
        x, y, z = position
        # Bedrock stores the x axis as the outer dimension, then z, then y.
        return y + z * size_y + x * size_y * size_z

    block_indices = [-1] * volume
    palette_entries: list[tuple[str, dict[str, str | int | float | bool]]] = []
    palette_lookup: dict[
        tuple[str, tuple[tuple[str, str | int | float | bool], ...]], int
    ] = {}
    position_data = nbtlib.Compound({})
    occupied: set[tuple[int, int, int]] = set()

    def add_palette_block(
        position: tuple[int, int, int],
        name: str,
        states: dict[str, str | int | float | bool],
        block_entity: nbtlib.Compound | None = None,
    ) -> None:
        if position in occupied:
            raise ValueError(f"Two blocks share structure position {position}")
        occupied.add(position)

        # Sorting makes palette identity independent of dictionary insertion order.
        state_key = tuple(sorted(states.items()))
        palette_key = (name, state_key)
        if palette_key not in palette_lookup:
            palette_lookup[palette_key] = len(palette_entries)
            palette_entries.append((name, states))

        index = linear_index(position)
        block_indices[index] = palette_lookup[palette_key]
        if block_entity is not None:
            position_data[str(index)] = nbtlib.Compound(
                {"block_entity_data": block_entity}
            )

    # Ordinary blocks: barriers, supports, buttons, levers, and so on.
    for block in ordinary_blocks:
        position = local_position(block.position)
        add_palette_block(position, block.name, block.states)

    # Command blocks and their block-entity command data.
    for block in command_blocks:
        position = local_position(block.position)
        states: dict[str, str | int | float | bool] = {
            "conditional_bit": block.conditional,
            "facing_direction": block.direction.value,
        }
        entity = _command_block_entity(block)
        entity["x"] = tag.Int(position[0])
        entity["y"] = tag.Int(position[1])
        entity["z"] = tag.Int(position[2])
        add_palette_block(
            position,
            _command_block_name(block.blockType),
            states,
            entity,
        )

    block_palette = tag.List[tag.Compound]()
    for name, states in palette_entries:
        block_palette.append(
            nbtlib.Compound(
                {
                    "name": tag.String(name),
                    "states": nbtlib.Compound(
                        {
                            state_name: _as_nbt_value(value)
                            for state_name, value in states.items()
                        }
                    ),
                    "version": tag.Int(BLOCK_VERSION),
                }
            )
        )

    structure_nbt = nbtlib.Compound(
        {
            "format_version": tag.Int(1),
            "size": tag.List[tag.Int]([size_x, size_y, size_z]),
            "structure_world_origin": tag.List[tag.Int]([0, 0, 0]),
            "structure": nbtlib.Compound(
                {
                    "block_indices": tag.List[tag.List[tag.Int]](
                        [
                            tag.List[tag.Int](block_indices),
                            tag.List[tag.Int]([-1] * volume),
                        ]
                    ),
                    "entities": tag.List[tag.Compound]([]),
                    "palette": nbtlib.Compound(
                        {
                            "default": nbtlib.Compound(
                                {
                                    "block_palette": block_palette,
                                    "block_position_data": position_data,
                                }
                            )
                        }
                    ),
                }
            ),
        }
    )

    destination = Path(output_path)
    if destination.suffix.lower() != ".mcstructure":
        destination = destination.with_suffix(".mcstructure")
    destination.parent.mkdir(parents=True, exist_ok=True)

    if avoid_overwrite and destination.exists():
        original = destination
        counter = 1
        while destination.exists():
            destination = original.with_name(
                f"{original.stem}_{counter}{original.suffix}"
            )
            counter += 1

    nbt_file = nbtlib.File(structure_nbt, gzipped=False, byteorder="little")
    nbt_file.save(str(destination), gzipped=False, byteorder="little")
    return destination


if __name__ == "__main__":
    # Put this example in your main compiler file once it has generated a list.
    command_blocks: list[CommandBlock] = []
    extra_blocks: list[StructureBlock] = []

    # HOW TO SET A BLOCK AT A POSITION:
    # extra_blocks.append(StructureBlock("minecraft:barrier", (2, 0, 3)))

    # HOW TO ADD A FLOOR OF BARRIERS:
    # This fills the inclusive rectangle from (0, 0, 0) to (7, 0, 7).
    # add_barrier_floor(extra_blocks, minimum=(0, 0, 0), maximum=(7, 0, 7))

    # HOW TO ADD A LEVER OR BUTTON ATTACHED TO A BLOCK:
    # 1. Add the block that supports it at its position.
    # 2. Add the lever/button one block beside, above, or below that support.
    # 3. Set the attachment/facing states required by the Bedrock version you
    #    target. Block-state names and values are specific to that block/version.
    # Example positions only; fill states using the target version's Bedrock
    # block-state definitions:
    # extra_blocks.append(StructureBlock("minecraft:stone", (3, 1, 3)))
    # extra_blocks.append(StructureBlock("minecraft:lever", (3, 2, 3), {
    #     "lever_direction": "up_east_west",
    #     "open_bit": False,
    # }))
    # extra_blocks.append(StructureBlock("minecraft:stone_button", (4, 1, 3), {
    #     "facing_direction": 4,
    #     "button_pressed_bit": False,
    # }))

    # save_structure(command_blocks, "output/my_structure.mcstructure", blocks=extra_blocks)
    pass
