# Command Block Compiler
# ver 1.0.0
# Jack Leskowski


from dataclasses import dataclass
from pathlib import Path
from nbtlib import tag
from enum import Enum
import nbtlib


class CommandBlockType(Enum):
    IMPULSE = "impulse"
    CHAIN = "chain"
    REPEATING = "repeating"


class Direction(Enum):
    DOWN = 0
    UP = 1
    NORTH = 2
    SOUTH = 3
    WEST = 4
    EAST = 5


@dataclass
class CommandBlock:
    blockType: CommandBlockType
    command: str

    position: tuple[int, int, int]

    conditional: bool = False
    waitTicks: int = 0
    direction: Direction = Direction.UP
    auto: bool = True

    name: str = "@Jack Leskwoski"

    def __str__(self) -> str:
        return f"""{self.blockType.value.title()} Command Block
@{self.name}
{self.command}
{tuple(self.position)} {self.direction.name.title()} Facing
{"Always Active" if self.auto else "Needs Redstone"}
{"C" if self.conditional else "Unc"}onditional
{self.waitTicks} ticks
"""

    def toDict(self) -> dict:
        return {
            "blockType": self.blockType.value,
            "command": self.command,
            "position": self.position,
            "conditional": self.conditional,
            "waitTicks": self.waitTicks,
            "direction": self.direction.name,
            "auto": self.auto,
        }


