"""
wave_manager.py — Campaign level definitions, wave spawning, rewards, and HUD.

Single source of truth for campaign level metadata, platform layouts, and enemy
wave compositions so campaign.py and WaveManager always stay in sync.
"""

import copy
import pygame

import global_vars
from global_vars import (
    width, height,
    DEFAULT_Y_POS, TEXT_ANTI_ALIASING,
    white, gold, green,
)
import enemy as enemy_mod
from enemy import CrystalMauler, GroundMonk, ForestRangerEnemy, draw_boss_hp_bars, preload_enemy_types
import enemy_abilities
from campaign_level_data import (
    ABILITY_CATALOG,
    ARENA_WIDTH,
    GROUND_Y,
    discover_custom_levels,
    normalize_level_data,
)


def get_enemy_class_map() -> dict:
    """Return mapping of Enemy class name -> Enemy subclass (auto-synced with enemy.ENEMY_REGISTRY)."""
    return dict(enemy_mod.ENEMY_REGISTRY)


_CUSTOM_LEVELS = {}
_TEMP_LEVELS = {}


def _get_override_level_data(level: int):
    """Return normalized override dict from temp playtest registry or custom JSON levels."""
    if level in _TEMP_LEVELS:
        return _TEMP_LEVELS[level]
    return _CUSTOM_LEVELS.get(level)


# ──────────────────────────────────────────────────────────────────────────────
#  REWARD DEFINITIONS  (id, display_name, description)
# ──────────────────────────────────────────────────────────────────────────────
_REWARDS = [
    ('hp',      'HP Restored',    '+25% Max HP recovered'),
    ('mana',    'Mana Surge',     '+50% Max Mana restored'),
    ('shield',  'Crystal Shield', '+15% Max HP as Temp HP'),
    ('damage',  'Power Shard',    '+15% damage dealt for next wave'),
    ('special', 'Special Charge', 'Special meter fully charged'),
]

_REWARD_DISPLAY_MS = 2200
_WAVE_CLEAR_DELAY_MS = 900


