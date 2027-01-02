"""
Automated headless verification suite for HERO FIGHTING v1.0-baseline.

Run from D:\\Game\\HERO FIGHTING:
    $env:SDL_VIDEODRIVER='dummy'; $env:SDL_AUDIODRIVER='dummy'; python "D:\\Game\\HERO FIGHTING\\tests\\test_v1_baseline.py"
"""

import os
import py_compile
import re
import sys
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

import global_vars  # noqa: E402
import arena_platform  # noqa: E402
import heroes  # noqa: E402
import bot_ai  # noqa: E402
import key  # noqa: E402
from enemy import CrystalMauler  # noqa: E402
from summon import SummonConfig, SummonManager  # noqa: E402
from summons.skeleton import Skeleton  # noqa: E402
from wave_manager import (  # noqa: E402
    CAMPAIGN_LEVELS_PER_PAGE,
    WaveManager,
    build_level_platforms,
    get_level_base_enemy_count,
    get_level_difficulty_enemy_counts,
)
import button  # noqa: E402
import campaign  # noqa: E402


ALL_HERO_CLASSES = [
    heroes.Fire_Wizard,
    heroes.Wanderer_Magician,
    heroes.Fire_Knight,
    heroes.Wind_Hashashin,
    heroes.Water_Princess,
    heroes.Forest_Ranger,
    heroes.Yurei,
    heroes.Chthulu,
    heroes.Phantom_Assassin,
]

CORE_MODULES = [
    "global_vars.py",
    "key.py",
    "button.py",
    "arena_platform.py",
    "player.py",
    "heroes.py",
    "gameloop.py",
    "campaign.py",
    "wave_manager.py",
    "summon.py",
    os.path.join("summons", "skeleton.py"),
    "enemy.py",
    "bot_ai.py",
]

HERO_FILES = [
    os.path.join("hero_codes", "fire_wizard.py"),
    os.path.join("hero_codes", "wanderer_magician.py"),
    os.path.join("hero_codes", "fire_knight.py"),
    os.path.join("hero_codes", "wind_hashashin.py"),
    os.path.join("hero_codes", "water_princess.py"),
    os.path.join("hero_codes", "forest_ranger.py"),
    os.path.join("hero_codes", "yurei.py"),
    os.path.join("hero_codes", "chthulu.py"),
    os.path.join("hero_codes", "phantom_assassin.py"),
]


def reset_test_globals():
    """Reset mutable globals so every test starts isolated."""
    SummonManager.clear()
    arena_platform.clear_platforms()
    global_vars.attack_display.empty()
    global_vars.PAUSED = False
    global_vars.SINGLE_MODE_ACTIVE = False
    global_vars.HERO1_BOT = False
    global_vars.active_net_client = None
    global_vars.FRAME_COUNTER = 0
    global_vars.PAUSED_TOTAL_DURATION = 0


