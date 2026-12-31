from dataclasses import dataclass
from enum import Enum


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