# ──────────────────────────────────────────────────────────────────────────────
#  LEVEL DEFINITIONS (Single Source of Truth)
# ──────────────────────────────────────────────────────────────────────────────
def _build_level_waves(level: int, screen_w: float) -> list:
    """Return list of waves; each wave is a list of enemy spawn dicts."""
    override = _get_override_level_data(level)
    if override is not None:
        cls_map = get_enemy_class_map()
        src_w = float(override.get("arena_width", ARENA_WIDTH) or ARENA_WIDTH)
        scale_x = float(screen_w) / max(1.0, src_w)
        waves_out = []
        for w in override.get("waves") or []:
            enemies_raw = w.get("enemies") if isinstance(w, dict) else w
            wave_list = []
            for edef in enemies_raw or []:
                etype = edef.get("type", "CrystalMauler")
                cls = cls_map.get(etype, CrystalMauler)
                entry = {
                    "cls": cls,
                    "x": float(edef.get("x", ARENA_WIDTH * 0.8)) * scale_x,
                    "hp": float(edef.get("hp", 1.0)),
                    "dmg": float(edef.get("dmg", 1.0)),
                    "speed": float(edef.get("speed", 1.0)),
                    "elite": bool(edef.get("elite", False)),
                    "delay": int(edef.get("delay", 0)),
                    "scale": float(edef.get("scale", 1.0)),
                    "custom_name": edef.get("custom_name"),
                    "is_boss": bool(edef.get("is_boss", False)),
                    "ai_profile": edef.get("ai_profile"),
                    "abilities": edef.get("abilities"),
                    "stat_overrides": edef.get("stat_overrides"),
                }
                if edef.get("y") is not None:
                    entry["y"] = float(edef["y"])
                wave_list.append(entry)
            waves_out.append(wave_list)
        return waves_out

    W = screen_w

    if level == 1:
        # Level 1: Waterfall Plains (5 -> 8 -> 12 = 25 enemies, 1 Elite Boss)
        return [
            # Wave 1 — Scout Swarm (5 enemies, includes 1 Ranged Forest Ranger)
            [
                {'cls': CrystalMauler,     'x': W * 0.80, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 0},
                {'cls': GroundMonk,        'x': W * 0.14, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 1800},
                {'cls': CrystalMauler,     'x': W * 0.86, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 3600},
                {'cls': GroundMonk,        'x': W * 0.90, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 5400},
                {'cls': ForestRangerEnemy, 'x': W * 0.88, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 7400},
            ],
            # Wave 2 — Pincer Ambush (8 enemies, both flanks + 2 Forest Rangers)
            [
                {'cls': CrystalMauler,     'x': W * 0.78, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 0},
                {'cls': GroundMonk,        'x': W * 0.12, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 1600},
                {'cls': ForestRangerEnemy, 'x': W * 0.88, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 3400},
                {'cls': CrystalMauler,     'x': W * 0.08, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 5000},
                {'cls': GroundMonk,        'x': W * 0.84, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 6800},
                {'cls': CrystalMauler,     'x': W * 0.14, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 8400},
                {'cls': ForestRangerEnemy, 'x': W * 0.92, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 10200},
                {'cls': GroundMonk,        'x': W * 0.82, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 11800},
            ],
            # Wave 3 — Overwhelming Horde (12 enemies + 3 Forest Rangers + Elite Crystal Mauler)
            [
                {'cls': CrystalMauler,     'x': W * 0.78, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 0},
                {'cls': GroundMonk,        'x': W * 0.12, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.05, 'elite': False, 'delay': 1500},
                {'cls': ForestRangerEnemy, 'x': W * 0.88, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 3000},
                {'cls': CrystalMauler,     'x': W * 0.10, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 4600},
                {'cls': CrystalMauler,     'x': W * 0.84, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 6200},
                {'cls': ForestRangerEnemy, 'x': W * 0.08, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.05, 'elite': False, 'delay': 7800},
                {'cls': CrystalMauler,     'x': W * 0.80, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 9400},
                {'cls': GroundMonk,        'x': W * 0.14, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 11000},
                {'cls': CrystalMauler,     'x': W * 0.86, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 12600},
                {'cls': ForestRangerEnemy, 'x': W * 0.92, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.05, 'elite': False, 'delay': 14200},
                {'cls': GroundMonk,        'x': W * 0.10, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 15800},
                {'cls': CrystalMauler,     'x': W * 0.88, 'hp': 1.75, 'dmg': 1.25, 'speed': 1.15, 'elite': True,  'delay': 18000},
            ],
        ]

    if level == 2:
        # Level 2: Dark Forest (7 -> 11 -> 15 = 33 enemies, Dual Elite Bosses)
        return [
            # Wave 1 — Forest Ambush (7 enemies, 2 Forest Rangers)
            [
                {'cls': GroundMonk,        'x': W * 0.78, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 0},
                {'cls': CrystalMauler,     'x': W * 0.12, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 1600},
                {'cls': ForestRangerEnemy, 'x': W * 0.88, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 3300},
                {'cls': GroundMonk,        'x': W * 0.08, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 5000},
                {'cls': CrystalMauler,     'x': W * 0.84, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 6700},
                {'cls': GroundMonk,        'x': W * 0.10, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 8400},
                {'cls': ForestRangerEnemy, 'x': W * 0.92, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 10200},
            ],
            # Wave 2 — Relentless Swarm (11 enemies, 3 Forest Rangers)
            [
                {'cls': GroundMonk,        'x': W * 0.76, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 0},
                {'cls': CrystalMauler,     'x': W * 0.12, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 1500},
                {'cls': ForestRangerEnemy, 'x': W * 0.90, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 3000},
                {'cls': CrystalMauler,     'x': W * 0.08, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 4600},
                {'cls': GroundMonk,        'x': W * 0.82, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 6200},
                {'cls': CrystalMauler,     'x': W * 0.14, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 7800},
                {'cls': ForestRangerEnemy, 'x': W * 0.88, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 9400},
                {'cls': CrystalMauler,     'x': W * 0.10, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 11000},
                {'cls': GroundMonk,        'x': W * 0.86, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.15, 'elite': False, 'delay': 12600},
                {'cls': CrystalMauler,     'x': W * 0.12, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 14200},
                {'cls': ForestRangerEnemy, 'x': W * 0.92, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 15800},
            ],
            # Wave 3 — Nightmare Assault (15 enemies, 4 Forest Rangers + Dual Elite Bosses)
            [
                {'cls': GroundMonk,        'x': W * 0.78, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 0},
                {'cls': CrystalMauler,     'x': W * 0.12, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 1400},
                {'cls': ForestRangerEnemy, 'x': W * 0.88, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.05, 'elite': False, 'delay': 2800},
                {'cls': CrystalMauler,     'x': W * 0.08, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 4200},
                {'cls': GroundMonk,        'x': W * 0.84, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.15, 'elite': False, 'delay': 5600},
                {'cls': ForestRangerEnemy, 'x': W * 0.10, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.05, 'elite': False, 'delay': 7000},
                {'cls': GroundMonk,        'x': W * 0.90, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.15, 'elite': False, 'delay': 8500},
                {'cls': CrystalMauler,     'x': W * 0.06, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 10000},
                {'cls': ForestRangerEnemy, 'x': W * 0.86, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 11500},
                {'cls': CrystalMauler,     'x': W * 0.14, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 13000},
                {'cls': GroundMonk,        'x': W * 0.82, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.20, 'elite': False, 'delay': 14500},
                {'cls': CrystalMauler,     'x': W * 0.10, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 16000},
                {'cls': ForestRangerEnemy, 'x': W * 0.92, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 17500},
                {'cls': GroundMonk,        'x': W * 0.08, 'hp': 1.80, 'dmg': 1.30, 'speed': 1.25, 'elite': True,  'delay': 19500},
                {'cls': CrystalMauler,     'x': W * 0.90, 'hp': 2.00, 'dmg': 1.40, 'speed': 1.15, 'elite': True,  'delay': 21500},
            ],
        ]

    return []


