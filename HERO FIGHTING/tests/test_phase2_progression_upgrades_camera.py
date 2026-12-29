"""
Phase 2 verification suite:
  1. Level schema Phase 2 extensions + cumulative Hero/Item upgrade point math
  2. Persistent progressive unlocking (Unlock All ON vs OFF) + star recording
  3. Hero Upgrades (all 7 stats, Campaign caps, PvP untouched) + Item Forge (positive-only scaling)
  4. Mathematical UI Non-Overlap Suite for all dynamic slot counts 1..10 + Campaign HUD bars
  5. Lazy-loaded CampaignBackgroundManager (all 5 modes + LRU cache + wide parallax)
  6. Wide-arena (2560px) WaveManager, Platforms, Enemy arena bounds, and Fire Wizard clamp
"""

import os
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("HERO_FIGHTING_WINDOWED", "1")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import pygame

import campaign_level_data as cld
import global_vars
import heroes
import campaign_progress
import campaign_upgrades
from campaign_bg import CampaignBackgroundManager
import wave_manager


class TestPhase2ProgressionUpgradesCamera(unittest.TestCase):
    def test_01_cumulative_upgrade_points_and_wide_level_schema(self):
        levels = {
            1: cld.normalize_level_data({"id": 1, "hero_upgrade_points_gain": 0, "item_upgrade_points_gain": 0}),
            2: cld.normalize_level_data({"id": 2, "hero_upgrade_points_gain": 1, "item_upgrade_points_gain": 1}),
            3: cld.normalize_level_data({
                "id": 3,
                "arena_width": 2560,
                "parallax_speed": 0.45,
                "max_item_slots": 8,
                "hero_upgrade_points_gain": 1,
                "item_upgrade_points_gain": 2,
                "hero_spawn": {"x": 2100, "y": cld.GROUND_Y},
                "waves": [{"name": "W1", "reward": "auto", "enemies": [{"type": "CrystalMauler", "x": 2400}]}],
            }),
        }

        self.assertEqual(cld.compute_cumulative_upgrade_points(1, levels)["hero_points"], 0)
        self.assertEqual(cld.compute_cumulative_upgrade_points(2, levels)["hero_points"], 1)
        p3 = cld.compute_cumulative_upgrade_points(3, levels)
        self.assertEqual(p3["hero_points"], 2)
        self.assertEqual(p3["item_points"], 3)
        self.assertEqual(levels[3]["hero_spawn"]["x"], 2100)
        self.assertEqual(levels[3]["max_item_slots"], 8)

        issues = cld.validate_level_data(levels[3])
        self.assertFalse(any("outside arena bounds" in i["message"] for i in issues), issues)

    def test_02_progressive_unlocking_and_toggle(self):
        orig_unlock_all = global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS
        orig_logged = global_vars.logged_in
        orig_user = global_vars.username
        orig_stars = dict(getattr(global_vars, "campaign_level_stars", {}) or {})
        try:
            global_vars.logged_in = False
            global_vars.username = None
            global_vars.campaign_level_stars = {}

            with tempfile.TemporaryDirectory() as td:
                pfile = os.path.join(td, "campaign_progress.json")

                # When Unlock All = OFF, only Level 1 is unlocked initially
                global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = False
                self.assertTrue(campaign_progress.is_level_unlocked(1, [1, 2, 3], progress_path=pfile))
                self.assertFalse(campaign_progress.is_level_unlocked(2, [1, 2, 3], progress_path=pfile))
                self.assertFalse(campaign_progress.is_level_unlocked(3, [1, 2, 3], progress_path=pfile))

                # Completing Level 1 on Easy unlocks Level 2 and persists 1 star
                campaign_progress.record_level_clear(1, "EASY", next_level_id=2, progress_path=pfile)
                self.assertTrue(campaign_progress.is_level_unlocked(2, [1, 2, 3], progress_path=pfile))
                self.assertFalse(campaign_progress.is_level_unlocked(3, [1, 2, 3], progress_path=pfile))
                self.assertEqual(campaign_progress.get_earned_stars(1, progress_path=pfile), 1)

                # Completing Level 1 on Hard upgrades stars to 3
                campaign_progress.record_level_clear(1, "HARD", next_level_id=2, progress_path=pfile)
                self.assertEqual(campaign_progress.get_earned_stars(1, progress_path=pfile), 3)

                # Toggling Unlock All = ON opens every level while keeping points intact
                global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = True
                self.assertTrue(campaign_progress.is_level_unlocked(3, [1, 2, 3], progress_path=pfile))

                # Full loadout persistence (hero name + equipped items + upgrade allocations)
                campaign_progress.save_loadout(
                    "Phantom_Assassin",
                    ["Burning Fury", "Machete", "Spirit Feather"],
                    {"max_hp": 3, "attack_dmg": 2},
                    {"Burning Fury": 4, "Machete": 2},
                    progress_path=pfile,
                )
                loaded_lo = campaign_progress.get_saved_loadout(progress_path=pfile)
                self.assertEqual(loaded_lo["hero_name"], "Phantom_Assassin")
                self.assertEqual(loaded_lo["equipped_items"], ["Burning Fury", "Machete", "Spirit Feather"])
                self.assertEqual(loaded_lo["hero_upgrades"], {"max_hp": 3, "attack_dmg": 2})
                self.assertEqual(loaded_lo["item_upgrades"], {"Burning Fury": 4, "Machete": 2})
        finally:
            global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = orig_unlock_all
            global_vars.logged_in = orig_logged
            global_vars.username = orig_user
            global_vars.campaign_level_stars = orig_stars

    def test_03_hero_stat_upgrades_and_pvp_isolation(self):
        base_hero = heroes.Fire_Wizard(global_vars.PLAYER_1, [])
        base_hero.is_campaign = False
        base_hero.apply_item_bonuses()

        upg_hero = heroes.Fire_Wizard(global_vars.PLAYER_1, [])
        upg_hero.is_campaign = True
        upg_hero.apply_item_bonuses()
        alloc = {
            "max_hp": 2,       # Strength
            "attack_dmg": 2,   # Agility
            "spell_power": 3,  # Spell Power (+6%/pt -> +18%)
            "mana_regen": 2,   # Intelligence
            "speed_as": 2,     # Attack
            "defense": 10,     # Defense (+1.5%/pt -> +15%)
            "special_cdr": 2,  # Speed
        }
        campaign_upgrades.apply_campaign_hero_upgrades(upg_hero, alloc)

        by_id = {s["id"]: s["effects"] for s in campaign_upgrades.get_hero_stat_definitions()}
        str_step = float(by_id["max_hp"].get("str_flat", by_id["max_hp"].get("str", 0.0)))
        agi_step = float(by_id["attack_dmg"].get("agi_flat", by_id["attack_dmg"].get("agi", 0.0)))
        int_step = float(by_id["mana_regen"].get("int_flat", by_id["mana_regen"].get("int", 0.0)))
        sp_step = float(by_id["spell_power"].get("spell_power_per", 0.0))
        self.assertAlmostEqual(upg_hero.strength, base_hero.strength + 2.0 * str_step, places=4)
        self.assertAlmostEqual(upg_hero.agility, base_hero.agility + 2.0 * agi_step, places=4)
        self.assertAlmostEqual(upg_hero.intelligence, base_hero.intelligence + 2.0 * int_step, places=4)
        self.assertGreater(upg_hero.max_health, base_hero.max_health)
        self.assertGreater(upg_hero.basic_attack_damage, base_hero.basic_attack_damage)
        self.assertAlmostEqual(upg_hero.spell_power, 3.0 * sp_step, places=4)
        self.assertGreater(upg_hero.attacks[0].damage, base_hero.attacks[0].damage)
        self.assertGreater(upg_hero.max_mana, base_hero.max_mana)
        self.assertGreater(upg_hero.mana_regen, base_hero.mana_regen)
        self.assertGreater(upg_hero.speed, base_hero.speed)
        self.assertGreater(upg_hero.attack_speed, base_hero.attack_speed)

        # Verify artificial Campaign caps are removed while anti-immortality DR guardrail (<= 85%) holds
        by_name = {it.name: it for it in heroes.items}
        tank_upg = heroes.Fire_Knight(global_vars.PLAYER_1, [])
        tank_upg.is_campaign = True
        tank_upg.items = [
            campaign_upgrades.clone_and_upgrade_item(by_name[n], 10)
            for n in ("Tough Stone", "Crimson Hearthstone", "Wrench of Protection")
        ]
        tank_upg.apply_item_bonuses()
        campaign_upgrades.apply_campaign_hero_upgrades(tank_upg, {"defense": 15})
        self.assertGreater(tank_upg.damage_reduce, 0.40)
        self.assertAlmostEqual(tank_upg.damage_reduce, 0.525, places=4)
        campaign_upgrades.apply_campaign_hero_upgrades(tank_upg, {}, level_bonuses={"dmg_reduce_per": 1.5})
        self.assertLessEqual(tank_upg.damage_reduce, 0.85 + 1e-6)

        pa_upg = heroes.Phantom_Assassin(global_vars.PLAYER_1, [])
        pa_upg.is_campaign = True
        pa_upg.items = [
            campaign_upgrades.clone_and_upgrade_item(by_name[n], 10)
            for n in ("Machete", "Undead Marrow", "Enchanted Bracelet", "Azure Myststone")
        ]
        pa_upg.apply_item_bonuses()
        campaign_upgrades.apply_campaign_hero_upgrades(pa_upg, {}, level_bonuses={"atk_speed_flat": 400.0})
        self.assertGreater(pa_upg.crit_damage, 2.00)
        self.assertAlmostEqual(pa_upg.crit_damage, 2.275, places=4)
        self.assertGreater(pa_upg.lifesteal, 0.32)
        self.assertAlmostEqual(pa_upg.lifesteal, 0.33, places=4)
        self.assertGreater(pa_upg.spell_lifesteal, 0.28)
        self.assertAlmostEqual(pa_upg.spell_lifesteal, 0.345, places=4)
        self.assertGreater(pa_upg.attack_speed, 480.0)
        self.assertLessEqual(pa_upg.attack_speed, global_vars.MAX_ATTACK_SPEED)

        # Ensure standard PvP Fire_Wizard remains completely untouched
        pvp_check = heroes.Fire_Wizard(global_vars.PLAYER_1, [])
        pvp_check.apply_item_bonuses()
        self.assertEqual(pvp_check.max_health, base_hero.max_health)
        self.assertEqual(pvp_check.strength, base_hero.strength)
        self.assertEqual(pvp_check.spell_power, base_hero.spell_power)

    def test_04_item_forge_scales_positive_only_and_never_worsens_drawbacks(self):
        by_name = {it.name: it for it in heroes.items}

        # Tough Stone has +dmg_reduce_per (0.12), +hp_flat (6.0), -move_speed_per (-0.10)
        ts_base = by_name["Tough Stone"]
        orig_info = dict(ts_base.info)
        ts_up = campaign_upgrades.clone_and_upgrade_item(ts_base, rank=3)
        self.assertGreater(ts_up.info["dmg_reduce_per"], ts_base.info["dmg_reduce_per"])
        self.assertGreater(ts_up.info["hp_flat"], ts_base.info["hp_flat"])
        self.assertEqual(ts_up.info["move_speed_per"], -0.10)  # drawback untouched!
        self.assertEqual(ts_base.info, orig_info)               # template unmutated!
        self.assertEqual(ts_up.name, "Tough Stone +3")

        # Mysterious Mushroom has +outgoing_damage_per (0.25) and drawback +dmg_increase_per (0.14)
        mm_base = by_name["Mysterious Mushroom"]
        mm_up = campaign_upgrades.clone_and_upgrade_item(mm_base, rank=4)
        self.assertGreater(mm_up.info["outgoing_damage_per"], mm_base.info["outgoing_damage_per"])
        self.assertEqual(mm_up.info["dmg_increase_per"], mm_base.info["dmg_increase_per"])

        # Passive item forging: Ancient Elixir (revive HP + CD reduction), Burning Fury (flame dmg + CD),
        # Unbound Shackle (duration locked at 1.5s while CD drops), Wrench (shield cap scales), Titan's Fang (boss cap scales)
        ae_base = by_name["Ancient Elixir"]
        ae_up = campaign_upgrades.clone_and_upgrade_item(ae_base, rank=4)
        self.assertEqual(ae_up.info["immortality"], 1.0)
        self.assertGreater(ae_up.info["mana_flat"], ae_base.info["mana_flat"])
        self.assertLess(ae_up.cooldown, ae_base.cooldown)
        self.assertGreater(ae_up.forge_revive_hp_ratio, 0.35)

        f_cfg = campaign_upgrades.get_item_forge_config()
        core_step = float(f_cfg.get("bonus_scale_per_rank", 0.06))
        cd_step = float(f_cfg.get("cooldown_reduce_per_rank", 0.02))

        bf_base = by_name["Burning Fury"]
        bf_up = campaign_upgrades.clone_and_upgrade_item(bf_base, rank=6)
        self.assertLess(bf_up.cooldown, bf_base.cooldown)
        self.assertAlmostEqual(bf_up.forge_flame_dmg_mult, 1.0 + 6 * core_step, places=4)

        us_base = by_name["Unbound Shackle"]
        us_up = campaign_upgrades.clone_and_upgrade_item(us_base, rank=6)
        self.assertAlmostEqual(us_up.info["unbound_shackle"], 1.5, places=4)
        self.assertLess(us_up.cooldown, us_base.cooldown)

        tf_base = by_name["Titan's Fang"]
        tf_up = campaign_upgrades.clone_and_upgrade_item(tf_base, rank=6)
        self.assertGreater(tf_up.forge_titans_boss_cap, 10.0)

        # Forged descriptions update numbers with {{forge_up|...}}, keep drawbacks/constants plain,
        # and Item tooltips render cleanly with hashable cache keys
        self.assertEqual(int(f_cfg.get("default_max_rank", 0)), 10)

        bf_dmg = round(18.0 * (1.0 + 6 * core_step), 1)
        bf_cd = round(max(1.0, bf_base.cooldown * max(0.50, 1.0 - 6 * cd_step)), 1)
        wb_cap = round(18.0 * (1.0 + 4 * core_step), 1)
        ae_rev = int(round(min(0.60, 0.35 + 4 * 0.02) * 100))
        ae_cd = round(max(1.0, ae_base.cooldown * max(0.50, 1.0 - 4 * cd_step)), 1)
        us_cd = round(max(1.0, us_base.cooldown * max(0.50, 1.0 - 6 * cd_step)), 1)
        ub_del = round(max(3.0, 6.0 * max(0.50, 1.0 - 4 * cd_step)), 1)

        self.assertIn(f"{{{{forge_up|{bf_dmg:g}}}}}", bf_up.description)
        self.assertIn(f"{{{{forge_up|{bf_cd:g}s}}}}", bf_up.description)
        self.assertIn("4 flame pillars", bf_up.description)
        self.assertIn(f"{{{{forge_up|{ae_rev}%}}}}", ae_up.description)
        self.assertIn(f"{{{{forge_up|{ae_cd:g}s}}}}", ae_up.description)
        self.assertIn("1.5s while dealing 0% damage", us_up.description)
        self.assertIn(f"{{{{forge_up|{us_cd:g}s}}}}", us_up.description)
        self.assertIn("lowers movement speed by 10%", ts_up.description)
        self.assertIn("damage taken by 14%", mm_up.description)
        self.assertNotIn("{{forge_up|", bf_base.description)
        self.assertNotIn("{{forge_up|", bf_base.base_description)

        # Max +10 forge scaling checks
        bf_10 = campaign_upgrades.clone_and_upgrade_item(bf_base, rank=10)
        ae_10 = campaign_upgrades.clone_and_upgrade_item(ae_base, rank=10)
        tf_10 = campaign_upgrades.clone_and_upgrade_item(tf_base, rank=10)
        self.assertAlmostEqual(bf_10.forge_flame_dmg_mult, 1.6, places=4)
        self.assertAlmostEqual(ae_10.forge_revive_hp_ratio, 0.55, places=4)
        self.assertAlmostEqual(tf_10.forge_titans_boss_cap, 14.0, places=2)

        wb_up = campaign_upgrades.clone_and_upgrade_item(by_name["Wrench of Protection"], rank=4)
        ub_up = campaign_upgrades.clone_and_upgrade_item(by_name["Unwavering Banner"], rank=4)
        mc_up = campaign_upgrades.clone_and_upgrade_item(by_name["Machete"], rank=3)
        for forged_it in (bf_up, ae_up, us_up, ts_up, mm_up, tf_up, wb_up, ub_up, mc_up):
            tstats = forged_it.generate_tooltip_stats(include_live_cd=False)
            self.assertIsInstance(tstats, dict)
            # Hashable check + live tooltip build/draw without error
            forged_it.update((640, 360))
            tstats_live = forged_it.generate_tooltip_stats(include_live_cd=True)
            self.assertIsInstance(tuple(tstats_live.items()), tuple)

        self.assertIsInstance(mc_up.generate_tooltip_stats()["Critical Chance"], tuple)
        self.assertIsInstance(mc_up.generate_tooltip_stats()["Critical Chance"][0], tuple)
        self.assertIn(f"{{{{forge_up|{wb_cap:g}}}}}", wb_up.description)
        self.assertIn(f"{{{{forge_up|{ub_del:g}s}}}}", ub_up.description)

        # Centralized shared upgrade point pool between Hero Stats & Item Forge + hover helper
        panel = campaign_upgrades.CampaignUpgradesPanel(
            total_points=10,
            max_item_rank=6,
            max_slots=8,
            initial_hero_alloc={"max_hp": 6},
            initial_item_alloc={"Old Axe": 6},  # must clamp to remaining 4!
            new_points_earned=2,
        )
        self.assertEqual(panel.hero_points_spent, 6)
        self.assertEqual(panel.item_points_spent, 4)
        self.assertEqual(panel.points_remaining, 0)
        panel.active_tab = "item"
        cards = panel._compute_item_cards([bf_base, mc_up])
        hov = panel.get_hovered_item(cards[0][3].center, [bf_base, mc_up])
        self.assertIsNotNone(hov)
        self.assertEqual(hov[0].base_name, "Burning Fury")

    def test_05_ui_non_overlap_for_all_slot_counts_1_to_10(self):
        # Reference surrounding UI rects in campaign_hero_select (1280x720)
        hero_portrait_deselect_zone = pygame.Rect(0, 580, 130, 140)
        start_button_rect = pygame.Rect(556, 629, 170, 40)
        hero_grid_upper_row = pygame.Rect(720, 478, 560, 242)
        diff_buttons_zone = pygame.Rect(740, 104, 520, 34)
        item_picker_zone = pygame.Rect(45, 143, 510, 360)
        pagination_zone = pygame.Rect(200, 540, 220, 40)

        up_rect = campaign_upgrades.HERO_SELECT_UPGRADE_PANEL_RECT
        tray_rect = campaign_upgrades.HERO_SELECT_SLOT_TRAY_RECT
        for obstacle in (diff_buttons_zone, item_picker_zone, hero_grid_upper_row, tray_rect):
            self.assertFalse(up_rect.colliderect(obstacle), f"Upgrade panel overlaps {obstacle}")

        for obstacle in (hero_portrait_deselect_zone, pagination_zone, start_button_rect, hero_grid_upper_row, up_rect):
            self.assertFalse(tray_rect.colliderect(obstacle), f"Slot tray overlaps {obstacle}")

        for max_slots in range(1, 11):
            slot_rects = campaign_upgrades.compute_hero_select_slot_rects(max_slots)
            self.assertEqual(len(slot_rects), max_slots)
            for i, r in enumerate(slot_rects):
                self.assertTrue(tray_rect.contains(r), f"Slot {i}/{max_slots} outside tray: {r}")
                for j in range(i + 1, len(slot_rects)):
                    self.assertFalse(r.colliderect(slot_rects[j]), f"Slots {i}&{j} overlap for N={max_slots}")

        # In-game HUD bounds (1280x720) — also verified clear of attack_stats & attribute_stats rows!
        hud_bounds = campaign_upgrades.INGAME_ITEM_HUD_BOUNDS
        portrait_rect = pygame.Rect(32, 32, 86, 86)
        attack_stats_rect = pygame.Rect(135, 14, 240, 24)
        attribute_stats_rect = pygame.Rect(135, 44, 210, 24)
        special_bar_rect = pygame.Rect(95, 120, 210, 20)
        boss_hp_panel_rect = pygame.Rect(392, 110, 496, 80)
        center_banner_rect = pygame.Rect(480, 16, 320, 96)
        for obstacle in (portrait_rect, attack_stats_rect, attribute_stats_rect, special_bar_rect, boss_hp_panel_rect, center_banner_rect):
            self.assertFalse(hud_bounds.colliderect(obstacle), f"In-game item bounds overlap {obstacle}")

        for count in range(1, 11):
            centers = campaign_upgrades.compute_ingame_item_centers(count)
            self.assertEqual(len(centers), count)
            icon_rects = [pygame.Rect(cx - 13, cy - 13, 26, 26) for cx, cy in centers]
            for i, ir in enumerate(icon_rects):
                self.assertTrue(hud_bounds.contains(ir), f"HUD item {i}/{count} outside bounds: {ir}")
                for j in range(i + 1, len(icon_rects)):
                    self.assertFalse(ir.colliderect(icon_rects[j]), f"HUD items {i}&{j} overlap for N={count}")

        # Verify Campaign HP/Mana bar width clamp stays left of Boss HP panel (x=392)
        tank_hero = heroes.Crystal_Mauler if hasattr(heroes, "Crystal_Mauler") else heroes.Fire_Knight(global_vars.PLAYER_1, [])
        if callable(tank_hero) and not hasattr(tank_hero, "is_campaign"):
            tank_hero = tank_hero(global_vars.PLAYER_1, [])
        tank_hero.is_campaign = True
        tank_hero.max_health = 900.0
        tank_hero.health = 900.0
        tank_hero.max_mana = 900.0
        tank_hero.mana = 900.0
        tank_hero.white_health_p1 = 900.0
        tank_hero.white_mana_p1 = 900.0
        tank_hero.player_status(900.0, 900.0, 100.0)
        self.assertLess(tank_hero.hp_decor_p1.right, 392)
        self.assertLess(tank_hero.mana_decor_p1.right, 392)

    def test_06_lazy_background_manager_all_5_modes_and_wide_parallax(self):
        mgr = CampaignBackgroundManager(max_cache=3)
        samples = {
            "animate_bg": next(k for k, v in cld.BACKGROUND_CATALOG.items() if v.get("mode") == "animate_bg"),
            "frames": next(k for k, v in cld.BACKGROUND_CATALOG.items() if v.get("mode") == "frames"),
            "gif": next(k for k, v in cld.BACKGROUND_CATALOG.items() if v.get("mode") == "gif"),
            "static": next(k for k, v in cld.BACKGROUND_CATALOG.items() if v.get("mode") == "static"),
            "parallax": next(k for k, v in cld.BACKGROUND_CATALOG.items() if v.get("mode") == "parallax"),
        }
        surf = pygame.Surface((1280, 720))
        for mode_name, bg_id in samples.items():
            surf.fill((0, 0, 0))
            mgr.draw(surf, bg_id, camera_x=0.0, arena_width=2560, parallax_speed=0.4)
            mgr.draw(surf, bg_id, camera_x=640.0, arena_width=2560, parallax_speed=0.4)
            self.assertLessEqual(len(mgr._cache), 3, f"LRU cap exceeded on {mode_name}")

        mgr.clear_cache()
        self.assertEqual(len(mgr._cache), 0)

    def test_07_wide_arena_wave_manager_and_platforms_no_double_scaling(self):
        wide_lvl = cld.normalize_level_data({
            "id": 9901,
            "arena_width": 2560,
            "max_item_slots": 7,
            "hero_upgrade_points_gain": 2,
            "level_enemy_mults": {"hp": 1.25, "dmg": 1.10, "speed": 1.0},
            "platforms": [
                {"x": 2100, "y": cld.GROUND_Y - 100, "width": 220, "height": 18, "platform_type": "pass_through"},
            ],
            "waves": [
                {"name": "Far Edge", "reward": "auto", "enemies": [
                    {"type": "CrystalMauler", "x": 2400, "delay": 0},
                ]},
            ],
        })
        lid = wave_manager.register_temp_level(wide_lvl)
        try:
            plats = wave_manager.build_level_platforms(lid, screen_w=2560, ground_y=cld.GROUND_Y)
            self.assertEqual(plats[0]["x"], 2100)
            self.assertEqual(plats[0]["width"], 220)

            hero = heroes.Fire_Wizard(global_vars.PLAYER_1, [])
            hero.is_campaign = True
            hero.limit_movement_right = 2560
            wm = wave_manager.WaveManager(level=lid, hero=hero, screen_width=2560, ground_y=cld.GROUND_Y, difficulty="NORMAL")
            self.assertEqual(len(wm._spawn_queue), 1)
            enemy_obj = wm._spawn_queue[0][1]
            self.assertAlmostEqual(enemy_obj.x_pos, 2400.0, places=2)
            self.assertAlmostEqual(enemy_obj.arena_width, 2560.0, places=2)
        finally:
            wave_manager.unregister_temp_level(lid)

    def test_08_slow_burn_vfx_cleanup_on_enemy_death(self):
        import enemy
        from unittest.mock import patch

        global_vars.attack_display.empty()
        hero = heroes.Fire_Wizard(global_vars.PLAYER_1, [])
        hero.is_campaign = True
        clock_ms = [50_000]

        with patch("pygame.time.get_ticks", side_effect=lambda: clock_ms[0]):
            # Case A: Enemy killed directly while burning -> Slow Burn VFX clears immediately
            mob1 = enemy.ENEMY_REGISTRY["GreenSlime"](x=600, y=global_vars.DEFAULT_Y_POS, targets=[hero])
            mob1.add_slow_burn_stack(12.0, hero, now_ms=clock_ms[0])
            self.assertIsNotNone(mob1._slow_burn_vfx)
            self.assertTrue(mob1._slow_burn_vfx.alive())
            mob1.take_damage(9999.0, enemy=hero)
            mob1.update()
            self.assertTrue(mob1.is_dead())
            self.assertIsNone(mob1._slow_burn_vfx)
            self.assertEqual(mob1._slow_burn_stacks, [])
            global_vars.attack_display.update()
            self.assertEqual(len(global_vars.attack_display), 0)

            # Case B: Enemy dies from a Slow Burn DoT tick -> VFX cleans up immediately on that tick
            mob2 = enemy.ENEMY_REGISTRY["GreenSlime"](x=650, y=global_vars.DEFAULT_Y_POS, targets=[hero])
            mob2.health = 2.0
            mob2.add_slow_burn_stack(20.0, hero, now_ms=clock_ms[0])
            self.assertIsNotNone(mob2._slow_burn_vfx)
            self.assertTrue(mob2._slow_burn_vfx.alive())
            clock_ms[0] += 400
            mob2.update()
            self.assertTrue(mob2.is_dead())
            self.assertIsNone(mob2._slow_burn_vfx)
            self.assertEqual(mob2._slow_burn_stacks, [])
            global_vars.attack_display.update()
            self.assertEqual(len(global_vars.attack_display), 0)

    def test_09_star_economy_and_persistent_cleared_level_progression(self):
        import campaign

        orig_unlock_all = global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS
        orig_logged = global_vars.logged_in
        orig_user = global_vars.username
        orig_stars = dict(getattr(global_vars, "campaign_level_stars", {}) or {})
        try:
            global_vars.logged_in = False
            global_vars.username = None
            global_vars.campaign_level_stars = {}
            levels_map = wave_manager.CAMPAIGN_LEVELS

            # 1 & 2: Fresh profile (Unlock All = False) + Star point upgrades on re-clear
            with tempfile.TemporaryDirectory() as td:
                pfile = os.path.join(td, "campaign_progress.json")
                global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = False
                b1 = campaign_progress.get_effective_progression_budget(1, levels_map, progress_path=pfile)
                self.assertEqual(b1["total_points"], 0)
                self.assertEqual(b1["max_item_slots"], 4)
                self.assertEqual(b1["max_ability_items"], 2)
                self.assertEqual(b1["max_item_upgrade_rank"], 2)
                self.assertEqual(b1["remaining_star_points"], 3)

                campaign_progress.record_level_clear(1, "EASY", next_level_id=2, progress_path=pfile)
                self.assertEqual(
                    campaign_progress.get_effective_progression_budget(1, levels_map, progress_path=pfile)["total_points"],
                    1,
                )
                campaign_progress.record_level_clear(1, "NORMAL", next_level_id=2, progress_path=pfile)
                self.assertEqual(
                    campaign_progress.get_effective_progression_budget(1, levels_map, progress_path=pfile)["total_points"],
                    2,
                )
                campaign_progress.record_level_clear(1, "HARD", next_level_id=2, progress_path=pfile)
                self.assertEqual(
                    campaign_progress.get_effective_progression_budget(1, levels_map, progress_path=pfile)["total_points"],
                    3,
                )

            # 3: Clear Levels 1..8 on Normal -> keep all 4 caps (L9) & 16 pts when replaying Level 1
            with tempfile.TemporaryDirectory() as td2:
                pfile2 = os.path.join(td2, "campaign_progress.json")
                global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = False
                global_vars.campaign_level_stars = {}
                for lid in range(1, 9):
                    campaign_progress.record_level_clear(lid, "NORMAL", next_level_id=lid + 1, progress_path=pfile2)

                rep1 = campaign_progress.get_effective_progression_budget(1, levels_map, progress_path=pfile2)
                self.assertEqual(rep1["total_points"], 16)
                self.assertEqual(rep1["max_item_slots"], 5)
                self.assertEqual(rep1["max_ability_items"], 2)
                self.assertEqual(rep1["max_item_upgrade_rank"], 3)
                self.assertEqual(rep1["remaining_star_points"], 1)
                self.assertTrue(rep1["cleared"])

                # Clearing Level 1 on Hard adds only the +1 star delta (16 -> 17)
                campaign_progress.record_level_clear(1, "HARD", next_level_id=2, progress_path=pfile2)
                rep1_h = campaign_progress.get_effective_progression_budget(1, levels_map, progress_path=pfile2)
                self.assertEqual(rep1_h["total_points"], 17)
                self.assertEqual(rep1_h["remaining_star_points"], 0)

            # 4: Unlock All = True respects earned Easy pts for already-unlocked L1..L6 while allowing dev jump to L40
            with tempfile.TemporaryDirectory() as td3:
                pfile3 = os.path.join(td3, "campaign_progress.json")
                global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = True
                global_vars.campaign_level_stars = {}
                for lid in range(1, 6):
                    campaign_progress.record_level_clear(lid, "EASY", next_level_id=lid + 1, progress_path=pfile3)

                b6 = campaign_progress.get_effective_progression_budget(6, levels_map, progress_path=pfile3)
                self.assertEqual(b6["total_points"], 5)
                b40 = campaign_progress.get_effective_progression_budget(40, levels_map, progress_path=pfile3)
                self.assertEqual(b40["total_points"], 78)
                self.assertEqual(b40["max_item_slots"], 8)
                self.assertEqual(b40["max_ability_items"], 3)
                self.assertEqual(b40["max_item_upgrade_rank"], 10)
                b1_after = campaign_progress.get_effective_progression_budget(1, levels_map, progress_path=pfile3)
                self.assertEqual(b1_after["total_points"], 5)

            # 5: CampaignLevelTile + CampaignLevelTooltip headless render with progression_budget
            tile = campaign.CampaignLevelTile(1, levels_map[1], (200, 160), unlocked=True, levels_dict=levels_map)
            surf = pygame.Surface((1280, 720))
            tile.draw(surf, hovered=True)
            tile.tooltip.draw(surf, tile.union_rect)
            self.assertGreater(tile.tooltip.surface.get_width(), 200)
            self.assertGreater(tile.tooltip.surface.get_height(), 150)
        finally:
            global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = orig_unlock_all
            global_vars.logged_in = orig_logged
            global_vars.username = orig_user
            global_vars.campaign_level_stars = orig_stars

    def test_10_all_9_heroes_campaign_uncapped_and_combat_stability(self):
        import enemy

        all_hero_classes = (
            heroes.Fire_Wizard,
            heroes.Wanderer_Magician,
            heroes.Fire_Knight,
            heroes.Wind_Hashashin,
            heroes.Water_Princess,
            heroes.Forest_Ranger,
            heroes.Yurei,
            heroes.Phantom_Assassin,
            heroes.Chthulu,
        )
        by_name = {it.name: it for it in heroes.items}
        orig_hero1 = getattr(heroes, "hero1", None)
        orig_hero1_group = getattr(heroes, "hero1_group", None)

        try:
            for cls in all_hero_classes:
                name = cls.__name__
                global_vars.attack_display.empty()

                # 1. PvP baseline (is_campaign = False)
                base_h = cls(global_vars.PLAYER_1, [])
                base_h.is_campaign = False
                base_h.apply_item_bonuses()
                base_skill_dmgs = [float(a.damage) for a in base_h.attacks[:4]]

                # 2. Uncapped Campaign Tank/DR + 85% anti-immortality guardrail
                dr_h = cls(global_vars.PLAYER_1, [])
                dr_h.is_campaign = True
                dr_h.items = [
                    campaign_upgrades.clone_and_upgrade_item(by_name[n], 10)
                    for n in ("Tough Stone", "Crimson Hearthstone", "Wrench of Protection")
                ]
                dr_h.apply_item_bonuses()
                campaign_upgrades.apply_campaign_hero_upgrades(dr_h, {"defense": 15})
                self.assertGreater(dr_h.damage_reduce, 0.40, name)
                self.assertAlmostEqual(dr_h.damage_reduce, 0.525, places=4, msg=name)
                campaign_upgrades.apply_campaign_hero_upgrades(dr_h, {}, level_bonuses={"dmg_reduce_per": 1.5})
                self.assertLessEqual(dr_h.damage_reduce, 0.85 + 1e-6, name)

                # 3. Uncapped Campaign Offense/Sustain/Spell Power + Live 30-frame Campaign tick
                off_h = cls(global_vars.PLAYER_1, [])
                off_h.is_campaign = True
                off_h.items = [
                    campaign_upgrades.clone_and_upgrade_item(by_name[n], 10)
                    for n in ("Machete", "Undead Marrow", "Enchanted Bracelet", "Azure Myststone", "Crimson Crystal")
                ]
                off_h.apply_item_bonuses()
                campaign_upgrades.apply_campaign_hero_upgrades(
                    off_h,
                    {"max_hp": 5, "attack_dmg": 5, "spell_power": 5, "mana_regen": 5},
                    level_bonuses={"atk_speed_flat": 500.0},
                )
                self.assertGreaterEqual(off_h.crit_damage, 1.425 - 1e-4, name)
                if cls is heroes.Phantom_Assassin:
                    self.assertGreater(off_h.crit_damage, 2.00)
                self.assertGreaterEqual(off_h.lifesteal, 0.33 - 1e-4, name)
                if cls is heroes.Forest_Ranger:
                    self.assertGreaterEqual(off_h.lifesteal, 0.43 - 1e-4)
                self.assertGreaterEqual(off_h.spell_lifesteal, 0.345 - 1e-4, name)
                self.assertGreater(off_h.attack_speed, 480.0, name)
                self.assertLessEqual(off_h.attack_speed, global_vars.MAX_ATTACK_SPEED + 1e-6, name)
                self.assertGreater(off_h.max_health, base_h.max_health, name)
                self.assertGreater(off_h.basic_attack_damage, base_h.basic_attack_damage, name)
                for i, base_dmg in enumerate(base_skill_dmgs):
                    if base_dmg > 0:
                        self.assertGreater(off_h.attacks[i].damage, base_dmg * 1.5, f"{name} skill {i}")

                off_h.x_pos = 400.0
                off_h.y_pos = float(global_vars.DEFAULT_Y_POS)
                off_h.facing_right = True
                off_h.rect.midbottom = (int(off_h.x_pos), int(off_h.y_pos))
                off_h.update_hitbox()
                e1 = enemy.ENEMY_REGISTRY["CrystalMauler"](x=500, y=global_vars.DEFAULT_Y_POS, targets=[off_h])
                e2 = enemy.ENEMY_REGISTRY["BlueWitch"](x=680, y=global_vars.DEFAULT_Y_POS, targets=[off_h])
                e_grp = pygame.sprite.Group(e1, e2)
                off_h.enemy = [e1, e2]
                heroes.hero1 = off_h
                heroes.hero1_group = pygame.sprite.Group(off_h)
                for _ in range(30):
                    global_vars.FRAME_COUNTER += 1
                    off_h.enemy[:] = [e for e in e_grp if not e.is_dead()]
                    off_h.update()
                    e_grp.update()
                    global_vars.attack_display.update()

                # 4. PvP isolation check (PvP base untouched + DR still capped <= 25%)
                pvp_plain = cls(global_vars.PLAYER_1, [])
                pvp_plain.is_campaign = False
                pvp_plain.apply_item_bonuses()
                self.assertEqual(pvp_plain.max_health, base_h.max_health, name)
                self.assertEqual(pvp_plain.strength, base_h.strength, name)

                pvp_dr = cls(global_vars.PLAYER_1, [])
                pvp_dr.is_campaign = False
                pvp_dr.items = [by_name[n] for n in ("Tough Stone", "Crimson Hearthstone", "Wrench of Protection")]
                pvp_dr.apply_item_bonuses()
                self.assertLessEqual(pvp_dr.damage_reduce, 0.25 + 1e-6, name)
        finally:
            global_vars.attack_display.empty()
            heroes.hero1 = orig_hero1
            heroes.hero1_group = orig_hero1_group


if __name__ == "__main__":
    unittest.main()
