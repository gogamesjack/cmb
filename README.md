# CMB

CMB turns concise command-block source into a Minecraft Bedrock `.mcstructure` file. The included `demoNavi.cmb` is the first example. Python 3.10 or newer is required.

## Desktop app and workspace

Put each project in its own folder under `workspace/`, with its `.cmb` source inside. The GUI is a small IDE: its left pane lists workspace projects, and its editor supports new, open, save, undo, and CMB syntax colors. **Check** validates both layouts without writing files. **Full** runs the large compiler with bootstrap, RAM, and supports. **Towers** runs the compact tower-only compiler. **Compile both** runs both and writes both `.mcstructure` files. Each compile action saves the source first. Output goes to a `build` folder beside the source file by default. Errors appear in the Problems pane; double-click one to jump to its source line. Choose another output folder from the File menu when needed. Keyboard shortcuts use Command on macOS and Control on Windows: N, O, S, K for Check, and B for Compile both.

The IDE launchers are in the top-level `cmb` folder:

| System | IDE location in this project | Open it |
| --- | --- | --- |
| macOS | `CMB Compiler.app` | Double-click the app bundle. |
| Windows 11 | `CMB Compiler.bat` | Double-click the batch file. |

On this Mac, the full IDE path is `/Users/jackleskowski/Downloads/cmb/CMB Compiler.app`. On Windows 11, the path is `CMB Compiler.bat` inside whichever folder you copied the `cmb` project to.

**macOS:** Double-click `CMB Compiler.app` in this folder. The launcher uses this folder's `.venv`, creating it and installing dependencies on first run if needed. Python 3.10 or newer with Tkinter is required. Keep the app bundle in this folder; it uses the source code beside it.

**Windows 11:** Double-click `CMB Compiler.bat` in this folder. The launcher creates a separate `.venv-win` and installs dependencies on first run, then opens the GUI. Install Python 3.10 or newer with Tkinter first, and allow `py` or `python` on your PATH. Keep the batch file in this folder. Windows execution has not been tested on a Windows machine yet.

The app uses Python's built-in Tkinter. Agents working on `.cmb` projects should read `AGENTS.md`, which specifies CMB syntax and the Minecraft Bedrock command target.

## Install and compile

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m cmb demoNavi.cmb
.venv/bin/python -m cmb --towers-only demoNavi.cmb
```

The full output goes to `build/demoNavi.mcstructure`. The tower-only output goes to `build/demoNavi_towers.mcstructure`. Each repeat build replaces its own generated file. After installation, `cmb` and `cmb-towers` are separate commands for these two outputs; `python -m cmb --towers-only` also runs the compact compiler. Use `-o path/name.mcstructure` to choose a location. `--check` parses, checks, and lays out without writing. `--json --check -` reads source on standard input and returns diagnostics for an editor. `--palette path/to/palette.json` selects another four-block `int2` palette.

## Language

Use four spaces for indentation and end statements with `;`. `//` starts a comment. Top-level uppercase assignments define selector or text aliases; `preload = true;` powers the add-area and initialization bootstrap towers when the structure loads. `first` declares RAM and contains initialization commands. `last` contains cleanup commands. Other sections are named towers.

```cmb
preload = true;
PLAYER = @a;

first {
    state: int2;
    state = {0: Idle, 1: Follow, 2: Alert, 3: Roam};
}

follow {
    R: if state == Follow as PLAYER tp self ^^^1;
    C: state = Alert;
}
```

`int2` occupies one block and holds values 0–3. An omitted initializer means 0. Value maps give numbers readable names. Declarations are global and belong in `first`. Assignments in towers generate RAM writes. `if state == Follow` and `if state != Follow` generate block tests; join tests with `and` or `&&`. `or` is not supported yet.

`R`, `A`, and `I` start a tower: needs-redstone repeating (initially off), repeating initially on, and impulse. Later blocks use `U` or `C` for unconditional or conditional chain. `A` uses a powered redstone cell and lever so symbolic controls can turn it off; its serialized command-block `auto` setting is therefore Needs Redstone. `as TARGET`, `at TARGET`, and `asat TARGET` add `execute` context; `asat` executes as and at the same entity. `self` means `@s`. A command following execute arguments gets `run` automatically. Packed coordinates such as `^^^2` are expanded to `^ ^ ^2`; coordinates already separated by spaces are kept. A leading slash is optional.

`ON tower;`, `OFF tower;`, and `TOGGLE tower;` generate commands to change the redstone cell beneath a named tower. For repeating towers, they also update its lever. A toggle uses a temporary gold block to avoid switching twice. Put these operations inside a tower and give the statement a block marker. These operations can target bootstrap towers as well.

Parameterized shorthand ("multi-hand") uses uppercase parameter names. Each argument replaces a whole token in the body, then normal aliases and CMB execute shorthand apply. For example:

```cmb
KILL TARGETS = /execute asat TARGETS run tp @s ~ -100 ~;

cleanup {
    I: KILL @e[type=endermite,name=Bombchu];
}
```

Multiple parameters are allowed and are passed in order. Arguments are single whitespace-free tokens, such as an alias or selector. Quoted text is left alone. The compiler reports a source error when the argument count is wrong.