def build_level_platforms(level: int, screen_w: float = width, ground_y: float = DEFAULT_Y_POS) -> list:
    """Return Platform constructor kwarg dicts for a campaign level."""
    override = _get_override_level_data(level)
    if override is not None:
        src_w = float(override.get("arena_width", ARENA_WIDTH) or ARENA_WIDTH)
        scale_x = float(screen_w) / max(1.0, src_w)
        gy = int(ground_y)
        out = []
        for p in override.get("platforms") or []:
            pdef = {
                "x": int(round(float(p.get("x", 0)) * scale_x)),
                "y": gy - (GROUND_Y - int(round(float(p.get("y", 400))))),
                "width": max(20, int(round(float(p.get("width", 200)) * scale_x))),
                "height": max(8, int(round(float(p.get("height", 18))))),
                "anchor": p.get("anchor", "topleft"),
                "image_path": p.get("image_path"),
                "image_mode": p.get("image_mode", "stretch"),
                "color": tuple(p.get("color", (100, 100, 100))),
                "opacity": int(p.get("opacity", 255)),
                "visible": bool(p.get("visible", True)),
                "hitbox_offset_x": int(p.get("hitbox_offset_x", 0)),
                "hitbox_offset_y": int(p.get("hitbox_offset_y", 0)),
                "hitbox_width": int(round(p["hitbox_width"] * scale_x)) if p.get("hitbox_width") is not None else None,
                "hitbox_height": int(p.get("hitbox_height", 10)),
                "landing_tolerance": float(p.get("landing_tolerance", 8.0)),
                "edge_forgiveness": float(p.get("edge_forgiveness", 5.0)),
                "platform_type": p.get("platform_type", "pass_through"),
                "friction": float(p.get("friction", 1.0)),
                "bounce_force": float(p.get("bounce_force", 0.0)),
                "breakable_hp": int(p.get("breakable_hp", 0)),
                "break_delay": int(p.get("break_delay", 0)),
                "respawn_time": int(p.get("respawn_time", 0)),
                "move_path": [
                    (int(round(float(pt[0]) * scale_x)), gy - (GROUND_Y - int(round(float(pt[1])))))
                    for pt in (p.get("move_path") or [])
                    if isinstance(pt, (list, tuple)) and len(pt) >= 2
                ] or None,
                "move_speed": float(p.get("move_speed", 1.0)),
                "move_loop": bool(p.get("move_loop", True)),
                "active": bool(p.get("active", True)),
                "z_order": int(p.get("z_order", 0)),
                "debug_show_hitbox": bool(p.get("debug_show_hitbox", False)),
            }
            out.append(pdef)
        return out

    W = screen_w
    gy = int(ground_y)

    if level == 1:
        return [
            {
                'x': int(W * 0.28), 'y': gy - 95,
                'width': 230, 'height': 18, 'anchor': 'midtop',
                'platform_type': 'pass_through',
                'color': (72, 108, 96),
            },
            {
                'x': int(W * 0.72), 'y': gy - 95,
                'width': 230, 'height': 18, 'anchor': 'midtop',
                'platform_type': 'pass_through',
                'color': (72, 108, 96),
            },
            {
                'x': int(W * 0.50), 'y': gy - 170,
                'width': 280, 'height': 18, 'anchor': 'midtop',
                'platform_type': 'pass_through',
                'color': (88, 128, 114),
            },
        ]

    if level == 2:
        plat_w = 220
        left_x = int(W * 0.31)
        right_x = int(W * 0.69) - plat_w
        mid_y = gy - 175
        return [
            {
                'x': int(W * 0.22), 'y': gy - 95,
                'width': 210, 'height': 18, 'anchor': 'midtop',
                'platform_type': 'pass_through',
                'color': (78, 56, 98),
            },
            {
                'x': int(W * 0.78), 'y': gy - 95,
                'width': 210, 'height': 18, 'anchor': 'midtop',
                'platform_type': 'pass_through',
                'color': (78, 56, 98),
            },
            {
                'x': left_x, 'y': mid_y,
                'width': plat_w, 'height': 18, 'anchor': 'topleft',
                'platform_type': 'pass_through',
                'color': (108, 70, 134),
                'move_path': [(left_x, mid_y), (right_x, mid_y)],
                'move_speed': 1.25,
                'move_loop': False,
            },
        ]

    return []


# ──────────────────────────────────────────────────────────────────────────────
#  CAMPAIGN DIFFICULTY & PAGINATION CONTRACT (Normal = Baseline for All Levels)
# ──────────────────────────────────────────────────────────────────────────────
# NOTE FOR CODEBASE & TASK MANAGERS:
#   - Normal (2 Stars) is the baseline (1.00x) for every campaign level.
#   - Easy   (1 Star)  is 30% easier  (0.70x of Normal base enemy count).
#   - Hard   (3 Stars) is 50% harder  (1.50x of Normal base enemy count).
#   - Example: if a level has 20 base enemies on Normal ->
#       Easy = 14 (-30%), Normal = 20 (Base), Hard = 30 (+50%).
#   - Campaign Level Select displays 20 level boxes per page (5x4 grid).
#   - Every 20th level (Level 20, 40, ...) is a Boss level; after box 20,
#     the bottom-right Next arrow advances to the next page of level boxes.
CAMPAIGN_LEVELS_PER_PAGE = 20
CAMPAIGN_BOSS_INTERVAL = 20

CAMPAIGN_DIFFICULTY_TIERS = (
    ('EASY',   'Easy',   1, 0.70, '-30%', (110, 235, 140)),
    ('NORMAL', 'Normal', 2, 1.00, 'Base', (255, 225, 115)),
    ('HARD',   'Hard',   3, 1.50, '+50%', (255, 120, 100)),
)


CAMPAIGN_LEVELS = {
    1: {
        'id': 1,
        'title': 'LEVEL 1: WATERFALL PLAINS',
        'short_name': 'WATERFALL PLAINS',
        'environment': 'Waterfall & Plains (Day)',
        'bg_attr': 'waterfall_bg',
        'difficulty': 'NORMAL',
        'difficulty_stars': 2,
        'is_boss': False,
        'accent': (100, 220, 255),
        'bg_idle': (18, 26, 38, 205),
        'bg_hover': (30, 45, 62, 225),
        'border_idle': (60, 110, 150),
        'arena_width': 1280,
        'parallax_speed': 0.40,
        'max_item_slots': 4,
        'max_ability_items': 2,
        'hero_upgrade_points_gain': 0,
        'item_upgrade_points_gain': 0,
        'max_item_upgrade_rank': 5,
        'hero_stat_bonuses': {},
        'level_enemy_mults': {'hp': 1.0, 'dmg': 1.0, 'speed': 1.0},
        'highlights': [
            '3 Waves (5 -> 8 -> 12 enemies)',
            'Crystal Maulers, Ground Monks, Forest Rangers & Elite',
            '3 tiered stone ledges for aerial mobility',
        ],
    },
    2: {
        'id': 2,
        'title': 'LEVEL 2: DARK FOREST',
        'short_name': 'DARK FOREST',
        'environment': 'Dark Forest (Night)',
        'bg_attr': 'dark_forest_bg',
        'difficulty': 'HARD',
        'difficulty_stars': 3,
        'is_boss': False,
        'accent': (255, 130, 220),
        'bg_idle': (30, 18, 38, 205),
        'bg_hover': (52, 30, 64, 225),
        'border_idle': (130, 60, 110),
        'arena_width': 1280,
        'parallax_speed': 0.40,
        'max_item_slots': 4,
        'max_ability_items': 2,
        'hero_upgrade_points_gain': 1,
        'item_upgrade_points_gain': 1,
        'max_item_upgrade_rank': 5,
        'hero_stat_bonuses': {},
        'level_enemy_mults': {'hp': 1.0, 'dmg': 1.0, 'speed': 1.0},
        'highlights': [
            '3 Waves (7 -> 11 -> 15 enemies)',
            'Melee flanks, Forest Ranger archers & Dual Elites',
            'Outer ledges + moving center platform',
        ],
    },
}

