import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import nbtlib

from cmb import CMBError, compile_both_file, compile_file, compile_source
from structureblock import save_structure


DEMO = Path(__file__).resolve().parents[1].joinpath("demoNavi.cmb").read_text()
BOMBCHU = Path(__file__).resolve().parents[1].joinpath("demoBombchu.cmb").read_text()


class CompilerTests(unittest.TestCase):
    def test_single_compiler_modes_write_separate_files(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "sample.cmb"
            source.write_text(DEMO, encoding="utf-8")
            _, full = compile_file(source)
            towers = source.parent / "build" / "sample_towers.mcstructure"
            self.assertTrue(full.is_file())
            self.assertFalse(towers.exists())
            _, compact = compile_file(source, towers_only=True)
            self.assertEqual(compact, towers)
            self.assertTrue(compact.is_file())

    def test_gui_compile_pair_writes_both_outputs(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "sample.cmb"
            source.write_text(DEMO)
            full, towers = compile_both_file(source)
            self.assertEqual(full.name, "sample.mcstructure")
            self.assertEqual(towers.name, "sample_towers.mcstructure")
            self.assertEqual(full.parent, source.parent / "build")
            self.assertTrue(full.is_file() and towers.is_file())
            self.assertGreater(int(nbtlib.load(full, byteorder="little")["size"][0]),
                               int(nbtlib.load(towers, byteorder="little")["size"][0]))

    def test_tower_only_structure_packs_columns_without_support_blocks(self):
        source = """first {\n    state: int2;\n}\na {\n    I: ON e;\n    U: say second;\n}\nb {\n    R: say b;\n}\nc {\n    R: say c;\n}\nd {\n    R: say d;\n}\ne {\n    R: say e;\n}\n"""
        full = compile_source(source)
        compact = compile_source(source, towers_only=True)
        self.assertEqual(set(full.layout.towers) - set(compact.layout.towers),
                         {"cmb_add_area", "cmb_remove_area", "cmb_initialize", "cmb_cleanup"})
        self.assertEqual(compact.layout.towers, {
            "a": (0, 0, 0), "b": (1, 0, 0), "c": (2, 0, 0),
            "d": (0, 0, 1), "e": (1, 0, 1),
        })
        self.assertEqual(compact.blocks, [])
        self.assertEqual([block.position for block in compact.commands if block.name == "a"],
                         [(0, 0, 0), (0, 1, 0)])
        self.assertIn("setblock ~1 ~-1 ~1 minecraft:redstone_block", compact.commands[0].command)
        self.assertFalse(any("minecraft:lever" in block.command for block in compact.commands))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "source.cmb"
            path.write_text(source)
            _, full_output = compile_file(path)
            _, compact_output = compile_file(path, towers_only=True)
            self.assertNotEqual(full_output, compact_output)
            self.assertEqual(compact_output.name, "source_towers.mcstructure")
            result = nbtlib.load(compact_output, byteorder="little")
            self.assertEqual(tuple(map(int, result["size"])), (3, 2, 2))
            palette = result["structure"]["palette"]["default"]
            self.assertEqual(len(palette["block_position_data"]), len(compact.commands))
            self.assertTrue(all("command_block" in str(entry["name"])
                                for entry in palette["block_palette"]))

    def test_demo_commands_and_structure_round_trip(self):
        build = compile_source(DEMO)
        self.assertEqual(build.checked.variables["naviState"].address, 0)
        self.assertEqual([block.name for block in build.commands[:2]], ["cmb_add_area"] * 2)
        follow = [block for block in build.commands if block.name == "naviFollow"]
        self.assertEqual(len(follow), 3)
        self.assertTrue(follow[1].conditional)
        self.assertIn("if block", follow[0].command)
        self.assertIn("minecraft:orange_concrete", follow[0].command)
        self.assertIn("as @e[tag=navi] at @a run tp @s ^ ^ ^1 facing @a", follow[0].command)
        self.assertIn("tp @s ~ ~ ~ ~-90", follow[1].command)
        self.assertEqual(len({b.position for b in build.commands + build.blocks}), len(build.commands + build.blocks))
        with TemporaryDirectory() as folder:
            output = save_structure(build.commands, Path(folder) / "demo.mcstructure", blocks=build.blocks)
            result = nbtlib.load(output, byteorder="little")
            self.assertEqual(int(result["format_version"]), 1)
            self.assertEqual(len(result["structure"]["palette"]["default"]["block_position_data"]), len(build.commands))
            self.assertEqual(tuple(map(int, result["size"])), (build.layout.width, max(b.position[1] for b in build.commands) + 1, build.layout.depth))

    def test_ram_control_and_explicit_coordinates(self):
        source = """first {
    state: int2 = 2;
    state = {0: Off, 1: On, 2: Wait};
}
worker {
    R: if state == Wait and state != On as @a tp self 1 2 3;
    U: state = On;
    U: TOGGLE worker;
}
"""
        build = compile_source(source)
        self.assertEqual(build.checked.variables["state"].initial, 2)
        worker = [block.command for block in build.commands if block.name == "worker"]
        self.assertIn("tp @s 1 2 3", worker[0])
        self.assertEqual(worker[0].count("block"), 2)
        self.assertIn("minecraft:orange_concrete", worker[1])
        self.assertEqual(len(worker), 7)
        self.assertIn("minecraft:gold_block", worker[2])

    def test_bad_ram_value_has_location(self):
        source = "first {\n    state: int2;\n}\nworker {\n    R: state = 4;\n}\n"
        with self.assertRaises(CMBError) as raised:
            compile_source(source)
        self.assertEqual(raised.exception.location.line, 5)
        self.assertIn("out of range", raised.exception.message)

    def test_or_is_explicitly_unsupported(self):
        source = "first {\n    state: int2;\n}\nworker {\n    R: if state == 0 or state == 1 say yes;\n}\n"
        with self.assertRaisesRegex(CMBError, "not supported"):
            compile_source(source)

    def test_ram_check_stays_at_command_block_context(self):
        source = """PLAYER = @a;
first {
    state: int2;
}
worker {
    A: at PLAYER if state == 0 say \"PLAYER\";
}
"""
        build = compile_source(source)
        worker = next(block for block in build.commands if block.name == "worker")
        self.assertIn("if block", worker.command)
        self.assertLess(worker.command.index("if block"), worker.command.index("at @a"))
        self.assertIn('say "PLAYER"', worker.command)
        root = build.layout.towers["worker"]
        below = next(block for block in build.blocks if block.position == (root[0], root[1] - 1, root[2]))
        self.assertEqual(below.name, "minecraft:redstone_block")
        self.assertFalse(worker.auto)

    def test_multi_hand_expands_arguments_and_keeps_name_literals(self):
        source = """BOMB = @e[name=Bombchu];
KILL TARGETS = /execute asat TARGETS run tp @s ~ -100 ~;
MOVE TARGETS PLACE = /execute asat TARGETS run tp @s PLACE;
worker {
    I: KILL BOMB;
    U: MOVE BOMB ^^^1;
}
"""
        build = compile_source(source)
        worker = [block.command for block in build.commands if block.name == "worker"]
        self.assertEqual(worker[0], "execute as @e[name=Bombchu] at @s run tp @s ~ -100 ~")
        self.assertEqual(worker[1], "execute as @e[name=Bombchu] at @s run tp @s ^ ^ ^1")
        with self.assertRaisesRegex(CMBError, "expects 1 argument"):
            compile_source(source.replace("KILL BOMB;", "KILL;"))

    def test_bombchu_example_has_per_entity_scores_and_detonation(self):
        build = compile_source(BOMBCHU)
        spawn = [block.command for block in build.commands if block.name == "bombchuSpawn"]
        move = [block.command for block in build.commands if block.name == "bombchuMove"]
        explode = [block.command for block in build.commands if block.name == "bombchuExplode"]
        self.assertIn('summon endermite "Bombchu"', spawn[0])
        self.assertIn("scoreboard players set @s bcTimer 400", " ".join(spawn))
        self.assertIn("scoreboard players set @s bcSurface 0", " ".join(spawn))
        self.assertTrue(all("execute as @e[" in command for command in move))
        self.assertTrue(any("if block ~ ~-1 ~ minecraft:infested_cobblestone" in command for command in move))
        self.assertTrue(any("minecraft:air replace minecraft:infested_cobblestone" in command for command in explode))
        self.assertTrue(any("particle minecraft:wind_explosion_emitter" in command for command in explode))
        self.assertTrue(explode[-1].endswith("tp @s ~ -100 ~"))


if __name__ == "__main__":
    unittest.main()
