"""
Canonical hero profiles, skill range/role metadata, and item feature extraction
derived directly from HERO FIGHTING's 9 heroes and item_data.json.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List, Optional, Tuple

import numpy as np
from path_helper import resource_path

HERO_NAMES: Tuple[str, ...] = (
    "Fire_Wizard",
    "Wanderer_Magician",
    "Fire_Knight",
    "Wind_Hashashin",
    "Water_Princess",
    "Forest_Ranger",
    "Yurei",
    "Chthulu",
    "Phantom_Assassin",
)
HERO_TO_IDX: Dict[str, int] = {name: i for i, name in enumerate(HERO_NAMES)}
NUM_HEROES: int = len(HERO_NAMES)

# Skill metadata per hero (normal & special) for range encoding, legality masks, and teacher priors.
# Each skill entry: (min_range, max_range, role)
# Roles: 'damage', 'cc', 'heal', 'buff', 'dash', 'stealth', 'backstep'
HERO_SKILL_META: Dict[str, Dict] = {
    "Fire_Wizard": {
        "basic_range": 108.0,
        "preferred_min": 55.0,
        "preferred_max": 220.0,
        "is_ranged": False,
        "allow_s1_air": False,
        "allow_s1_away": False,
        "allow_s2_away": False,
        "skills": [
            (30.0, 260.0, "damage"),   # S1 Fireball
            (0.0, 270.0, "damage"),    # S2 Inferno Flames
            (0.0, 210.0, "damage"),    # S3 Incineration
            (0.0, 280.0, "damage"),    # S4 Fire Blast
        ],
        "sp_skills": [
            (20.0, 340.0, "damage"),   # SP1 Fireball Barrage
            (0.0, 380.0, "damage"),    # SP2 Wide Inferno
            (0.0, 440.0, "damage"),    # SP3 Flame Spire
            (0.0, 620.0, "damage"),    # SP4 Giant Fireball
        ],
    },
    "Wanderer_Magician": {
        "basic_range": 740.0,
        "preferred_min": 250.0,
        "preferred_max": 660.0,
        "is_ranged": True,
        "allow_s1_air": False,
        "allow_s1_away": False,
        "allow_s2_away": False,
        "skills": [
            (60.0, 760.0, "damage"),   # S1 Starlight
            (0.0, 1400.0, "heal"),     # S2 Healing Wind
            (0.0, 960.0, "cc"),        # S3 Energy Blast (targeted slow)
            (100.0, 980.0, "damage"),  # S4 Arcane Orb
        ],
        "sp_skills": [
            (40.0, 820.0, "damage"),   # SP1 Triple Starlight
            (0.0, 1400.0, "heal"),     # SP2 Empowered Healing Wind
            (0.0, 960.0, "cc"),        # SP3 Energy Blast+
            (80.0, 980.0, "damage"),   # SP4 Curse of Affliction
        ],
    },
    "Fire_Knight": {
        "basic_range": 112.0,
        "preferred_min": 20.0,
        "preferred_max": 135.0,
        "is_ranged": False,
        "allow_s1_air": False,
        "allow_s1_away": False,
        "allow_s2_away": False,
        "skills": [
            (0.0, 135.0, "damage"),    # S1 Scorching Slash (basic proc)
            (0.0, 210.0, "cc"),        # S2 Eruption (2s stun)
            (0.0, 215.0, "damage"),    # S3 Incendiary
            (0.0, 330.0, "damage"),    # S4 Fire of Destruction
        ],
        "sp_skills": [
            (0.0, 150.0, "damage"),    # SP1 Scorching Slash+
            (0.0, 310.0, "cc"),        # SP2 Triple Eruption (chain stun)
            (0.0, 270.0, "cc"),        # SP3 Scorching Tornado (2.5s stun)
            (0.0, 360.0, "damage"),    # SP4 Hellfire Blast
        ],
    },
    "Wind_Hashashin": {
        "basic_range": 175.0,
        "sp_basic_range": 295.0,
        "preferred_min": 40.0,
        "preferred_max": 195.0,
        "is_ranged": False,
        "allow_s1_air": True,
        "allow_s1_away": True,
        "allow_s2_away": False,
        "skills": [
            (0.0, 620.0, "dash"),      # S1 Wind Dash (works in air!)
            (0.0, 360.0, "cc"),        # S2 Tornado Slash (slow)
            (0.0, 185.0, "cc"),        # S3 Enslice (instant stun)
            (0.0, 450.0, "damage"),    # S4 Omnislash (rush lock + I-frames)
        ],
        "sp_skills": [
            (0.0, 620.0, "dash"),      # SP1 Wind Dash+
            (0.0, 195.0, "cc"),        # SP2 Enslice (slot 2 in special!)
            (0.0, 420.0, "cc"),        # SP3 Tornado Slash+ (slot 3 in special!)
            (0.0, 550.0, "damage"),    # SP4 Mark of Death (rush + clones)
        ],
    },
    "Water_Princess": {
        "basic_range": 122.0,
        "preferred_min": 40.0,
        "preferred_max": 230.0,
        "is_ranged": False,
        "allow_s1_air": False,
        "allow_s1_away": False,
        "allow_s2_away": False,
        "skills": [
            (0.0, 200.0, "heal"),      # S1 Aqua Mend (burst + 3s heal spring)
            (0.0, 680.0, "damage"),    # S2 Monsoon Torrent
            (0.0, 1400.0, "heal"),     # S3 Tidal Blessing (big heal)
            (0.0, 240.0, "cc"),        # S4 Leviathan's Vortex (3.5s freeze + burst)
        ],
        "sp_skills": [
            (0.0, 260.0, "damage"),    # SP1 Glacial Surge
            (0.0, 740.0, "cc"),        # SP2 Abyssal Deluge (50% slow + dmg)
            (0.0, 1400.0, "heal"),     # SP3 Oceanic Renewal
            (0.0, 290.0, "cc"),        # SP4 Maelstrom Surge (freeze + shots)
        ],
    },
    "Forest_Ranger": {
        "basic_range": 1080.0,
        "preferred_min": 240.0,
        "preferred_max": 900.0,
        "is_ranged": True,
        "allow_s1_air": False,
        "allow_s1_away": True,
        "allow_s2_away": False,
        "skills": [
            (0.0, 1400.0, "buff"),     # S1 Haste (roll + 8s AS/MS buff)
            (50.0, 920.0, "cc"),       # S2 Magic Arrow (1.5s root, basic proc)
            (90.0, 420.0, "cc"),       # S3 Arrow Volley (leap + root)
            (80.0, 1040.0, "damage"),  # S4 Powershot (piercing beam)
        ],
        "sp_skills": [
            (0.0, 1400.0, "buff"),     # SP1 Haste+
            (50.0, 950.0, "cc"),       # SP2 Magic Arrow+
            (60.0, 520.0, "cc"),       # SP3 Raining Arrow
            (80.0, 1080.0, "damage"),  # SP4 Death Beam
        ],
    },
    "Yurei": {
        "basic_range": 96.0,
        "preferred_min": 25.0,
        "preferred_max": 180.0,
        "is_ranged": False,
        "allow_s1_air": False,
        "allow_s1_away": False,
        "allow_s2_away": False,
        "skills": [
            (0.0, 130.0, "cc"),        # S1 Cursed Seal (root beneath self)
            (40.0, 760.0, "cc"),       # S2 Phantom Apparition (homing 1.5s freeze)
            (30.0, 640.0, "cc"),       # S3 Banshee's Wail (2.5s freeze line)
            (0.0, 1400.0, "stealth"),  # S4 Spectral Veil (6s invuln stealth)
        ],
        "sp_skills": [
            (0.0, 150.0, "cc"),        # SP1 Abyssal Seal
            (40.0, 820.0, "cc"),       # SP2 Twin Apparitions
            (30.0, 680.0, "cc"),       # SP3 Soul Shatter (3.0s freeze)
            (0.0, 1400.0, "stealth"),  # SP4 Haunting Vanish
        ],
    },
    "Chthulu": {
        "basic_range": 132.0,
        "preferred_min": 20.0,
        "preferred_max": 155.0,
        "is_ranged": False,
        "allow_s1_air": False,
        "allow_s1_away": False,
        "allow_s2_away": False,
        "skills": [
            (0.0, 1400.0, "buff"),     # S1 Eldritch Flight (+100% MS 10s)
            (0.0, 620.0, "cc"),        # S2 Abyssal Mire (70% slow)
            (0.0, 290.0, "cc"),        # S3 Void Miasma (5s silence fog)
            (0.0, 210.0, "damage"),    # S4 Cataclysmic Burst (I-frame nuke)
        ],
        "sp_skills": [
            (0.0, 1400.0, "buff"),     # SP1 Eldritch Flight+ (15s)
            (0.0, 640.0, "cc"),        # SP2 Tide of Dread (pools + 70% slow)
            (0.0, 320.0, "cc"),        # SP3 Plague of Silence
            (0.0, 240.0, "damage"),    # SP4 Eldritch Cataclysm
        ],
    },
    "Phantom_Assassin": {
        "basic_range": 124.0,
        "preferred_min": 20.0,
        "preferred_max": 145.0,
        "is_ranged": False,
        "allow_s1_air": False,
        "allow_s1_away": False,
        "allow_s2_away": True,
        "skills": [
            (0.0, 310.0, "damage"),    # S1 Void Slash
            (0.0, 165.0, "backstep"),  # S2 Step Back (backward dash + 70% slow)
            (0.0, 255.0, "cc"),        # S3 Iaido Casualty (dash + 1.0s freeze)
            (150.0, 345.0, "cc"),      # S4 Thousand Cuts (slashes spawn +260px ahead)
        ],
        "sp_skills": [
            (0.0, 350.0, "damage"),    # SP1 Twin Void Slash
            (0.0, 180.0, "backstep"),  # SP2 Step Back+
            (0.0, 275.0, "cc"),        # SP3 Iaijutsu
            (150.0, 365.0, "cc"),      # SP4 Thousand Cuts+ (slashes spawn +260px ahead)
        ],
    },
}


# 16-dim continuous hero archetype profile used by ML Itemizer & combat context:
# [hp_norm, mp_norm, atk_norm, as_norm, spd_norm, spell_reliance, phys_reliance,
#  heal_kit, cc_kit, mobility_kit, burst_kit, mana_hunger, crit_innate,
#  special_power, is_ranged, tankiness]
HERO_ARCHETYPE_VECTORS: Dict[str, np.ndarray] = {
    "Fire_Wizard": np.array(
        [0.45, 0.78, 0.35, 0.45, 0.55, 0.96, 0.22, 0.00, 0.10, 0.35, 0.92, 0.78, 0.00, 0.90, 0.00, 0.35],
        dtype=np.float32,
    ),
    "Wanderer_Magician": np.array(
        [0.58, 0.50, 0.65, 0.60, 0.55, 0.86, 0.55, 0.85, 0.45, 0.45, 0.72, 0.55, 0.00, 0.85, 1.00, 0.50],
        dtype=np.float32,
    ),
    "Fire_Knight": np.array(
        [1.00, 0.50, 1.00, 0.28, 0.35, 0.72, 0.82, 0.25, 0.85, 0.20, 0.85, 0.65, 0.00, 0.92, 0.00, 0.95],
        dtype=np.float32,
    ),
    "Wind_Hashashin": np.array(
        [0.52, 0.62, 0.40, 0.55, 0.95, 0.78, 0.65, 0.00, 0.62, 0.98, 0.86, 0.55, 0.00, 0.88, 0.00, 0.40],
        dtype=np.float32,
    ),
    "Water_Princess": np.array(
        [0.52, 0.88, 0.32, 0.35, 0.45, 0.95, 0.25, 1.00, 0.82, 0.30, 0.78, 1.00, 0.00, 0.86, 0.00, 0.62],
        dtype=np.float32,
    ),
    "Forest_Ranger": np.array(
        [0.25, 1.00, 0.55, 0.88, 0.85, 0.55, 0.95, 0.42, 0.75, 0.80, 0.70, 0.70, 0.15, 0.80, 1.00, 0.20],
        dtype=np.float32,
    ),
    "Yurei": np.array(
        [0.45, 0.62, 0.68, 0.72, 0.68, 0.80, 0.70, 0.00, 0.96, 0.72, 0.76, 0.62, 0.00, 0.82, 0.00, 0.38],
        dtype=np.float32,
    ),
    "Chthulu": np.array(
        [0.92, 0.75, 0.85, 0.45, 0.15, 0.86, 0.68, 0.05, 0.88, 0.45, 0.90, 0.72, 0.00, 0.88, 0.00, 0.90],
        dtype=np.float32,
    ),
    "Phantom_Assassin": np.array(
        [0.48, 0.62, 0.62, 0.78, 0.82, 0.58, 0.98, 0.00, 0.72, 0.86, 0.95, 0.50, 1.00, 0.85, 0.00, 0.36],
        dtype=np.float32,
    ),
}
HERO_ARCHETYPE_DIM: int = 16


def get_hero_name(hero_obj_or_name) -> str:
    """Resolve canonical hero class name from instance, class, or string."""
    if isinstance(hero_obj_or_name, str):
        if hero_obj_or_name in HERO_TO_IDX:
            return hero_obj_or_name
        norm = hero_obj_or_name.replace(" ", "_")
        return norm if norm in HERO_TO_IDX else "Fire_Wizard"
    if hero_obj_or_name is None:
        return "Fire_Wizard"
    # Bot subclasses wrap selected_hero -> walk MRO to find canonical hero name
    cls = hero_obj_or_name if isinstance(hero_obj_or_name, type) else hero_obj_or_name.__class__
    for base in cls.__mro__:
        if base.__name__ in HERO_TO_IDX:
            return base.__name__
    hb = getattr(hero_obj_or_name, "hero_bot", None)
    if hb in HERO_TO_IDX:
        return hb
    return "Fire_Wizard"


def hero_one_hot(hero_name: str) -> np.ndarray:
    vec = np.zeros((NUM_HEROES,), dtype=np.float32)
    idx = HERO_TO_IDX.get(get_hero_name(hero_name), 0)
    vec[idx] = 1.0
    return vec


def hero_archetype_vec(hero_name: str) -> np.ndarray:
    return HERO_ARCHETYPE_VECTORS.get(get_hero_name(hero_name), HERO_ARCHETYPE_VECTORS["Fire_Wizard"]).copy()


def get_hero_skill_meta(hero_name: str) -> Dict:
    return HERO_SKILL_META.get(get_hero_name(hero_name), HERO_SKILL_META["Fire_Wizard"])


# ──────────────────────────────────────────────────────────────────────────────
#  Item Feature Extraction directly from item_data.json (all 41 items + future)
# ──────────────────────────────────────────────────────────────────────────────

ITEM_FEATURE_NAMES: Tuple[str, ...] = (
    "hp_power",            # 0: hp_flat, hp_per, str_flat, str_per, all_stats_flat
    "hp_regen_power",      # 1: hp_regen_flat, hp_regen_per, elixir_restore_hp
    "mana_power",          # 2: mana_flat, mana_per, int_flat, int_per, all_stats_flat
    "mana_sustain",        # 3: mana_regen_flat, mana_regen_per, mana_refund_per, elixir_restore_mana, mana_restore_per
    "phys_atk_power",      # 4: atk_flat, atk_per, agi_flat, all_stats_flat, execute_basic_atk
    "atk_speed_power",     # 5: atk_speed_flat, atk_speed_per
    "crit_power",          # 6: crit_chance_per, crit_dmg_per
    "spell_power",         # 7: spell_power_per, spawn_flame
    "outgoing_amp",        # 8: outgoing_damage_per
    "lifesteal_phys",      # 9: lifesteal_per
    "lifesteal_spell",     # 10: spell_lifesteal_per
    "heal_amp",            # 11: heal_received_per, heal_when_low, elixir_restore_hp
    "cdr_power",           # 12: cd_reduce_per
    "mana_reduce_power",   # 13: mana_reduce_per
    "move_speed_mod",      # 14: move_speed_per, move_speed_flat (signed)
    "special_power",       # 15: sp_increase_per, sp_duration_per
    "dmg_reduce",          # 16: dmg_reduce_per
    "dmg_taken_risk",      # 17: dmg_increase_per, negative hp_per
    "dmg_return",          # 18: dmg_return_per (Curse of Warlord)
    "shield_temp_hp",      # 19: temp_hp_increase, extra_temp_hp, banner_temp_hp
    "barrier_phys",        # 20: physical_barrier_increase (Crimson Orb)
    "barrier_spell",       # 21: spell_barrier_increase (Arcane Orb)
    "anti_heal",           # 22: grievous_wounds, venom_dps (Venom Vial)
    "anti_shield_dr",      # 23: shatter_cleaver, dr_pierce_per (Siegebreaker)
    "anti_cc_shackle",     # 24: unbound_shackle (Unbound Shackle)
    "anti_cc_bulwark",     # 25: disable_guard (Iron Bulwark)
    "anti_tank_hp",        # 26: max_hp_on_hit (Titan's Fang)
    "anti_mana",           # 27: mana_burn_flat, mana_burn_flat_dmg_per (Mana Leech)
    "anti_burst_save",     # 28: immortality, heal_when_low (Ancient Elixir, Last Breath)
    "is_ability_item",     # 29: category in ('passive', 'active')
)
ITEM_FEAT_DIM: int = len(ITEM_FEATURE_NAMES)

_ITEM_CATALOG_CACHE: Optional[List[Dict]] = None
_ITEM_FEATURE_MAP_CACHE: Optional[Dict[str, np.ndarray]] = None


def load_item_catalog(force_reload: bool = False) -> List[Dict]:
    """Load item definitions directly from item_data.json without importing pygame."""
    global _ITEM_CATALOG_CACHE, _ITEM_FEATURE_MAP_CACHE
    if _ITEM_CATALOG_CACHE is not None and not force_reload:
        return _ITEM_CATALOG_CACHE
    path = resource_path("item_data.json")
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    items_list = raw.get("items", []) if isinstance(raw, dict) else []
    _ITEM_CATALOG_CACHE = items_list
    _ITEM_FEATURE_MAP_CACHE = None
    return _ITEM_CATALOG_CACHE


def encode_item_dict(item_dict: Dict) -> np.ndarray:
    """Encode one item_data.json entry into a normalized ITEM_FEAT_DIM feature vector."""
    btypes = item_dict.get("bonus_type", []) or []
    bvals = item_dict.get("bonus_value", []) or []
    info = {t: float(v) for t, v in zip(btypes, bvals)}
    cat = str(item_dict.get("category", "normal")).lower()

    v = np.zeros((ITEM_FEAT_DIM,), dtype=np.float32)

    all_flat = info.get("all_stats_flat", 0.0)
    str_tot = info.get("str_flat", 0.0) + all_flat + info.get("str_per", 0.0) * 40.0
    int_tot = info.get("int_flat", 0.0) + all_flat + info.get("int_per", 0.0) * 40.0
    agi_tot = info.get("agi_flat", 0.0) + all_flat + info.get("agi_per", 0.0) * 30.0

    # 0: hp_power
    hp_per = info.get("hp_per", 0.0)
    v[0] = (info.get("hp_flat", 0.0) + max(0.0, hp_per) * 140.0 + str_tot * 3.5) / 40.0
    # 1: hp_regen_power
    v[1] = (info.get("hp_regen_flat", 0.0) + info.get("hp_regen_per", 0.0) * 2.5 + info.get("elixir_restore_hp", 0.0) / 5.0) / 2.0
    # 2: mana_power
    v[2] = (info.get("mana_flat", 0.0) + info.get("mana_per", 0.0) * 200.0 + int_tot * 5.0) / 65.0
    # 3: mana_sustain
    v[3] = (
        info.get("mana_regen_flat", 0.0)
        + info.get("mana_regen_per", 0.0) * 5.0
        + info.get("mana_refund_per", 0.0) * 3.2
        + info.get("elixir_restore_mana", 0.0) / 6.0
        + info.get("mana_restore_per", 0.0) * 2.0
    ) / 2.5
    # 4: phys_atk_power
    v[4] = (
        info.get("atk_flat", 0.0)
        + info.get("atk_per", 0.0) * 7.0
        + agi_tot * 0.2
        + info.get("execute_basic_atk", 0.0) * 3.0
    ) / 2.5
    # 5: atk_speed_power
    v[5] = (info.get("atk_speed_flat", 0.0) / 30.0) + (info.get("atk_speed_per", 0.0) / 0.15)
    # 6: crit_power
    v[6] = (info.get("crit_chance_per", 0.0) / 0.20) * (0.5 + 0.5 * info.get("crit_dmg_per", 0.0) / 0.90)
    # 7: spell_power
    v[7] = (info.get("spell_power_per", 0.0) / 0.20) + (0.85 if "spawn_flame" in info else 0.0)
    # 8: outgoing_amp
    v[8] = info.get("outgoing_damage_per", 0.0) / 0.25
    # 9: lifesteal_phys
    v[9] = info.get("lifesteal_per", 0.0) / 0.25
    # 10: lifesteal_spell
    v[10] = info.get("spell_lifesteal_per", 0.0) / 0.20
    # 11: heal_amp
    v[11] = (
        info.get("heal_received_per", 0.0) / 0.20
        + (0.75 if "heal_when_low" in info else 0.0)
        + (0.60 if "elixir_restore_hp" in info else 0.0)
    )
    # 12: cdr_power
    v[12] = info.get("cd_reduce_per", 0.0) / 0.20
    # 13: mana_reduce_power
    v[13] = info.get("mana_reduce_per", 0.0) / 0.20
    # 14: move_speed_mod (signed)
    v[14] = (info.get("move_speed_per", 0.0) / 0.10) + (info.get("move_speed_flat", 0.0) / 0.22)
    # 15: special_power
    v[15] = (info.get("sp_increase_per", 0.0) / 0.60) * 0.7 + (info.get("sp_duration_per", 0.0) / 0.20) * 0.3
    # 16: dmg_reduce (universal DR + partial contribution from typed Armor / Magic Resistance)
    v[16] = (
        info.get("dmg_reduce_per", 0.0) / 0.20
        + 0.45 * (info.get("armor_per", 0.0) / 0.22)
        + 0.45 * (info.get("magic_resist_per", 0.0) / 0.22)
    )
    # 17: dmg_taken_risk
    v[17] = (info.get("dmg_increase_per", 0.0) / 0.20) + (max(0.0, -hp_per) / 0.15)
    # 18: dmg_return
    v[18] = info.get("dmg_return_per", 0.0) / 0.20
    # 19: shield_temp_hp
    v[19] = (
        info.get("extra_temp_hp", 0.0)
        + info.get("banner_temp_hp", 0.0)
        + info.get("temp_hp_increase", 0.0) * 2.5
    ) / 30.0
    # 20: barrier_phys / anti-physical defense (Physical Barrier + Armor)
    v[20] = (info.get("physical_barrier_increase", 0.0) / 15.0) + (info.get("armor_per", 0.0) / 0.22)
    # 21: barrier_spell / anti-spell defense (Spell Barrier + Magic Resistance)
    v[21] = (info.get("spell_barrier_increase", 0.0) / 15.0) + (info.get("magic_resist_per", 0.0) / 0.22)
    # 22: anti_heal
    v[22] = (info.get("grievous_wounds", 0.0) / 0.50) * 0.8 + (info.get("venom_dps", 0.0) / 2.0) * 0.2
    # 23: anti_shield_dr
    v[23] = (info.get("shatter_cleaver", 0.0) / 0.40) * 0.55 + (info.get("dr_pierce_per", 0.0) / 0.35) * 0.45
    # 24: anti_cc_shackle
    v[24] = 1.0 if "unbound_shackle" in info else 0.0
    # 25: anti_cc_bulwark
    v[25] = 1.0 if "disable_guard" in info else 0.0
    # 26: anti_tank_hp
    v[26] = info.get("max_hp_on_hit", 0.0) / 0.015
    # 27: anti_mana
    v[27] = info.get("mana_burn_flat", 0.0) / 6.0
    # 28: anti_burst_save
    v[28] = (1.0 if "immortality" in info else 0.0) + (0.85 if "heal_when_low" in info else 0.0)
    # 29: is_ability_item
    v[29] = 1.0 if cat in ("passive", "active") else 0.0

    return np.clip(v, -2.0, 2.5).astype(np.float32)


def get_item_feature_map() -> Dict[str, np.ndarray]:
    """Return cached map {item_name: np.ndarray(ITEM_FEAT_DIM)} for all items in item_data.json."""
    global _ITEM_FEATURE_MAP_CACHE
    if _ITEM_FEATURE_MAP_CACHE is not None:
        return _ITEM_FEATURE_MAP_CACHE
    catalog = load_item_catalog()
    _ITEM_FEATURE_MAP_CACHE = {entry["name"]: encode_item_dict(entry) for entry in catalog}
    return _ITEM_FEATURE_MAP_CACHE


def aggregate_items_vector(item_names: List[str]) -> np.ndarray:
    """Sum normalized item feature vectors for a hero's equipped items."""
    fmap = get_item_feature_map()
    out = np.zeros((ITEM_FEAT_DIM,), dtype=np.float32)
    for name in item_names or ():
        vec = fmap.get(name)
        if vec is not None:
            out += vec
    return out


def item_names_from_hero(hero) -> List[str]:
    """Extract equipped item names from a live Player/Hero object safely."""
    items = getattr(hero, "items", None) or []
    return [getattr(it, "name", "") for it in items if getattr(it, "name", "")]