class BaselineVerificationTests(unittest.TestCase):
    def setUp(self):
        reset_test_globals()

    def tearDown(self):
        reset_test_globals()

    def test_01_stdlib_platform_and_zero_syntax_warnings(self):
        import platform as stdlib_platform

        self.assertTrue(hasattr(stdlib_platform, "system"))
        self.assertTrue(callable(stdlib_platform.system))
        for sym in ("Platform", "update_platforms", "clear_platforms", "load_platforms_from_list"):
            self.assertTrue(hasattr(arena_platform, sym), f"Missing arena_platform.{sym}")

        for rel in CORE_MODULES + HERO_FILES:
            abs_path = os.path.join(PROJECT_ROOT, rel)
            self.assertTrue(os.path.isfile(abs_path), f"Missing source file: {abs_path}")
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("error", SyntaxWarning)
                py_compile.compile(abs_path, doraise=True)
            syntax_warns = [w for w in caught if issubclass(w.category, SyntaxWarning)]
            self.assertEqual(syntax_warns, [], f"SyntaxWarning in {rel}: {syntax_warns}")

    def test_02_all_9_heroes_ui_items_and_bots(self):
        raw_load_pattern = re.compile(r"pygame\.image\.load\((?!\s*resource_path\()")
        for rel in HERO_FILES:
            abs_path = os.path.join(PROJECT_ROOT, rel)
            with open(abs_path, encoding="utf-8") as fh:
                for lineno, line in enumerate(fh, 1):
                    stripped = line.lstrip()
                    if stripped.startswith("#"):
                        continue
                    self.assertIsNone(
                        raw_load_pattern.search(line),
                        f"Raw pygame.image.load without resource_path in {rel}:{lineno}: {line.strip()}",
                    )

        self.assertGreaterEqual(len(heroes.items), 2, "Expected at least 2 catalog items")
        sample_item_names = [it.name for it in heroes.items[:2]]

        total_tooltips_checked = 0
        for cls in ALL_HERO_CLASSES:
            hero_name = cls.__name__
            display_name = hero_name.replace("_", " ")
            self.assertTrue(hasattr(cls, "HERO_DISPLAY_DATA"), f"{hero_name} missing HERO_DISPLAY_DATA")
            self.assertIn(display_name, heroes.HERO_DISPLAY_CACHE, f"{display_name} missing in HERO_DISPLAY_CACHE")

            p1 = cls(1, None)
            p2 = cls(2, None)
            p1.enemy = [p2]
            p2.enemy = [p1]

            cached_stats, cached_trait, cached_icon = heroes.HERO_DISPLAY_CACHE[display_name]
            self.assertEqual(cached_stats["Max Health"][0], int(p1.max_health), f"{hero_name} HP drift")
            self.assertEqual(cached_stats["Max Mana"][0], int(p1.max_mana), f"{hero_name} Mana drift")
            self.assertAlmostEqual(cached_stats["Attack Damage"][0], round(p1.basic_attack_damage, 2), places=2, msg=f"{hero_name} ATK drift")
            self.assertIsNotNone(cached_trait)
            self.assertIsNotNone(cached_icon)

            self.assertEqual(len(p1.attacks), 6, f"{hero_name} should have 6 base Attacks")
            self.assertEqual(len(p1.attacks_special), 5, f"{hero_name} should have 5 special Attacks")

            for atk in list(p1.attacks) + list(p1.attacks_special):
                atk.info_bubble = None
                atk._tooltip_cache_key = None
                atk.display_info(global_vars.screen, atk.skill_rect.center)
                bubble_1 = atk.info_bubble
                self.assertIsNotNone(bubble_1, f"{hero_name} tooltip failed for {atk.skill_name}")
                atk.display_info(global_vars.screen, atk.skill_rect.center)
                self.assertIs(atk.info_bubble, bubble_1, f"{hero_name} tooltip cache miss for {atk.skill_name}")
                total_tooltips_checked += 1

            equipped = heroes.get_items_by_names(sample_item_names)
            self.assertEqual(len(equipped), 2)
            p1.items = equipped
            p1.apply_item_bonuses()
            for idx, item in enumerate(p1.items):
                item.draw_icon((100 + idx * 50, 500), small="smallest")
                self.assertIsNotNone(item.ingame_rect, f"{hero_name} item ingame_rect not set")
                item.update((100 + idx * 50, 500))
                self.assertIsNotNone(item._tooltip_bubble, f"{hero_name} item tooltip not rendered")

            for _ in range(10):
                p1.update()
                p2.update()

            bot_cls = bot_ai.create_bot(cls, 2, p1)
            bot = bot_cls(2, p1)
            bot.bot_logic()
            bot.update()

        self.assertEqual(total_tooltips_checked, 99)

    def test_03_mouse_skill_casting_and_hud_feedback(self):
        hero = heroes.Fire_Wizard(1, None)
        p2 = heroes.Fire_Knight(2, None)
        hero.enemy = [p2]
        p2.enemy = [hero]

        self.assertTrue(hero.can_accept_mouse_skills())

        # Rising edge checks on Skills 1-4 and Special
        slot_expectations = [
            (0, "skill1"),
            (1, "skill2"),
            (2, "skill3"),
            (3, "skill4"),
            (5, "special"),
        ]
        for idx, key_name in slot_expectations:
            pos = hero.attacks[idx].skill_rect.center
            hero._prev_mouse_left = False
            r_click = hero.get_mouse_skill_inputs(mouse_pos=pos, mouse_pressed=(True, False, False))
            self.assertTrue(r_click[key_name], f"{key_name} should trigger on click rising edge")

            r_hold = hero.get_mouse_skill_inputs(mouse_pos=pos, mouse_pressed=(True, False, False))
            self.assertFalse(r_hold[key_name], f"{key_name} must not re-trigger while held")

            r_release = hero.get_mouse_skill_inputs(mouse_pos=pos, mouse_pressed=(False, False, False))
            self.assertFalse(r_release[key_name])

            r_reclick = hero.get_mouse_skill_inputs(mouse_pos=pos, mouse_pressed=(True, False, False))
            self.assertTrue(r_reclick[key_name], f"{key_name} should re-trigger after release")

        # Holdable Basic Attack
        basic_pos = hero.attacks[4].skill_rect.center
        hero._prev_mouse_left = False
        b1 = hero.get_mouse_skill_inputs(mouse_pos=basic_pos, mouse_pressed=(True, False, False))
        b2 = hero.get_mouse_skill_inputs(mouse_pos=basic_pos, mouse_pressed=(True, False, False))
        b3 = hero.get_mouse_skill_inputs(mouse_pos=basic_pos, mouse_pressed=(False, False, False))
        self.assertTrue(b1["basic"] and b2["basic"] and not b3["basic"])

        # Per-frame LAN cache preserves rising edge for a second call with frame_id
        hero._prev_mouse_left = False
        hero._mouse_input_frame = -1
        pos1 = hero.attacks[0].skill_rect.center
        cached_1 = hero.get_mouse_skill_inputs(mouse_pos=pos1, mouse_pressed=(True, False, False), frame_id=999)
        cached_2 = hero.get_mouse_skill_inputs(frame_id=999)
        self.assertIs(cached_1, cached_2)
        self.assertTrue(cached_2["skill1"])

        # Blocking conditions
        global_vars.PAUSED = True
        self.assertFalse(hero.can_accept_mouse_skills())
        global_vars.PAUSED = False

        hero.health = 0
        self.assertFalse(hero.can_accept_mouse_skills())
        hero.health = hero.max_health

        global_vars.SINGLE_MODE_ACTIVE = True
        self.assertFalse(p2.can_accept_mouse_skills())
        global_vars.HERO1_BOT = True
        self.assertFalse(hero.can_accept_mouse_skills())
        global_vars.HERO1_BOT = False
        global_vars.SINGLE_MODE_ACTIVE = False

        skel = SummonManager.spawn(Skeleton, hero, enemy_list=[p2])
        self.assertFalse(skel.can_accept_mouse_skills())

        # Hover & press HUD drawing executes cleanly
        orig_get_pos = global_vars.pygame.mouse.get_pos
        orig_get_pressed = global_vars.pygame.mouse.get_pressed
        try:
            center_0 = hero.attacks[0].skill_rect.center
            global_vars.pygame.mouse.get_pos = lambda: center_0
            global_vars.pygame.mouse.get_pressed = lambda: (False, False, False)
            hero.attacks[0].draw_skill_icon(
                global_vars.screen, hero.mana, special=hero.special, player_type=hero.player_type, player=hero
            )
            global_vars.pygame.mouse.get_pressed = lambda: (True, False, False)
            hero.attacks[0].draw_skill_icon(
                global_vars.screen, hero.mana, special=hero.special, player_type=hero.player_type, player=hero
            )
        finally:
            global_vars.pygame.mouse.get_pos = orig_get_pos
            global_vars.pygame.mouse.get_pressed = orig_get_pressed

    def test_04_platform_physics_all_9_heroes_and_types(self):
        # All 9 heroes on pass-through & moving platforms + edge walk-off
        for cls in ALL_HERO_CLASSES:
            hero_name = cls.__name__
            reset_test_globals()

            plat = arena_platform.Platform(x=300, y=420, width=240, height=18, platform_type="pass_through")
            global_vars.active_platforms.append(plat)

            hero = cls(1, None)
            opp = heroes.Fire_Wizard(2, None)
            hero.enemy = [opp]

            # 1) Upward jump through pass-through does not snap
            hero.x_pos = float(plat.hitbox_rect.centerx)
            hero.y_pos = float(plat.hitbox_rect.top + 4)
            hero._prev_y_pos = float(plat.hitbox_rect.top + 16)
            hero.y_velocity = -12.0
            hero.jumping = True
            hero.update()
            self.assertIsNone(hero.on_platform, f"{hero_name} snapped upward onto pass_through")

            # 2) Downward landing lands cleanly
            hero.x_pos = float(plat.hitbox_rect.centerx)
            hero.y_pos = float(plat.hitbox_rect.top - 6)
            hero._prev_y_pos = float(plat.hitbox_rect.top - 14)
            hero.y_velocity = 8.0
            hero.jumping = True
            for _ in range(3):
                hero.update()
                if hero.on_platform is plat:
                    break
            self.assertIs(hero.on_platform, plat, f"{hero_name} failed to land on pass_through")
            self.assertEqual(hero.y_pos, plat.hitbox_rect.top, f"{hero_name} y_pos mismatch on landing")
            self.assertTrue(hero.is_grounded(), f"{hero_name} not grounded after landing")

            # 3) Upward + horizontal moving platform carry with zero flicker
            global_vars.active_platforms.clear()
            mplat = arena_platform.Platform(
                x=300,
                y=440,
                width=240,
                height=18,
                platform_type="pass_through",
                move_path=[(300, 440), (340, 420)],
                move_speed=2.0,
                move_loop=False,
            )
            global_vars.active_platforms.append(mplat)
            hero.on_platform = mplat
            hero.x_pos = float(mplat.hitbox_rect.centerx)
            hero.y_pos = float(mplat.hitbox_rect.top)
            hero._prev_y_pos = hero.y_pos
            hero.y_velocity = 0.0
            hero.jumping = False

            expected_x = hero.x_pos
            for frame in range(10):
                arena_platform.update_platforms()
                expected_x += mplat.delta_x
                hero.update()
                self.assertIs(hero.on_platform, mplat, f"{hero_name} detached from moving platform at frame {frame}")
                self.assertTrue(hero.is_grounded(), f"{hero_name} lost grounded state on moving platform")
                self.assertAlmostEqual(hero.x_pos, expected_x, places=2, msg=f"{hero_name} delta_x drift")

            # 4) Walk off platform edge triggers fall
            hero.x_pos = float(mplat.hitbox_rect.right + mplat.edge_forgiveness + 25)
            hero.update()
            self.assertIsNone(hero.on_platform, f"{hero_name} stayed attached after walking off edge")
            self.assertTrue(hero.jumping, f"{hero_name} jumping flag not set after walking off edge")

        # Visual & hitbox alignment for Phantom_Assassin (108) and Chthulu (28)
        reset_test_globals()
        plat = arena_platform.Platform(x=300, y=420, width=260, height=20, platform_type="solid")
        global_vars.active_platforms.append(plat)
        for cls, expected_pad in ((heroes.Phantom_Assassin, 108), (heroes.Chthulu, 28)):
            h = cls(1, None)
            h.update()
            self.assertEqual(h.rect.bottom - round(h.y_pos), expected_pad, f"{cls.__name__} ground visual offset")
            ground_hb_offset = h.hitbox_rect.bottom - round(h.y_pos)

            h.on_platform = plat
            h.x_pos = float(plat.hitbox_rect.centerx)
            h.y_pos = float(plat.hitbox_rect.top)
            h._prev_y_pos = h.y_pos
            h.y_velocity = 0.0
            h.jumping = False
            h.update()
            self.assertEqual(h.rect.bottom - round(h.y_pos), expected_pad, f"{cls.__name__} platform visual offset")
            self.assertEqual(
                h.hitbox_rect.bottom - round(h.y_pos),
                ground_hb_offset,
                f"{cls.__name__} platform hitbox alignment drifted from ground",
            )

        # Special platform types: solid, slippery, bouncy, breakable
        reset_test_globals()
        solid = arena_platform.Platform(x=200, y=430, width=200, height=20, platform_type="solid")
        hero = heroes.Fire_Wizard(1, None)
        hero.x_pos = float(solid.hitbox_rect.centerx)
        hero.y_pos = float(solid.hitbox_rect.top + 4)
        hero._prev_y_pos = float(solid.hitbox_rect.top + 14)
        hero.y_velocity = -10.0
        self.assertFalse(solid.check_landing(hero), "Solid platform snapped during upward jump")
        hero.y_pos = float(solid.hitbox_rect.top + 2)
        hero._prev_y_pos = float(solid.hitbox_rect.top - 8)
        hero.y_velocity = 10.0
        self.assertTrue(solid.check_landing(hero), "Solid platform missed falling landing")

        slippery = arena_platform.Platform(x=200, y=430, width=200, height=20, platform_type="slippery", friction=1.3)
        hero.slowed = True
        hero.slow_speed = 2.0
        slippery.apply_effects(hero)
        self.assertAlmostEqual(hero.speed, 2.0 * 1.3, places=5)

        mauler = CrystalMauler(x=300, y=430, targets=[hero])
        base_spd = mauler.default_speed
        for _ in range(5):
            slippery.apply_effects(mauler)
        self.assertAlmostEqual(mauler.speed, base_spd * 1.3, places=5)

        bouncy = arena_platform.Platform(x=200, y=430, width=200, height=20, platform_type="bouncy", bounce_force=18)
        hero.on_platform = bouncy
        hero.jumping = False
        hero.y_velocity = 0.0
        bouncy.apply_effects(hero, just_landed=True)
        self.assertEqual(hero.y_velocity, -18)
        self.assertTrue(hero.jumping)
        self.assertIsNone(hero.on_platform)

        breakable = arena_platform.Platform(
            x=200, y=430, width=200, height=20,
            platform_type="breakable", breakable_hp=1, break_delay=0, respawn_time=500,
        )
        breakable.apply_effects(hero, just_landed=True)
        self.assertTrue(breakable._broken)
        self.assertFalse(breakable.active)
        breakable._respawn_timer -= 600
        breakable.update()
        self.assertFalse(breakable._broken)
        self.assertTrue(breakable.active)
        self.assertEqual(breakable.breakable_hp, 1)

    def test_05_summon_system(self):
        owner = heroes.Fire_Wizard(1, None)
        target = heroes.Fire_Knight(2, None)
        owner.enemy = [target]
        target.enemy = [owner]

        base_hp = Skeleton.DEFAULT_CONFIG.max_health
        base_dmg = Skeleton.DEFAULT_CONFIG.basic_attack_damage
        cfg = Skeleton.DEFAULT_CONFIG.merge(
            inherit_owner_stats={
                "max_health": ("max_health", 0.3),
                "basic_attack_damage": ("basic_attack_damage", 0.5),
            },
            status_immunities=("freeze", "stun"),
            extra_attrs={"custom_shield_aura": 42, "burn_resist": 0.5},
        )
        s = SummonManager.spawn(Skeleton, owner, enemy_list=[target], config=cfg)

        self.assertTrue(s.is_summon)
        self.assertFalse(s.counts_for_victory)
        self.assertEqual(s.custom_shield_aura, 42)
        self.assertEqual(s.burn_resist, 0.5)
        self.assertAlmostEqual(s.max_health, base_hp + owner.max_health * 0.3, places=4)
        self.assertAlmostEqual(s.basic_attack_damage, base_dmg + owner.basic_attack_damage * 0.5, places=4)
        self.assertIn(s, target.enemy)

        # AI mode: chase_melee moves & attacks when in range
        s.x_pos = 200.0
        target.x_pos = 400.0
        target._sync_rect_to_pos()
        s._sync_rect_to_pos()
        s.move_towards_enemy()
        self.assertGreater(s.x_pos, 200.0)

        target.x_pos = float(s.rect.centerx + 20)
        target._sync_rect_to_pos()
        s.running = False
        s.attacking = False
        s.last_attack_time = -s.attack_cooldown - 100
        atk_before = len(global_vars.attack_display)
        s.attack_if_ready()
        self.assertGreater(len(global_vars.attack_display), atk_before)

        # Status immunities: freeze(1) & stun ignored; slow(3) applies
        s.movement_status(1)
        s.stun(True, s.x_pos, s.y_pos, 0)
        self.assertFalse(s.frozen)
        self.assertFalse(s.stunned)
        s.movement_status(3, slow_rate=0.5)
        self.assertTrue(s.slowed)

        # Platform landing
        plat = arena_platform.Platform(x=200, y=420, width=220, height=18, platform_type="solid")
        global_vars.active_platforms.append(plat)
        s.x_pos = float(plat.hitbox_rect.centerx)
        s.y_pos = float(plat.hitbox_rect.top - 4)
        s._prev_y_pos = float(plat.hitbox_rect.top - 14)
        s.y_velocity = 8.0
        s.on_platform = None
        s._update_physics_and_platforms()
        self.assertIs(s.on_platform, plat)

        # AI mode: kiting_ranged backs away inside half preferred_range
        kite_cfg = Skeleton.DEFAULT_CONFIG.merge(ai_mode="kiting_ranged", preferred_range=200.0, max_active_per_owner=10)
        s_kite = SummonManager.spawn(Skeleton, owner, enemy_list=[target], config=kite_cfg, x=300.0)
        target.x_pos = 340.0
        target._sync_rect_to_pos()
        s_kite._sync_rect_to_pos()
        s_kite.attacking = False
        s_kite.move_towards_enemy()
        self.assertLess(s_kite.x_pos, 300.0)

        # AI mode: stationary_turret never walks, faces enemy
        turret_cfg = Skeleton.DEFAULT_CONFIG.merge(ai_mode="stationary_turret", attack_range=50.0, max_active_per_owner=10)
        s_turret = SummonManager.spawn(Skeleton, owner, enemy_list=[target], config=turret_cfg, x=250.0)
        target.x_pos = 600.0
        target._sync_rect_to_pos()
        s_turret._sync_rect_to_pos()
        s_turret.facing_right = False
        s_turret.move_towards_enemy()
        self.assertEqual(s_turret.x_pos, 250.0)
        self.assertTrue(s_turret.facing_right)

        # AI mode: guard_owner returns toward owner beyond leash
        guard_cfg = Skeleton.DEFAULT_CONFIG.merge(ai_mode="guard_owner", leash_distance=100.0, max_active_per_owner=10)
        owner.x_pos = 150.0
        s_guard = SummonManager.spawn(Skeleton, owner, enemy_list=[target], config=guard_cfg, x=450.0)
        s_guard._sync_rect_to_pos()
        s_guard.move_towards_enemy()
        self.assertLess(s_guard.x_pos, 450.0)

        # Caps: max_active_per_owner=3 evicts oldest when spawning 4th
        SummonManager.clear()
        cap_cfg = Skeleton.DEFAULT_CONFIG.merge(max_active_per_owner=3)
        spawned = [SummonManager.spawn(Skeleton, owner, enemy_list=[target], config=cap_cfg) for _ in range(4)]
        self.assertTrue(spawned[0]._despawned)
        alive = [x for x in global_vars.summon_display if x.owner is owner and not x.is_dead()]
        self.assertEqual(len(alive), 3)

        # Lifetime, shift_timers, expiry prune
        oldest = alive[0]
        prev_spawn = oldest.spawn_time
        SummonManager.shift_timers(5000)
        self.assertEqual(oldest.spawn_time, prev_spawn + 5000)
        oldest.spawn_time -= oldest.duration_ms + 10000
        self.assertTrue(oldest.is_expired())
        SummonManager.update(global_vars.screen)
        self.assertNotIn(oldest, target.enemy)

        # Victory safety & clear()
        survivor = [x for x in global_vars.summon_display][0]
        survivor.take_damage(99999)
        self.assertTrue(survivor.is_dead())
        self.assertIsNone(survivor.winner)
        self.assertIsNone(getattr(owner, "winner", None))
        SummonManager.update(global_vars.screen)
        self.assertNotIn(survivor, target.enemy)

        SummonManager.clear()
        self.assertEqual(len(global_vars.summon_display), 0)

    def test_06_keybind_caching(self):
        key.invalidate_cache()
        fname = key.get_keybinds_filename()
        self.assertNotIn(fname, key._KEYBINDS_CACHE)

        d1 = key.read_settings()
        self.assertIn(fname, key._KEYBINDS_CACHE)
        cached_ref = key._KEYBINDS_CACHE[fname]

        d2 = key.read_settings()
        self.assertEqual(d1, d2)
        self.assertIsNot(d1, cached_ref)

        d1["_test_mutation_probe"] = True
        self.assertNotIn("_test_mutation_probe", key._KEYBINDS_CACHE[fname])

        key.invalidate_cache()
        self.assertEqual(key._KEYBINDS_CACHE, {})

    def test_07_campaign_wave_and_platform_builders(self):
        hero = heroes.Fire_Wizard(1, None)
        for lvl in (1, 2):
            plat_defs = build_level_platforms(lvl, global_vars.width, global_vars.DEFAULT_Y_POS)
            self.assertGreater(len(plat_defs), 0, f"Level {lvl} returned empty platform defs")
            arena_platform.clear_platforms()
            arena_platform.load_platforms_from_list(plat_defs)
            self.assertEqual(len(global_vars.active_platforms), len(plat_defs))

            wm = WaveManager(lvl, hero, global_vars.width, global_vars.DEFAULT_Y_POS)
            self.assertEqual(wm.total_waves, 3)
            self.assertGreater(len(wm._spawn_queue), 0)

    def test_08_campaign_level_select_ui_and_difficulty_scaling(self):
        # 1. ImageButton fku custom-size + pixel_scale works cleanly
        custom_btn = button.ImageButton(
            image_path=global_vars.resource_path("assets/UI/buttons/Button BG.png"),
            pos=(200, 200),
            scale=1,
            text="TEST",
            font_path=global_vars.FONT_PATH,
            font_size=14,
            text_color="white",
            fku=True,
            scale_val=(120, 32),
            pixel_scale=True,
        )
        self.assertEqual(custom_btn.image.get_size(), (120, 32))
        modern_btn = button.ImageButton(
            image_path=global_vars.resource_path("assets/UI/buttons/Button BG.png"),
            pos=(200, 200),
            scale=1,
            text="TEST",
            font_path=global_vars.FONT_PATH,
            font_size=14,
            text_color="white",
            custom_size=(140, 36),
            pixel_scale=True,
        )
        self.assertEqual(modern_btn.image.get_size(), (140, 36))
        self.assertEqual(modern_btn.button_height, 36)
        self.assertEqual(modern_btn.height_from_B, 36)
        self.assertIs(heroes.InfoTooltip, heroes.ImageBro)
        self.assertIs(heroes.create_title, button.create_title)
        self.assertEqual(global_vars.DEBUG_HITBOX_AND_DISTANCE, global_vars.hitboxanddistance)

        # 2. Normal-as-baseline scaling math (example: 20 -> 14 / 20 / 30; L1 25 -> 18 / 25 / 38; L2 33 -> 23 / 33 / 50)
        ex20 = {t["key"]: t["enemies"] for t in get_level_difficulty_enemy_counts(20)}
        self.assertEqual(ex20, {"EASY": 14, "NORMAL": 20, "HARD": 30})

        l1_base = get_level_base_enemy_count(1)
        l2_base = get_level_base_enemy_count(2)
        self.assertEqual(l1_base, 25)
        self.assertEqual(l2_base, 33)
        self.assertEqual({t["key"]: t["enemies"] for t in get_level_difficulty_enemy_counts(l1_base)}, {"EASY": 18, "NORMAL": 25, "HARD": 38})
        self.assertEqual({t["key"]: t["enemies"] for t in get_level_difficulty_enemy_counts(l2_base)}, {"EASY": 23, "NORMAL": 33, "HARD": 50})

        # 3. CampaignLevelSelectView renders cleanly headless (40 stages across 2 pages)
        surf = global_vars.pygame.Surface((global_vars.width, global_vars.height))
        view = campaign.CampaignLevelSelectView()
        self.assertEqual(view.total_pages, 2)
        p1_tiles = view.get_tiles()
        self.assertEqual([t.level_id for t in p1_tiles], list(range(1, 21)))
        self.assertTrue(p1_tiles[-1].is_boss)  # Level 20 Page 1 Boss
        view.draw(surf, (0, 0), draw_bg=True)
        for tile in (p1_tiles[0], p1_tiles[1], p1_tiles[9], p1_tiles[-1]):
            view.draw(surf, tile.box_rect.center, draw_bg=True)
            self.assertEqual(view.handle_click(tile.box_rect.center), tile.level_id)
            self.assertEqual(view.handle_click(tile.name_rect.center), tile.level_id)

        self.assertEqual(view.handle_click(view._active_next_btn().rect.center), "page_changed")
        self.assertEqual(view.page, 1)
        p2_tiles = view.get_tiles()
        self.assertEqual([t.level_id for t in p2_tiles], list(range(21, 41)))
        self.assertTrue(p2_tiles[-1].is_boss)  # Level 40 Grand Finale Boss
        for tile in (p2_tiles[0], p2_tiles[9], p2_tiles[-1]):
            view.draw(surf, tile.box_rect.center, draw_bg=True)
            self.assertEqual(view.handle_click(tile.box_rect.center), tile.level_id)

        self.assertEqual(view.handle_click(campaign.campaign_back_button.rect.center), "back_to_menu")

        # 4. 20-per-page pagination and 20th-level Boss flag
        mock_levels = {}
        for i in range(1, 23):
            mock_levels[i] = {
                "id": i,
                "title": f"LEVEL {i}: {'BOSS CITADEL' if i == 20 else f'STAGE {i}'}",
                "short_name": "BOSS CITADEL" if i == 20 else f"STAGE {i}",
                "environment": "Test Arena",
                "difficulty": "HARD" if i % 3 == 0 else ("EASY" if i % 3 == 1 else "NORMAL"),
                "difficulty_stars": 3 if i == 20 else ((i - 1) % 3) + 1,
                "base_enemy_count": 20 + i,
                "waves": 3,
                "highlights": ["3 Waves", "Normal baseline scaling"],
            }

        paged_view = campaign.CampaignLevelSelectView(levels_dict=mock_levels)
        self.assertEqual(paged_view.total_pages, 2)
        self.assertEqual(len(paged_view.get_tiles()), CAMPAIGN_LEVELS_PER_PAGE)
        self.assertTrue(paged_view.get_tiles()[-1].is_boss)
        self.assertEqual(paged_view.get_tiles()[-1].level_id, 20)
        paged_view.draw(surf, paged_view.get_tiles()[-1].box_rect.center, draw_bg=True)

        next_pos = paged_view._active_next_btn().rect.center
        self.assertEqual(paged_view.handle_click(next_pos), "page_changed")
        self.assertEqual(paged_view.page, 1)
        self.assertEqual([t.level_id for t in paged_view.get_tiles()], [21, 22])
        paged_view.draw(surf, (0, 0), draw_bg=True)

        prev_pos = paged_view._active_prev_btn().rect.center
        self.assertEqual(paged_view.handle_click(prev_pos), "page_changed")
        self.assertEqual(paged_view.page, 0)

    def test_09_stat_pipeline_soft_caps_and_engine_fixes(self):
        from unittest.mock import patch
        from player import apply_soft_cap
        import gameloop

        # 1. Soft-cap diminishing return curve (PvP vs Campaign bypass)
        self.assertAlmostEqual(apply_soft_cap(0.20, 0.30, 0.50), 0.20, places=4)
        self.assertAlmostEqual(apply_soft_cap(0.30, 0.30, 0.50), 0.30, places=4)
        self.assertAlmostEqual(apply_soft_cap(0.50, 0.30, 0.50), 0.40, places=4)
        self.assertAlmostEqual(apply_soft_cap(0.50, 0.30, 0.50, is_campaign=True), 0.50, places=4)
        self.assertAlmostEqual(apply_soft_cap(0.50, 0.25, 0.50), 0.375, places=4)

        # 2. Deterministic pipeline preserves Fire Knight +5 HP & additive item bonuses
        fk_base = heroes.Fire_Knight(1, [])
        base_hp = fk_base.max_health
        fk = heroes.Fire_Knight(1, [])
        fk.items = heroes.get_items_by_names(["War Helmet", "Tough Stone"])
        fk.apply_item_bonuses()
        # War Helmet: +5 STR then +10% STR => (35+5)*1.1 - 35 = +9.0 STR; Tough Stone: +6 HP flat
        expected_hp = base_hp + (9.0 * fk.str_mult) + 6.0
        self.assertAlmostEqual(fk.max_health, expected_hp, places=2)
        self.assertAlmostEqual(fk.last_health_regen, fk.health_regen, places=6)

        # 3. Fixed agi_flat / all_stats_flat delta math on basic_attack_damage
        fw_base = heroes.Fire_Wizard(1, [])
        fw = heroes.Fire_Wizard(1, [])
        fw.items = heroes.get_items_by_names(["Old Axe", "Mighty Booster"])
        fw.apply_item_bonuses()
        expected_atk = (fw_base.basic_attack_damage + (4.0 + 6.0) * fw.agi_mult + 0.8) * 1.25
        self.assertAlmostEqual(fw.basic_attack_damage, expected_atk, places=3)

        # 4. Wanderer Magician Special Mode preserves +55 Mana from Princess Necklace
        wm_base = heroes.Wanderer_Magician(1, [])
        wm = heroes.Wanderer_Magician(1, [])
        wm.items = heroes.get_items_by_names(["Princess Necklace"])
        wm.apply_item_bonuses()
        self.assertAlmostEqual(wm.max_mana, wm_base.max_mana + 55.0, places=2)
        self.assertAlmostEqual(wm.base_max_mana, wm.max_mana, places=2)
        self.assertAlmostEqual(wm.special_bonus_mana, wm.max_mana + 60.0, places=2)

        # 5. reset_all() preserves hero's item-scaled last_health_regen
        import pygame
        orig_g1 = getattr(gameloop.main, "hero1_group", None)
        orig_g2 = getattr(gameloop.main, "hero2_group", None)
        orig_h3 = getattr(gameloop.main, "hero3", None)
        try:
            expected_regen = fk.health_regen
            gameloop.main.hero1_group = pygame.sprite.Group(fk)
            gameloop.main.hero2_group = pygame.sprite.Group()
            gameloop.main.hero3 = None
            gameloop.reset_all()
            self.assertAlmostEqual(fk.health_regen, expected_regen, places=6)
        finally:
            gameloop.main.hero1_group = orig_g1
            gameloop.main.hero2_group = orig_g2
            gameloop.main.hero3 = orig_h3

        # 6. Spell Power uncapped (+44% with 2x Crimson Crystal) scales skill dmg & healing
        fw2 = heroes.Fire_Wizard(1, [])
        base_s1 = fw2.attacks[0].damage
        fw2.items = heroes.get_items_by_names(["Crimson Crystal", "Crimson Crystal"])
        fw2.apply_item_bonuses()
        self.assertAlmostEqual(fw2.spell_power, 0.44, places=4)
        self.assertAlmostEqual(fw2.attacks[0].damage, round(base_s1 * 1.44, 2), places=2)

        wm2_base = heroes.Wanderer_Magician(1, [])
        wm2 = heroes.Wanderer_Magician(1, [])
        wm2.items = heroes.get_items_by_names(["Crimson Crystal"])
        wm2.apply_item_bonuses()
        self.assertAlmostEqual(wm2.attacks[1].damage, wm2_base.attacks[1].damage * 1.22, places=3)

        # 7. Water Princess uses actual 80/160/200/240 mana costs while keeping innate delayed 20%/25% drain
        wp_mana = heroes.Water_Princess(1, [])
        self.assertEqual(wp_mana.max_mana, 240)
        self.assertEqual([sk.mana_cost for sk in wp_mana.attacks[:4]], [80, 160, 200, 240])
        wp_mana.attacks[3].is_basic_attack = False
        self.assertEqual(wp_mana.attacks[3]._effective_mana_cost(), 240)
        wp_mana.special_active = False
        wp_mana.update_mana_values()
        self.assertAlmostEqual(wp_mana.atk4_mana_consume * 35.0, 192.0, places=3)
        wp_mana.special_active = True
        wp_mana.update_mana_values()
        self.assertAlmostEqual(wp_mana.atk4_special_mana_consume * 35.0, 180.0, places=3)

    def test_10_combat_mechanics_and_passive_reworks(self):
        from unittest.mock import patch
        import pygame

        clock_ms = [10000]
        def fake_ticks():
            return clock_ms[0]

        dummy_frame = pygame.Surface((40, 40), pygame.SRCALPHA)

        with patch("pygame.time.get_ticks", side_effect=fake_ticks):
            # 1. 20% non-hero scaling + Mana Essence decoupled from take_special() & Cheese
            att = heroes.Fire_Wizard(1, [])
            att.items = heroes.get_items_by_names(["Undead Marrow", "Enchanted Bracelet", "Mana Essence", "Cheese"])
            att.apply_item_bonuses()
            hero_tgt = heroes.Wanderer_Magician(2, [])
            mob_tgt = CrystalMauler(500, 500, [])

            att.health = 50.0
            att.mana = 20.0
            atk_h = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=10.0, final_dmg=0, who_attacks=att, who_attacked=[hero_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, is_basic_attack=True, add_mana=False,
            )
            atk_h._apply_damage(hero_tgt, 10.0)
            hp_gain_hero = att.health - 50.0
            mp_gain_hero = att.mana - 20.0

            att.health = 50.0
            att.mana = 20.0
            atk_m = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=10.0, final_dmg=0, who_attacks=att, who_attacked=[mob_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, is_basic_attack=True, add_mana=False,
            )
            atk_m._apply_damage(mob_tgt, 10.0)
            hp_gain_mob = att.health - 50.0
            mp_gain_mob = att.mana - 20.0
            self.assertAlmostEqual(hp_gain_mob, hp_gain_hero * 0.20, places=3)
            self.assertAlmostEqual(mp_gain_mob, mp_gain_hero * 0.20, places=3)

            # Spell lifesteal 20% non-hero scaling
            att.health = 50.0
            sp_h = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=10.0, final_dmg=0, who_attacks=att, who_attacked=[hero_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, is_basic_attack=False, add_mana=False,
            )
            sp_h._apply_damage(hero_tgt, 10.0)
            sls_hero = att.health - 50.0
            att.health = 50.0
            sp_h._apply_damage(mob_tgt, 10.0)
            sls_mob = att.health - 50.0
            self.assertAlmostEqual(sls_mob, sls_hero * 0.20, places=3)

            mana_before_sp = att.mana
            att.special = 0.0
            att.take_special(10.0)
            self.assertAlmostEqual(att.mana, mana_before_sp, places=4)
            self.assertAlmostEqual(att.special, 18.0, places=3)
            self.assertAlmostEqual(att.get_special_drain(), global_vars.SPECIAL_DURATION / 1.25, places=5)

            # 2. Mana Leech: 0-mana deals 0, burns 7 mana + 35% bonus dmg per basic hit (clamped to remaining mana)
            ml_att = heroes.Fire_Wizard(1, [])
            ml_att.items = heroes.get_items_by_names(["Mana Leech"])
            ml_att.apply_item_bonuses()
            ml_tgt = heroes.Wanderer_Magician(2, [])
            ml_tgt.mana = 0.0
            hp0 = ml_tgt.health
            ml_atk = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=10.0, final_dmg=0, who_attacks=ml_att, who_attacked=[ml_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, is_basic_attack=True,
            )
            ml_atk._apply_damage(ml_tgt, 10.0)
            self.assertAlmostEqual(hp0 - ml_tgt.health, 10.0, places=3)

            ml_tgt.mana = 20.0
            hp1 = ml_tgt.health
            clock_ms[0] += 500
            ml_atk._apply_damage(ml_tgt, 10.0)
            # Burns 7 mana + 35% * 7 = 2.45 extra dmg -> 12.45 total
            self.assertAlmostEqual(ml_tgt.mana, 13.0, places=3)
            self.assertAlmostEqual(hp1 - ml_tgt.health, 12.45, places=3)
            # Hit 2 (+100ms): burns 7 mana down to 6.0
            clock_ms[0] += 100
            ml_atk._apply_damage(ml_tgt, 10.0)
            self.assertAlmostEqual(ml_tgt.mana, 6.0, places=3)
            # Hit 3: clamps burn to remaining 6.0 mana (+2.1 bonus dmg -> 12.1 total)
            hp_partial = ml_tgt.health
            ml_atk._apply_damage(ml_tgt, 10.0)
            self.assertAlmostEqual(ml_tgt.mana, 0.0, places=3)
            self.assertAlmostEqual(hp_partial - ml_tgt.health, 12.1, places=3)

            # 3. Burning Fury: invisibility + shared damage_group_id + Spell Power
            global_vars.attack_display.empty()
            yurei = heroes.Yurei(1, [])
            y_tgt = heroes.Wanderer_Magician(2, [])
            yurei.enemy = [y_tgt]
            yurei.items = heroes.get_items_by_names(["Burning Fury", "Crimson Crystal"])
            yurei.apply_item_bonuses()
            yurei.invisible = True
            yurei.item_activation(yurei.rect)
            flames = list(global_vars.attack_display.sprites())
            self.assertEqual(len(flames), 4)
            y_hp_before = y_tgt.health
            for fl in flames:
                fl._apply_damage(y_tgt, fl.dmg)
            expected_tick = (18.0 / len(flames[0].frames)) * 1.22
            self.assertAlmostEqual(y_hp_before - y_tgt.health, expected_tick, places=3)

            # 4. Last Breath: lethal burst from >30% + smooth 5s heal
            global_vars.attack_display.empty()
            lb = heroes.Fire_Knight(1, [])
            lb.items = heroes.get_items_by_names(["Last Breath"])
            lb.apply_item_bonuses()
            lb.health = lb.max_health * 0.60
            lb.take_damage(lb.health + 50.0)  # lethal burst from >30%
            self.assertFalse(lb.is_dead())
            self.assertGreaterEqual(lb.health, 1.0)
            self.assertTrue(lb._last_breath_active)
            expected_total = 0.85 * lb.strength
            self.assertAlmostEqual(lb._last_breath_remaining_base, expected_total, places=2)
            for _ in range(52):
                clock_ms[0] += 100
                lb.item_activation(lb.rect)
            self.assertFalse(lb._last_breath_active)
            self.assertGreaterEqual(lb.health, expected_total * 0.99)

            # 5. Unwavering Banner: 6 + 14 Temp HP, 6s damage lockout, +1.2/s regen cap 14
            ub = heroes.Fire_Wizard(1, [])
            ub.items = heroes.get_items_by_names(["Unwavering Banner"])
            ub.apply_item_bonuses()
            self.assertAlmostEqual(ub.temp_hp, 20.0, places=2)
            self.assertAlmostEqual(ub.banner_temp_hp, 14.0, places=2)
            ub.take_damage(10.0)
            self.assertAlmostEqual(ub.temp_hp, 10.0, places=2)
            self.assertAlmostEqual(ub.banner_temp_hp, 4.0, places=2)
            ub.item_activation(ub.rect)
            clock_ms[0] += 5000  # 5s < 6s
            ub.item_activation(ub.rect)
            self.assertAlmostEqual(ub.banner_temp_hp, 4.0, places=2)
            clock_ms[0] += 1200  # now >6s out of combat
            for _ in range(60):
                clock_ms[0] += 200
                ub.item_activation(ub.rect)
            self.assertAlmostEqual(ub.banner_temp_hp, 14.0, places=2)
            self.assertAlmostEqual(ub.temp_hp, 20.0, places=2)

            # 6. Ancient Elixir: 5s invuln (0-2.8s hold HP=1, 2.8-4s reverse anim fast regen to 35%, 4-5s grace)
            ae = heroes.Fire_Wizard(1, [])
            ae.items = heroes.get_items_by_names(["Ancient Elixir"])
            ae.apply_item_bonuses()
            ae.attacks[0].last_used_time = clock_ms[0]
            cd_start = ae.attacks[0].last_used_time
            ae.health = 10.0
            ae.take_damage(500.0)
            self.assertTrue(ae.reviving)
            self.assertTrue(ae.is_invulnerable())
            self.assertAlmostEqual(ae.health, 1.0, places=2)
            self.assertFalse(ae.can_move())
            self.assertFalse(ae.can_cast())
            ae.take_damage(999.0)  # immune while reviving
            self.assertAlmostEqual(ae.health, 1.0, places=2)
            # Advance to t=2.6s (still fallen phase < 2.8s): HP stays 1.0
            for _ in range(13):
                clock_ms[0] += 200
                ae.update_revive()
            self.assertTrue(ae.reviving)
            self.assertAlmostEqual(ae.health, 1.0, places=2)
            # Advance to t=3.4s (mid reverse anim 2.8-4.0s): fast regen actively rising
            for _ in range(4):
                clock_ms[0] += 200
                ae.update_revive()
            self.assertGreater(ae.health, 5.0)
            self.assertLess(ae.health, ae.max_health * ae.REVIVE_HP_RATIO)
            # Finish revive at t=4.0s: standing, 35% HP, still invulnerable for 1s grace
            for _ in range(3):
                clock_ms[0] += 200
                ae.update_revive()
            self.assertFalse(ae.reviving)
            self.assertTrue(ae.is_invulnerable())
            self.assertAlmostEqual(ae.health, ae.max_health * ae.REVIVE_HP_RATIO, places=2)
            self.assertGreaterEqual(ae.attacks[0].last_used_time, cd_start + 4000)
            # At t=4.5s (during 1s post-revive grace): still immune to damage
            clock_ms[0] += 500
            ae.take_damage(50.0)
            self.assertAlmostEqual(ae.health, ae.max_health * ae.REVIVE_HP_RATIO, places=2)
            # At t=5.1s (after grace expires): takes damage normally
            clock_ms[0] += 600
            self.assertFalse(ae.is_invulnerable())
            ae.take_damage(10.0)
            self.assertLess(ae.health, ae.max_health * ae.REVIVE_HP_RATIO)

            # 7. Elixir & Wrench of Protection (5s delay + 18 cap)
            ew = heroes.Fire_Wizard(1, [])
            ew.items = heroes.get_items_by_names(["Elixir", "Wrench of Protection"])
            ew.apply_item_bonuses()
            ew.health = ew.max_health - 20.0
            ew.mana = ew.max_mana - 30.0
            clock_ms[0] += 100
            ew.item_activation(ew.rect)  # Elixir procs on t=0 ready (+4.32 HP, +12.96 Mana via +8% self-amp), Wrench initializes 5s delay
            self.assertAlmostEqual(ew.wrench_temp_hp, 0.0, places=2)
            self.assertAlmostEqual(ew.health, ew.max_health - 15.68, places=2)
            self.assertAlmostEqual(ew.mana, ew.max_mana - 17.04, places=2)
            clock_ms[0] += 4000
            ew.item_activation(ew.rect)
            self.assertAlmostEqual(ew.wrench_temp_hp, 0.0, places=2)
            for step in range(4):
                clock_ms[0] += (1500 if step == 0 else 13100)
                ew.item_activation(ew.rect)
            self.assertAlmostEqual(ew.wrench_temp_hp, 18.0, places=2)

    def test_11_six_new_counterplay_items_stun_and_ui_rules(self):
        from unittest.mock import patch
        import pygame

        # 1. All 43 items loaded & categorized (9 passive items including Crimson/Arcane Orbs, 34 normal items)
        self.assertEqual(len(heroes.items), 43)
        passive_items = [it for it in heroes.items if it.category == "passive"]
        normal_items = [it for it in heroes.items if it.category == "normal"]
        self.assertEqual(len(passive_items), 9)
        self.assertEqual(len(normal_items), 34)
        # Verify Armor & Magic Resistance item tooltips and typed damage mitigation
        sm_item = next(it for it in heroes.items if it.name == "Scale Mail")
        sr_item = next(it for it in heroes.items if it.name == "Spellward Ring")
        self.assertIn("Armor", sm_item.generate_tooltip_stats())
        self.assertIn("Magic Resistance", sr_item.generate_tooltip_stats())
        arm_h = heroes.Fire_Wizard(1, [])
        arm_h.items = heroes.get_items_by_names(["Scale Mail", "War Helmet"])
        arm_h.apply_item_bonuses()
        expected_arm = min(0.40, arm_h.base_armor + arm_h.agility * global_vars.AGILITY_ARMOR_BONUS + 0.30)
        expected_arm_mr = min(0.40, arm_h.base_magic_resist + arm_h.intelligence * global_vars.INTELLIGENCE_MR_BONUS)
        self.assertAlmostEqual(arm_h.armor_per, expected_arm, places=3)
        self.assertAlmostEqual(arm_h.magic_resist_per, expected_arm_mr, places=3)
        hp_a = arm_h.health
        arm_h.take_damage(100.0, is_basic_attack=True)
        self.assertAlmostEqual(hp_a - arm_h.health, 100.0 * (1.0 - expected_arm), places=2)
        hp_a2 = arm_h.health
        arm_h.take_damage(100.0, is_basic_attack=False)
        self.assertAlmostEqual(hp_a2 - arm_h.health, 100.0 * (1.0 - expected_arm_mr), places=2)
        mr_h = heroes.Fire_Wizard(1, [])
        mr_h.items = heroes.get_items_by_names(["Spellward Ring", "Emblem Amulet"])
        mr_h.apply_item_bonuses()
        expected_mr = min(0.40, mr_h.base_magic_resist + mr_h.intelligence * global_vars.INTELLIGENCE_MR_BONUS + 0.30)
        expected_mr_arm = min(0.40, mr_h.base_armor + mr_h.agility * global_vars.AGILITY_ARMOR_BONUS)
        self.assertAlmostEqual(mr_h.magic_resist_per, expected_mr, places=3)
        self.assertAlmostEqual(mr_h.armor_per, expected_mr_arm, places=3)
        hp_m = mr_h.health
        mr_h.take_damage(100.0, is_basic_attack=False)
        self.assertAlmostEqual(hp_m - mr_h.health, 100.0 * (1.0 - expected_mr), places=2)
        hp_m2 = mr_h.health
        mr_h.take_damage(100.0, is_basic_attack=True)
        self.assertAlmostEqual(hp_m2 - mr_h.health, 100.0 * (1.0 - expected_mr_arm), places=2)
        # Distinct 40% caps: 40% DR + 40% Armor apply as separate layers (100 * 0.6 * 0.6 = 36.0)
        sep_h = heroes.Fire_Wizard(1, [])
        sep_h.items = heroes.get_items_by_names(["Tough Stone", "Tough Stone", "Scale Mail", "Scale Mail"])
        sep_h.apply_item_bonuses()
        self.assertAlmostEqual(sep_h.damage_reduce, 0.40, places=3)
        self.assertAlmostEqual(sep_h.armor_per, 0.40, places=3)
        expected_sep_mr = min(0.40, sep_h.base_magic_resist + sep_h.intelligence * global_vars.INTELLIGENCE_MR_BONUS)
        hp_s = sep_h.health
        sep_h.take_damage(100.0, is_basic_attack=True)
        self.assertAlmostEqual(hp_s - sep_h.health, 36.0, places=2)
        hp_s2 = sep_h.health
        sep_h.take_damage(100.0, is_basic_attack=False)
        self.assertAlmostEqual(hp_s2 - sep_h.health, 60.0 * (1.0 - expected_sep_mr), places=2)
        banner = next(it for it in heroes.items if it.name == "Unwavering Banner")
        self.assertEqual(banner.category, "passive")
        self.assertEqual(banner.cooldown, 6)
        self.assertEqual(banner.get_border_color(), (224, 102, 255))
        self.assertEqual(banner.generate_tooltip_stats()["Type"], ("Ability", "light_magenta"))
        vial = next(it for it in heroes.items if it.name == "Venom Vial")
        self.assertEqual(vial.category, "normal")
        self.assertEqual(vial.get_border_color(), global_vars.gold)
        self.assertEqual(vial.generate_tooltip_stats()["Type"], ("Item", "gold"))
        # Max special bar = 200 & live SFX/mute volume sync across heroes
        self.assertEqual(global_vars.MAX_SPECIAL, 200)
        fw_vol = heroes.Fire_Wizard(1, [])
        wp_vol = heroes.Water_Princess(1, [])
        pa_vol = heroes.Phantom_Assassin(1, [])
        self.assertEqual(fw_vol.max_special, 200)
        old_vol, old_mute = global_vars.MAIN_VOLUME, global_vars.MUTE
        try:
            import player as _player_mod
            for _h in (fw_vol, wp_vol, pa_vol):
                for _k, _v in _h.__dict__.items():
                    if _k.endswith("sound") or _k.startswith("sound"):
                        if hasattr(_v, "play") and hasattr(_v, "set_volume"):
                            self.assertIsInstance(
                                _v, _player_mod._DynamicVolumeSound,
                                f"{type(_h).__name__}.{_k} must use _DynamicVolumeSound"
                            )

            global_vars.MUTE = False
            global_vars.MAIN_VOLUME = 0.25
            fw_vol.special_sound.play()
            self.assertAlmostEqual(fw_vol.special_sound._sound.get_volume(), 0.25, places=2)
            _player_mod.sync_all_sfx_volumes()
            self.assertAlmostEqual(fw_vol.basic_sound._sound.get_volume(), 0.125, places=2)
            self.assertAlmostEqual(fw_vol.atk1_sound._sound.get_volume(), 0.20, places=2)
            self.assertAlmostEqual(wp_vol.atk1_sound._sound.get_volume(), 0.20, places=2)
            self.assertAlmostEqual(pa_vol.sound1._sound.get_volume(), 0.20, places=2)

            global_vars.MUTE = True
            _player_mod.sync_all_sfx_volumes()
            self.assertAlmostEqual(fw_vol.basic_sound._sound.get_volume(), 0.0, places=2)
            self.assertAlmostEqual(fw_vol.atk1_sound._sound.get_volume(), 0.0, places=2)
            self.assertAlmostEqual(wp_vol.atk1_sound._sound.get_volume(), 0.0, places=2)
            self.assertAlmostEqual(pa_vol.sound1._sound.get_volume(), 0.0, places=2)
            self.assertIsNone(fw_vol.special_sound.play())
            self.assertIsNone(fw_vol.atk1_sound.play())
            self.assertAlmostEqual(fw_vol.special_sound._sound.get_volume(), 0.0, places=2)
            fw_vol.special_sound.stop()
        finally:
            global_vars.MAIN_VOLUME, global_vars.MUTE = old_vol, old_mute
            _player_mod.sync_all_sfx_volumes()

        clock_ms = [20000]
        dummy_frame = pygame.Surface((40, 40), pygame.SRCALPHA)

        with patch("pygame.time.get_ticks", side_effect=lambda: clock_ms[0]):
            # 2. Venom Vial: -50% healing + single non-duplicating VFX sprite
            global_vars.attack_display.empty()
            vv_att = heroes.Fire_Wizard(1, [])
            vv_att.items = heroes.get_items_by_names(["Venom Vial"])
            vv_att.apply_item_bonuses()
            vv_tgt = heroes.Wanderer_Magician(2, [])
            vv_atk = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=1.0, final_dmg=0, who_attacks=vv_att, who_attacked=[vv_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, is_basic_attack=True,
            )
            vv_atk._apply_damage(vv_tgt, 1.0)
            self.assertAlmostEqual(vv_tgt.get_heal_multiplier(), 0.50, places=3)
            self.assertEqual(len(global_vars.attack_display), 1)
            vfx = vv_tgt._grievous_vfx
            self.assertEqual(vfx.follow_offset, (0, 0))
            self.assertLessEqual(vfx.frame_duration, 100)
            self.assertGreater(vfx.repeat_animation, 1)
            self.assertAlmostEqual(len(vfx.frames) * vfx.frame_duration * vfx.repeat_animation, 4000, delta=150)
            clock_ms[0] += 1000
            vv_atk._apply_damage(vv_tgt, 1.0)
            self.assertEqual(len(global_vars.attack_display), 1)

            # 3. Siegebreaker: +45% shielded vs +12% unshielded
            sc_att = heroes.Wanderer_Magician(1, [])
            sc_att.items = heroes.get_items_by_names(["Siegebreaker"])
            sc_att.apply_item_bonuses()
            sc_tgt = heroes.Wanderer_Magician(2, [])
            sc_atk = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=10.0, final_dmg=0, who_attacks=sc_att, who_attacked=[sc_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True,
            )
            hp_unsh = sc_tgt.health
            sc_atk._apply_damage(sc_tgt, 10.0)
            self.assertAlmostEqual(hp_unsh - sc_tgt.health, 11.2, places=2)
            sc_tgt.temp_hp = 50.0
            hp_sh_total = sc_tgt.temp_hp + sc_tgt.health
            sc_atk._apply_damage(sc_tgt, 10.0)
            self.assertAlmostEqual(hp_sh_total - (sc_tgt.temp_hp + sc_tgt.health), 14.5, places=2)

            # 4. Iron Bulwark: Silence 6%, Slow 8%, Root 12%, Freeze/Stun 16% + 30% total DR cap
            ib = heroes.Fire_Wizard(1, [])
            ib.items = heroes.get_items_by_names(["Iron Bulwark"])
            ib.apply_item_bonuses()
            self.assertAlmostEqual(ib._get_disable_guard_dr(), 0.0, places=3)
            ib.movement_status(4, source="s")
            self.assertAlmostEqual(ib._get_disable_guard_dr(), 0.06, places=3)
            ib.movement_status(3, source="sl")
            self.assertAlmostEqual(ib._get_disable_guard_dr(), 0.08, places=3)
            ib.movement_status(2, source="r")
            self.assertAlmostEqual(ib._get_disable_guard_dr(), 0.12, places=3)
            ib.movement_status(1, source="f")
            self.assertAlmostEqual(ib._get_disable_guard_dr(), 0.16, places=3)
            # Total DR (Tough Stone x2 + Crimson Hearthstone + Iron Bulwark Freeze) capped at 25%
            ib_cap = heroes.Fire_Wizard(1, [])
            ib_cap.items = heroes.get_items_by_names(["Tough Stone", "Tough Stone", "Crimson Hearthstone", "Iron Bulwark"])
            ib_cap.apply_item_bonuses()
            ib_cap.movement_status(1, source="f")
            hp_cap = ib_cap.health
            ib_cap.take_damage(100.0)
            self.assertAlmostEqual(hp_cap - ib_cap.health, 75.0, places=2)

            # 5. Unbound Shackle: ignores Silence/non-movement debuffs, triggers on Movement Disables (Freeze/Stun/Slow/Root)
            us = heroes.Fire_Wizard(1, [])
            us.items = heroes.get_items_by_names(["Unbound Shackle"])
            us.apply_item_bonuses()
            us_tgt = heroes.Wanderer_Magician(2, [])
            global_vars.attack_display.empty()
            us.movement_status(4, source="silence_only")
            self.assertLessEqual(us.damage_immune_until, clock_ms[0])
            self.assertEqual(len(global_vars.attack_display), 0)
            us.movement_status(3, source="slow_move_disable")
            self.assertGreater(us.damage_immune_until, clock_ms[0])
            self.assertGreater(us.outgoing_damage_zero_until, clock_ms[0])
            shackle_vfx = list(global_vars.attack_display.sprites())
            self.assertEqual(len(shackle_vfx), 1)
            self.assertEqual(len(shackle_vfx[0].frames), 15)
            self.assertLessEqual(shackle_vfx[0].frame_duration, 100.0)
            self.assertAlmostEqual(
                len(shackle_vfx[0].frames) * shackle_vfx[0].frame_duration * shackle_vfx[0].repeat_animation,
                1500.0, delta=50.0
            )
            hp_us = us.health
            us.take_damage(50.0)
            self.assertAlmostEqual(us.health, hp_us, places=3)
            hp_ut = us_tgt.health
            us_atk = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=20.0, final_dmg=0, who_attacks=us, who_attacked=[us_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True,
            )
            us_atk._apply_damage(us_tgt, 20.0)
            self.assertAlmostEqual(us_tgt.health, hp_ut, places=3)

            # 6. Titan's Fang: 1.5% Max HP, capped at 5.0 vs CrystalMauler boss, spawns on-hit VFX
            global_vars.attack_display.empty()
            tf_att = heroes.Fire_Wizard(1, [])
            tf_att.items = heroes.get_items_by_names(["Titan's Fang"])
            tf_att.apply_item_bonuses()
            boss = CrystalMauler(500, 500, [])
            boss.max_health = 1000.0
            boss.health = 1000.0
            tf_atk = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=10.0, final_dmg=0, who_attacks=tf_att, who_attacked=[boss],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, is_basic_attack=True,
            )
            tf_atk._apply_damage(boss, 10.0)
            expected_dmg = 15.0 * (1.0 - float(getattr(boss, "armor_per", 0.0)))
            self.assertAlmostEqual(1000.0 - boss.health, expected_dmg, places=2)
            self.assertEqual(len(global_vars.attack_display), 1)

            # 7. Mercy Flintlock high-HP ramp (+40% at 100% -> +10% at 65% -> -20% at <=30%)
            mf_att = heroes.Fire_Wizard(1, [])
            mf_att.items = heroes.get_items_by_names(["Mercy Flintlock"])
            mf_att.apply_item_bonuses()
            mf_tgt = heroes.Wanderer_Magician(2, [])
            mf_tgt.max_health = 200.0
            mf_atk = heroes.Attack_Display(
                x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
                speed=0, dmg=10.0, final_dmg=0, who_attacks=mf_att, who_attacked=[mf_tgt],
                moving=False, continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, is_basic_attack=True,
            )
            mf_tgt.health = 200.0  # 100% -> +40%
            mf_atk._apply_damage(mf_tgt, 10.0)
            self.assertAlmostEqual(200.0 - mf_tgt.health, 14.0, places=2)
            mf_tgt.health = 130.0  # 65% -> +10%
            mf_atk._apply_damage(mf_tgt, 10.0)
            self.assertAlmostEqual(130.0 - mf_tgt.health, 11.0, places=2)
            mf_tgt.health = 60.0   # 30% -> -20%
            mf_atk._apply_damage(mf_tgt, 10.0)
            self.assertAlmostEqual(60.0 - mf_tgt.health, 8.0, places=2)
            mf_tgt.health = 20.0   # 10% -> -20% clamp
            mf_atk._apply_damage(mf_tgt, 10.0)
            self.assertAlmostEqual(20.0 - mf_tgt.health, 8.0, places=2)

            # 8. Stun full lockout across all actions
            st_hero = heroes.Wind_Hashashin(1, [])
            st_hero.stunned = True
            self.assertFalse(st_hero.can_move())
            self.assertFalse(st_hero.can_cast())
            self.assertFalse(st_hero.can_cast_skill())
            self.assertFalse(st_hero.can_basic_attack())
            st_hero.input(True, True, True, True, True, False, True, True, False)
            self.assertFalse(any((st_hero.attacking1, st_hero.attacking2, st_hero.attacking3, st_hero.basic_attacking, st_hero.running)))

            # 9. MAX_ABILITY_ITEMS == 2 cap in EquippedItem & PlayerSelector
            eq = heroes.EquippedItem(heroes.items)
            for _ in range(10):
                eq.populate_random_items(4)
                ab_cnt = sum(1 for it in eq.item if it.is_ability_item())
                self.assertLessEqual(ab_cnt, global_vars.MAX_ABILITY_ITEMS)

            sels = [heroes.PlayerSelector(it.image, (100, 100), it, small=True) for it in heroes.items]
            passive_idxs = [i for i, it in enumerate(heroes.items) if it.is_ability_item()]
            normal_idx = next(i for i, it in enumerate(heroes.items) if not it.is_ability_item())
            for pi in passive_idxs[:3]:
                sels[pi].update(sels[pi].decor_rect.center, (True, False, False), sels, max_selected=4)
            self.assertEqual(sum(1 for s in sels if s.selected), 2)
            sels[normal_idx].update(sels[normal_idx].decor_rect.center, (True, False, False), sels, max_selected=4)
            self.assertTrue(sels[normal_idx].selected)

            # 10. Optional Universal Short Dash & keybind backward compatibility
            dash_hero = heroes.Fire_Wizard(1, [])
            x0 = dash_hero.x_pos
            global_vars.ENABLE_UNIVERSAL_DASH = False
            self.assertFalse(dash_hero.try_universal_dash())
            global_vars.ENABLE_UNIVERSAL_DASH = True
            dash_hero.facing_right = True
            self.assertTrue(dash_hero.try_universal_dash())
            self.assertAlmostEqual(dash_hero.x_pos, x0 + 70.0, places=2)
            self.assertFalse(dash_hero.try_universal_dash())
            clock_ms[0] += 4600
            self.assertTrue(dash_hero.try_universal_dash())
            global_vars.ENABLE_UNIVERSAL_DASH = False

            kb = key.read_settings()
            self.assertIn("dash_p1", kb)
            self.assertIn("active_item_2_p2", kb)
            self.assertEqual(list(kb.keys())[:18], list(key.data.keys())[:18])

            # 11. Campaign session stars (0 when guest, 1/2/3 on clear) + ForestRangerEnemy ranged archer
            import tempfile as _tempfile
            from unittest.mock import patch as _patch
            from enemy import ForestRangerEnemy
            old_stars = dict(getattr(global_vars, "campaign_level_stars", {}))
            with _tempfile.TemporaryDirectory() as _td:
                tmp_prog = os.path.join(_td, "campaign_progress.json")
                try:
                    with _patch.object(campaign.campaign_progress, "_resolve_progress_path", return_value=tmp_prog):
                        global_vars.campaign_level_stars = {}
                        c_view = campaign.CampaignLevelSelectView()
                        self.assertEqual(c_view.get_tiles()[0].stars, 0)
                        campaign.record_campaign_level_clear(1, "EASY")
                        self.assertEqual(campaign.get_earned_level_stars(1), 1)
                        campaign.record_campaign_level_clear(1, "HARD")
                        self.assertEqual(campaign.get_earned_level_stars(1), 3)
                finally:
                    global_vars.campaign_level_stars = old_stars
            global_vars.campaign_difficulty = "NORMAL"

            wm_easy = WaveManager(1, dash_hero, global_vars.width, global_vars.DEFAULT_Y_POS, difficulty="EASY")
            wm_norm = WaveManager(1, dash_hero, global_vars.width, global_vars.DEFAULT_Y_POS, difficulty="NORMAL")
            wm_hard = WaveManager(1, dash_hero, global_vars.width, global_vars.DEFAULT_Y_POS, difficulty="HARD")
            self.assertLess(wm_easy.total_level_enemies, wm_norm.total_level_enemies)
            self.assertGreater(wm_hard.total_level_enemies, wm_norm.total_level_enemies)
            self.assertTrue(any(e["cls"] is ForestRangerEnemy for w in wm_norm.waves for e in w))

            global_vars.attack_display.empty()
            ranger = ForestRangerEnemy(x=800, y=global_vars.DEFAULT_Y_POS, targets=[dash_hero])
            dash_hero.x_pos = 550
            ranger._spawn_melee_attack()
            arrows = list(global_vars.attack_display.sprites())
            self.assertEqual(len(arrows), 1)
            self.assertLess(arrows[0].speed, 0)  # fired left toward hero at x=550

    def test_12_special_mode_duration_and_active_gain(self):
        """Verify 20s Special duration, 20% active gain, Cheese, Summon share, Mana Essence, and HUD timer."""
        import pygame

        self.assertEqual(global_vars.MAX_SPECIAL, 200)
        self.assertEqual(global_vars.SPECIAL_DURATION_SECONDS, 20)
        self.assertAlmostEqual(global_vars.SPECIAL_ACTIVE_GAIN_MULT, 0.20, places=6)
        self.assertAlmostEqual(
            global_vars.MAX_SPECIAL / (global_vars.SPECIAL_DURATION * global_vars.FPS),
            20.0,
            places=6,
        )

        hero = heroes.Fire_Wizard(1, [])
        cheese_hero = heroes.Wanderer_Magician(2, [])
        cheese_hero.items = heroes.get_items_by_names(["Cheese", "Mana Essence"])
        cheese_hero.apply_item_bonuses()

        # 1. Base 20s drain & Cheese duration multiplier
        cheese_gain_mult = 1.0 + cheese_hero.special_increase
        cheese_dur_mult = 1.0 + cheese_hero.special_duration_per
        self.assertAlmostEqual(hero.max_special / (hero.get_special_drain() * global_vars.FPS), 20.0, places=5)
        self.assertAlmostEqual(
            cheese_hero.max_special / (cheese_hero.get_special_drain() * global_vars.FPS),
            20.0 * cheese_dur_mult,
            places=5,
        )

        # Simulate exact 1200 frames (20s at 60 FPS) of Special drain on base hero
        hero.special = float(hero.max_special)
        hero.special_active = True
        for _ in range(global_vars.SPECIAL_DURATION_SECONDS * global_vars.FPS - 1):
            hero.special -= hero.get_special_drain()
        self.assertGreater(hero.special, 0.0)
        hero.special -= hero.get_special_drain()
        self.assertLessEqual(hero.special, 1e-9)

        # 2. 100% gain when inactive vs 20% gain when special_active is True
        hero.special_active = False
        hero.special = 0.0
        hero.take_special(10.0)
        self.assertAlmostEqual(hero.special, 10.0, places=4)

        hero.special_active = True
        hero.special = 100.0
        hero.take_special(10.0)
        self.assertAlmostEqual(hero.special, 102.0, places=4)
        hero.special = hero.max_special - 1.0
        hero.take_special(50.0)
        self.assertAlmostEqual(hero.special, hero.max_special, places=4)

        # Negative amount (drain, if ever called) must not be attenuated to 20%
        hero.special = 50.0
        hero.take_special(-10.0)
        self.assertAlmostEqual(hero.special, 40.0, places=4)

        # 3. With Cheese + Mana Essence: Special gain scales by 0.20 * cheese_gain_mult; Mana Essence unaffected
        cheese_hero.special_active = False
        cheese_hero.special = 0.0
        mana_before = cheese_hero.mana
        cheese_hero.take_special(10.0)
        self.assertAlmostEqual(cheese_hero.special, 10.0 * cheese_gain_mult, places=4)
        self.assertAlmostEqual(cheese_hero.mana, mana_before, places=4)

        cheese_hero.special_active = True
        cheese_hero.special = 100.0
        cheese_hero._mana_essence_pool = 0.0
        dummy_frame = pygame.Surface((40, 40), pygame.SRCALPHA)
        atk_active = heroes.Attack_Display(
            x=0, y=0, frames=[dummy_frame], frame_duration=50, repeat_animation=1,
            speed=0, dmg=10.0, final_dmg=0, who_attacks=cheese_hero, who_attacked=[hero],
            moving=False, continuous_dmg=False, per_end_dmg=(False, False),
            disable_collide=True, is_basic_attack=False, add_mana=False,
        )
        atk_active._apply_damage(hero, 10.0)
        dealt = 10.0 * (1.0 + getattr(cheese_hero, "outgoing_damage_per", 0.0))
        self.assertAlmostEqual(
            cheese_hero.special,
            100.0 + dealt * global_vars.SPECIAL_MULTIPLIER * global_vars.SPECIAL_ACTIVE_GAIN_MULT * cheese_gain_mult,
            places=4,
        )
        self.assertAlmostEqual(cheese_hero._mana_essence_pool, dealt * cheese_hero.mana_refund, places=4)

        # 4. Summon special share respects owner's 20% active-mode multiplier
        sk_cfg = Skeleton.DEFAULT_CONFIG.merge(grants_owner_special_ratio=0.5)
        sk = SummonManager.spawn(Skeleton, hero, enemy_list=[cheese_hero], config=sk_cfg)
        hero.special_active = True
        hero.special = 100.0
        sk.take_special(20.0)
        self.assertAlmostEqual(hero.special, 100.0 + 20.0 * 0.5 * global_vars.SPECIAL_ACTIVE_GAIN_MULT, places=4)
        sk.despawn()

        # 5. HUD status-effect timer stays synced to 20s base / Cheese duration
        hero.special_active = True
        hero.special = float(hero.max_special)
        effs = hero.get_active_status_effects()
        sp_eff = next((e for e in effs if e.get("name") == "Special Mode"), None)
        self.assertIsNotNone(sp_eff)
        self.assertAlmostEqual(sp_eff["max_s"], 20.0, places=3)
        self.assertAlmostEqual(sp_eff["remaining_s"], 20.0, places=3)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(BaselineVerificationTests)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