MAX_CAMPAIGN_LEVEL = max(CAMPAIGN_LEVELS)

_BUILTIN_CAMPAIGN_LEVELS = copy.deepcopy(CAMPAIGN_LEVELS)


def _level_data_to_campaign_meta(lvl: dict) -> dict:
    waves = lvl.get("waves") or []
    base_count = sum(len(w.get("enemies") or []) for w in waves)
    return {
        "id": int(lvl["id"]),
        "title": lvl["title"],
        "short_name": lvl["short_name"],
        "environment": lvl["environment"],
        "bg_attr": lvl["bg_attr"],
        "difficulty": lvl["difficulty"],
        "difficulty_stars": int(lvl["difficulty_stars"]),
        "is_boss": bool(lvl["is_boss"]),
        "accent": tuple(lvl["accent"][:3]),
        "bg_idle": tuple(lvl["bg_idle"][:4]),
        "bg_hover": tuple(lvl["bg_hover"][:4]),
        "border_idle": tuple(lvl["border_idle"][:3]),
        "arena_width": int(lvl.get("arena_width", ARENA_WIDTH) or ARENA_WIDTH),
        "parallax_speed": float(lvl.get("parallax_speed", 0.40)),
        "max_item_slots": int(lvl.get("max_item_slots", 4) or 4),
        "max_ability_items": int(lvl.get("max_ability_items", 2)),
        "upgrade_points_gain": int(lvl.get("upgrade_points_gain", max(int(lvl.get("hero_upgrade_points_gain", 0) or 0), int(lvl.get("item_upgrade_points_gain", 0) or 0))) or 0),
        "hero_upgrade_points_gain": int(lvl.get("hero_upgrade_points_gain", 0) or 0),
        "item_upgrade_points_gain": int(lvl.get("item_upgrade_points_gain", 0) or 0),
        "max_item_upgrade_rank": int(lvl.get("max_item_upgrade_rank", 6) or 6),
        "hero_stat_bonuses": dict(lvl.get("hero_stat_bonuses") or {}),
        "level_enemy_mults": dict(lvl.get("level_enemy_mults") or {"hp": 1.0, "dmg": 1.0, "speed": 1.0}),
        "highlights": list(lvl.get("highlights") or []),
        "hero_spawn": dict(lvl.get("hero_spawn") or {}),
        "waves": len(waves),
        "base_enemy_count": base_count,
    }


def _sync_campaign_levels_dict():
    """Rebuild CAMPAIGN_LEVELS in-place from built-ins + custom JSONs + temp playtest overrides."""
    global MAX_CAMPAIGN_LEVEL
    merged = copy.deepcopy(_BUILTIN_CAMPAIGN_LEVELS)
    for lid, lvl in _CUSTOM_LEVELS.items():
        merged[lid] = _level_data_to_campaign_meta(lvl)
    for lid, lvl in _TEMP_LEVELS.items():
        merged[lid] = _level_data_to_campaign_meta(lvl)
    CAMPAIGN_LEVELS.clear()
    for lid in sorted(merged):
        CAMPAIGN_LEVELS[lid] = merged[lid]
    MAX_CAMPAIGN_LEVEL = max(CAMPAIGN_LEVELS) if CAMPAIGN_LEVELS else 1


def reload_custom_levels(levels_dir: str = None) -> dict:
    """Re-scan campaign_levels/ for *.json files and refresh CAMPAIGN_LEVELS."""
    _CUSTOM_LEVELS.clear()
    _CUSTOM_LEVELS.update(discover_custom_levels(levels_dir))
    _sync_campaign_levels_dict()
    return dict(_CUSTOM_LEVELS)


def register_temp_level(level_data: dict) -> int:
    """Register an in-memory level override (used by --playtest and tests)."""
    norm = normalize_level_data(level_data)
    lid = int(norm["id"])
    _TEMP_LEVELS[lid] = norm
    _sync_campaign_levels_dict()
    return lid


def unregister_temp_level(level_id: int):
    """Remove an in-memory temporary level override."""
    _TEMP_LEVELS.pop(int(level_id), None)
    _sync_campaign_levels_dict()


def get_max_campaign_level() -> int:
    return max(CAMPAIGN_LEVELS) if CAMPAIGN_LEVELS else 1


def get_next_campaign_level(current_level: int):
    """Return the next available campaign level ID after current_level, or None."""
    for lid in sorted(CAMPAIGN_LEVELS):
        if lid > int(current_level):
            return lid
    return None


reload_custom_levels()


def get_level_info(level: int) -> dict:
    fallback = CAMPAIGN_LEVELS.get(1) or next(iter(CAMPAIGN_LEVELS.values()))
    return CAMPAIGN_LEVELS.get(level, fallback)


def get_level_wave_counts(level: int) -> list:
    """Return enemy count per wave for a level using the Normal baseline wave builder."""
    return [len(w) for w in _build_level_waves(level, width)]


def get_level_base_enemy_count(level: int, levels_dict=None) -> int:
    """Return Normal-baseline total enemy count for a level."""
    counts = get_level_wave_counts(level)
    if counts:
        return sum(counts)
    source = levels_dict if levels_dict is not None else CAMPAIGN_LEVELS
    return int(source.get(level, {}).get('base_enemy_count', 0))