Commands outside the implemented CMB shorthand pass through to Bedrock. CMB does not claim to validate the whole Minecraft command language. Try the structure in the target game version before depending on version-sensitive syntax.

## Layout and output

The four bootstrap towers are emitted first: add ticking area, remove ticking area, initialize RAM and `first`, then run `last` and clear RAM. They are impulse roots with unconditional chains and cherry buttons. When `preload` is true, towers 1 and 3 start with redstone beneath their roots; their first command replaces that block with nether wart. Bootstrap placement order does not guarantee tick execution order in the game.

Towers are placed on a four-block grid with one clear horizontal cell beyond the side-mounted control. The compiler chooses compact rectangular dimensions and puts RAM in a separate row. A barrier floor lies at y=0. `python -m cmb` prints RAM addresses, tower positions, and dimensions.

The tower-only compiler places user-defined towers in adjacent X/Z columns, starting at Y=0, and stacks each tower's command blocks upward. It uses a near-square grid with no spacing. It omits the four bootstrap towers, RAM blocks, barrier floor, supports, buttons, levers, concrete, and preload setup. The commands themselves are still compiled, including references to RAM or control cells; those references need the omitted supporting blocks if you intend to run the compact structure on its own. ON/OFF/TOGGLE omit lever updates in this layout because adjacent columns may occupy the lever position.

The structure writer keeps the old compiler's little endian, uncompressed NBT format, two block-index layers, command block entity fields, and block version. It rejects overlapping blocks and translates negative coordinates to local structure coordinates. `structureblock.py` has examples for an ordinary block, barrier floor, lever, and button. `BLOCK_VERSION` and the lever/button state dictionaries are the main places to adjust for another Bedrock version. The [official Bedrock block listing](https://learn.microsoft.com/en-us/minecraft/creator/reference/content/vanillalistingsreference/blocks) lists state names, and the [block state reference](https://learn.microsoft.com/en-us/minecraft/creator/reference/content/blockreference/examples/blockstateslist) lists `lever_direction` values.

The default RAM palette in `cmb/ram_palette.json` uses four plain concrete blocks. Edit that file or supply `--palette`; use distinct blocks that can be reliably placed and tested by `execute if block` in your target version. Other suggested block families have not been verified as safe RAM cells.

## Bombchu example

`demoBombchu.cmb` uses the multi-hand `KILL` shorthand. Place a named parent with `/summon endermite "Bombchus" ~ ~ ~`. It spawns a named `Bombchu` child facing the nearest player. The child receives its own `bcTimer = 400` and `bcSurface = 0` scores, then the parent is marked spent and teleported to Y=-100. The movement tower uses the surface score for floor, climb, ceiling, and descent modes; the ceiling mode snaps under the block above to counter gravity. Contact with infested cobblestone sets the timer to zero. The detonation tower replaces infested cobblestone in a 3×3×3 cube, emits `minecraft:wind_explosion_emitter`, and teleports the child away.

The example uses vanilla command blocks and is a movement prototype. Endermite AI, gravity, collision, and command tower tick order need testing in Bedrock; the ceiling and wall transitions may need tuning for your world. The [Bedrock summon command](https://learn.microsoft.com/en-us/minecraft/creator/commands/commands/summon?view=minecraft-bedrock-stable), [scoreboard command](https://learn.microsoft.com/en-us/minecraft/creator/commands/commands/scoreboard?view=minecraft-bedrock-stable), [execute command](https://learn.microsoft.com/en-us/minecraft/creator/commands/commands/execute?view=minecraft-bedrock-stable), and [fill command](https://learn.microsoft.com/en-us/minecraft/creator/reference/content/commandsreference/examples/commands/fill?view=minecraft-bedrock-stable) describe the Bedrock syntax used here.

## Files

- `cmb/parser.py` — source statements and locations.
- `cmb/semantics.py` — declarations, values, and range checks.
- `cmb/commands.py` — aliases, execute shorthand, and RAM tests.
- `cmb/compiler.py` — bootstrap, RAM writes, tower operations, and CLI build.
- `cmb/layout.py` — tower packing, controls, and barrier floor.
- `structureblock.py` — `.mcstructure` serialization.
- `commandBlock.py` — command-block model and enums.
- `vscode-cmb/` — local VS Code extension and starter command catalog.

## VS Code

Open `vscode-cmb/` in VS Code and use **Run Extension** in the Extension Development Host, or package it with `vsce package` and install the resulting VSIX. Open the CMB project as the workspace and install the Python package in the interpreter selected by `cmb.pythonPath`. The extension highlights CMB syntax, completes keywords and document symbols, offers starter command and particle completions, shows simple command signatures, navigates to definitions, and runs compiler diagnostics on edits. The catalog is `vscode-cmb/catalog/bedrock-1.21-starter.json`; add or change entries there as Bedrock evolves. It is intentionally a starter catalog, not exhaustive command validation.

## Check

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m cmb --check demoNavi.cmb
```

The tests inspect generated commands, positions, error locations, and an NBT round trip. In-game behavior and the target version's block states still need a Bedrock import check.
