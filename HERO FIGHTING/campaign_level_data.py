"""
campaign_level_data.py — Pure-Python data model, catalogs, JSON persistence,
validation, and Python code export for Campaign Mode levels.

CRITICAL DESIGN RULE:
    This module MUST NOT import `pygame`, `global_vars`, `enemy`, `wave_manager`,
    or `campaign`. `global_vars` opens a fullscreen SDL window at import time, so
    keeping this module pure stdlib allows the Level Editor GUI and headless
    tooling to inspect, edit, validate, and save levels cleanly.
"""

from collections import OrderedDict, deque
import copy
import json
import math
import os

from path_helper import resource_path


# ──────────────────────────────────────────────────────────────────────────────
#  CANONICAL ARENA & PHYSICS CONSTANTS (Synced with global_vars.py / player.py)
# ──────────────────────────────────────────────────────────────────────────────
SCHEMA_VERSION = 1

ARENA_WIDTH = 1280
ARENA_HEIGHT = 720
GROUND_Y_FLOAT = (ARENA_HEIGHT * 0.76) * 1.05       # 574.56
GROUND_Y = int(GROUND_Y_FLOAT)                      # 574
HUD_TOP_HEIGHT = int(ARENA_HEIGHT * 0.165)          # 118

DEFAULT_HERO_SPAWN = {"x": int(ARENA_WIDTH * 0.25), "y": GROUND_Y}

HERO_GRAVITY = 0.6
HERO_JUMP_FORCE = -13.0
HERO_MAX_JUMP_HEIGHT = (abs(HERO_JUMP_FORCE) ** 2) / (2.0 * HERO_GRAVITY)  # ~140.83 px

CAMPAIGN_LEVELS_DIR = "campaign_levels"
ENEMIES_CONFIG_FILE = "campaign_enemies.json"
ABILITIES_CONFIG_FILE = "campaign_abilities.json"
BACKGROUNDS_CONFIG_FILE = "campaign_backgrounds.json"
UPGRADES_CONFIG_FILE = "campaign_upgrades_config.json"
CAMPAIGN_BOSS_INTERVAL = 20

AI_PROFILES = (
    "chase_melee",
    "ranged_kite",
    "flank_dash",
    "shield_tank",
    "healer_support",
    "boss_multiphase",
)

DIFFICULTY_TIERS = (
    ("EASY",   "Easy",   1, 0.70, "-30%", (110, 235, 140)),
    ("NORMAL", "Normal", 2, 1.00, "Base", (255, 225, 115)),
    ("HARD",   "Hard",   3, 1.50, "+50%", (255, 120, 100)),
)

REWARD_OPTIONS = (
    ("auto",    "Auto (Default Cycle)"),
    ("hp",      "HP Restored (+25% HP)"),
    ("mana",    "Mana Surge (+50% Mana)"),
    ("shield",  "Crystal Shield (+15% Temp HP)"),
    ("damage",  "Power Shard (+15% DMG)"),
    ("special", "Special Charge (100%)"),
)
VALID_REWARD_IDS = {rid for rid, _ in REWARD_OPTIONS}


# ──────────────────────────────────────────────────────────────────────────────
#  DYNAMIC JSON REGISTRIES (Enemies, Abilities, Backgrounds)
# ──────────────────────────────────────────────────────────────────────────────
_FALLBACK_ENEMIES = OrderedDict([
    ("CrystalMauler", {
        "id": "CrystalMauler",
        "name": "Crystal Mauler",
        "role": "Heavy Melee Tank",
        "max_health": 40.0,
        "health_regen": 0.6,
        "attack_damage": 5.0,
        "speed_mult": 0.55,
        "attack_range": 75,
        "preferred_min_range": 0,
        "attack_cooldown": 1400,
        "attack_hit_frame": 4,
        "animation_speed": 110,
        "hitbox_w": 70,
        "hitbox_h": 75,
        "feet_offset": 2,
        "sprite_scale": 2.05,
        "faces_left": False,
        "tint_rgb": None,
        "ai_profile": "chase_melee",
        "attack_style": "melee",
        "projectile_speed": 0.0,
        "projectile_color": [255, 255, 255],
        "is_boss_default": False,
        "default_abilities": [],
        "color": "#5ec8ff",
        "idle_frame": "assets/characters/others/crystal/Elementals_Crystal_Mauler_Free_v1.0/animations/PNG/idle/idle_1.png",
        "preview_crop": None,
        "animations": {
            "idle":   {"mode": "folder", "folder": "assets/characters/others/crystal/Elementals_Crystal_Mauler_Free_v1.0/animations/PNG/idle",     "prefix": "idle_",     "count": 8,  "start": 1, "pad": 0, "ext": ".png"},
            "run":    {"mode": "folder", "folder": "assets/characters/others/crystal/Elementals_Crystal_Mauler_Free_v1.0/animations/PNG/run",      "prefix": "run_",      "count": 8,  "start": 1, "pad": 0, "ext": ".png"},
            "attack": {"mode": "folder", "folder": "assets/characters/others/crystal/Elementals_Crystal_Mauler_Free_v1.0/animations/PNG/1_atk",    "prefix": "1_atk_",    "count": 7,  "start": 1, "pad": 0, "ext": ".png"},
            "hurt":   {"mode": "folder", "folder": "assets/characters/others/crystal/Elementals_Crystal_Mauler_Free_v1.0/animations/PNG/take_hit", "prefix": "take_hit_", "count": 6,  "start": 1, "pad": 0, "ext": ".png"},
            "death":  {"mode": "folder", "folder": "assets/characters/others/crystal/Elementals_Crystal_Mauler_Free_v1.0/animations/PNG/death",    "prefix": "death_",    "count": 15, "start": 1, "pad": 0, "ext": ".png"},
        },
    }),
    ("GroundMonk", {
        "id": "GroundMonk",
        "name": "Ground Monk",
        "role": "Fast Melee",
        "max_health": 30.0,
        "health_regen": 0.4,
        "attack_damage": 6.0,
        "speed_mult": 0.70,
        "attack_range": 70,
        "preferred_min_range": 0,
        "attack_cooldown": 1100,
        "attack_hit_frame": 3,
        "animation_speed": 100,
        "hitbox_w": 55,
        "hitbox_h": 78,
        "feet_offset": 16,
        "sprite_scale": 2.35,
        "faces_left": False,
        "tint_rgb": None,
        "ai_profile": "chase_melee",
        "attack_style": "melee",
        "projectile_speed": 0.0,
        "projectile_color": [255, 255, 255],
        "is_boss_default": False,
        "default_abilities": [],
        "color": "#f0ad4e",
        "idle_frame": "assets/characters/others/ground/Elementals_ground_monk_FREE_v1.3/png/idle/idle_1.png",
        "preview_crop": None,
        "animations": {
            "idle":   {"mode": "folder", "folder": "assets/characters/others/ground/Elementals_ground_monk_FREE_v1.3/png/idle",     "prefix": "idle_",     "count": 6,  "start": 1, "pad": 0, "ext": ".png"},
            "run":    {"mode": "folder", "folder": "assets/characters/others/ground/Elementals_ground_monk_FREE_v1.3/png/run",      "prefix": "run_",      "count": 8,  "start": 1, "pad": 0, "ext": ".png"},
            "attack": {"mode": "folder", "folder": "assets/characters/others/ground/Elementals_ground_monk_FREE_v1.3/png/1_atk",    "prefix": "1_atk_",    "count": 6,  "start": 1, "pad": 0, "ext": ".png"},
            "hurt":   {"mode": "folder", "folder": "assets/characters/others/ground/Elementals_ground_monk_FREE_v1.3/png/take_hit", "prefix": "take_hit_", "count": 6,  "start": 1, "pad": 0, "ext": ".png"},
            "death":  {"mode": "folder", "folder": "assets/characters/others/ground/Elementals_ground_monk_FREE_v1.3/png/death",    "prefix": "death_",    "count": 18, "start": 1, "pad": 0, "ext": ".png"},
        },
    }),
    ("ForestRangerEnemy", {
        "id": "ForestRangerEnemy",
        "name": "Forest Ranger",
        "role": "Ranged Archer",
        "max_health": 26.0,
        "health_regen": 0.3,
        "attack_damage": 4.5,
        "speed_mult": 0.65,
        "attack_range": 360,
        "preferred_min_range": 160,
        "attack_cooldown": 1750,
        "attack_hit_frame": 6,
        "animation_speed": 95,
        "hitbox_w": 48,
        "hitbox_h": 82,
        "feet_offset": 2,
        "sprite_scale": 2.0,
        "faces_left": False,
        "tint_rgb": None,
        "ai_profile": "ranged_kite",
        "attack_style": "arrow",
        "projectile_speed": 11.0,
        "projectile_color": [120, 235, 140],
        "is_boss_default": False,
        "default_abilities": [],
        "color": "#6be07d",
        "idle_frame": "assets/characters/Forest Ranger/PNG/idle/idle_1.png",
        "preview_crop": None,
        "animations": {
            "idle":   {"mode": "folder", "folder": "assets/characters/Forest Ranger/PNG/idle",     "prefix": "idle_",     "count": 12, "start": 1, "pad": 0, "ext": ".png"},
            "run":    {"mode": "folder", "folder": "assets/characters/Forest Ranger/PNG/run",      "prefix": "run_",      "count": 10, "start": 1, "pad": 0, "ext": ".png"},
            "attack": {"mode": "folder", "folder": "assets/characters/Forest Ranger/PNG/1_atk",    "prefix": "1_atk_",    "count": 10, "start": 1, "pad": 0, "ext": ".png"},
            "hurt":   {"mode": "folder", "folder": "assets/characters/Forest Ranger/PNG/take_hit", "prefix": "take_hit_", "count": 6,  "start": 1, "pad": 0, "ext": ".png"},
            "death":  {"mode": "folder", "folder": "assets/characters/Forest Ranger/PNG/death",    "prefix": "death_",    "count": 19, "start": 1, "pad": 0, "ext": ".png"},
        },
    }),
])