def get_level_stars(level: int, levels_dict=None) -> int:
    """Return 1..3 difficulty star rating for a level (Normal=2 baseline)."""
    source = levels_dict if levels_dict is not None else CAMPAIGN_LEVELS
    cfg = source.get(level, {})
    if 'difficulty_stars' in cfg:
        return max(1, min(3, int(cfg['difficulty_stars'])))
    diff = str(cfg.get('difficulty', 'NORMAL')).upper()
    return {'EASY': 1, 'NORMAL': 2, 'HARD': 3}.get(diff, 2)


def is_boss_level(level: int, levels_dict=None) -> bool:
    """Return True if the level is explicitly flagged as boss or lands on a 20th milestone."""
    source = levels_dict if levels_dict is not None else CAMPAIGN_LEVELS
    cfg = source.get(level, {})
    if 'is_boss' in cfg:
        return bool(cfg['is_boss'])
    return level > 0 and level % CAMPAIGN_BOSS_INTERVAL == 0


def get_level_difficulty_enemy_counts(base_count: int) -> list:
    """
    Compute Easy (-30%), Normal (Base), and Hard (+50%) enemy counts from Normal baseline.
    Uses standard round-half-up so e.g. base 20 -> Easy 14, Normal 20, Hard 30.
    """
    tiers = []
    for key, label, stars, mult, modifier, color in CAMPAIGN_DIFFICULTY_TIERS:
        enemies = max(1, int(base_count * mult + 0.5)) if base_count > 0 else 0
        tiers.append({
            'key': key,
            'label': label,
            'stars': stars,
            'enemies': enemies,
            'mult': mult,
            'modifier': modifier,
            'color': color,
        })
    return tiers


CAMPAIGN_DIFFICULTY_STAT_SCALING = {
    'EASY':   {'count_mult': 0.70, 'hp_mult': 0.85, 'dmg_mult': 0.85, 'speed_mult': 0.95},
    'NORMAL': {'count_mult': 1.00, 'hp_mult': 1.00, 'dmg_mult': 1.00, 'speed_mult': 1.00},
    'HARD':   {'count_mult': 1.50, 'hp_mult': 1.25, 'dmg_mult': 1.18, 'speed_mult': 1.05},
}


def scale_waves_for_difficulty(waves: list, difficulty: str = 'NORMAL', arena_width: float = None) -> list:
    """Scale Normal-baseline waves for EASY (-30% enemies), NORMAL (Base), or HARD (+50% enemies).

    Boss-aware & uncluttered:
      - Bosses (is_boss=True) are always preserved and never duplicated on Hard.
      - Extra Hard spawns interleave across the wave's natural spawn window alternating
        spread flank positions instead of appending a slow 45-second conga-line tail.
    """
    diff_key = str(difficulty or 'NORMAL').upper()
    cfg = CAMPAIGN_DIFFICULTY_STAT_SCALING.get(diff_key, CAMPAIGN_DIFFICULTY_STAT_SCALING['NORMAL'])
    count_mult = cfg['count_mult']
    hp_m = cfg['hp_mult']
    dmg_m = cfg['dmg_mult']
    spd_m = cfg['speed_mult']
    aw = float(arena_width if arena_width is not None else width)
    flank_fracs = (0.12, 0.88, 0.24, 0.76, 0.08, 0.92, 0.34, 0.66)

    scaled_waves = []
    for w in waves:
        if not w:
            scaled_waves.append([])
            continue
        target = max(1, int(len(w) * count_mult + 0.5))
        bosses = [dict(e) for e in w if e.get('is_boss')]
        elites = [dict(e) for e in w if e.get('elite') and not e.get('is_boss')]
        regulars = [dict(e) for e in w if not e.get('elite') and not e.get('is_boss')]

        if target == len(w):
            chosen = [dict(e) for e in w]
        elif target < len(w):
            kept_bosses = bosses[:]
            rem_slots = max(0, target - len(kept_bosses))
            kept_elites = elites[:rem_slots]
            need_reg = max(0, rem_slots - len(kept_elites))
            if need_reg >= len(regulars):
                kept_reg = regulars[:]
            elif need_reg == 0:
                kept_reg = []
            else:
                step = len(regulars) / float(need_reg)
                kept_reg = [dict(regulars[min(len(regulars) - 1, int(i * step))]) for i in range(need_reg)]
            chosen = kept_bosses + kept_reg + kept_elites
        else:
            chosen = [dict(e) for e in w]
            extra_need = max(0, target - len(chosen))
            # Never clone bosses; pick from regulars first, then non-boss elites
            pool = regulars if regulars else (elites if elites else bosses)
            if pool and extra_need > 0:
                max_delay = max((int(e.get('delay', 0)) for e in chosen), default=0)
                if bosses:
                    # Boss wave escorts arrive at paced intervals across the boss fight
                    window_start = 4500
                    window_span = max(8000, max_delay + 4000 - window_start)
                else:
                    # Interleave extra spawns cleanly within the wave's active cadence
                    window_start = 900
                    window_span = max(4500, max_delay + 1800 - window_start)
                step_ms = window_span / float(max(1, extra_need))
                for idx in range(extra_need):
                    clone = dict(pool[idx % len(pool)])
                    clone['elite'] = False
                    clone['is_boss'] = False
                    clone['custom_name'] = None
                    clone['y'] = None
                    clone['delay'] = int(round(window_start + idx * step_ms))
                    clone['x'] = aw * flank_fracs[idx % len(flank_fracs)]
                    chosen.append(clone)

        chosen.sort(key=lambda entry: int(entry.get('delay', 0)))
        for entry in chosen:
            entry['hp'] = round(entry.get('hp', 1.0) * hp_m, 3)
            entry['dmg'] = round(entry.get('dmg', 1.0) * dmg_m, 3)
            entry['speed'] = round(entry.get('speed', 1.0) * spd_m, 3)
        scaled_waves.append(chosen)

    return scaled_waves


