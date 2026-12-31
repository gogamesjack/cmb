"""Resolve RAM declarations and named values before generating blocks."""

import re

from .model import CMBError, CheckedProgram, Program, Variable


DECL = re.compile(r"^([a-z][A-Za-z_0-9]*)\s*:\s*int(\d+)(?:\s*=\s*(\d+))?$")
MAP = re.compile(r"^([a-z][A-Za-z_0-9]*)\s*=\s*\{(.*)\}$")
ASSIGN = re.compile(r"^([a-z][A-Za-z_0-9]*)\s*=\s*([A-Za-z_0-9]+)$")
CHECK = re.compile(r"\b(if|unless)\s+([a-z][A-Za-z_0-9]*)\s*(==|!=)\s*([A-Za-z_0-9]+)")


def resolve_value(variable: Variable, value: str, location) -> int:
    if value.isdecimal():
        result = int(value)
    elif value in variable.values:
        result = variable.values[value]
    else:
        raise CMBError(f"'{value}' is not a value of {variable.name}", location)
    if not 0 <= result < 2**variable.width:
        raise CMBError(f"{variable.name} is int{variable.width}; {result} is out of range", location)
    return result


def check(program: Program) -> CheckedProgram:
    variables: dict[str, Variable] = {}
    first = program.sections.get("first")
    address = 0
    if first:
        for statement in first.statements:
            if statement.marker:
                continue
            declaration = DECL.fullmatch(statement.text)
            if declaration:
                name, bits, initial_text = declaration.groups()
                width = int(bits)
                if width != 2:
                    raise CMBError("only int2 is supported in this version", statement.location)
                if name in variables:
                    raise CMBError(f"duplicate RAM variable '{name}'", statement.location)
                initial = int(initial_text) if initial_text else 0
                variable = Variable(name, width, address, initial, statement.location)
                resolve_value(variable, str(initial), statement.location)
                variables[name] = variable
                address += 1
                continue
            value_map = MAP.fullmatch(statement.text)
            if value_map:
                name, body = value_map.groups()
                if name not in variables:
                    raise CMBError(f"value map for undeclared RAM variable '{name}'", statement.location)
                variable = variables[name]
                for entry in body.split(","):
                    if not entry.strip():
                        continue
                    pair = re.fullmatch(r"\s*(\d+)\s*:\s*([A-Za-z_][A-Za-z_0-9]*)\s*", entry)
                    if not pair:
                        raise CMBError("expected 'number: Name' in value map", statement.location)
                    number, label = pair.groups()
                    value = resolve_value(variable, number, statement.location)
                    if label in variable.values or value in variable.values.values():
                        raise CMBError("duplicate name or number in value map", statement.location)
                    variable.values[label] = value
                continue
    for section in program.sections.values():
        for statement in section.statements:
            if DECL.fullmatch(statement.text) and section.name != "first":
                raise CMBError("RAM declarations belong in first", statement.location)
            assignment = ASSIGN.fullmatch(statement.text)
            if assignment and assignment.group(1) in variables:
                resolve_value(variables[assignment.group(1)], assignment.group(2), statement.location)
            for match in CHECK.finditer(statement.text):
                name = match.group(2)
                if name in variables:
                    resolve_value(variables[name], match.group(4), statement.location)
                elif match.group(4) in {v for var in variables.values() for v in var.values}:
                    raise CMBError(f"unknown RAM variable '{name}'", statement.location)
    return CheckedProgram(program, variables)
