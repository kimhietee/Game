"""
Tests for Base Armor, Base Magic Resistance, and AGI/INT defense scaling across
global_vars, all 9 heroes, Player stat pipeline, Hero Select tooltip, In-Game
Hero Stat Panel, PvP (40%) vs Campaign (85%) caps, and Campaign +AGI/+INT upgrades.
"""

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("HERO_FIGHTING_WINDOWED", "1")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import global_vars
import heroes
import player as player_mod
import campaign_upgrades


EXPECTED_BASE_DEFENSES = {
    "Chthulu": (0.08, 0.04),
    "Fire_Knight": (0.07, 0.03),
    "Yurei": (0.02, 0.06),
    "Water_Princess": (0.00, 0.06),
    "Fire_Wizard": (0.00, 0.05),
    "Forest_Ranger": (0.00, 0.02),
    "Wanderer_Magician": (0.01, 0.04),
    "Wind_Hashashin": (0.01, 0.02),
    "Phantom_Assassin": (0.00, 0.01),
}

HERO_CLASSES = [
    heroes.Chthulu,
    heroes.Fire_Knight,
    heroes.Yurei,
    heroes.Water_Princess,
    heroes.Fire_Wizard,
    heroes.Forest_Ranger,
    heroes.Wanderer_Magician,
    heroes.Wind_Hashashin,
    heroes.Phantom_Assassin,
]