# ──────────────────────────────────────────────────────────────────────────────
#  WAVE MANAGER
# ──────────────────────────────────────────────────────────────────────────────
class WaveManager:
    """
    Manages enemy waves for a single campaign level run.

    States:
        'spawning'  – queuing enemies onto the field (staggered)
        'fighting'  – enemies alive, waiting for all to die
        'reward'    – brief pause, showing between-wave reward banner
        'complete'  – all waves cleared
    """

    SPAWN_STAGGER_MS = 1600

    def __init__(self, level: int, hero, screen_width: float, ground_y: float, difficulty: str = 'NORMAL'):
        self.level = level
        self.hero = hero
        self.screen_w = screen_width
        self.ground_y = ground_y
        self.difficulty = str(difficulty or 'NORMAL').upper()
        if self.difficulty not in CAMPAIGN_DIFFICULTY_STAT_SCALING:
            self.difficulty = 'NORMAL'

        override = _get_override_level_data(level)
        self._wave_rewards = []
        if override is not None:
            for w in override.get("waves") or []:
                if isinstance(w, dict):
                    self._wave_rewards.append(str(w.get("reward", "auto") or "auto"))
                else:
                    self._wave_rewards.append("auto")

        base_waves = _build_level_waves(level, screen_width)
        self.waves = scale_waves_for_difficulty(base_waves, self.difficulty, arena_width=self.screen_w)

        # Apply optional per-level global enemy stat multipliers cleanly on top of difficulty scaling
        level_cfg = override if override is not None else get_level_info(level)
        lem = (level_cfg or {}).get('level_enemy_mults') or {}
        l_hp = float(lem.get('hp', 1.0) or 1.0)
        l_dmg = float(lem.get('dmg', 1.0) or 1.0)
        l_spd = float(lem.get('speed', 1.0) or 1.0)
        self._level_hp_mult = l_hp
        self._level_dmg_mult = l_dmg
        self._level_spd_mult = l_spd
        self._diff_cfg = CAMPAIGN_DIFFICULTY_STAT_SCALING.get(self.difficulty, CAMPAIGN_DIFFICULTY_STAT_SCALING['NORMAL'])
        if abs(l_hp - 1.0) > 1e-4 or abs(l_dmg - 1.0) > 1e-4 or abs(l_spd - 1.0) > 1e-4:
            for w in self.waves:
                for entry in w:
                    entry['hp'] = round(entry.get('hp', 1.0) * l_hp, 3)
                    entry['dmg'] = round(entry.get('dmg', 1.0) * l_dmg, 3)
                    entry['speed'] = round(entry.get('speed', 1.0) * l_spd, 3)

        self.total_waves = len(self.waves)
        self.total_level_enemies = sum(len(w) for w in self.waves)
        self.wave_index = 0

        self.enemy_group = pygame.sprite.Group()
        self._state = 'spawning'
        self._spawn_queue = []        # list of [trigger_time_ms, Enemy]
        self._wave_clear_time = 0
        self._enemies_spawned_total = 0

        # Reward state
        self._reward_id = None
        self._reward_label = ''
        self._reward_desc = ''
        self._reward_end_time = 0
        self._damage_boost_active = False

        # Fonts (cached once)
        self._wave_font = global_vars.get_font(22)
        self._sub_font = global_vars.get_font(16)
        self._reward_font = global_vars.get_font(34)
        self._desc_font = global_vars.get_font(18)

        # Pre-cache only enemy animations used in this level (+ summoned minions)
        cls_map = get_enemy_class_map()
        used_classes = set()
        for w in self.waves:
            for edef in w:
                e_cls = edef.get("cls")
                if e_cls is not None:
                    used_classes.add(e_cls)
                    ab_list = edef.get("abilities") if edef.get("abilities") is not None else getattr(e_cls, "DEFAULT_ABILITIES", ())
                    for ab in ab_list or ():
                        ab_cfg = ABILITY_CATALOG.get(ab, {}) if isinstance(ab, str) else (ab if isinstance(ab, dict) else {})
                        stype = ab_cfg.get("summon_type")
                        if stype and stype in cls_map:
                            used_classes.add(cls_map[stype])
        preload_enemy_types(list(used_classes))
        enemy_abilities.clear_enemy_zones()

        # Kick off Wave 1
        self._begin_wave()

    # ──────────────────────────────────────────────────────────────────────────
    #  WAVE LIFECYCLE
    # ──────────────────────────────────────────────────────────────────────────
    def _begin_wave(self):
        # Remove any lingering corpses from the previous wave before starting a new wave
        for e in list(self.enemy_group):
            if e.is_dead():
                e.kill()

        if self.wave_index >= self.total_waves:
            self._state = 'complete'
            self._clear_temporary_buffs()
            return

        wave_def = self.waves[self.wave_index]
        now = pygame.time.get_ticks()
        self._spawn_queue = []

        for i, edef in enumerate(wave_def):
            spawn_y = edef.get('y') if edef.get('y') is not None else self.ground_y
            e = edef['cls'](
                x=edef['x'],
                y=spawn_y,
                targets=[self.hero],
                spawn_callback=self.spawn_minion,
                allies_ref=self.enemy_group,
                arena_width=self.screen_w,
            )
            e.apply_difficulty(
                hp_mult=edef.get('hp', 1.0),
                dmg_mult=edef.get('dmg', 1.0),
                speed_mult=edef.get('speed', 1.0),
                is_elite=edef.get('elite', False),
            )
            e.apply_spawn_overrides(
                scale=edef.get('scale', 1.0),
                custom_name=edef.get('custom_name'),
                is_boss=True if edef.get('is_boss') else None,
                ai_profile=edef.get('ai_profile'),
                abilities=edef.get('abilities'),
                stat_overrides=edef.get('stat_overrides'),
            )
            trigger = now + edef.get('delay', i * self.SPAWN_STAGGER_MS)
            self._spawn_queue.append([trigger, e])

        self._state = 'spawning'

    def spawn_minion(self, enemy_type_id: str, x: float, y: float, hp_mult: float = 0.75, dmg_mult: float = 0.8):
        """Spawn a minion mid-wave (e.g. from summon_minions boss ability), inheriting level & difficulty scaling."""
        cls_map = get_enemy_class_map()
        cls = cls_map.get(enemy_type_id, CrystalMauler)
        minion = cls(
            x=float(x),
            y=float(y if y is not None else self.ground_y),
            targets=[self.hero] if self.hero is not None else [],
            spawn_callback=None,
            allies_ref=self.enemy_group,
            arena_width=self.screen_w,
        )
        dcfg = getattr(self, '_diff_cfg', CAMPAIGN_DIFFICULTY_STAT_SCALING['NORMAL'])
        eff_hp = float(hp_mult) * float(getattr(self, '_level_hp_mult', 1.0)) * float(dcfg['hp_mult'])
        eff_dmg = float(dmg_mult) * float(getattr(self, '_level_dmg_mult', 1.0)) * float(dcfg['dmg_mult'])
        eff_spd = float(getattr(self, '_level_spd_mult', 1.0)) * float(dcfg['speed_mult'])
        minion.apply_difficulty(hp_mult=eff_hp, dmg_mult=eff_dmg, speed_mult=eff_spd)
        self.enemy_group.add(minion)
        if self.hero is not None:
            if not isinstance(getattr(self.hero, 'enemy', None), list):
                self.hero.enemy = []
            if minion not in self.hero.enemy:
                self.hero.enemy.append(minion)
            for atk in global_vars.attack_display:
                if getattr(atk, '_tracks_enemy_list', False) and getattr(atk, 'who_attacks', None) is self.hero:
                    atk.add_target(minion)
        return minion

    def _clear_temporary_buffs(self):
        if self._damage_boost_active and self.hero is not None:
            self.hero.campaign_damage_mult = 1.0
            self._damage_boost_active = False

    def _all_enemies_dead(self) -> bool:
        if self._spawn_queue:
            return False
        return not any(not e.is_dead() for e in self.enemy_group)

    def _apply_reward(self, reward_id: str):
        """Apply the between-wave reward cleanly to the hero."""
        h = self.hero
        if h is None or h.is_dead():
            return

        # Expire any prior single-wave damage buff before applying the new reward
        self._clear_temporary_buffs()

        if reward_id == 'hp':
            h.health = min(h.max_health, h.health + h.max_health * 0.25)
        elif reward_id == 'mana':
            h.mana = min(h.max_mana, h.mana + h.max_mana * 0.50)
        elif reward_id == 'shield':
            shield_amt = h.max_health * 0.15
            if hasattr(h, 'take_temp_hp'):
                h.take_temp_hp(shield_amt)
            else:
                h.temp_hp = getattr(h, 'temp_hp', 0.0) + shield_amt
        elif reward_id == 'damage':
            h.campaign_damage_mult = 1.15
            self._damage_boost_active = True
        elif reward_id == 'special':
            if hasattr(h, 'special') and hasattr(h, 'max_special'):
                h.special = h.max_special

    def _trigger_reward(self):
        reward_map = {r_id: (r_id, lbl, dsc) for r_id, lbl, dsc in _REWARDS}
        chosen_id = None
        if self.wave_index < len(self._wave_rewards):
            cand = self._wave_rewards[self.wave_index]
            if cand in reward_map:
                chosen_id = cand
        if chosen_id is not None:
            rid, label, desc = reward_map[chosen_id]
        else:
            idx = self.wave_index % len(_REWARDS)
            rid, label, desc = _REWARDS[idx]
        self._reward_id = rid
        self._reward_label = label
        self._reward_desc = desc
        self._apply_reward(rid)
        self._reward_end_time = pygame.time.get_ticks() + _REWARD_DISPLAY_MS
        self._state = 'reward'

    # ──────────────────────────────────────────────────────────────────────────
    #  PAUSE & CLEANUP
    # ──────────────────────────────────────────────────────────────────────────
    def shift_timers(self, dt: int):
        """Shift all wave and enemy timers forward after a pause."""
        for entry in self._spawn_queue:
            entry[0] += dt
            entry[1].shift_timers(dt)
        for e in self.enemy_group:
            e.shift_timers(dt)
        enemy_abilities.shift_enemy_zone_timers(dt)
        if self._wave_clear_time > 0:
            self._wave_clear_time += dt
        if self._reward_end_time > 0:
            self._reward_end_time += dt

    def cleanup(self):
        """Reset temporary buffs, enemy zones, and clear all enemies."""
        self._clear_temporary_buffs()
        self._spawn_queue.clear()
        self.enemy_group.empty()
        enemy_abilities.clear_enemy_zones()

    # ──────────────────────────────────────────────────────────────────────────
    #  UPDATE  (call once per frame when not paused)
    # ──────────────────────────────────────────────────────────────────────────
    def update(self):
        now = pygame.time.get_ticks()
        hero_dead = self.hero is not None and self.hero.is_dead()

        # Drip-feed spawn queue (pause spawning if the hero already died)
        newly_spawned = []
        if self._spawn_queue and not hero_dead:
            remaining = []
            for entry in self._spawn_queue:
                if now >= entry[0]:
                    enemy_obj = entry[1]
                    self.enemy_group.add(enemy_obj)
                    newly_spawned.append(enemy_obj)
                    self._enemies_spawned_total += 1
                else:
                    remaining.append(entry)
            self._spawn_queue = remaining

        # Immediately register newly spawned enemies into hero.enemy & active hero attacks
        if newly_spawned and self.hero is not None:
            if not isinstance(getattr(self.hero, 'enemy', None), list):
                self.hero.enemy = []
            for enemy_obj in newly_spawned:
                if enemy_obj not in self.hero.enemy:
                    self.hero.enemy.append(enemy_obj)
            for atk in global_vars.attack_display:
                if getattr(atk, '_tracks_enemy_list', False) and getattr(atk, 'who_attacks', None) is self.hero:
                    for enemy_obj in newly_spawned:
                        atk.add_target(enemy_obj)

        # Update active enemy AI, physics, and animations (frozen in Dev Training Dummy mode)
        if not (getattr(global_vars, 'DEV_MODE', False) and getattr(global_vars, 'DEV_FREEZE_ENEMIES', False)):
            self.enemy_group.update()
            enemy_abilities.update_enemy_zones([self.hero] if self.hero is not None else [])

        # Keep hero's living enemy target list synchronized in-place
        if self.hero is not None:
            living = [e for e in self.enemy_group if not e.is_dead()]
            if isinstance(getattr(self.hero, 'enemy', None), list):
                self.hero.enemy[:] = living
            else:
                self.hero.enemy = living
            if getattr(self.hero, 'target', None) is not None:
                if hasattr(self.hero.target, 'is_dead') and self.hero.target.is_dead():
                    self.hero.target = None

        if hero_dead:
            return

        # State machine
        if self._state in ('spawning', 'fighting'):
            if self._state == 'spawning' and any(not e.is_dead() for e in self.enemy_group):
                self._state = 'fighting'

            if self._state == 'fighting' and self._all_enemies_dead():
                if self._wave_clear_time == 0:
                    self._wave_clear_time = now
                elif now - self._wave_clear_time >= _WAVE_CLEAR_DELAY_MS:
                    self._wave_clear_time = 0
                    if self.wave_index >= self.total_waves - 1:
                        self._clear_temporary_buffs()
                        self._state = 'complete'
                    else:
                        self._trigger_reward()

        elif self._state == 'reward':
            if now >= self._reward_end_time:
                self.wave_index += 1
                self._begin_wave()

    # ──────────────────────────────────────────────────────────────────────────
    #  DRAW
    # ──────────────────────────────────────────────────────────────────────────
    def draw(self, surface):
        """Render enemy ground zones and all active enemies, with anti-overlap nameplate staggering."""
        enemy_abilities.draw_enemy_zones(surface)
        living = [e for e in self.enemy_group if not e.is_dead()]
        living.sort(key=lambda e: e.hitbox_rect.centerx)
        placed = []  # list of (cx, top_y)
        for e in living:
            cx = e.hitbox_rect.centerx
            base_y = e.hitbox_rect.top - 32
            y_off = 0
            for _ in range(4):
                ny = base_y - y_off
                if any(abs(cx - px) < 92 and abs(ny - py) < 15 for px, py in placed):
                    y_off += 15
                else:
                    break
            e._nameplate_y_offset = y_off
            placed.append((cx, base_y - y_off))
        for e in self.enemy_group:
            e.draw(surface)

    def draw_hud(self, surface):
        """Render wave counter, boss HP bars, and active reward notification."""
        self._draw_wave_label(surface)
        draw_boss_hp_bars(surface, self.enemy_group)
        if self._state == 'reward':
            self._draw_reward_popup(surface)

    def _draw_wave_label(self, surface):
        if self._state == 'complete':
            label = "ALL WAVES CLEARED!"
            color = (100, 255, 100)
        elif self._state == 'reward':
            label = f"Wave {self.wave_index + 1} / {self.total_waves}  -  CLEARED!"
            color = gold
        else:
            rem = self.remaining_enemies()
            label = f"Wave {self.wave_index + 1} / {self.total_waves}   |   Enemies: {rem}"
            color = white

        surf = self._wave_font.render(label, TEXT_ANTI_ALIASING, color)
        surface.blit(surf, (width // 2 - surf.get_width() // 2, 82))

        if self._damage_boost_active and self._state in ('spawning', 'fighting'):
            buff_surf = self._sub_font.render("Power Shard Active (+15% DMG)", TEXT_ANTI_ALIASING, gold)
            surface.blit(buff_surf, (width // 2 - buff_surf.get_width() // 2, 108))

    def _draw_reward_popup(self, surface):
        now = pygame.time.get_ticks()
        remaining = max(0, self._reward_end_time - now)
        progress = max(0.0, min(1.0, remaining / _REWARD_DISPLAY_MS))
        alpha = max(0, min(255, int(progress * 255 * 1.8)))

        from campaign_upgrades import get_nine_slice_panel
        panel_w, panel_h = 440, 108
        panel = get_nine_slice_panel("assets/UI/buttons/Button BG.png", (panel_w, panel_h), border=8).copy()
        panel.set_alpha(max(0, min(255, int(235 * progress))))
        px = width // 2 - panel_w // 2
        py = height // 2 - panel_h // 2 - 40
        surface.blit(panel, (px, py))

        cleared_surf = self._wave_font.render("WAVE CLEARED!", TEXT_ANTI_ALIASING, (100, 255, 120))
        cleared_surf.set_alpha(alpha)
        surface.blit(cleared_surf, (width // 2 - cleared_surf.get_width() // 2, py + 8))

        r_surf = self._reward_font.render(f"+ {self._reward_label}", TEXT_ANTI_ALIASING, gold)
        r_surf.set_alpha(alpha)
        surface.blit(r_surf, (width // 2 - r_surf.get_width() // 2, py + 36))

        d_surf = self._desc_font.render(self._reward_desc, TEXT_ANTI_ALIASING, (215, 215, 215))
        d_surf.set_alpha(alpha)
        surface.blit(d_surf, (width // 2 - d_surf.get_width() // 2, py + 78))

    # ──────────────────────────────────────────────────────────────────────────
    #  PUBLIC HELPERS
    # ──────────────────────────────────────────────────────────────────────────
    def is_complete(self) -> bool:
        return self._state == 'complete'

    def remaining_enemies(self) -> int:
        alive_on_field = sum(1 for e in self.enemy_group if not e.is_dead())
        return alive_on_field + len(self._spawn_queue)

    def current_wave_number(self) -> int:
        return min(self.wave_index + 1, max(1, self.total_waves))

    def wave_label(self) -> str:
        if self._state == 'complete':
            return "ALL WAVES CLEARED!"
        return f"Wave {self.current_wave_number()} / {self.total_waves}"