_FALLBACK_BACKGROUNDS = OrderedDict([
    ("waterfall_bg", {
        "id": "waterfall_bg",
        "label": "Waterfall & Plains (Day)",
        "mode": "animate_bg",
        "attr": "waterfall_bg",
        "preview": "assets/backgrounds/animated_bg/Waterfall/1.gif",
        "size": [1280, int(720 * 0.798)],
        "pos": [0, 0],
    }),
    ("dark_forest_bg", {
        "id": "dark_forest_bg",
        "label": "Dark Forest (Night)",
        "mode": "animate_bg",
        "attr": "dark_forest_bg",
        "preview": "assets/backgrounds/animated_bg/Dark Forest/1.gif",
        "size": [1280, int(720 * 0.798)],
        "pos": [0, 0],
    }),
])

_FALLBACK_ABILITIES = OrderedDict()

_FALLBACK_UPGRADES_CONFIG = {
    "hero_stats": [
        {
            "id": "max_hp",
            "label": "Max Health",
            "short_desc": "+6% & +6 Max HP / pt",
            "icon": "assets/icons/hp bonus.png",
            "max_rank": 10,
            "effects": {"hp_per": 0.06, "hp_flat": 6.0},
        },
        {
            "id": "attack_dmg",
            "label": "Attack Damage",
            "short_desc": "+4.5% & +0.4 ATK / pt",
            "icon": "assets/icons/atk dmg icon.png",
            "max_rank": 10,
            "effects": {"atk_per": 0.045, "atk_flat": 0.4},
        },
        {
            "id": "spell_power",
            "label": "Spell Power",
            "short_desc": "+14% Spell Power / pt",
            "icon": "assets/item icons/new items/2 Icons with back/Icons_24.png",
            "max_rank": 10,
            "effects": {"spell_power_per": 0.14},
        },
        {
            "id": "mana_regen",
            "label": "Mana & Regen",
            "short_desc": "+8% Mana, +10% Regen / pt",
            "icon": "assets/icons/mana bonus.png",
            "max_rank": 10,
            "effects": {"mana_per": 0.08, "mana_regen_per": 0.10},
        },
        {
            "id": "speed_as",
            "label": "Move & Atk Spd",
            "short_desc": "+2.5% MS, +7 AS / pt",
            "icon": "assets/item icons/in use/Icons_11.png",
            "max_rank": 10,
            "effects": {"move_speed_per": 0.025, "atk_speed_flat": 7.0},
        },
        {
            "id": "defense",
            "label": "Defense / DR",
            "short_desc": "+2.5% DR (40% cap), +0.35/s HP",
            "icon": "assets/item icons/2 Icons with back/Icons_21.png",
            "max_rank": 10,
            "effects": {"dmg_reduce_per": 0.025, "hp_regen_flat": 0.35},
        },
        {
            "id": "special_cdr",
            "label": "Special & CDR",
            "short_desc": "+8% SP, +2.5% CDR (45% cap)",
            "icon": "assets/icons/special bonus.png",
            "max_rank": 10,
            "effects": {"sp_increase_per": 0.08, "cd_reduce_per": 0.025},
        },
    ],
    "item_forge": {
        "bonus_scale_per_rank": 0.15,
        "spell_scale_per_rank": 0.24,
        "volatile_scale_per_rank": 0.08,
        "cooldown_reduce_per_rank": 0.03,
        "default_max_rank": 6,
        "volatile_types": [
            "crit_chance_per", "crit_dmg_per", "lifesteal_per", "spell_lifesteal_per",
            "execute_basic_atk", "outgoing_damage_per", "cd_reduce_per", "mana_reduce_per",
            "dmg_reduce_per", "max_hp_on_hit", "dr_pierce_per", "shatter_cleaver",
            "shatter_cleaver_base", "heal_received_per", "mana_restore_per",
        ],
        "spell_types": ["spell_power_per", "spell_dmg_per"],
        "drawback_types": ["dmg_increase_per", "health_cost_per"],
        "non_scaling_types": ["immortality", "spawn_flame", "disable_guard", "unbound_shackle"],
        "campaign_caps": {
            "dmg_reduce_per": 0.40,
            "cd_reduce_per": 0.45,
            "mana_reduce_per": 0.45,
            "crit_chance_per": 0.65,
            "crit_dmg_per": 2.00,
            "lifesteal_per": 0.32,
            "spell_lifesteal_per": 0.28,
            "attack_speed": 480.0,
        },
    },
}

ENEMY_CATALOG = OrderedDict()
ABILITY_CATALOG = OrderedDict()
BACKGROUND_CATALOG = OrderedDict()
UPGRADES_CONFIG = {}