class BaseArmorMagicResistScalingTests(unittest.TestCase):
    def test_01_global_constants_and_all_9_heroes_init_and_display_cache(self):
        self.assertAlmostEqual(global_vars.AGILITY_ARMOR_BONUS, 0.001, places=6)
        self.assertAlmostEqual(global_vars.INTELLIGENCE_MR_BONUS, 0.001, places=6)

        for cls in HERO_CLASSES:
            cls_name = cls.__name__
            display_name = cls_name.replace("_", " ")
            exp_arm, exp_mr = EXPECTED_BASE_DEFENSES[cls_name]

            # Config & HERO_DISPLAY_DATA synced
            self.assertIn("base_armor", cls.HERO_CONFIG, cls_name)
            self.assertIn("base_magic_resist", cls.HERO_CONFIG, cls_name)
            self.assertAlmostEqual(cls.HERO_CONFIG["base_armor"], exp_arm, places=5, msg=cls_name)
            self.assertAlmostEqual(cls.HERO_CONFIG["base_magic_resist"], exp_mr, places=5, msg=cls_name)
            self.assertAlmostEqual(cls.HERO_DISPLAY_DATA["base_armor"], exp_arm, places=5, msg=cls_name)
            self.assertAlmostEqual(cls.HERO_DISPLAY_DATA["base_magic_resist"], exp_mr, places=5, msg=cls_name)

            # Live hero initialization (before apply_item_bonuses)
            h = cls(1, [])
            exp_total_arm = min(
                player_mod.PVP_MAX_DAMAGE_REDUCTION,
                max(0.0, exp_arm + h.agility * global_vars.AGILITY_ARMOR_BONUS),
            )
            exp_total_mr = min(
                player_mod.PVP_MAX_DAMAGE_REDUCTION,
                max(0.0, exp_mr + h.intelligence * global_vars.INTELLIGENCE_MR_BONUS),
            )
            self.assertAlmostEqual(h.base_armor, exp_arm, places=5, msg=cls_name)
            self.assertAlmostEqual(h.base_magic_resist, exp_mr, places=5, msg=cls_name)
            self.assertAlmostEqual(h.armor_per, exp_total_arm, places=5, msg=cls_name)
            self.assertAlmostEqual(h.magic_resist_per, exp_total_mr, places=5, msg=cls_name)

            # Hero Select hover tooltip cache shows exact starting Armor & Magic Resistance
            stats, _trait, _icon = heroes.HERO_DISPLAY_CACHE[display_name]
            self.assertIn("Armor", stats, cls_name)
            self.assertIn("Magic Resistance", stats, cls_name)
            self.assertEqual(stats["Armor"][0], f"{round(exp_total_arm * 100, 1):g}%", cls_name)
            self.assertEqual(stats["Magic Resistance"][0], f"{round(exp_total_mr * 100, 1):g}%", cls_name)

            # In-game Hero Stat Panel shows live Armor & MR without spurious empty Item Stats
            _hname, top_stats, item_rows, _trait_block = h.build_ingame_hero_tooltip_data()
            self.assertIn("Armor", top_stats, cls_name)
            self.assertIn("Magic Resistance", top_stats, cls_name)
            self.assertEqual(top_stats["Armor"][0], f"{round(exp_total_arm * 100, 1):g}%", cls_name)
            self.assertEqual(top_stats["Magic Resistance"][0], f"{round(exp_total_mr * 100, 1):g}%", cls_name)
            self.assertFalse(
                any(lbl in ("Armor", "Magic Resistance") for _, lbl, _, _ in item_rows),
                f"{cls_name} should not duplicate Armor/MR in item_rows",
            )

            # Both Hero Select and In-Game tooltips render cleanly without exceptions
            from button import DisplaySkillInfo
            hs_tip = DisplaySkillInfo(
                image_path=heroes.text_box_img,
                pos=(640, 360),
                skill_name=display_name,
                skill_icon_path=_icon,
                stats=stats,
                info_text=_trait,
                font_path=global_vars.FONT_PATH,
                font_size=global_vars.font_size * 1.2,
                text_color="white",
                anchor="midbottom",
                text_scale=1.1,
                columns=3,
            )
            hs_tip.drawing_info(global_vars.screen)
            h.show_ingame_hero_tooltip(global_vars.screen, (100, 100))
            self.assertIsNotNone(h._ingame_hero_tooltip)

        # Bare Player without HERO_CONFIG defaults base_armor and base_magic_resist to 0.0
        bare = player_mod.Player(1, [])
        self.assertAlmostEqual(bare.base_armor, 0.0, places=6)
        self.assertAlmostEqual(bare.base_magic_resist, 0.0, places=6)
        self.assertAlmostEqual(bare.armor_per, bare.agility * global_vars.AGILITY_ARMOR_BONUS, places=6)
        self.assertAlmostEqual(bare.magic_resist_per, bare.intelligence * global_vars.INTELLIGENCE_MR_BONUS, places=6)

    def test_02_item_agi_int_and_resistance_items_and_pvp_40_cap(self):
        # Mighty Booster (+6 all stats) increases AGI & INT -> increases Armor & MR by +0.6%
        ch = heroes.Chthulu(1, [])
        start_arm = ch.armor_per
        start_mr = ch.magic_resist_per
        ch.items = heroes.get_items_by_names(["Mighty Booster"])
        ch.apply_item_bonuses()
        self.assertAlmostEqual(ch.armor_per, start_arm + 6.0 * global_vars.AGILITY_ARMOR_BONUS, places=5)
        self.assertAlmostEqual(ch.magic_resist_per, start_mr + 6.0 * global_vars.INTELLIGENCE_MR_BONUS, places=5)

        # Scale Mail (+22% Armor) + Curse of Warlord (+10% Armor) on Chthulu (10.5% innate) -> hits 40% PvP cap
        ch_cap = heroes.Chthulu(1, [])
        ch_cap.items = heroes.get_items_by_names(["Scale Mail", "Curse of Warlord", "Tough Stone", "Tough Stone"])
        ch_cap.apply_item_bonuses()
        self.assertAlmostEqual(ch_cap.damage_reduce, 0.40, places=5)
        self.assertAlmostEqual(ch_cap.armor_per, 0.40, places=5)
        # Magic Resist stays independent at Chthulu's innate 8.0%
        self.assertAlmostEqual(ch_cap.magic_resist_per, 0.08, places=5)

        # In-game Hero Stat Panel displays "(Max)" at 40% PvP cap
        _, top_stats, _, _ = ch_cap.build_ingame_hero_tooltip_data()
        self.assertEqual(top_stats["Armor"][0], "40% (Max)")
        self.assertEqual(top_stats["Magic Resistance"][0], "8%")

        # Distinct PvP 40% layers in take_damage: 100 * (1 - 0.40) * (1 - 0.40) = 36.0 basic, 100 * 0.60 * 0.92 = 55.2 spell
        hp0 = ch_cap.health
        ch_cap.take_damage(100.0, is_basic_attack=True)
        self.assertAlmostEqual(hp0 - ch_cap.health, 36.0, places=2)
        hp1 = ch_cap.health
        ch_cap.take_damage(100.0, is_basic_attack=False)
        self.assertAlmostEqual(hp1 - ch_cap.health, 55.2, places=2)

        # Siegebreaker dr_pierce_per (35%) pierces both DR and Armor/MR
        sb = heroes.Phantom_Assassin(2, [ch_cap])
        sb.items = heroes.get_items_by_names(["Siegebreaker"])
        sb.apply_item_bonuses()
        hp2 = ch_cap.health
        ch_cap.take_damage(100.0, enemy=sb, is_basic_attack=True)
        pierced = 0.40 * (1.0 - 0.35)
        expected_sb_dmg = 100.0 * (1.0 - pierced) * (1.0 - pierced)
        self.assertAlmostEqual(hp2 - ch_cap.health, expected_sb_dmg, places=2)

    def test_03_campaign_agi_int_upgrades_and_85_cap(self):
        # Campaign +AGI ("attack_dmg") and +INT ("mana_regen") hero upgrades scale Armor & MR
        h = heroes.Chthulu(1, [])
        h.is_campaign = True
        h.apply_item_bonuses()
        base_arm = h.armor_per
        base_mr = h.magic_resist_per

        # +10 ranks in Agility (+20 AGI) and +10 ranks in Intelligence (+20 INT)
        campaign_upgrades.apply_campaign_hero_upgrades(h, {"attack_dmg": 10, "mana_regen": 10})
        self.assertAlmostEqual(h.armor_per, base_arm + 20.0 * global_vars.AGILITY_ARMOR_BONUS, places=5)
        self.assertAlmostEqual(h.magic_resist_per, base_mr + 20.0 * global_vars.INTELLIGENCE_MR_BONUS, places=5)

        # Campaign breaks PvP 40% cap cleanly (e.g. > 40% Armor and > 40% MR) and caps at 85%
        by_name = {it.name: it for it in heroes.items}
        camp_tank = heroes.Chthulu(1, [])
        camp_tank.is_campaign = True
        camp_tank.items = [
            campaign_upgrades.clone_and_upgrade_item(by_name["Scale Mail"], 10),     # 0.33 armor
            campaign_upgrades.clone_and_upgrade_item(by_name["Scale Mail"], 10),     # 0.33 armor
            campaign_upgrades.clone_and_upgrade_item(by_name["Spellward Ring"], 10), # 0.33 mr
            campaign_upgrades.clone_and_upgrade_item(by_name["Spellward Ring"], 10), # 0.33 mr
        ]
        camp_tank.apply_item_bonuses()
        campaign_upgrades.apply_campaign_hero_upgrades(camp_tank, {"attack_dmg": 15, "mana_regen": 15})
        # Chthulu: 0.08 + (25 + 30)*0.001 + 0.66 = 0.795 Armor; 0.04 + (40 + 30)*0.001 + 0.66 = 0.770 MR
        self.assertGreater(camp_tank.armor_per, 0.40)
        self.assertAlmostEqual(camp_tank.armor_per, 0.795, places=4)
        self.assertGreater(camp_tank.magic_resist_per, 0.40)
        self.assertAlmostEqual(camp_tank.magic_resist_per, 0.770, places=4)
        _, top_mid, _, _ = camp_tank.build_ingame_hero_tooltip_data()
        self.assertEqual(top_mid["Armor"][0], "79.5%")
        self.assertEqual(top_mid["Magic Resistance"][0], "77%")

        # Pushing beyond 85% clamps cleanly at 85% and shows "(Max)" in Campaign HUD stat panel
        campaign_upgrades.apply_campaign_hero_upgrades(
            camp_tank,
            {},
            level_bonuses={"armor_per": 0.50, "magic_resist_per": 0.50},
        )
        self.assertAlmostEqual(camp_tank.armor_per, 0.85, places=5)
        self.assertAlmostEqual(camp_tank.magic_resist_per, 0.85, places=5)
        _, top_max, _, _ = camp_tank.build_ingame_hero_tooltip_data()
        self.assertEqual(top_max["Armor"][0], "85% (Max)")
        self.assertEqual(top_max["Magic Resistance"][0], "85% (Max)")


if __name__ == "__main__":
    unittest.main()
