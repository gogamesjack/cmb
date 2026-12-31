# CMB agent guide

This repository compiles `.cmb` source files into **Minecraft Bedrock Edition** `.mcstructure` files. Commands inside CMB towers are Bedrock commands. Do not substitute Java Edition command syntax or assume that Minecraft commands are fully validated by this compiler.

## Project layout

- Put each new project in its own folder under `workspace/`. Keep its `.cmb` source there. Compiled files go into that project's `build/` folder by default.
- `cmb/parser.py` parses CMB; `cmb/semantics.py` checks RAM declarations and values; `cmb/commands.py` lowers CMB shorthand; `cmb/compiler.py` builds the two layouts; `structureblock.py` writes Bedrock NBT.
- `cmb/gui.py` is the cross-platform Tkinter IDE with a workspace tree, syntax-colored editor, diagnostics, and both structure builds. `CMB Compiler.app` launches it on macOS; `CMB Compiler.bat` launches it on Windows 11.
- `README.md` documents usage and layout. Run `python -m unittest discover -s tests -v` in an installed environment after changing the compiler.

## CMB syntax

- Put one statement per line, end each statement with `;`, and use `//` for comments outside quoted text. A statement may wrap onto following lines until its semicolon. Use four-space indentation for readability.
- At top level, `preload = true;` or `false;` controls full-layout bootstrap startup. Uppercase aliases use `PLAYER = @a;`. Parameterized shorthand uses uppercase names and parameters, such as `KILL TARGETS = /kill TARGETS;`.
- `first { ... }` declares RAM and holds initialization commands. `last { ... }` holds cleanup commands. Other sections are named vertical command-block towers. Tower names starting with `cmb_` are reserved.
- Only `int2` RAM is supported. Declare it in `first`, for example `state: int2 = 1;`; values range from 0 to 3. Optional named values use `state = {0: Idle, 1: Active};`. A tower may assign `state = Active;` or test `if state == Active` / `if state != Active`. Combine tests with `and` or `&&`; `or` is unsupported.
- Each tower statement needs a marker. The first command must use `R:` (repeating initially off), `A:` (repeating initially on in the full layout), or `I:` (impulse). Later commands use `U:` (unconditional chain) or `C:` (conditional chain).
- `as TARGET`, `at TARGET`, and `asat TARGET` prepend Bedrock `execute` context. `self` becomes `@s`. Packed coordinates such as `^^^1` become `^ ^ ^1`. A leading `/` is optional. Ordinary Minecraft command text otherwise passes through; confirm version-sensitive Bedrock syntax in game.
- `ON tower;`, `OFF tower;`, and `TOGGLE tower;` target a tower's redstone control cell. The full layout includes supporting blocks and bootstrap towers. The tower-only layout packs user towers in adjacent X/Z columns from Y=0 and omits bootstrap, RAM blocks, floor, and controls. RAM and control references in compact commands may require external supporting blocks.

Example:

```cmb
preload = true;
PLAYER = @a;

first {
    state: int2 = 0;
    state = {0: Idle, 1: Active};
}

greet {
    R: if state == Active as PLAYER say Hello;
    U: state = Idle;
}
```

The Bedrock command syntax in examples is illustrative; the compiler checks CMB structure and shorthand, not the complete Minecraft command grammar.