def _load_upgrades_json() -> dict:
    abs_path = resource_path(UPGRADES_CONFIG_FILE)
    loaded = {}
    if os.path.isfile(abs_path):
        try:
            with open(abs_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                loaded = copy.deepcopy(raw)
        except Exception as exc:
            print(f"[CampaignRegistries] Warning: failed to read '{UPGRADES_CONFIG_FILE}': {exc}")

    out = copy.deepcopy(_FALLBACK_UPGRADES_CONFIG)
    if isinstance(loaded.get("hero_stats"), list) and loaded["hero_stats"]:
        out["hero_stats"] = [copy.deepcopy(s) for s in loaded["hero_stats"] if isinstance(s, dict) and s.get("id")]
    elif isinstance(loaded.get("hero_stats"), dict) and loaded["hero_stats"]:
        stats_list = []
        for k, v in loaded["hero_stats"].items():
            if isinstance(v, dict):
                entry = copy.deepcopy(v)
                entry.setdefault("id", str(k))
                stats_list.append(entry)
        if stats_list:
            out["hero_stats"] = stats_list

    if isinstance(loaded.get("item_forge"), dict):
        out["item_forge"].update(copy.deepcopy(loaded["item_forge"]))
    return out


def _load_json_section(rel_path: str, top_key: str, fallback: OrderedDict) -> OrderedDict:
    abs_path = resource_path(rel_path)
    out = OrderedDict()
    if os.path.isfile(abs_path):
        try:
            with open(abs_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            items = raw.get(top_key, raw) if isinstance(raw, dict) else {}
            if isinstance(items, dict):
                for key, val in items.items():
                    if isinstance(val, dict):
                        entry = copy.deepcopy(val)
                        entry.setdefault("id", str(key))
                        out[str(key)] = entry
        except Exception as exc:
            print(f"[CampaignRegistries] Warning: failed to read '{rel_path}': {exc}")
    if not out:
        for k, v in fallback.items():
            out[k] = copy.deepcopy(v)
    return out


def reload_registries() -> tuple:
    """Reload ENEMY_CATALOG, ABILITY_CATALOG, BACKGROUND_CATALOG, and UPGRADES_CONFIG from JSON."""
    new_enemies = _load_json_section(ENEMIES_CONFIG_FILE, "enemies", _FALLBACK_ENEMIES)
    new_abilities = _load_json_section(ABILITIES_CONFIG_FILE, "abilities", _FALLBACK_ABILITIES)
    new_bgs = _load_json_section(BACKGROUNDS_CONFIG_FILE, "backgrounds", _FALLBACK_BACKGROUNDS)
    new_upgrades = _load_upgrades_json()

    ENEMY_CATALOG.clear()
    ENEMY_CATALOG.update(new_enemies)
    ABILITY_CATALOG.clear()
    ABILITY_CATALOG.update(new_abilities)
    BACKGROUND_CATALOG.clear()
    BACKGROUND_CATALOG.update(new_bgs)
    UPGRADES_CONFIG.clear()
    UPGRADES_CONFIG.update(new_upgrades)
    return ENEMY_CATALOG, ABILITY_CATALOG, BACKGROUND_CATALOG


def _save_registry_json(rel_path: str, top_key: str, catalog: dict) -> str:
    abs_path = resource_path(rel_path)
    parent = os.path.dirname(abs_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    payload = {top_key: catalog}
    with open(abs_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")
    return abs_path


def save_enemy_registry(enemies: dict = None) -> str:
    target = enemies if enemies is not None else dict(ENEMY_CATALOG)
    path = _save_registry_json(ENEMIES_CONFIG_FILE, "enemies", target)
    reload_registries()
    return path


def save_ability_registry(abilities: dict = None) -> str:
    target = abilities if abilities is not None else dict(ABILITY_CATALOG)
    path = _save_registry_json(ABILITIES_CONFIG_FILE, "abilities", target)
    reload_registries()
    return path


def save_background_registry(backgrounds: dict = None) -> str:
    target = backgrounds if backgrounds is not None else dict(BACKGROUND_CATALOG)
    path = _save_registry_json(BACKGROUNDS_CONFIG_FILE, "backgrounds", target)
    reload_registries()
    return path


def save_upgrades_config(cfg: dict = None) -> str:
    target = cfg if cfg is not None else dict(UPGRADES_CONFIG)
    abs_path = resource_path(UPGRADES_CONFIG_FILE)
    parent = os.path.dirname(abs_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as fh:
        json.dump(target, fh, indent=2)
        fh.write("\n")
    reload_registries()
    return abs_path


reload_registries()

HERO_CATALOG = [
    ("Fire_Wizard",       "Fire Wizard"),
    ("Wanderer_Magician", "Wanderer Magician"),
    ("Fire_Knight",       "Fire Knight"),
    ("Wind_Hashashin",    "Wind Hashashin"),
    ("Water_Princess",    "Water Princess"),
    ("Forest_Ranger",     "Forest Ranger"),
    ("Yurei",             "Yurei"),
    ("Chthulu",           "Chthulu"),
    ("Phantom_Assassin",  "Phantom Assassin"),
]

PLATFORM_TYPES = ("pass_through", "solid", "moving", "breakable", "bouncy", "slippery")
IMAGE_MODES = ("stretch", "tile", "fit", "normal", "crop")

PLATFORM_TYPE_COLORS = {
    "pass_through": [76, 118, 104],
    "solid":        [96, 104, 122],
    "moving":       [112, 74, 146],
    "breakable":    [146, 94, 58],
    "bouncy":       [62, 152, 118],
    "slippery":     [98, 168, 214],
}


# ──────────────────────────────────────────────────────────────────────────────
#  FACTORY HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def _clamp(val, lo, hi):
    return max(lo, min(hi, val))


def _coerce_rgb(color_val, default=(100, 100, 100)) -> list:
    if isinstance(color_val, (list, tuple)) and len(color_val) >= 3:
        out = [int(_clamp(int(c), 0, 255)) for c in color_val[:3]]
        if len(color_val) >= 4:
            out.append(int(_clamp(int(color_val[3]), 0, 255)))
        return out
    return list(default)


def make_default_platform(**overrides) -> dict:
    """Return a clean Platform dict with all arena_platform.Platform fields."""
    base = {
        "x": 540,
        "y": 460,
        "width": 220,
        "height": 18,
        "anchor": "topleft",
        "image_path": None,
        "image_mode": "stretch",
        "color": [76, 118, 104],
        "opacity": 255,
        "visible": True,
        "hitbox_offset_x": 0,
        "hitbox_offset_y": 0,
        "hitbox_width": None,
        "hitbox_height": 10,
        "landing_tolerance": 8.0,
        "edge_forgiveness": 5.0,
        "platform_type": "pass_through",
        "friction": 1.0,
        "bounce_force": 0.0,
        "breakable_hp": 0,
        "break_delay": 0,
        "respawn_time": 0,
        "move_path": [],
        "move_speed": 1.0,
        "move_loop": True,
        "active": True,
        "z_order": 0,
        "debug_show_hitbox": False,
    }
    base.update(overrides)
    return normalize_platform_dict(base)


def make_platform_preset(preset_name: str, x: int = 540, y: int = 460) -> dict:
    """Build a ready-to-use platform dict from one of the 6 preset types."""
    x = int(x)
    y = int(y)
    if preset_name == "solid":
        return make_default_platform(
            x=x, y=y, width=200, height=24,
            platform_type="solid",
            color=PLATFORM_TYPE_COLORS["solid"],
        )
    if preset_name == "moving":
        x2 = min(ARENA_WIDTH - 220, x + 220)
        if x2 == x:
            x2 = max(20, x - 220)
        return make_default_platform(
            x=x, y=y, width=200, height=18,
            platform_type="moving",
            color=PLATFORM_TYPE_COLORS["moving"],
            move_path=[[x, y], [x2, y]],
            move_speed=1.3,
            move_loop=False,
        )
    if preset_name == "breakable":
        return make_default_platform(
            x=x, y=y, width=180, height=18,
            platform_type="breakable",
            color=PLATFORM_TYPE_COLORS["breakable"],
            breakable_hp=2,
            break_delay=250,
            respawn_time=4000,
        )
    if preset_name == "bouncy":
        return make_default_platform(
            x=x, y=y, width=160, height=18,
            platform_type="bouncy",
            color=PLATFORM_TYPE_COLORS["bouncy"],
            bounce_force=18.0,
        )
    if preset_name == "slippery":
        return make_default_platform(
            x=x, y=y, width=240, height=18,
            platform_type="slippery",
            color=PLATFORM_TYPE_COLORS["slippery"],
            friction=1.35,
        )
    # Default: pass_through
    return make_default_platform(
        x=x, y=y, width=220, height=18,
        platform_type="pass_through",
        color=PLATFORM_TYPE_COLORS["pass_through"],
    )


def make_default_enemy(**overrides) -> dict:
    """Return a clean enemy spawn dict for a wave."""
    base = {
        "type": "CrystalMauler",
        "x": int(ARENA_WIDTH * 0.80),
        "y": None,  # None means spawn on ground (DEFAULT_Y_POS)
        "delay": 0,
        "hp": 1.0,
        "dmg": 1.0,
        "speed": 1.0,
        "elite": False,
        "scale": 1.0,
        "custom_name": None,
        "is_boss": False,
        "ai_profile": None,
        "abilities": None,
        "stat_overrides": {},
    }
    base.update(overrides)
    return normalize_enemy_dict(base)


def make_blank_level(level_id: int = 3) -> dict:
    """Create a fresh starter campaign level ready for editing."""
    lid = max(1, int(level_id))
    bg_key = "waterfall_bg"
    env_label = BACKGROUND_CATALOG[bg_key]["label"]
    data = {
        "schema_version": SCHEMA_VERSION,
        "id": lid,
        "title": f"LEVEL {lid}: CUSTOM ARENA",
        "short_name": f"CUSTOM ARENA {lid}",
        "environment": env_label,
        "bg_attr": bg_key,
        "difficulty": "NORMAL",
        "difficulty_stars": 2,
        "is_boss": (lid % CAMPAIGN_BOSS_INTERVAL == 0),
        "accent": [100, 220, 255],
        "bg_idle": [18, 26, 38, 205],
        "bg_hover": [30, 45, 62, 225],
        "border_idle": [60, 110, 150],
        "arena_width": ARENA_WIDTH,
        "parallax_speed": 0.40,
        "max_item_slots": 4,
        "max_ability_items": 2,
        "hero_upgrade_points_gain": 0,
        "item_upgrade_points_gain": 0,
        "max_item_upgrade_rank": 5,
        "hero_stat_bonuses": {},
        "level_enemy_mults": {"hp": 1.0, "dmg": 1.0, "speed": 1.0},
        "hero_spawn": dict(DEFAULT_HERO_SPAWN),
        "platforms": [
            make_platform_preset("pass_through", x=530, y=GROUND_Y - 100),
        ],
        "waves": [
            {
                "name": "Wave 1",
                "reward": "auto",
                "enemies": [
                    make_default_enemy(type="CrystalMauler", x=int(ARENA_WIDTH * 0.78), delay=0),
                    make_default_enemy(type="GroundMonk", x=int(ARENA_WIDTH * 0.16), delay=1600),
                    make_default_enemy(type="ForestRangerEnemy", x=int(ARENA_WIDTH * 0.88), delay=3200),
                ],
            }
        ],
        "highlights": [],
    }
    data["highlights"] = generate_auto_highlights(data)
    return data


# ──────────────────────────────────────────────────────────────────────────────
#  NORMALIZATION & DIFFICULTY HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def _resolve_anchor_to_topleft(x: float, y: float, w: int, h: int, anchor: str):
    if anchor == "center":
        return int(round(x - w // 2)), int(round(y - h // 2))
    if anchor == "midtop":
        return int(round(x - w // 2)), int(round(y))
    if anchor == "midbottom":
        return int(round(x - w // 2)), int(round(y - h))
    return int(round(x)), int(round(y))


def normalize_platform_dict(raw: dict, normalize_anchor: bool = False) -> dict:
    """Coerce and sanitize a platform dictionary."""
    d = dict(raw or {})
    w = max(20, int(round(float(d.get("width", 200)))))
    h = max(8, int(round(float(d.get("height", 18)))))
    anchor = str(d.get("anchor", "topleft") or "topleft")
    if anchor not in ("topleft", "center", "midtop", "midbottom"):
        anchor = "topleft"

    raw_x = float(d.get("x", 0))
    raw_y = float(d.get("y", 400))
    if normalize_anchor and anchor != "topleft":
        px, py = _resolve_anchor_to_topleft(raw_x, raw_y, w, h, anchor)
        anchor = "topleft"
    else:
        px, py = int(round(raw_x)), int(round(raw_y))

    ptype = str(d.get("platform_type", "solid") or "solid")
    if ptype == "one_way":
        ptype = "pass_through"
    if ptype not in PLATFORM_TYPES:
        ptype = "pass_through"

    imode = str(d.get("image_mode", "stretch") or "stretch")
    if imode not in IMAGE_MODES:
        imode = "stretch"

    img_path = d.get("image_path")
    if img_path is not None:
        img_path = str(img_path).strip() or None

    hb_w = d.get("hitbox_width", None)
    if hb_w is not None:
        try:
            hb_w = max(10, int(round(float(hb_w))))
        except (TypeError, ValueError):
            hb_w = None

    move_path = []
    for pt in (d.get("move_path") or []):
        if isinstance(pt, (list, tuple)) and len(pt) >= 2:
            move_path.append([int(round(float(pt[0]))), int(round(float(pt[1])))])

    return {
        "x": px,
        "y": py,
        "width": w,
        "height": h,
        "anchor": anchor,
        "image_path": img_path,
        "image_mode": imode,
        "color": _coerce_rgb(d.get("color"), PLATFORM_TYPE_COLORS.get(ptype, [100, 100, 100])),
        "opacity": int(_clamp(int(round(float(d.get("opacity", 255)))), 0, 255)),
        "visible": bool(d.get("visible", True)),
        "hitbox_offset_x": int(round(float(d.get("hitbox_offset_x", 0)))),
        "hitbox_offset_y": int(round(float(d.get("hitbox_offset_y", 0)))),
        "hitbox_width": hb_w,
        "hitbox_height": max(2, int(round(float(d.get("hitbox_height", 10))))),
        "landing_tolerance": max(1.0, float(d.get("landing_tolerance", 8.0))),
        "edge_forgiveness": max(0.0, float(d.get("edge_forgiveness", 5.0))),
        "platform_type": ptype,
        "friction": max(0.1, float(d.get("friction", 1.0))),
        "bounce_force": max(0.0, float(d.get("bounce_force", 0.0))),
        "breakable_hp": max(0, int(round(float(d.get("breakable_hp", 0))))),
        "break_delay": max(0, int(round(float(d.get("break_delay", 0))))),
        "respawn_time": max(0, int(round(float(d.get("respawn_time", 0))))),
        "move_path": move_path,
        "move_speed": max(0.1, float(d.get("move_speed", 1.0))),
        "move_loop": bool(d.get("move_loop", True)),
        "active": bool(d.get("active", True)),
        "z_order": int(round(float(d.get("z_order", 0)))),
        "debug_show_hitbox": bool(d.get("debug_show_hitbox", False)),
    }


def normalize_enemy_dict(raw: dict) -> dict:
    """Coerce and sanitize an enemy spawn dict (backwards-compatible with Phase 1 overrides)."""
    d = dict(raw or {})
    etype = str(d.get("type") or d.get("cls") or "CrystalMauler")
    raw_y = d.get("y", None)
    if raw_y is not None and raw_y != "":
        try:
            y_val = int(round(float(raw_y)))
        except (TypeError, ValueError):
            y_val = None
    else:
        y_val = None

    raw_scale = d.get("scale", 1.0)
    try:
        scale_val = round(_clamp(float(raw_scale if raw_scale is not None else 1.0), 0.4, 3.0), 3)
    except (TypeError, ValueError):
        scale_val = 1.0

    cname = d.get("custom_name", None)
    if cname is not None:
        cname = str(cname).strip() or None

    ai_prof = d.get("ai_profile", None)
    if ai_prof is not None:
        ai_prof = str(ai_prof).strip() or None
        if ai_prof and ai_prof not in AI_PROFILES:
            ai_prof = None

    abilities_raw = d.get("abilities", None)
    if isinstance(abilities_raw, list):
        abilities_val = []
        for item in abilities_raw:
            if isinstance(item, str) and item.strip():
                abilities_val.append(item.strip())
            elif isinstance(item, dict) and (item.get("id") or item.get("kind")):
                abilities_val.append(copy.deepcopy(item))
    else:
        abilities_val = None

    so_raw = d.get("stat_overrides", None)
    stat_overrides = dict(so_raw) if isinstance(so_raw, dict) else {}

    out = {
        "type": etype,
        "x": int(round(float(d.get("x", int(ARENA_WIDTH * 0.80))))),
        "y": y_val,
        "delay": max(0, int(round(float(d.get("delay", 0))))),
        "hp": round(max(0.1, float(d.get("hp", 1.0))), 3),
        "dmg": round(max(0.1, float(d.get("dmg", 1.0))), 3),
        "speed": round(max(0.1, float(d.get("speed", 1.0))), 3),
        "elite": bool(d.get("elite", False)),
        "scale": scale_val,
        "custom_name": cname,
        "is_boss": bool(d.get("is_boss", False)),
        "ai_profile": ai_prof,
        "abilities": abilities_val,
        "stat_overrides": stat_overrides,
    }
    return out


def normalize_level_data(raw: dict, normalize_anchor: bool = False) -> dict:
    """Normalize a loaded or edited level dictionary into canonical schema v1."""
    d = copy.deepcopy(raw) if isinstance(raw, dict) else {}

    try:
        lid = int(d.get("id", 3))
    except (TypeError, ValueError):
        lid = 3

    bg_attr = str(d.get("bg_attr", "waterfall_bg") or "waterfall_bg")
    default_env = BACKGROUND_CATALOG.get(bg_attr, {}).get("label", "Custom Arena")

    diff = str(d.get("difficulty", "NORMAL") or "NORMAL").upper()
    if diff not in ("EASY", "NORMAL", "HARD"):
        diff = "NORMAL"

    default_stars = {"EASY": 1, "NORMAL": 2, "HARD": 3}[diff]
    try:
        stars = int(_clamp(int(d.get("difficulty_stars", default_stars)), 1, 3))
    except (TypeError, ValueError):
        stars = default_stars

    try:
        arena_w = int(_clamp(int(round(float(d.get("arena_width", ARENA_WIDTH)))), ARENA_WIDTH, 4096))
    except (TypeError, ValueError):
        arena_w = ARENA_WIDTH

    try:
        p_speed = round(_clamp(float(d.get("parallax_speed", 0.40)), 0.0, 1.0), 3)
    except (TypeError, ValueError):
        p_speed = 0.40

    try:
        max_slots = int(_clamp(int(round(float(d.get("max_item_slots", 4)))), 1, 10))
    except (TypeError, ValueError):
        max_slots = 4

    try:
        max_abilities = int(_clamp(int(round(float(d.get("max_ability_items", 2)))), 0, 10))
    except (TypeError, ValueError):
        max_abilities = 2

    try:
        hero_pts_gain = int(_clamp(int(round(float(d.get("hero_upgrade_points_gain", 0)))), 0, 50))
    except (TypeError, ValueError):
        hero_pts_gain = 0

    try:
        item_pts_gain = int(_clamp(int(round(float(d.get("item_upgrade_points_gain", 0)))), 0, 50))
    except (TypeError, ValueError):
        item_pts_gain = 0

    raw_shared_pts = d.get("upgrade_points_gain", None)
    if raw_shared_pts is not None:
        try:
            shared_pts_gain = int(_clamp(int(round(float(raw_shared_pts))), 0, 50))
        except (TypeError, ValueError):
            shared_pts_gain = max(hero_pts_gain, item_pts_gain)
    else:
        shared_pts_gain = max(hero_pts_gain, item_pts_gain)

    try:
        max_forge_rank = int(_clamp(int(round(float(d.get("max_item_upgrade_rank", 6)))), 1, 15))
    except (TypeError, ValueError):
        max_forge_rank = 6

    raw_hsb = d.get("hero_stat_bonuses")
    hero_stat_bonuses = {}
    if isinstance(raw_hsb, dict):
        for k, v in raw_hsb.items():
            try:
                hero_stat_bonuses[str(k)] = round(float(v), 4)
            except (TypeError, ValueError):
                pass

    raw_lem = d.get("level_enemy_mults")
    if isinstance(raw_lem, dict):
        try:
            lem_hp = round(max(0.1, float(raw_lem.get("hp", 1.0))), 3)
        except (TypeError, ValueError):
            lem_hp = 1.0
        try:
            lem_dmg = round(max(0.1, float(raw_lem.get("dmg", 1.0))), 3)
        except (TypeError, ValueError):
            lem_dmg = 1.0
        try:
            lem_spd = round(max(0.1, float(raw_lem.get("speed", 1.0))), 3)
        except (TypeError, ValueError):
            lem_spd = 1.0
        level_enemy_mults = {"hp": lem_hp, "dmg": lem_dmg, "speed": lem_spd}
    else:
        level_enemy_mults = {"hp": 1.0, "dmg": 1.0, "speed": 1.0}

    hero_spawn_raw = d.get("hero_spawn") or {}
    if isinstance(hero_spawn_raw, (list, tuple)) and len(hero_spawn_raw) >= 2:
        hs_x, hs_y = hero_spawn_raw[0], hero_spawn_raw[1]
    elif isinstance(hero_spawn_raw, dict):
        hs_x = hero_spawn_raw.get("x", DEFAULT_HERO_SPAWN["x"])
        hs_y = hero_spawn_raw.get("y", DEFAULT_HERO_SPAWN["y"])
    else:
        hs_x, hs_y = DEFAULT_HERO_SPAWN["x"], DEFAULT_HERO_SPAWN["y"]
    hero_spawn = {
        "x": int(_clamp(int(round(float(hs_x))), 25, arena_w - 25)),
        "y": int(_clamp(int(round(float(hs_y))), 60, GROUND_Y)),
    }

    platforms = [
        normalize_platform_dict(p, normalize_anchor=normalize_anchor)
        for p in (d.get("platforms") or [])
        if isinstance(p, dict)
    ]

    waves = []
    for idx, w in enumerate(d.get("waves") or []):
        if isinstance(w, list):
            enemies_raw = w
            w_name = f"Wave {idx + 1}"
            w_reward = "auto"
        elif isinstance(w, dict):
            enemies_raw = w.get("enemies") or []
            w_name = str(w.get("name") or f"Wave {idx + 1}")
            w_reward = str(w.get("reward") or "auto")
            if w_reward not in VALID_REWARD_IDS:
                w_reward = "auto"
        else:
            continue
        enemies = [normalize_enemy_dict(e) for e in enemies_raw if isinstance(e, dict)]
        waves.append({
            "name": w_name,
            "reward": w_reward,
            "enemies": enemies,
        })

    short_name = str(d.get("short_name") or f"CUSTOM ARENA {lid}").strip() or f"CUSTOM ARENA {lid}"
    title = str(d.get("title") or f"LEVEL {lid}: {short_name}").strip() or f"LEVEL {lid}: {short_name}"

    highlights = [str(h) for h in (d.get("highlights") or []) if str(h).strip()][:3]

    out = {
        "schema_version": SCHEMA_VERSION,
        "id": lid,
        "title": title,
        "short_name": short_name,
        "environment": str(d.get("environment") or default_env),
        "bg_attr": bg_attr,
        "difficulty": diff,
        "difficulty_stars": stars,
        "is_boss": bool(d.get("is_boss", lid > 0 and lid % CAMPAIGN_BOSS_INTERVAL == 0)),
        "accent": _coerce_rgb(d.get("accent"), [100, 220, 255])[:3],
        "bg_idle": _coerce_rgb(d.get("bg_idle"), [18, 26, 38, 205]),
        "bg_hover": _coerce_rgb(d.get("bg_hover"), [30, 45, 62, 225]),
        "border_idle": _coerce_rgb(d.get("border_idle"), [60, 110, 150])[:3],
        "arena_width": arena_w,
        "parallax_speed": p_speed,
        "max_item_slots": max_slots,
        "max_ability_items": max_abilities,
        "upgrade_points_gain": shared_pts_gain,
        "hero_upgrade_points_gain": hero_pts_gain,
        "item_upgrade_points_gain": item_pts_gain,
        "max_item_upgrade_rank": max_forge_rank,
        "hero_stat_bonuses": hero_stat_bonuses,
        "level_enemy_mults": level_enemy_mults,
        "hero_spawn": hero_spawn,
        "platforms": platforms,
        "waves": waves,
        "highlights": highlights,
    }
    if not out["highlights"]:
        out["highlights"] = generate_auto_highlights(out)
    return out


def compute_cumulative_upgrade_points(level_id: int, levels_map: dict) -> dict:
    """
    Sum centralized Upgrade Points (and legacy per-bucket Hero/Item point gains)
    across all levels with ID <= level_id.
    Allows e.g. Level 1 = 0 pts, Level 2 = +1 (1 total), working identically
    whether unlocked progressively or via Unlock All Levels.
    """
    target_id = int(level_id)
    total_shared = 0
    total_hero = 0
    total_item = 0
    gain_here_shared = 0
    gain_here_h = 0
    gain_here_i = 0

    for lid_raw, cfg in (levels_map or {}).items():
        try:
            lid = int(lid_raw)
        except (TypeError, ValueError):
            continue
        if lid > target_id or not isinstance(cfg, dict):
            continue
        h_gain = max(0, int(cfg.get("hero_upgrade_points_gain", 0) or 0))
        i_gain = max(0, int(cfg.get("item_upgrade_points_gain", 0) or 0))
        raw_s = cfg.get("upgrade_points_gain", None)
        s_gain = max(0, int(raw_s or 0)) if raw_s is not None else max(h_gain, i_gain)
        total_shared += s_gain
        total_hero += h_gain
        total_item += i_gain
        if lid == target_id:
            gain_here_shared = s_gain
            gain_here_h = h_gain
            gain_here_i = i_gain

    return {
        "total_points": total_shared,
        "points_gain": gain_here_shared,
        "hero_points": total_hero,
        "item_points": total_item,
        "hero_gain": gain_here_h,
        "item_gain": gain_here_i,
    }


def compute_difficulty_counts(base_count: int) -> list:
    """Compute Easy (-30%), Normal (Base), and Hard (+50%) enemy counts using round-half-up."""
    tiers = []
    for key, label, stars, mult, modifier, color in DIFFICULTY_TIERS:
        enemies = max(1, int(base_count * mult + 0.5)) if base_count > 0 else 0
        tiers.append({
            "key": key,
            "label": label,
            "stars": stars,
            "enemies": enemies,
            "mult": mult,
            "modifier": modifier,
            "color": color,
        })
    return tiers


def generate_auto_highlights(level_data: dict) -> list:
    """Generate 3 concise Campaign Tooltip highlight bullets from level contents."""
    waves = level_data.get("waves") or []
    counts = [len(w.get("enemies") or []) for w in waves]
    if counts:
        split = " -> ".join(str(c) for c in counts)
        line1 = f"{len(counts)} Wave{'s' if len(counts) != 1 else ''} ({split} enemies)"
    else:
        line1 = "0 Waves configured"

    seen_types = []
    elite_cnt = 0
    for w in waves:
        for e in (w.get("enemies") or []):
            t = e.get("type", "CrystalMauler")
            disp = ENEMY_CATALOG.get(t, {}).get("name", t)
            if disp not in seen_types:
                seen_types.append(disp)
            if e.get("elite"):
                elite_cnt += 1
    roster = ", ".join(seen_types) if seen_types else "No enemies"
    if elite_cnt > 0:
        line2 = f"{roster} ({elite_cnt} Elite{'s' if elite_cnt != 1 else ''})"
    else:
        line2 = roster

    plats = level_data.get("platforms") or []
    if not plats:
        line3 = "Flat arena floor (no elevated platforms)"
    else:
        ptypes = []
        for p in plats:
            pt = p.get("platform_type", "pass_through").replace("_", "-")
            if p.get("move_path") and pt != "moving":
                pt = "moving"
            if pt not in ptypes:
                ptypes.append(pt)
        line3 = f"{len(plats)} platform{'s' if len(plats) != 1 else ''} ({', '.join(ptypes)})"

    return [line1, line2, line3]


# ──────────────────────────────────────────────────────────────────────────────
#  BUILT-IN LEVEL TEMPLATES (Synced with wave_manager.py)
# ──────────────────────────────────────────────────────────────────────────────
def get_builtin_level_dict(level_id: int) -> dict:
    """Return a full editable copy of built-in Level 1 or Level 2."""
    W = ARENA_WIDTH
    gy = GROUND_Y

    if int(level_id) == 1:
        raw = {
            "id": 1,
            "title": "LEVEL 1: WATERFALL PLAINS",
            "short_name": "WATERFALL PLAINS",
            "environment": "Waterfall & Plains (Day)",
            "bg_attr": "waterfall_bg",
            "difficulty": "NORMAL",
            "difficulty_stars": 2,
            "is_boss": False,
            "accent": [100, 220, 255],
            "bg_idle": [18, 26, 38, 205],
            "bg_hover": [30, 45, 62, 225],
            "border_idle": [60, 110, 150],
            "arena_width": ARENA_WIDTH,
            "parallax_speed": 0.40,
            "max_item_slots": 4,
            "max_ability_items": 2,
            "hero_upgrade_points_gain": 0,
            "item_upgrade_points_gain": 0,
            "max_item_upgrade_rank": 5,
            "hero_stat_bonuses": {},
            "level_enemy_mults": {"hp": 1.0, "dmg": 1.0, "speed": 1.0},
            "hero_spawn": dict(DEFAULT_HERO_SPAWN),
            "platforms": [
                {"x": int(W * 0.28), "y": gy - 95,  "width": 230, "height": 18, "anchor": "midtop", "platform_type": "pass_through", "color": [72, 108, 96]},
                {"x": int(W * 0.72), "y": gy - 95,  "width": 230, "height": 18, "anchor": "midtop", "platform_type": "pass_through", "color": [72, 108, 96]},
                {"x": int(W * 0.50), "y": gy - 170, "width": 280, "height": 18, "anchor": "midtop", "platform_type": "pass_through", "color": [88, 128, 114]},
            ],
            "waves": [
                {
                    "name": "Wave 1 - Scout Swarm",
                    "reward": "auto",
                    "enemies": [
                        {"type": "CrystalMauler",     "x": int(W * 0.80), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 0},
                        {"type": "GroundMonk",        "x": int(W * 0.14), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 1800},
                        {"type": "CrystalMauler",     "x": int(W * 0.86), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 3600},
                        {"type": "GroundMonk",        "x": int(W * 0.90), "hp": 1.0, "dmg": 1.0, "speed": 1.05, "elite": False, "delay": 5400},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.88), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 7400},
                    ],
                },
                {
                    "name": "Wave 2 - Pincer Ambush",
                    "reward": "auto",
                    "enemies": [
                        {"type": "CrystalMauler",     "x": int(W * 0.78), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 0},
                        {"type": "GroundMonk",        "x": int(W * 0.12), "hp": 1.0, "dmg": 1.0, "speed": 1.05, "elite": False, "delay": 1600},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.88), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 3400},
                        {"type": "CrystalMauler",     "x": int(W * 0.08), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 5000},
                        {"type": "GroundMonk",        "x": int(W * 0.84), "hp": 1.0, "dmg": 1.0, "speed": 1.10, "elite": False, "delay": 6800},
                        {"type": "CrystalMauler",     "x": int(W * 0.14), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 8400},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.92), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 10200},
                        {"type": "GroundMonk",        "x": int(W * 0.82), "hp": 1.0, "dmg": 1.0, "speed": 1.10, "elite": False, "delay": 11800},
                    ],
                },
                {
                    "name": "Wave 3 - Overwhelming Horde",
                    "reward": "auto",
                    "enemies": [
                        {"type": "CrystalMauler",     "x": int(W * 0.78), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 0},
                        {"type": "GroundMonk",        "x": int(W * 0.12), "hp": 1.0,  "dmg": 1.0,  "speed": 1.05, "elite": False, "delay": 1500},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.88), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 3000},
                        {"type": "CrystalMauler",     "x": int(W * 0.10), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 4600},
                        {"type": "CrystalMauler",     "x": int(W * 0.84), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 6200},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.08), "hp": 1.0,  "dmg": 1.0,  "speed": 1.05, "elite": False, "delay": 7800},
                        {"type": "CrystalMauler",     "x": int(W * 0.80), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 9400},
                        {"type": "GroundMonk",        "x": int(W * 0.14), "hp": 1.0,  "dmg": 1.0,  "speed": 1.10, "elite": False, "delay": 11000},
                        {"type": "CrystalMauler",     "x": int(W * 0.86), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 12600},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.92), "hp": 1.0,  "dmg": 1.0,  "speed": 1.05, "elite": False, "delay": 14200},
                        {"type": "GroundMonk",        "x": int(W * 0.10), "hp": 1.0,  "dmg": 1.0,  "speed": 1.10, "elite": False, "delay": 15800},
                        {"type": "CrystalMauler",     "x": int(W * 0.88), "hp": 1.75, "dmg": 1.25, "speed": 1.15, "elite": True,  "delay": 18000},
                    ],
                },
            ],
            "highlights": [
                "3 Waves (5 -> 8 -> 12 enemies)",
                "Crystal Maulers, Ground Monks, Forest Rangers & Elite",
                "3 tiered stone ledges for aerial mobility",
            ],
        }
        return normalize_level_data(raw, normalize_anchor=True)

    if int(level_id) == 2:
        plat_w = 220
        left_x = int(W * 0.31)
        right_x = int(W * 0.69) - plat_w
        mid_y = gy - 175
        raw = {
            "id": 2,
            "title": "LEVEL 2: DARK FOREST",
            "short_name": "DARK FOREST",
            "environment": "Dark Forest (Night)",
            "bg_attr": "dark_forest_bg",
            "difficulty": "HARD",
            "difficulty_stars": 3,
            "is_boss": False,
            "accent": [255, 130, 220],
            "bg_idle": [30, 18, 38, 205],
            "bg_hover": [52, 30, 64, 225],
            "border_idle": [130, 60, 110],
            "arena_width": ARENA_WIDTH,
            "parallax_speed": 0.40,
            "max_item_slots": 4,
            "max_ability_items": 2,
            "hero_upgrade_points_gain": 1,
            "item_upgrade_points_gain": 1,
            "max_item_upgrade_rank": 5,
            "hero_stat_bonuses": {},
            "level_enemy_mults": {"hp": 1.0, "dmg": 1.0, "speed": 1.0},
            "hero_spawn": dict(DEFAULT_HERO_SPAWN),
            "platforms": [
                {"x": int(W * 0.22), "y": gy - 95, "width": 210, "height": 18, "anchor": "midtop", "platform_type": "pass_through", "color": [78, 56, 98]},
                {"x": int(W * 0.78), "y": gy - 95, "width": 210, "height": 18, "anchor": "midtop", "platform_type": "pass_through", "color": [78, 56, 98]},
                {
                    "x": left_x, "y": mid_y, "width": plat_w, "height": 18, "anchor": "topleft",
                    "platform_type": "pass_through", "color": [108, 70, 134],
                    "move_path": [[left_x, mid_y], [right_x, mid_y]],
                    "move_speed": 1.25, "move_loop": False,
                },
            ],
            "waves": [
                {
                    "name": "Wave 1 - Forest Ambush",
                    "reward": "auto",
                    "enemies": [
                        {"type": "GroundMonk",        "x": int(W * 0.78), "hp": 1.0, "dmg": 1.0, "speed": 1.05, "elite": False, "delay": 0},
                        {"type": "CrystalMauler",     "x": int(W * 0.12), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 1600},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.88), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 3300},
                        {"type": "GroundMonk",        "x": int(W * 0.08), "hp": 1.0, "dmg": 1.0, "speed": 1.10, "elite": False, "delay": 5000},
                        {"type": "CrystalMauler",     "x": int(W * 0.84), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 6700},
                        {"type": "GroundMonk",        "x": int(W * 0.10), "hp": 1.0, "dmg": 1.0, "speed": 1.10, "elite": False, "delay": 8400},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.92), "hp": 1.0, "dmg": 1.0, "speed": 1.05, "elite": False, "delay": 10200},
                    ],
                },
                {
                    "name": "Wave 2 - Relentless Swarm",
                    "reward": "auto",
                    "enemies": [
                        {"type": "GroundMonk",        "x": int(W * 0.76), "hp": 1.0, "dmg": 1.0, "speed": 1.10, "elite": False, "delay": 0},
                        {"type": "CrystalMauler",     "x": int(W * 0.12), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 1500},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.90), "hp": 1.0, "dmg": 1.0, "speed": 1.05, "elite": False, "delay": 3000},
                        {"type": "CrystalMauler",     "x": int(W * 0.08), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 4600},
                        {"type": "GroundMonk",        "x": int(W * 0.82), "hp": 1.0, "dmg": 1.0, "speed": 1.10, "elite": False, "delay": 6200},
                        {"type": "CrystalMauler",     "x": int(W * 0.14), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 7800},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.88), "hp": 1.0, "dmg": 1.0, "speed": 1.05, "elite": False, "delay": 9400},
                        {"type": "CrystalMauler",     "x": int(W * 0.10), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 11000},
                        {"type": "GroundMonk",        "x": int(W * 0.86), "hp": 1.0, "dmg": 1.0, "speed": 1.15, "elite": False, "delay": 12600},
                        {"type": "CrystalMauler",     "x": int(W * 0.12), "hp": 1.0, "dmg": 1.0, "speed": 1.0,  "elite": False, "delay": 14200},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.92), "hp": 1.0, "dmg": 1.0, "speed": 1.10, "elite": False, "delay": 15800},
                    ],
                },
                {
                    "name": "Wave 3 - Nightmare Assault",
                    "reward": "auto",
                    "enemies": [
                        {"type": "GroundMonk",        "x": int(W * 0.78), "hp": 1.0,  "dmg": 1.0,  "speed": 1.10, "elite": False, "delay": 0},
                        {"type": "CrystalMauler",     "x": int(W * 0.12), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 1400},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.88), "hp": 1.0,  "dmg": 1.0,  "speed": 1.05, "elite": False, "delay": 2800},
                        {"type": "CrystalMauler",     "x": int(W * 0.08), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 4200},
                        {"type": "GroundMonk",        "x": int(W * 0.84), "hp": 1.0,  "dmg": 1.0,  "speed": 1.15, "elite": False, "delay": 5600},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.10), "hp": 1.0,  "dmg": 1.0,  "speed": 1.05, "elite": False, "delay": 7000},
                        {"type": "GroundMonk",        "x": int(W * 0.90), "hp": 1.0,  "dmg": 1.0,  "speed": 1.15, "elite": False, "delay": 8500},
                        {"type": "CrystalMauler",     "x": int(W * 0.06), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 10000},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.86), "hp": 1.0,  "dmg": 1.0,  "speed": 1.10, "elite": False, "delay": 11500},
                        {"type": "CrystalMauler",     "x": int(W * 0.14), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 13000},
                        {"type": "GroundMonk",        "x": int(W * 0.82), "hp": 1.0,  "dmg": 1.0,  "speed": 1.20, "elite": False, "delay": 14500},
                        {"type": "CrystalMauler",     "x": int(W * 0.10), "hp": 1.0,  "dmg": 1.0,  "speed": 1.0,  "elite": False, "delay": 16000},
                        {"type": "ForestRangerEnemy", "x": int(W * 0.92), "hp": 1.0,  "dmg": 1.0,  "speed": 1.10, "elite": False, "delay": 17500},
                        {"type": "GroundMonk",        "x": int(W * 0.08), "hp": 1.80, "dmg": 1.30, "speed": 1.25, "elite": True,  "delay": 19500},
                        {"type": "CrystalMauler",     "x": int(W * 0.90), "hp": 2.00, "dmg": 1.40, "speed": 1.15, "elite": True,  "delay": 21500},
                    ],
                },
            ],
            "highlights": [
                "3 Waves (7 -> 11 -> 15 enemies)",
                "Melee flanks, Forest Ranger archers & Dual Elites",
                "Outer ledges + moving center platform",
            ],
        }
        return normalize_level_data(raw, normalize_anchor=True)

    return make_blank_level(level_id=level_id)


