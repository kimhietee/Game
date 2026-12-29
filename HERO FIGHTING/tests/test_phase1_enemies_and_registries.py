"""
Automated headless verification suite for Phase 1:
- Extracted enemy/VFX/platform/background assets on disk
- Data-driven JSON registries (enemies, abilities, backgrounds)
- Spritesheet slicing, facing normalization, tinting, 6 AI profiles, Boss HP bar
- All 11 fixed enemy abilities, telegraphed ground zones, timed status cleanup
- WaveManager dynamic enemy spawning, overrides, and minion summons

Run from D:\\Game\\HERO FIGHTING:
    $env:SDL_VIDEODRIVER='dummy'; $env:SDL_AUDIODRIVER='dummy'; python "D:\\Game\\HERO FIGHTING\\tests\\test_phase1_enemies_and_registries.py"
"""

import os
import py_compile
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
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
import enemy  # noqa: E402
import enemy_abilities  # noqa: E402
import global_vars  # noqa: E402
import heroes  # noqa: E402
import wave_manager  # noqa: E402
from path_helper import resource_path  # noqa: E402


PHASE1_MODULES = [
    "campaign_level_data.py",
    "campaign_level_editor.py",
    "enemy_abilities.py",
    "enemy.py",
    "wave_manager.py",
]


