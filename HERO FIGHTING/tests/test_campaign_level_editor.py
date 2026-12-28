"""
Automated headless verification suite for the Campaign Level Editor,
campaign_level_data schema/validation/export, and Campaign JSON auto-loading.

Run from D:\\Game\\HERO FIGHTING:
    $env:SDL_VIDEODRIVER='dummy'; $env:SDL_AUDIODRIVER='dummy'; python "D:\\Game\\HERO FIGHTING\\tests\\test_campaign_level_editor.py"
"""

import ast
import os
import py_compile
import subprocess
import sys
import tempfile
import unittest
import warnings

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
elif sys.path[0] != PROJECT_ROOT:
    sys.path.remove(PROJECT_ROOT)
    sys.path.insert(0, PROJECT_ROOT)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import campaign_level_data as cld  # noqa: E402
import Animate_BG  # noqa: E402
import arena_platform  # noqa: E402
import campaign  # noqa: E402
import enemy  # noqa: E402
import global_vars  # noqa: E402
import heroes  # noqa: E402
import wave_manager  # noqa: E402
from path_helper import resource_path  # noqa: E402


TARGET_FILES = [
    "campaign_level_data.py",
    "campaign_level_editor.py",
    "wave_manager.py",
    "campaign.py",
    "global_vars.py",
]