# ──────────────────────────────────────────────────────────────────────────────
#  JSON PERSISTENCE & DISCOVERY
# ──────────────────────────────────────────────────────────────────────────────
def get_campaign_levels_dir() -> str:
    return resource_path(CAMPAIGN_LEVELS_DIR)


def default_level_filename(level_id: int) -> str:
    return f"level_{max(1, int(level_id))}.json"


def save_level_to_json(level_data: dict, file_path: str) -> str:
    """Normalize and save a level dict as formatted UTF-8 JSON."""
    normalized = normalize_level_data(level_data)
    abs_path = os.path.abspath(file_path)
    parent = os.path.dirname(abs_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as fh:
        json.dump(normalized, fh, indent=2)
        fh.write("\n")
    return abs_path


def load_level_from_json(file_path: str, normalize_anchor: bool = False) -> dict:
    """Load and normalize a campaign level JSON file."""
    with open(file_path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise ValueError(f"Expected JSON object in '{file_path}', got {type(raw).__name__}")
    return normalize_level_data(raw, normalize_anchor=normalize_anchor)


def discover_custom_levels(levels_dir: str = None) -> dict:
    """
    Scan `levels_dir` (defaults to `campaign_levels/`) for `*.json` level files.
    Invalid JSON files are skipped with a warning rather than crashing startup.
    Returns an OrderedDict[int, dict] sorted by ascending level ID.
    """
    target_dir = levels_dir if levels_dir is not None else get_campaign_levels_dir()
    if not target_dir or not os.path.isdir(target_dir):
        return OrderedDict()

    found = {}
    for entry in sorted(os.listdir(target_dir)):
        if not entry.lower().endswith(".json"):
            continue
        full_path = os.path.join(target_dir, entry)
        if not os.path.isfile(full_path):
            continue
        try:
            lvl = load_level_from_json(full_path)
            lid = int(lvl["id"])
            if lid < 1:
                print(f"[CampaignLevels] Warning: skipping '{entry}' with invalid id={lid}")
                continue
            lvl["_source_path"] = full_path
            found[lid] = lvl
        except Exception as exc:
            print(f"[CampaignLevels] Warning: failed to load '{entry}': {exc}")

    return OrderedDict((lid, found[lid]) for lid in sorted(found))


# ──────────────────────────────────────────────────────────────────────────────
#  VALIDATION & REACHABILITY CHECK
# ──────────────────────────────────────────────────────────────────────────────
def _platform_bounds(plat: dict) -> tuple:
    """Return (left, right, top, bounce_height) covering static or moving paths."""
    w = max(20, int(plat.get("width", 200)))
    x, y = _resolve_anchor_to_topleft(
        plat.get("x", 0),
        plat.get("y", 400),
        w,
        int(plat.get("height", 18)),
        plat.get("anchor", "topleft"),
    )
    move_path = plat.get("move_path") or []
    if move_path:
        xs = [int(pt[0]) for pt in move_path] + [x]
        ys = [int(pt[1]) for pt in move_path] + [y]
        left = min(xs)
        right = max(xs) + w
        top_min = min(ys)
        top_max = max(ys)
    else:
        left = x
        right = x + w
        top_min = y
        top_max = y

    bounce = float(plat.get("bounce_force", 0.0))
    bounce_h = (bounce ** 2) / (2.0 * HERO_GRAVITY) if (plat.get("platform_type") == "bouncy" and bounce > 0) else 0.0
    return left, right, top_min, top_max, bounce_h


def validate_level_data(level_data: dict) -> list:
    """
    Validate a level dictionary and return a list of issue dicts:
        [{"severity": "error" | "warning", "message": str}, ...]
    """
    issues = []

    def add(sev: str, msg: str):
        issues.append({"severity": sev, "message": msg})

    lid = level_data.get("id", 0)
    try:
        lid_int = int(lid)
    except (TypeError, ValueError):
        lid_int = 0
    if lid_int < 1:
        add("error", f"Level ID must be >= 1 (got {lid!r}).")

    if not str(level_data.get("title", "")).strip():
        add("warning", "Level title is empty.")
    if not str(level_data.get("short_name", "")).strip():
        add("warning", "Short name is empty.")

    arena_w = max(ARENA_WIDTH, int(level_data.get("arena_width", ARENA_WIDTH) or ARENA_WIDTH))

    bg_attr = level_data.get("bg_attr", "")
    if bg_attr not in BACKGROUND_CATALOG:
        add("warning", f"Unknown background '{bg_attr}'. Falling back to waterfall_bg.")

    waves = level_data.get("waves") or []
    if not waves:
        add("error", "Level has no waves. Add at least 1 wave.")
    else:
        for wi, w in enumerate(waves, 1):
            enemies = w.get("enemies") if isinstance(w, dict) else w
            if not enemies:
                add("error", f"Wave {wi} has 0 enemies.")
                continue
            for ei, e in enumerate(enemies, 1):
                etype = e.get("type", "")
                if etype not in ENEMY_CATALOG:
                    add("error", f"Wave {wi} Enemy #{ei}: unknown enemy type '{etype}'.")
                ex = float(e.get("x", 0))
                if ex < 15 or ex > arena_w - 15:
                    add("warning", f"Wave {wi} Enemy #{ei}: X={int(ex)} is near or outside arena bounds (15..{arena_w - 15}).")
                ey = e.get("y")
                if ey is not None and (float(ey) < 0 or float(ey) > GROUND_Y + 5):
                    add("warning", f"Wave {wi} Enemy #{ei}: Y={int(ey)} is outside playable height (0..{GROUND_Y}).")

    plats = level_data.get("platforms") or []
    active_plats = []
    for pi, p in enumerate(plats, 1):
        w = int(p.get("width", 200))
        h = int(p.get("height", 18))
        px, py = _resolve_anchor_to_topleft(
            p.get("x", 0), p.get("y", 400), w, h, p.get("anchor", "topleft")
        )
        if px + w <= 0 or px >= arena_w or py >= ARENA_HEIGHT or py + h <= 0:
            add("warning", f"Platform #{pi} lies completely outside the {arena_w}x{ARENA_HEIGHT} arena.")
        if py < HUD_TOP_HEIGHT:
            add("warning", f"Platform #{pi} (y={py}) overlaps the top HUD zone (y < {HUD_TOP_HEIGHT}).")

        ptype = p.get("platform_type", "pass_through")
        if ptype == "breakable" and int(p.get("breakable_hp", 0)) <= 0:
            add("warning", f"Platform #{pi} is 'breakable' but breakable_hp is 0 (it will never break).")
        if ptype == "bouncy" and float(p.get("bounce_force", 0.0)) <= 0.0:
            add("warning", f"Platform #{pi} is 'bouncy' but bounce_force is 0.")
        if ptype == "moving" and len(p.get("move_path") or []) < 2:
            add("warning", f"Platform #{pi} is 'moving' but has fewer than 2 waypoints.")

        if p.get("active", True):
            active_plats.append((pi, p))

    # Reachability BFS from ground (y = GROUND_Y)
    if active_plats:
        # Base jump can climb ~140.8px; allow +6px tolerance for platform hitbox thickness & edge forgiveness
        base_jump = HERO_MAX_JUMP_HEIGHT + 6.0
        reachable = set()
        queue = deque([("ground", 0, arena_w, GROUND_Y, 0.0)])

        bounds = {idx: _platform_bounds(p) for idx, p in active_plats}
        while queue:
            _tag, src_l, src_r, src_top, src_bounce = queue.popleft()
            max_climb = max(base_jump, src_bounce + 6.0)
            for idx, _p in active_plats:
                if idx in reachable:
                    continue
                pl, pr, p_top_min, p_top_max, p_bounce = bounds[idx]
                # Can reach if any point of the platform's vertical travel is at or below src_top,
                # OR within max_climb above src_top (and reasonably reachable horizontally).
                horiz_gap = max(0, pl - src_r, src_l - pr)
                if p_top_max >= src_top - max_climb and horiz_gap <= 520:
                    reachable.add(idx)
                    queue.append((f"plat_{idx}", pl, pr, p_top_min, p_bounce))

        for idx, _p in active_plats:
            if idx not in reachable:
                add("warning", f"Platform #{idx} may be unreachable from ground (max jump height is ~{int(HERO_MAX_JUMP_HEIGHT)} px).")

    return issues


# ──────────────────────────────────────────────────────────────────────────────
#  PYTHON CODE EXPORTER (Paste-Ready for wave_manager.py)
# ──────────────────────────────────────────────────────────────────────────────
def export_level_as_python(level_data: dict) -> str:
    """Generate clean, syntactically valid Python snippets ready to paste into wave_manager.py."""
    lvl = normalize_level_data(level_data, normalize_anchor=True)
    lid = lvl["id"]
    src_w = float(lvl.get("arena_width", ARENA_WIDTH) or ARENA_WIDTH)
    lines = [
        f"# === Generated Campaign Level {lid}: {lvl['title']} ===",
        "",
        "# 1) Paste inside _build_level_waves(level, screen_w) in wave_manager.py (indent 4 spaces):",
        f"if level == {lid}:",
        "    waves = [",
    ]
    for wi, w in enumerate(lvl["waves"], 1):
        wname = w.get("name") or f"Wave {wi}"
        lines.append(f"        # {wname} ({len(w['enemies'])} enemies)")
        lines.append("        [")
        for e in w["enemies"]:
            ratio = round(e["x"] / src_w, 4)
            parts = [
                f"'cls': {e['type']}",
                f"'x': W * {ratio}",
            ]
            if e.get("y") is not None:
                parts.append(f"'y': {int(e['y'])}")
            parts.extend([
                f"'hp': {e['hp']}",
                f"'dmg': {e['dmg']}",
                f"'speed': {e['speed']}",
                f"'elite': {e['elite']}",
                f"'delay': {e['delay']}",
            ])
            if e.get("scale", 1.0) != 1.0:
                parts.append(f"'scale': {e['scale']}")
            if e.get("custom_name"):
                parts.append(f"'custom_name': {e['custom_name']!r}")
            if e.get("is_boss"):
                parts.append(f"'is_boss': True")
            if e.get("ai_profile"):
                parts.append(f"'ai_profile': {e['ai_profile']!r}")
            if e.get("abilities") is not None:
                parts.append(f"'abilities': {e['abilities']!r}")
            if e.get("stat_overrides"):
                parts.append(f"'stat_overrides': {e['stat_overrides']!r}")
            lines.append("            {" + ", ".join(parts) + "},")
        lines.append("        ],")
    lines.extend([
        "    ]",
        "",
        "# 2) Paste inside build_level_platforms(level, screen_w, ground_y) in wave_manager.py (indent 4 spaces):",
        f"if level == {lid}:",
        "    platforms = [",
    ])
    for p in lvl["platforms"]:
        dy = GROUND_Y - int(p["y"])
        y_expr = f"gy - {dy}" if dy >= 0 else f"gy + {-dy}"
        p_dict_lines = [
            f"'x': int(W * {round(p['x'] / src_w, 4)})",
            f"'y': {y_expr}",
            f"'width': {p['width']}",
            f"'height': {p['height']}",
            f"'anchor': {p['anchor']!r}",
            f"'platform_type': {p['platform_type']!r}",
            f"'color': {tuple(p['color'][:3])!r}",
        ]
        if p.get("image_path"):
            p_dict_lines.append(f"'image_path': {p['image_path']!r}")
            p_dict_lines.append(f"'image_mode': {p['image_mode']!r}")
        if p.get("opacity", 255) != 255:
            p_dict_lines.append(f"'opacity': {p['opacity']}")
        if p.get("friction", 1.0) != 1.0:
            p_dict_lines.append(f"'friction': {p['friction']}")
        if p.get("bounce_force", 0.0) > 0:
            p_dict_lines.append(f"'bounce_force': {p['bounce_force']}")
        if p.get("breakable_hp", 0) > 0:
            p_dict_lines.append(f"'breakable_hp': {p['breakable_hp']}")
            p_dict_lines.append(f"'break_delay': {p['break_delay']}")
            p_dict_lines.append(f"'respawn_time': {p['respawn_time']}")
        if p.get("move_path"):
            pts = [tuple(pt) for pt in p["move_path"]]
            p_dict_lines.append(f"'move_path': {pts!r}")
            p_dict_lines.append(f"'move_speed': {p['move_speed']}")
            p_dict_lines.append(f"'move_loop': {p['move_loop']}")
        lines.append("        {" + ", ".join(p_dict_lines) + "},")
    lines.extend([
        "    ]",
        "",
        "# 3) Register inside CAMPAIGN_LEVELS in wave_manager.py:",
        f"CAMPAIGN_LEVELS[{lid}] = {{",
        f"    'id': {lid},",
        f"    'title': {lvl['title']!r},",
        f"    'short_name': {lvl['short_name']!r},",
        f"    'environment': {lvl['environment']!r},",
        f"    'bg_attr': {lvl['bg_attr']!r},",
        f"    'difficulty': {lvl['difficulty']!r},",
        f"    'difficulty_stars': {lvl['difficulty_stars']},",
        f"    'is_boss': {lvl['is_boss']},",
        f"    'accent': {tuple(lvl['accent'])!r},",
        f"    'bg_idle': {tuple(lvl['bg_idle'])!r},",
        f"    'bg_hover': {tuple(lvl['bg_hover'])!r},",
        f"    'border_idle': {tuple(lvl['border_idle'])!r},",
        f"    'arena_width': {lvl['arena_width']},",
        f"    'parallax_speed': {lvl['parallax_speed']},",
        f"    'max_item_slots': {lvl['max_item_slots']},",
        f"    'max_ability_items': {lvl['max_ability_items']},",
        f"    'hero_upgrade_points_gain': {lvl['hero_upgrade_points_gain']},",
        f"    'item_upgrade_points_gain': {lvl['item_upgrade_points_gain']},",
        f"    'max_item_upgrade_rank': {lvl['max_item_upgrade_rank']},",
        f"    'hero_stat_bonuses': {lvl['hero_stat_bonuses']!r},",
        f"    'level_enemy_mults': {lvl['level_enemy_mults']!r},",
        f"    'highlights': {lvl['highlights']!r},",
        "}",
    ])
    return "\n".join(lines) + "\n"
