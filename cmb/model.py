"""Source model shared by parsing, checking, and lowering."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Location:
    line: int
    column: int = 1


class CMBError(Exception):
    def __init__(self, message: str, location: Location):
        self.message = message
        self.location = location
        super().__init__(f"{location.line}:{location.column}: {message}")


@dataclass
class Statement:
    text: str
    location: Location
    marker: str | None = None


@dataclass
class Section:
    name: str
    location: Location
    statements: list[Statement] = field(default_factory=list)


@dataclass
class Program:
    preload: bool = False
    aliases: dict[str, str] = field(default_factory=dict)
    macros: dict[str, "Macro"] = field(default_factory=dict)
    sections: dict[str, Section] = field(default_factory=dict)


@dataclass
class Macro:
    name: str
    parameters: list[str]
    body: str
    location: Location


@dataclass
class Variable:
    name: str
    width: int
    address: int
    initial: int
    location: Location
    values: dict[str, int] = field(default_factory=dict)


@dataclass
class CheckedProgram:
    program: Program
    variables: dict[str, Variable]