def compileCommands(
    text: str, pathName: str = "commandBlocks", debug: bool = False
) -> None:
    text: str = text.strip()

    blocks: list[CommandBlock] = []
    pos: list[int] = [0, 0, 0]
    variables: dict[str, str] = {}

    for lineNumber, rawLine in enumerate(text.splitlines(), start=1):
        line: str = rawLine.strip()

        # Empty lines / full-line comments
        if not line or line.startswith("#"):
            continue

        # Inline comments
        if "#" in line:
            pivot: int = line.index("#")
            customName: str = line[pivot + 1 :].strip()
            line: str = line[:pivot].strip()
        else:
            customName: str = "@Jack Leskwoski"

        if not line:
            continue

        # Variables
        if line.startswith("var "):
            if "=" not in line:
                raise ValueError(f"Line {lineNumber}: variable needs '='")

            splitEqual: list[str] = line.split("=")
            variableName: str = splitEqual[0][3:].strip()
            variableValue: str = "=".join(splitEqual[1:]).strip()

            if not variableName:
                raise ValueError(f"Line {lineNumber}: variable name is empty")

            variables[variableName] = variableValue
            continue

        # Variable replacement
        while any("$" + key + "$" in line for key in variables.keys()):
            for key, value in variables.items():
                line = line.replace("$" + key + "$", value)

        # Clear Extra Spaces
        line: str = (
            line.strip().replace("  ", " ").replace("/ ", "/").replace(" /", "/")
        )

        if "/" not in line:
            raise ValueError(f"Line {lineNumber}: missing command '/'")

        # Position
        if line.startswith("("):
            closeParenIndex: int = line.index(")")
            positionText: str = line[1:closeParenIndex]
            position: list[int] = [
                int(item.strip()) for item in positionText.split(",")
            ]

            if len(position) != 3:
                raise ValueError(
                    f"Line {lineNumber}: position must be (x,y,z), got {positionText}"
                )

            pos = [position[0], position[1], position[2]]
            pivot: int = closeParenIndex + 1
            defaultType: CommandBlockType = CommandBlockType.IMPULSE
        else:
            pos[1] += 1
            pivot = 0
            defaultType = CommandBlockType.CHAIN

        # Block info is everything between position and command
        slashIndex: int = line.index("/")
        blockInfo: str = line[pivot:slashIndex].strip()

        # Ticks
        revIndex: int = len(blockInfo) - 1
        if blockInfo and blockInfo[-1].isdigit():
            while revIndex >= 0 and blockInfo[revIndex].isdigit():
                revIndex -= 1

            ticks: int = int(blockInfo[revIndex + 1 :])
            blockInfo = blockInfo[: revIndex + 1].strip()
        else:
            ticks = 0

        # Needs, Types & Conditions
        blockInfo = blockInfo.lower()

        if blockInfo.startswith("need"):
            auto: bool = False
            blockInfo = blockInfo[4:].strip()
        else:
            auto: bool = True

        condition: bool = False

        if not blockInfo:
            commandType: CommandBlockType = defaultType
        elif blockInfo == "u":
            commandType = CommandBlockType.CHAIN
        elif blockInfo == "c":
            commandType = CommandBlockType.CHAIN
            condition = True
        elif blockInfo == "i":
            commandType = CommandBlockType.IMPULSE
        elif blockInfo == "r":
            commandType = CommandBlockType.REPEATING
        else:
            raise ValueError(f"Line {lineNumber}: unknown block type '{blockInfo}'")

        command: str = line[slashIndex:]

        blocks.append(
            CommandBlock(
                blockType=commandType,
                conditional=condition,
                waitTicks=ticks,
                command=command,
                position=(pos[0], pos[1], pos[2]),
                direction=Direction.UP,
                auto=auto,
                name=customName,
            )
        )

    # Debug Prints
    if debug:
        for block in blocks:
            print(block)
        quit()

    # Saving .mcstructure | https://wiki.vg/Structure_format
    def blockName(block: CommandBlock) -> str:
        if block.blockType == CommandBlockType.CHAIN:
            return "minecraft:chain_command_block"
        if block.blockType == CommandBlockType.REPEATING:
            return "minecraft:repeating_command_block"
        return "minecraft:command_block"

    def linearIndex(x: int, y: int, z: int) -> int:
        return y + (z * size_y) + (x * size_y * size_z)

    size_x: int = max(b.position[0] for b in blocks) + 1 if blocks else 1
    size_y: int = max(b.position[1] for b in blocks) + 1 if blocks else 1
    size_z: int = max(b.position[2] for b in blocks) + 1 if blocks else 1

    volume: int = size_x * size_y * size_z

    # Bedrock uses two block layers.
    # -1 means air / no block.
    block_indices_layer_0: list[int] = [-1] * volume
    block_indices_layer_1: list[int] = [-1] * volume

    palette_items: list[tuple[str, int, bool]] = []
    palette_lookup: dict[tuple[str, int, bool], int] = {}

    block_position_data = nbtlib.Compound({})

    for block in blocks:
        key: tuple[str, int, bool] = (
            blockName(block),
            block.direction.value,
            block.conditional,
        )

        if key not in palette_lookup:
            palette_lookup[key] = len(palette_items)
            palette_items.append(key)

        palette_index: int = palette_lookup[key]

        x: int = block.position[0]
        y: int = block.position[1]
        z: int = block.position[2]

        index: int = linearIndex(x, y, z)
        block_indices_layer_0[index] = palette_index

        block_position_data[str(index)] = nbtlib.Compound(
            {
                "block_entity_data": nbtlib.Compound(
                    {
                        "id": tag.String("CommandBlock"),
                        "Command": tag.String(block.command),
                        "CustomName": tag.String(block.name),  # CUSTOM NAME
                        "TrackOutput": tag.Byte(1),
                        "auto": tag.Byte(
                            0
                            if block.blockType == CommandBlockType.IMPULSE
                            or not block.auto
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
            }
        )

    block_palette = tag.List[tag.Compound]()

    for name, facing_direction, conditional in palette_items:
        block_palette.append(
            nbtlib.Compound(
                {
                    "name": tag.String(name),
                    "states": nbtlib.Compound(
                        {
                            "conditional_bit": tag.Byte(1 if conditional else 0),
                            "facing_direction": tag.Int(facing_direction),
                        }
                    ),
                    "version": tag.Int(17959425),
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
                            tag.List[tag.Int](block_indices_layer_0),
                            tag.List[tag.Int](block_indices_layer_1),
                        ]
                    ),
                    "entities": tag.List[tag.Compound]([]),
                    "palette": nbtlib.Compound(
                        {
                            "default": nbtlib.Compound(
                                {
                                    "block_palette": block_palette,
                                    "block_position_data": block_position_data,
                                }
                            )
                        }
                    ),
                }
            ),
        }
    )

    # Save output
    path = pathName.replace(".mcstructure", "")

    # check if another path + ".mcstructure" exists, if so, add a number to the end until it doesn't exist
    counter: int = 0
    tempPath: str = path
    while Path(tempPath + ".mcstructure").exists():
        tempPath = f"{path}_{counter}"
        counter += 1

    out_path: Path = Path(tempPath + ".mcstructure")

    if out_path.suffix != ".mcstructure":
        out_path = out_path.with_suffix(".mcstructure")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    nbt_file = nbtlib.File(structure_nbt, gzipped=False, byteorder="little")
    nbt_file.save(str(out_path), gzipped=False, byteorder="little")
    print(f"Saved {len(blocks)} command blocks to '{out_path}'")


code: str = """
# Item Giver

R/clear @a[tag=McKayla,l=29] pottery_sherd
R/give @a[tag=McKayla,lm=30,hasitem={item=echo_shard,quantity=0}] echo_shard 1

R/execute as @a[tag=bridges,scores={arrowTimer=0}] unless entity @s[hasitem={item=arrow}] run scoreboard players set @s arrowTimer 60
U/execute as @a[tag=bridges,scores={arrowTimer=1..}] run scoreboard players remove @s arrowTimer 1
U/execute as @a[tag=bridges,scores={arrowTimer=1}] run replaceitem entity @s slot.hotbar 8 arrow 1
U/execute as @a[tag=bridges,hasitem={item=arrow}] run scoreboard players set @s arrowTimer 0
"""
compileCommands(code, pathName="bowCoolDown", debug=False)