class Phase1EnemiesAndRegistriesTests(unittest.TestCase):
    def tearDown(self):
        enemy_abilities.clear_enemy_zones()
        global_vars.attack_display.empty()
        wave_manager._TEMP_LEVELS.clear()
        wave_manager.reload_custom_levels()

    def test_01_compile_and_pygame_isolation(self):
        for rel in PHASE1_MODULES:
            abs_path = os.path.join(PROJECT_ROOT, rel)
            self.assertTrue(os.path.isfile(abs_path), f"Missing {abs_path}")
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("error", SyntaxWarning)
                py_compile.compile(abs_path, doraise=True)
            syntax_warns = [w for w in caught if issubclass(w.category, SyntaxWarning)]
            self.assertEqual(syntax_warns, [], f"SyntaxWarning in {rel}: {syntax_warns}")

        probe = (
            "import sys; "
            "import campaign_level_data; "
            "import campaign_level_editor; "
            "assert 'pygame' not in sys.modules; "
            "assert 'global_vars' not in sys.modules"
        )
        res = subprocess.run([sys.executable, "-c", probe], cwd=PROJECT_ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_02_registries_and_assets_exist(self):
        cld.reload_registries()
        self.assertEqual(len(cld.ENEMY_CATALOG), 15)
        self.assertGreaterEqual(len(cld.ABILITY_CATALOG), 11)
        self.assertGreaterEqual(len(cld.BACKGROUND_CATALOG), 50)

        for eid, cfg in cld.ENEMY_CATALOG.items():
            self.assertTrue(os.path.isfile(resource_path(cfg["idle_frame"])), f"{eid} missing idle_frame")
            for anim_key in ("idle", "run", "attack", "hurt", "death"):
                spec = cfg["animations"][anim_key]
                if spec["mode"] == "folder":
                    start = spec.get("start", 1)
                    pad = spec.get("pad", 0)
                    ext = spec.get("ext", ".png")
                    for idx in range(start, start + spec["count"]):
                        num = f"{idx:0{pad}d}" if pad > 0 else str(idx)
                        fp = resource_path(os.path.join(spec["folder"], f"{spec['prefix']}{num}{ext}"))
                        self.assertTrue(os.path.isfile(fp), f"{eid}.{anim_key} missing {fp}")
                elif spec["mode"] == "sheet":
                    fp = resource_path(spec["file"])
                    self.assertTrue(os.path.isfile(fp), f"{eid}.{anim_key} missing sheet {fp}")

        for bg_id, bg in cld.BACKGROUND_CATALOG.items():
            self.assertTrue(os.path.isfile(resource_path(bg["preview"])), f"{bg_id} missing preview")
            if bg.get("file"):
                self.assertTrue(os.path.isfile(resource_path(bg["file"])), f"{bg_id} missing file")
            if bg.get("folder"):
                self.assertTrue(os.path.isdir(resource_path(bg["folder"])), f"{bg_id} missing folder")
            for lyr in bg.get("layers", []):
                self.assertTrue(os.path.isfile(resource_path(lyr["file"])), f"{bg_id} missing layer")

    def test_03_all_15_enemies_frames_ai_and_overrides(self):
        hero = heroes.Fire_Wizard(1, [])
        hero.x_pos = 300.0
        hero.y_pos = float(global_vars.DEFAULT_Y_POS)
        surf = global_vars.pygame.Surface((global_vars.width, global_vars.height))

        self.assertEqual(len(enemy.ENEMY_REGISTRY), 15)
        for eid, cls in enemy.ENEMY_REGISTRY.items():
            inst = cls(x=750, y=global_vars.DEFAULT_Y_POS, targets=[hero])
            for anim_key in ("idle", "run", "attack", "hurt", "death"):
                right_frames, left_frames = inst.frames[anim_key]
                self.assertGreater(len(right_frames), 0, f"{eid} empty right frames for {anim_key}")
                self.assertEqual(len(right_frames), len(left_frames), f"{eid} flip mismatch for {anim_key}")
            inst.update()
            inst.draw(surf)

        # DemonSlimeBoss faces_left normalization check
        boss_cls = enemy.ENEMY_REGISTRY["DemonSlimeBoss"]
        self.assertTrue(boss_cls.SPRITE_FACES_LEFT)
        boss = boss_cls(x=800, y=global_vars.DEFAULT_Y_POS, targets=[hero])
        self.assertTrue(boss.is_boss)
        boss.health = boss.max_health * 0.40
        boss.update()
        self.assertTrue(boss.phase_2_active, "Boss Phase 2 should activate <= 50% HP")

        # Per-spawn overrides
        mob = enemy.ENEMY_REGISTRY["CrystalMauler"](x=800, y=global_vars.DEFAULT_Y_POS, targets=[hero])
        orig_hb_w = mob.hitbox_w
        mob.apply_spawn_overrides(
            scale=1.5,
            custom_name="Ancient Golem",
            is_boss=True,
            ai_profile="shield_tank",
            abilities=["shield_guard"],
            stat_overrides={"max_health": 500.0, "attack_damage": 18.0},
        )
        self.assertEqual(mob.name, "Ancient Golem")
        self.assertTrue(mob.is_boss)
        self.assertEqual(mob.ai_profile, "shield_tank")
        self.assertGreater(mob.hitbox_w, orig_hb_w)
        self.assertAlmostEqual(mob.max_health, 500.0)
        self.assertAlmostEqual(mob.basic_attack_damage, 18.0)

    def test_04_dynamic_enemy_registration_without_code_edits(self):
        custom_cfg = dict(cld.ENEMY_CATALOG["GroundMonk"])
        custom_cfg["id"] = "ShadowMonkTest"
        custom_cfg["name"] = "Shadow Monk Test"
        custom_cfg["max_health"] = 99.0

        with tempfile.TemporaryDirectory() as td:
            json_path = os.path.join(td, "campaign_enemies.json")
            orig_file = cld.ENEMIES_CONFIG_FILE
            try:
                cld.ENEMIES_CONFIG_FILE = json_path
                data = dict(cld.ENEMY_CATALOG)
                data["ShadowMonkTest"] = custom_cfg
                cld.save_enemy_registry(data)
                reg = enemy.reload_enemy_registry()
                self.assertIn("ShadowMonkTest", reg)
                self.assertIn("ShadowMonkTest", wave_manager.get_enemy_class_map())
                inst = reg["ShadowMonkTest"](x=600, y=global_vars.DEFAULT_Y_POS, targets=[])
                self.assertEqual(inst.name, "Shadow Monk Test")
                self.assertAlmostEqual(inst.max_health, 99.0)
            finally:
                cld.ENEMIES_CONFIG_FILE = orig_file
                enemy.reload_enemy_registry()

    def test_05_all_11_ability_kinds_and_timers(self):
        clock_ms = [50000]
        with patch("pygame.time.get_ticks", side_effect=lambda: clock_ms[0]):
            hero = heroes.Fire_Knight(1, [])
            hero.x_pos = 500.0
            hero.y_pos = float(global_vars.DEFAULT_Y_POS)
            hero.health = hero.max_health
            hero.update_hitbox()

            ally = enemy.ENEMY_REGISTRY["CrystalMauler"](x=620, y=global_vars.DEFAULT_Y_POS, targets=[hero])
            ally.health = 10.0

            boss = enemy.ENEMY_REGISTRY["DemonSlimeBoss"](x=640, y=global_vars.DEFAULT_Y_POS, targets=[hero])
            runner = boss.ability_runner
            surf = global_vars.pygame.Surface((global_vars.width, global_vars.height))

            # 1. ground_slow + telegraph -> activate -> slow -> cleanup
            runner._execute_slot(clock_ms[0], cld.ABILITY_CATALOG["ground_slow"], hero, [boss])
            self.assertEqual(len(enemy_abilities._ACTIVE_ZONES), 1)
            clock_ms[0] += 700
            enemy_abilities.update_enemy_zones([hero])
            self.assertTrue(hero.slowed)
            enemy_abilities.draw_enemy_zones(surf)
            enemy_abilities.clear_enemy_zones()
            self.assertFalse(hero.slowed)

            # 2. ground_root
            runner._execute_slot(clock_ms[0], cld.ABILITY_CATALOG["ground_root"], hero, [boss])
            clock_ms[0] += 750
            enemy_abilities.update_enemy_zones([hero])
            self.assertTrue(hero.rooted)
            enemy_abilities.clear_enemy_zones()
            self.assertFalse(hero.rooted)

            # 3. ground_slam (deals AoE dmg & knock-up stun)
            hp_before = hero.health
            hero.x_pos = boss.x_pos
            runner._execute_slot(clock_ms[0], cld.ABILITY_CATALOG["ground_slam"], hero, [boss])
            clock_ms[0] += 750
            enemy_abilities.update_enemy_zones([hero])
            self.assertLess(hero.health, hp_before)
            self.assertTrue(hero.stunned)
            hero.stunned = False
            enemy_abilities.clear_enemy_zones()

            # 4-7. Projectiles (fireball, frost_bolt, shadow_orb, poison_volley)
            hero.x_pos = 500.0
            boss.x_pos = 650.0
            for ab_id in ("fireball", "frost_bolt", "shadow_orb", "poison_volley"):
                global_vars.attack_display.empty()
                runner._execute_slot(clock_ms[0], cld.ABILITY_CATALOG[ab_id], hero, [boss])
                projs = list(global_vars.attack_display.sprites())
                self.assertEqual(len(projs), 1, f"{ab_id} did not spawn projectile")
                projs[0]._apply_damage(hero, projs[0].dmg)
                if ab_id == "fireball":
                    self.assertGreater(len(hero._slow_burn_stacks), 0)
                elif ab_id == "frost_bolt":
                    self.assertTrue(hero.slowed)
                    clock_ms[0] += 2500
                    enemy_abilities.update_enemy_zones([hero])
                    self.assertFalse(hero.slowed)
                elif ab_id == "poison_volley":
                    self.assertGreater(hero.grievous_wounds_until, 0)

            # 8. dash_strike
            boss.x_pos = 720.0
            hero.x_pos = 520.0
            runner._execute_slot(clock_ms[0], cld.ABILITY_CATALOG["dash_strike"], hero, [boss])
            self.assertLess(boss.x_pos, 720.0)

            # 9. shield_guard
            boss.temp_hp = 0.0
            runner._execute_slot(clock_ms[0], cld.ABILITY_CATALOG["shield_guard"], hero, [boss])
            self.assertGreater(boss.temp_hp, 0.0)
            self.assertGreater(boss.shield_until, clock_ms[0])

            # 10. ally_heal (visible green AoE over time + immediate first pulse & subsequent pulse)
            healer = enemy.ENEMY_REGISTRY["TideAcolyte"](x=640, y=global_vars.DEFAULT_Y_POS, targets=[hero], allies_ref=[ally])
            ally_hp_before = ally.health
            zones_before = len(enemy_abilities._ACTIVE_ZONES)
            self.assertTrue(healer.ability_runner._execute_slot(clock_ms[0], cld.ABILITY_CATALOG["ally_heal"], hero, [ally, healer]))
            self.assertGreater(ally.health, ally_hp_before)
            self.assertEqual(len(enemy_abilities._ACTIVE_ZONES), zones_before + 1)
            heal_zone = enemy_abilities._ACTIVE_ZONES[-1]
            self.assertEqual(heal_zone.kind, "ally_heal")
            ally_hp_after_pulse1 = ally.health
            clock_ms[0] += 1100
            enemy_abilities.update_enemy_zones([hero])
            self.assertGreater(ally.health, ally_hp_after_pulse1)
            enemy_abilities.draw_enemy_zones(surf)

            # 11. summon_minions + WaveManager integration + Boss HP bar
            custom_lvl = cld.make_blank_level(level_id=98)
            custom_lvl["waves"][0]["enemies"] = [
                cld.make_default_enemy(type="DemonSlimeBoss", x=850, delay=0, is_boss=True),
            ]
            wave_manager.register_temp_level(custom_lvl)
            wm = wave_manager.WaveManager(98, hero, global_vars.width, global_vars.DEFAULT_Y_POS)
            wm.update()
            live_boss = next(iter(wm.enemy_group))
            live_boss.health = live_boss.max_health * 0.60
            sum_cfg = cld.ABILITY_CATALOG.get("summon_minions") or next(
                v for v in cld.ABILITY_CATALOG.values() if v.get("kind") == "summon_minions"
            )
            live_boss.ability_runner._execute_slot(clock_ms[0], sum_cfg, hero, wm.enemy_group)
            self.assertGreater(len(wm.enemy_group), 1)

            # Verify per-type summon pools never let GreenSlimes block MagmaSlime spawning
            green_cfg = cld.ABILITY_CATALOG.get("summon_green_minions75")
            magma_cfg = cld.ABILITY_CATALOG.get("summon_magma_minions75")
            if green_cfg and magma_cfg:
                live_boss.ability_runner._summoned_by_type.clear()
                live_boss.ability_runner._summoned_refs.clear()
                for _ in range(3):
                    live_boss.ability_runner._execute_slot(clock_ms[0], green_cfg, hero, wm.enemy_group)
                self.assertTrue(live_boss.ability_runner._execute_slot(clock_ms[0], magma_cfg, hero, wm.enemy_group))

            wm.draw(surf)
            wm.draw_hud(surf)

            # Shift timers check
            before_shield = live_boss.shield_until
            live_boss.shield_until = clock_ms[0] + 2000
            wm.shift_timers(3000)
            self.assertEqual(live_boss.shield_until, clock_ms[0] + 5000)
            wm.cleanup()
            self.assertEqual(len(enemy_abilities._ACTIVE_ZONES), 0)
            self.assertEqual(before_shield, 0)

    def test_06_blue_witch_death_frames_aligned_and_complete(self):
        bw_cls = enemy.ENEMY_REGISTRY["BlueWitch"]
        bw = bw_cls(x=750, y=global_vars.DEFAULT_Y_POS, targets=[])
        idle_right, _ = bw.frames["idle"]
        death_right, death_left = bw.frames["death"]
        self.assertEqual(len(death_right), 12)
        self.assertEqual(len(death_left), 12)
        expected_size = idle_right[0].get_size()
        idle_bottom = idle_right[0].get_bounding_rect().bottom
        for idx, frame in enumerate(death_right):
            self.assertEqual(frame.get_size(), expected_size, f"death frame {idx} size mismatch")
            bb = frame.get_bounding_rect()
            self.assertGreater(bb.width, 0, f"death frame {idx} empty")
            self.assertGreater(bb.height, 0, f"death frame {idx} empty")
            self.assertLessEqual(
                abs(bb.bottom - idle_bottom), 3,
                f"death frame {idx} foot offset shifted: {bb.bottom} vs {idle_bottom}",
            )


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Phase1EnemiesAndRegistriesTests)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