class CampaignLevelEditorTests(unittest.TestCase):
    def tearDown(self):
        arena_platform.clear_platforms()
        global_vars.attack_display.empty()
        wave_manager._TEMP_LEVELS.clear()
        wave_manager.reload_custom_levels()

    def test_01_compile_and_isolated_imports(self):
        """All edited/new modules compile cleanly with zero SyntaxWarnings and data/editor stay pygame-free."""
        for rel in TARGET_FILES:
            abs_path = os.path.join(PROJECT_ROOT, rel)
            self.assertTrue(os.path.isfile(abs_path), f"Missing file: {abs_path}")
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("error", SyntaxWarning)
                py_compile.compile(abs_path, doraise=True)
            syntax_warns = [w for w in caught if issubclass(w.category, SyntaxWarning)]
            self.assertEqual(syntax_warns, [], f"SyntaxWarning in {rel}: {syntax_warns}")

        # Verify campaign_level_data and campaign_level_editor do NOT import pygame or global_vars
        probe = (
            "import sys; "
            "import campaign_level_data; "
            "import campaign_level_editor; "
            "assert 'pygame' not in sys.modules, 'pygame imported!'; "
            "assert 'global_vars' not in sys.modules, 'global_vars imported!'"
        )
        res = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, f"Isolation check failed: {res.stderr}")

        help_res = subprocess.run(
            [sys.executable, os.path.join(PROJECT_ROOT, "campaign_level_editor.py"), "--help"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(help_res.returncode, 0)
        self.assertIn("--playtest", help_res.stdout)

    def test_02_catalogs_sync_with_game_assets_and_classes(self):
        """ENEMY_CATALOG and BACKGROUND_CATALOG match live game classes, stats, and existing asset files."""
        cls_map = wave_manager.get_enemy_class_map()
        self.assertEqual(set(cld.ENEMY_CATALOG.keys()), set(cls_map.keys()))

        for etype, info in cld.ENEMY_CATALOG.items():
            e_cls = cls_map[etype]
            self.assertEqual(info["name"], e_cls.NAME)
            self.assertAlmostEqual(info["max_health"], e_cls.MAX_HEALTH)
            self.assertAlmostEqual(info["attack_damage"], e_cls.ATTACK_DAMAGE)
            self.assertAlmostEqual(info["speed_mult"], e_cls.SPEED_MULT)
            self.assertEqual(info["attack_range"], e_cls.ATTACK_RANGE)
            self.assertEqual(info["hitbox_w"], e_cls.HITBOX_W)
            self.assertEqual(info["hitbox_h"], e_cls.HITBOX_H)
            self.assertEqual(info["feet_offset"], e_cls.FEET_OFFSET)
            self.assertAlmostEqual(info["sprite_scale"], e_cls.SPRITE_SCALE)
            self.assertTrue(os.path.isfile(resource_path(info["idle_frame"])), f"Missing idle frame: {info['idle_frame']}")

        for bg_key, bg_info in cld.BACKGROUND_CATALOG.items():
            if bg_info.get("mode", "animate_bg") == "animate_bg":
                attr = bg_info.get("attr", bg_key)
                self.assertTrue(hasattr(Animate_BG, attr), f"Missing Animate_BG.{attr}")
            self.assertTrue(os.path.isfile(resource_path(bg_info["preview"])), f"Missing bg preview: {bg_info['preview']}")

    def test_03_builtin_templates_match_wave_manager(self):
        """Built-in Level 1 and Level 2 templates match wave_manager wave/enemy/platform counts."""
        expected = {
            1: ([5, 8, 12], 25, 3, "waterfall_bg"),
            2: ([7, 11, 15], 33, 3, "dark_forest_bg"),
        }
        for lid, (exp_waves, exp_total, exp_plats, exp_bg) in expected.items():
            lvl = cld.get_builtin_level_dict(lid)
            wave_counts = [len(w["enemies"]) for w in lvl["waves"]]
            self.assertEqual(wave_counts, exp_waves)
            self.assertEqual(sum(wave_counts), exp_total)
            self.assertEqual(len(lvl["platforms"]), exp_plats)
            self.assertEqual(lvl["bg_attr"], exp_bg)
            self.assertEqual(wave_counts, wave_manager.get_level_wave_counts(lid))
            self.assertEqual(sum(wave_counts), wave_manager.get_level_base_enemy_count(lid))

            issues = cld.validate_level_data(lvl)
            errs = [i for i in issues if i["severity"] == "error"]
            warns = [i for i in issues if i["severity"] == "warning"]
            self.assertEqual(errs, [], f"Built-in level {lid} errors: {errs}")
            self.assertEqual(warns, [], f"Built-in level {lid} warnings: {warns}")

    def test_04_json_roundtrip_validation_and_python_export(self):
        """JSON persistence, normalization, validation diagnostics, and Python code export work cleanly."""
        blank = cld.make_blank_level(level_id=7)
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "level_7.json")
            saved_path = cld.save_level_to_json(blank, out_path)
            self.assertTrue(os.path.isfile(saved_path))
            reloaded = cld.load_level_from_json(saved_path)
            self.assertEqual(reloaded["id"], 7)
            self.assertEqual(len(reloaded["waves"]), 1)
            self.assertEqual(len(reloaded["platforms"]), 1)

        # Legacy bare-list wave format normalization + clamping
        legacy = cld.normalize_level_data({
            "id": 5,
            "platforms": [{"x": 500, "y": 450, "width": 5, "height": 2, "opacity": 999, "anchor": "midtop"}],
            "waves": [
                [{"cls": "GroundMonk", "x": 400, "hp": -1, "delay": -50}],
            ],
        }, normalize_anchor=True)
        self.assertGreaterEqual(legacy["platforms"][0]["width"], 20)
        self.assertGreaterEqual(legacy["platforms"][0]["height"], 8)
        self.assertEqual(legacy["platforms"][0]["opacity"], 255)
        self.assertEqual(legacy["platforms"][0]["anchor"], "topleft")
        self.assertEqual(legacy["waves"][0]["enemies"][0]["type"], "GroundMonk")
        self.assertEqual(legacy["waves"][0]["enemies"][0]["delay"], 0)
        self.assertGreaterEqual(legacy["waves"][0]["enemies"][0]["hp"], 0.1)

        # Validation catches errors and warnings including unreachable platforms
        broken = {
            "id": 0,
            "title": "",
            "short_name": "",
            "bg_attr": "nonexistent_bg",
            "hero_spawn": {"x": 320, "y": 574},
            "platforms": [
                {"x": 200, "y": 80, "width": 160, "height": 18, "platform_type": "breakable", "breakable_hp": 0},
                {"x": 400, "y": 300, "width": 160, "height": 18, "platform_type": "bouncy", "bounce_force": 0},
                {"x": 600, "y": 450, "width": 160, "height": 18, "platform_type": "moving", "move_path": []},
            ],
            "waves": [
                {"name": "W1", "reward": "auto", "enemies": []},
                {"name": "W2", "reward": "auto", "enemies": [{"type": "FakeMob", "x": 5, "y": 700, "delay": 0}]},
            ],
        }
        issues = cld.validate_level_data(broken)
        msgs = "\n".join(i["message"] for i in issues)
        sevs = {i["severity"] for i in issues}
        self.assertIn("error", sevs)
        self.assertIn("warning", sevs)
        self.assertIn("unreachable", msgs.lower())
        self.assertIn("breakable_hp", msgs)
        self.assertIn("bounce_force", msgs)
        self.assertIn("fewer than 2 waypoints", msgs)
        self.assertIn("0 enemies", msgs)
        self.assertIn("unknown enemy type", msgs)

        # Python code export parses cleanly with ast.parse()
        lvl2 = cld.get_builtin_level_dict(2)
        py_code = cld.export_level_as_python(lvl2)
        tree = ast.parse(py_code)
        self.assertGreater(len(tree.body), 0)

    def test_05_campaign_json_autoload_and_gameplay_integration(self):
        """Custom JSON in a levels dir integrates with wave_manager, Platform, WaveManager, and Campaign UI."""
        custom = {
            "id": 3,
            "title": "LEVEL 3: SKY CITADEL",
            "short_name": "SKY CITADEL",
            "environment": "Highland Mountains",
            "bg_attr": "mountains_bg",
            "difficulty": "NORMAL",
            "difficulty_stars": 2,
            "is_boss": False,
            "hero_spawn": {"x": 200, "y": 574},
            "platforms": [
                cld.make_platform_preset("solid", x=180, y=470),
                cld.make_platform_preset("moving", x=420, y=380),
                cld.make_platform_preset("breakable", x=760, y=460),
                cld.make_platform_preset("bouncy", x=960, y=500),
                cld.make_platform_preset("slippery", x=500, y=510),
            ],
            "waves": [
                {
                    "name": "Sky Vanguard",
                    "reward": "shield",
                    "enemies": [
                        cld.make_default_enemy(type="ForestRangerEnemy", x=260, y=470, delay=0),
                        cld.make_default_enemy(type="CrystalMauler", x=900, y=None, delay=0),
                    ],
                },
                {
                    "name": "Boss Wave",
                    "reward": "damage",
                    "enemies": [
                        cld.make_default_enemy(type="GroundMonk", x=850, y=None, delay=0, hp=1.5, elite=True),
                    ],
                },
            ],
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            cld.save_level_to_json(custom, os.path.join(tmpdir, "level_3.json"))
            # Also drop an invalid JSON file to confirm graceful skip
            with open(os.path.join(tmpdir, "corrupt.json"), "w", encoding="utf-8") as fh:
                fh.write("{not valid json")

            loaded_map = wave_manager.reload_custom_levels(tmpdir)
            self.assertIn(3, loaded_map)
            self.assertIn(3, wave_manager.CAMPAIGN_LEVELS)
            self.assertEqual(wave_manager.get_next_campaign_level(2), 3)
            self.assertEqual(wave_manager.MAX_CAMPAIGN_LEVEL, 3)

            # Platform building creates all 5 live Platform objects
            plat_defs = wave_manager.build_level_platforms(3, global_vars.width, global_vars.DEFAULT_Y_POS)
            self.assertEqual(len(plat_defs), 5)
            arena_platform.clear_platforms()
            created = arena_platform.load_platforms_from_list(plat_defs)
            self.assertEqual(len(created), 5)
            self.assertEqual(created[0].platform_type, "solid")
            self.assertGreaterEqual(len(created[1].move_path), 2)
            self.assertEqual(created[2].breakable_hp, 2)
            self.assertEqual(created[3].bounce_force, 18.0)
            self.assertAlmostEqual(created[4].friction, 1.35)

            # WaveManager spawns elevated enemy at y=470 and applies difficulty scaling + custom wave reward
            hero = heroes.Fire_Wizard(1, [])
            wm_norm = wave_manager.WaveManager(3, hero, global_vars.width, global_vars.DEFAULT_Y_POS, difficulty="NORMAL")
            self.assertEqual(wm_norm.total_waves, 2)
            self.assertEqual(wm_norm.total_level_enemies, 3)
            wm_norm.update()
            spawned = list(wm_norm.enemy_group)
            self.assertEqual(len(spawned), 2)
            ranger = next(e for e in spawned if isinstance(e, enemy.ForestRangerEnemy))
            self.assertAlmostEqual(ranger.y_pos, 470.0, places=1)

            # Custom wave reward ('shield') applies temp_hp instead of HP heal
            hero.temp_hp = 0.0
            wm_norm._trigger_reward()
            self.assertEqual(wm_norm._reward_id, "shield")
            self.assertGreater(hero.temp_hp, 0.0)

            # Difficulty scaling check
            wm_hard = wave_manager.WaveManager(3, hero, global_vars.width, global_vars.DEFAULT_Y_POS, difficulty="HARD")
            self.assertGreater(wm_hard.total_level_enemies, wm_norm.total_level_enemies)

            # CampaignLevelSelectView renders Level 3 tile & tooltip cleanly headless
            surf = global_vars.pygame.Surface((global_vars.width, global_vars.height))
            view = campaign.CampaignLevelSelectView()
            tiles = view.get_tiles()
            self.assertEqual([t.level_id for t in tiles], [1, 2, 3])
            view.draw(surf, tiles[2].box_rect.center, draw_bg=True)
            self.assertEqual(view.handle_click(tiles[2].box_rect.center), 3)

        # Reloading an empty directory cleanly restores built-in [1, 2]
        with tempfile.TemporaryDirectory() as empty_dir:
            wave_manager.reload_custom_levels(empty_dir)
            self.assertEqual(sorted(wave_manager.CAMPAIGN_LEVELS.keys()), [1, 2])
            self.assertIsNone(wave_manager.get_next_campaign_level(2))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CampaignLevelEditorTests)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
