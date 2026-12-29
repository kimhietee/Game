"""Generate all 40 Campaign Levels (Page 1 = 1..20, Page 2 = 21..40) into campaign_levels/.

Usage:
    python tools/generate_campaign_levels.py

Deterministic and pygame-free: preserves built-in Level 1 and Level 2
platform/wave counts while applying Phase 1/2 upgrades, 40 unique verified
backgrounds, wide parallax arenas, enemy abilities, and progressive scaling.
"""

from __future__ import annotations

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import campaign_level_data as cld


# Piecewise linear anchors for level_enemy_mults: (level_id, hp_mult, dmg_mult, spd_mult)
# Tuned for Approach 1 (8 max item slots, 3 ability items, +6 max forge, 44 shared pts).
_MULT_ANCHORS = (
    (1, 1.00, 1.00, 1.00),
    (2, 1.05, 1.02, 1.00),
    (10, 1.75, 1.32, 1.05),
    (20, 2.90, 1.72, 1.10),
    (30, 4.20, 2.15, 1.16),
    (40, 5.50, 2.60, 1.22),
)

_REWARD_CYCLE = ("hp", "mana", "shield", "damage", "special")


def compute_level_enemy_mults(lid: int) -> dict:
    """Smooth piecewise-linear enemy stat scaling across Levels 1..40."""
    if lid <= _MULT_ANCHORS[0][0]:
        _, hp, dmg, spd = _MULT_ANCHORS[0]
        return {"hp": hp, "dmg": dmg, "speed": spd}
    for (l0, h0, d0, s0), (l1, h1, d1, s1) in zip(_MULT_ANCHORS, _MULT_ANCHORS[1:]):
        if lid <= l1:
            t = (lid - l0) / max(1, (l1 - l0))
            return {
                "hp": round(h0 + (h1 - h0) * t, 2),
                "dmg": round(d0 + (d1 - d0) * t, 2),
                "speed": round(s0 + (s1 - s0) * t, 2),
            }
    _, hp, dmg, spd = _MULT_ANCHORS[-1]
    return {"hp": hp, "dmg": dmg, "speed": spd}


def compute_point_gain(lid: int) -> int:
    """Centralized Upgrade Point gain per level (totals 44 shared points at Level 40)."""
    if lid <= 1:
        return 0
    if lid in (10, 20, 30, 35, 40):
        return 2
    return 1


def compute_slot_and_forge_caps(lid: int) -> tuple[int, int, int]:
    """Return (max_item_slots, max_ability_items, max_item_upgrade_rank) for level `lid`."""
    if lid <= 4:
        return 4, 2, 2
    if lid <= 6:
        return 4, 2, 3
    if lid <= 10:
        return 5, 2, 3
    if lid <= 14:
        return 5, 2, 4
    if lid <= 18:
        return 6, 2, 5
    if lid <= 20:
        return 6, 2, 6
    if lid <= 22:
        return 6, 3, 6
    if lid <= 26:
        return 7, 3, 7
    if lid <= 30:
        return 7, 3, 8
    if lid <= 34:
        return 8, 3, 9
    return 8, 3, 10


def compute_parallax_speed(arena_w: int, bg_attr: str) -> float:
    if bg_attr == "mossy_parallax":
        return 0.45
    if arena_w <= 1280:
        return 0.40
    if arena_w <= 1600:
        return 0.42
    if arena_w <= 1920:
        return 0.46
    if arena_w <= 2240:
        return 0.50
    if arena_w <= 2560:
        return 0.54
    return 0.58


def build_platforms_for_theme(theme: str, arena_w: int, gy: int = cld.GROUND_Y) -> list:
    """Construct verified, BFS-reachable platforms scaled to `arena_w`."""
    aw = int(arena_w)
    plats = []

    if theme == "tiered":
        sectors = max(1, round(aw / 960))
        step_x = aw // (sectors + 1)
        for s in range(sectors):
            cx = step_x * (s + 1)
            plats.append(cld.make_default_platform(
                x=max(80, cx - 260), y=gy - 96, width=210, height=18, platform_type="pass_through"
            ))
            plats.append(cld.make_default_platform(
                x=min(aw - 290, cx + 50), y=gy - 96, width=210, height=18, platform_type="pass_through"
            ))
            plats.append(cld.make_default_platform(
                x=cx - 125, y=gy - 188, width=250, height=18, platform_type="pass_through"
            ))
        return plats

    if theme == "moving_bridge":
        plats.append(cld.make_default_platform(x=170, y=gy - 98, width=210, height=18, platform_type="pass_through"))
        plats.append(cld.make_default_platform(x=aw - 380, y=gy - 98, width=210, height=18, platform_type="pass_through"))
        mid_start = 420
        mid_end = max(mid_start + 160, min(aw - 620, mid_start + 340))
        mv = cld.make_platform_preset("moving", x=mid_start, y=gy - 178)
        mv["move_path"] = [[mid_start, gy - 178], [mid_end, gy - 178]]
        mv["move_speed"] = 1.45
        plats.append(mv)
        if aw >= 1800:
            plats.append(cld.make_default_platform(
                x=int(aw * 0.50) - 120, y=gy - 96, width=240, height=18, platform_type="solid"
            ))
        return plats

    if theme == "cavern_cover":
        plats.append(cld.make_platform_preset("pass_through", x=220, y=gy - 96))
        plats.append(cld.make_default_platform(x=int(aw * 0.34), y=gy - 108, width=220, height=22, platform_type="solid"))
        plats.append(cld.make_platform_preset("breakable", x=int(aw * 0.36), y=gy - 205))
        if aw >= 1800:
            plats.append(cld.make_platform_preset("pass_through", x=int(aw * 0.62), y=gy - 98))
            plats.append(cld.make_platform_preset("breakable", x=int(aw * 0.64), y=gy - 196))
        plats.append(cld.make_platform_preset("pass_through", x=aw - 420, y=gy - 96))
        return plats

    if theme == "bouncy_aerial":
        b1 = cld.make_platform_preset("bouncy", x=220, y=gy - 74)
        b1["bounce_force"] = 20.5
        b2 = cld.make_platform_preset("bouncy", x=aw - 380, y=gy - 74)
        b2["bounce_force"] = 20.5
        plats.extend([b1, b2])
        # Low-mid stepping stone keeps standard jump BFS reachability valid alongside bounce pads
        plats.append(cld.make_default_platform(
            x=(aw - 240) // 2, y=gy - 115, width=240, height=18, platform_type="pass_through"
        ))
        plats.append(cld.make_default_platform(
            x=(aw - 300) // 2, y=gy - 220, width=300, height=18, platform_type="pass_through"
        ))
        if aw >= 1900:
            plats.append(cld.make_default_platform(x=int(aw * 0.25), y=gy - 155, width=200, height=18, platform_type="pass_through"))
            plats.append(cld.make_default_platform(x=int(aw * 0.75) - 200, y=gy - 155, width=200, height=18, platform_type="pass_through"))
        return plats

    if theme == "slippery_ridge":
        s1 = cld.make_platform_preset("slippery", x=210, y=gy - 96)
        s2 = cld.make_platform_preset("slippery", x=aw - 450, y=gy - 96)
        plats.extend([s1, s2])
        mx0 = max(480, int(aw * 0.38))
        mx1 = min(aw - 680, max(mx0 + 180, int(aw * 0.56)))
        mv = cld.make_platform_preset("moving", x=mx0, y=gy - 185)
        mv["move_path"] = [[mx0, gy - 185], [mx1, gy - 185]]
        mv["move_speed"] = 1.5
        plats.append(mv)
        if aw >= 1800:
            plats.append(cld.make_default_platform(
                x=(aw - 240) // 2, y=gy - 96, width=240, height=18, platform_type="pass_through"
            ))
        return plats

    if theme == "citadel":
        plats.append(cld.make_default_platform(x=170, y=gy - 96, width=220, height=18, platform_type="pass_through"))
        plats.append(cld.make_default_platform(x=aw - 390, y=gy - 96, width=220, height=18, platform_type="pass_through"))
        plats.append(cld.make_default_platform(x=(aw - 340) // 2, y=gy - 115, width=340, height=22, platform_type="solid"))
        plats.append(cld.make_default_platform(x=int(aw * 0.24), y=gy - 198, width=210, height=18, platform_type="pass_through"))
        plats.append(cld.make_default_platform(x=int(aw * 0.76) - 210, y=gy - 198, width=210, height=18, platform_type="pass_through"))
        if aw >= 2400:
            plats.append(cld.make_default_platform(x=(aw - 260) // 2, y=gy - 220, width=260, height=18, platform_type="pass_through"))
        return plats

    # Default / wide "gauntlet"
    plats.append(cld.make_platform_preset("pass_through", x=240, y=gy - 96))
    plats.append(cld.make_default_platform(x=620, y=gy - 108, width=210, height=22, platform_type="solid"))
    b1 = cld.make_platform_preset("bouncy", x=980, y=gy - 78)
    b1["bounce_force"] = 20.0
    plats.append(b1)
    plats.append(cld.make_default_platform(x=1140, y=gy - 110, width=220, height=18, platform_type="pass_through"))
    mv = cld.make_platform_preset("moving", x=1260, y=gy - 195)
    mv["move_path"] = [[1240, gy - 195], [min(aw - 420, 1580), gy - 195]]
    mv["move_speed"] = 1.5
    plats.append(mv)
    if aw >= 2200:
        plats.append(cld.make_platform_preset("breakable", x=1760, y=gy - 102))
    if aw >= 2500:
        plats.append(cld.make_platform_preset("slippery", x=2120, y=gy - 100))
        plats.append(cld.make_default_platform(x=aw - 420, y=gy - 188, width=220, height=18, platform_type="pass_through"))
    return plats


def _clamp_x(x: float, aw: int) -> int:
    return max(50, min(int(aw) - 50, int(round(x))))


def _enemy(
    etype: str,
    frac_x: float,
    aw: int,
    delay: int,
    *,
    y: int | None = None,
    hp: float = 1.0,
    dmg: float = 1.0,
    speed: float = 1.0,
    elite: bool = False,
    scale: float = 1.0,
    custom_name: str | None = None,
    is_boss: bool = False,
    abilities: list[str] | None = None,
) -> dict:
    return cld.make_default_enemy(
        type=etype,
        x=_clamp_x(aw * frac_x, aw),
        y=y,
        delay=int(delay),
        hp=round(float(hp), 2),
        dmg=round(float(dmg), 2),
        speed=round(float(speed), 2),
        elite=bool(elite),
        scale=round(float(scale), 2),
        custom_name=custom_name,
        is_boss=bool(is_boss),
        abilities=list(abilities) if abilities is not None else None,
    )


def _populate_wave(
    wave_idx: int,
    wave_name: str,
    roster: list[str],
    count: int,
    aw: int,
    stagger_ms: int,
    *,
    elite_every: int = 0,
    hp_boost: float = 1.0,
    dmg_boost: float = 1.0,
    spd_boost: float = 1.0,
    extra_enemies: list[dict] | None = None,
) -> dict:
    enemies = []
    # Well-spread alternating flanks across the full arena so packs never clump at spawn
    flanks = (0.86, 0.14, 0.72, 0.26, 0.92, 0.08, 0.62, 0.36, 0.80, 0.20)
    for i in range(count):
        etype = roster[i % len(roster)]
        is_el = bool(elite_every and (i % elite_every == elite_every - 1))
        frac = flanks[i % len(flanks)]
        delay = i * stagger_ms
        enemies.append(_enemy(
            etype, frac, aw, delay,
            hp=hp_boost * (1.2 if is_el else 1.0),
            dmg=dmg_boost * (1.12 if is_el else 1.0),
            speed=spd_boost,
            elite=is_el,
        ))
    if extra_enemies:
        enemies.extend(extra_enemies)
    enemies.sort(key=lambda e: int(e.get("delay", 0)))
    reward = _REWARD_CYCLE[wave_idx % len(_REWARD_CYCLE)]
    return {"name": wave_name, "reward": reward, "enemies": enemies}


# Stage specifications for Levels 3..40 (Levels 1 & 2 load directly from built-in templates)
# Boss & Mini-Boss stages use dedicated climax waves with curated timed escorts.
_STAGE_SPECS = [
    # ── Page 1: Act I (L3..10) ──
    {
        "id": 3, "title": "LEVEL 3: WINDY MEADOW", "short_name": "WINDY MEADOW",
        "environment": "Windy Meadow", "bg_attr": "nature_frames",
        "difficulty": "EASY", "stars": 1, "arena_w": 1280, "theme": "tiered",
        "waves": 3, "base_per_wave": 6, "stagger": 1050,
        "roster": ["GreenSlime", "GroundMonk", "ForestRangerEnemy", "GreenSlime"],
        "tag": "Slime Swarm & Forest Archers",
    },
    {
        "id": 4, "title": "LEVEL 4: CASCADE VALLEY", "short_name": "CASCADE VALLEY",
        "environment": "Cascade Valley", "bg_attr": "waterfall_day_bg",
        "difficulty": "EASY", "stars": 1, "arena_w": 1280, "theme": "tiered",
        "waves": 3, "base_per_wave": 7, "stagger": 1020,
        "roster": ["CrystalMauler", "BlueWitch", "TideAcolyte", "ForestRangerEnemy"],
        "tag": "Frost Slows & Acolyte Healing",
    },
    {
        "id": 5, "title": "LEVEL 5: ANCIENT WOODS", "short_name": "ANCIENT WOODS",
        "environment": "Ancient Woods", "bg_attr": "trees_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1760, "theme": "tiered",
        "waves": 3, "base_per_wave": 7, "stagger": 980, "elite_every": 5,
        "roster": ["ForestRangerEnemy", "GroundMonk", "MetalBladekeeper", "GreenSlime"],
        "miniboss": ("MetalBladekeeper", "Vanguard Kael", 1.28, 2.0, 1.20, ["dash_strike"]),
        "boss_escorts": [
            ("ForestRangerEnemy", 0.14, 3000, False),
            ("ForestRangerEnemy", 0.90, 7500, False),
            ("GroundMonk",        0.22, 12000, False),
        ],
        "tag": "Mini-Boss: Vanguard Kael (1760px)",
    },
    {
        "id": 6, "title": "LEVEL 6: MOONLIT FALLS", "short_name": "MOONLIT FALLS",
        "environment": "Moonlit Falls", "bg_attr": "smooth_waterfall_night_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1280, "theme": "moving_bridge",
        "waves": 3, "base_per_wave": 7, "stagger": 960, "elite_every": 5,
        "roster": ["WraithEnemy", "BlueWitch", "GreenSlime", "GroundMonk"],
        "tag": "Moving Bridge & Snare Runes",
    },
    {
        "id": 7, "title": "LEVEL 7: MOSSY CAVERN", "short_name": "MOSSY CAVERN",
        "environment": "Mossy Cavern", "bg_attr": "mossy_parallax",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1920, "theme": "cavern_cover",
        "waves": 3, "base_per_wave": 8, "stagger": 940, "elite_every": 4,
        "roster": ["CrystalMauler", "CinderJuggernaut", "TideAcolyte", "MagmaSlime"],
        "tag": "Multi-Layer Parallax & Breakable Cover",
    },
    {
        "id": 8, "title": "LEVEL 8: MISTY MONSOON", "short_name": "MISTY MONSOON",
        "environment": "Misty Monsoon", "bg_attr": "smooth_waterfall_rainy_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1280, "theme": "bouncy_aerial",
        "waves": 4, "base_per_wave": 7, "stagger": 920, "elite_every": 4,
        "roster": ["GaleStalker", "ArcaneWizard", "GroundMonk", "ForestRangerEnemy"],
        "tag": "Bouncy Pads & Gale Flankers",
    },
    {
        "id": 9, "title": "LEVEL 9: HIGHLAND RIDGE", "short_name": "HIGHLAND RIDGE",
        "environment": "Highland Ridge", "bg_attr": "mountains_bg",
        "difficulty": "HARD", "stars": 3, "arena_w": 1920, "theme": "slippery_ridge",
        "waves": 4, "base_per_wave": 7, "stagger": 900, "elite_every": 4,
        "roster": ["CinderJuggernaut", "ArcaneWizard", "MetalBladekeeper", "TideAcolyte"],
        "tag": "Slippery Ledges & Armored Vanguard",
    },
    {
        "id": 10, "title": "LEVEL 10: SHRINE OF THE SLIME TYRANT", "short_name": "SLIME SHRINE",
        "environment": "Ancient Shrine Glade", "bg_attr": "gif_zelda",
        "difficulty": "HARD", "stars": 3, "arena_w": 1920, "theme": "citadel", "is_boss": True,
        "waves": 4, "base_per_wave": 7, "stagger": 920, "elite_every": 4,
        "roster": ["GreenSlime", "MagmaSlime", "BlueWitch", "TideAcolyte"],
        "boss": ("DemonSlimeBoss", "Swamp Sovereign", 1.0, 1.45, 1.12, ["ground_slam", "summon_minions", "ground_slow"]),
        "boss_escorts": [
            ("TideAcolyte", 0.92, 4000, False),
            ("BlueWitch",   0.12, 9500, False),
            ("MagmaSlime",  0.20, 15500, False),
            ("GreenSlime",  0.88, 21000, False),
        ],
        "tag": "Act I Boss: Swamp Sovereign",
    },

    # ── Page 1: Act II (L11..20) ──
    {
        "id": 11, "title": "LEVEL 11: SUNSET HORIZON", "short_name": "SUNSET HORIZON",
        "environment": "Sunset Horizon", "bg_attr": "sunset_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1600, "theme": "tiered",
        "waves": 4, "base_per_wave": 7, "stagger": 900, "elite_every": 4,
        "roster": ["MagmaSlime", "ArcaneWizard", "ForestRangerEnemy", "GroundMonk"],
        "tag": "Pyro Barrage & Blazing Slimes",
    },
    {
        "id": 12, "title": "LEVEL 12: EMERALD RUINS", "short_name": "EMERALD RUINS",
        "environment": "Emerald Aura Ruins", "bg_attr": "green_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1280, "theme": "cavern_cover",
        "waves": 4, "base_per_wave": 7, "stagger": 880, "elite_every": 4,
        "roster": ["GaleStalker", "WraithEnemy", "TideAcolyte", "GreenSlime"],
        "tag": "Venom Darts & Root Ambush",
    },
    {
        "id": 13, "title": "LEVEL 13: STORMY CASCADE", "short_name": "STORMY CASCADE",
        "environment": "Stormy Cascade", "bg_attr": "waterfall_rainy_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1920, "theme": "slippery_ridge",
        "waves": 4, "base_per_wave": 7, "stagger": 880, "elite_every": 4,
        "roster": ["BlueWitch", "NeonPhantom", "CrystalMauler", "ForestRangerEnemy"],
        "tag": "Rain-Slick Stone & Cyber Strikes",
    },
    {
        "id": 14, "title": "LEVEL 14: AZURE SANCTUM", "short_name": "AZURE SANCTUM",
        "environment": "Azure Blade Sanctum", "bg_attr": "blue_bg",
        "difficulty": "HARD", "stars": 3, "arena_w": 1600, "theme": "moving_bridge",
        "waves": 4, "base_per_wave": 8, "stagger": 860, "elite_every": 4,
        "roster": ["MetalBladekeeper", "NeonPhantom", "BlueWitch", "GroundMonk"],
        "tag": "High-Speed Dash Duelists",
    },
    {
        "id": 15, "title": "LEVEL 15: MAGMA CHAMBER", "short_name": "MAGMA CHAMBER",
        "environment": "Magma Chamber", "bg_attr": "lava_bg",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "cavern_cover",
        "waves": 4, "base_per_wave": 8, "stagger": 860, "elite_every": 4,
        "roster": ["MagmaSlime", "ArcaneWizard", "CinderJuggernaut", "CrystalMauler"],
        "miniboss": ("CinderJuggernaut", "Pyre Warden", 1.35, 2.2, 1.25, ["shield_guard", "ground_slam", "fireball"]),
        "boss_escorts": [
            ("ArcaneWizard", 0.92, 3500, False),
            ("MagmaSlime",   0.14, 8500, False),
            ("ArcaneWizard", 0.12, 14000, False),
        ],
        "tag": "Mini-Boss: Pyre Warden (2240px)",
    },
    {
        "id": 16, "title": "LEVEL 16: VAST PIXEL CANYON", "short_name": "PIXEL CANYON",
        "environment": "Vast Pixel Canyon", "bg_attr": "bonus_bg_5",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 2400, "theme": "gauntlet",
        "waves": 4, "base_per_wave": 8, "stagger": 860, "elite_every": 4,
        "roster": ["ForestRangerEnemy", "GaleStalker", "CinderJuggernaut", "MagmaSlime"],
        "tag": "2400px Scrolling Canyon Gauntlet",
    },
    {
        "id": 17, "title": "LEVEL 17: PIXEL HORIZON I", "short_name": "PIXEL HORIZON I",
        "environment": "Pixel Horizon I", "bg_attr": "pixel_bg_1",
        "difficulty": "HARD", "stars": 3, "arena_w": 1600, "theme": "citadel",
        "waves": 4, "base_per_wave": 8, "stagger": 840, "elite_every": 3,
        "roster": ["ArcaneWizard", "BlueWitch", "WraithEnemy", "TideAcolyte"],
        "tag": "Arcane & Hex Caster Conclave",
    },
    {
        "id": 18, "title": "LEVEL 18: TWILIGHT FALLS", "short_name": "TWILIGHT FALLS",
        "environment": "Twilight Falls", "bg_attr": "waterfall_night_bg",
        "difficulty": "HARD", "stars": 3, "arena_w": 1920, "theme": "bouncy_aerial",
        "waves": 4, "base_per_wave": 8, "stagger": 840, "elite_every": 3,
        "roster": ["NeonPhantom", "GaleStalker", "MetalBladekeeper", "WraithEnemy"],
        "tag": "Nocturnal Flankers & Venom",
    },
    {
        "id": 19, "title": "LEVEL 19: CRIMSON SKY OVERLOOK", "short_name": "CRIMSON OVERLOOK",
        "environment": "Crimson Sky Panorama", "bg_attr": "gif_anime_aesthetic",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "tiered",
        "waves": 5, "base_per_wave": 8, "stagger": 820, "elite_every": 3,
        "roster": ["CinderJuggernaut", "ArcaneWizard", "NeonPhantom", "TideAcolyte", "MetalBladekeeper"],
        "tag": "5-Wave Crimson Citadel Approach",
    },
    {
        "id": 20, "title": "LEVEL 20: DRAGON SANCTUARY", "short_name": "DRAGON SANCTUARY",
        "environment": "Dragon Sanctuary", "bg_attr": "dragon_bg",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "citadel", "is_boss": True,
        "waves": 5, "base_per_wave": 8, "stagger": 840, "elite_every": 3,
        "roster": ["MagmaSlime", "ArcaneWizard", "CinderJuggernaut", "MetalBladekeeper"],
        "boss": ("DemonSlimeBoss", "Infernal Overlord", 1.15, 1.75, 1.22, ["ground_slam", "fireball", "summon_minions"]),
        "boss_escorts": [
            ("CinderJuggernaut", 0.72, 4000, False),
            ("ArcaneWizard",     0.12, 9500, False),
            ("MetalBladekeeper", 0.90, 15500, True),
            ("ArcaneWizard",     0.88, 21500, False),
        ],
        "tag": "Page 1 Boss: Infernal Overlord",
    },

    # ── Page 2: Act III (L21..30) ──
    {
        "id": 21, "title": "LEVEL 21: NEON CITY", "short_name": "NEON CITY",
        "environment": "Neon City", "bg_attr": "city_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1920, "theme": "tiered",
        "waves": 5, "base_per_wave": 8, "stagger": 820, "elite_every": 3,
        "roster": ["NeonPhantom", "MetalBladekeeper", "ArcaneWizard", "ForestRangerEnemy"],
        "tag": "Page 2 Opener: Cyber Vanguard",
    },
    {
        "id": 22, "title": "LEVEL 22: NEON ARCADE SKYLINE", "short_name": "ARCADE SKYLINE",
        "environment": "Neon Arcade Skyline", "bg_attr": "gif_future_gaming",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1920, "theme": "bouncy_aerial",
        "waves": 5, "base_per_wave": 8, "stagger": 820, "elite_every": 3,
        "roster": ["NeonPhantom", "GaleStalker", "BlueWitch", "GroundMonk"],
        "tag": "Aerial Launchers & Dash Ambush",
    },
    {
        "id": 23, "title": "LEVEL 23: TWILIGHT PIXEL CITY", "short_name": "TWILIGHT CITY",
        "environment": "Twilight Pixel City", "bg_attr": "gif_pixel_city_chill",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "moving_bridge",
        "waves": 5, "base_per_wave": 8, "stagger": 800, "elite_every": 3,
        "roster": ["WraithEnemy", "BlueWitch", "CinderJuggernaut", "TideAcolyte"],
        "tag": "Root Runes, Frost Traps & Barriers",
    },
    {
        "id": 24, "title": "LEVEL 24: PIXEL HORIZON II", "short_name": "PIXEL HORIZON II",
        "environment": "Pixel Horizon II", "bg_attr": "pixel_bg_2",
        "difficulty": "HARD", "stars": 3, "arena_w": 1920, "theme": "cavern_cover",
        "waves": 5, "base_per_wave": 8, "stagger": 800, "elite_every": 3,
        "roster": ["MagmaSlime", "GaleStalker", "GreenSlime", "ArcaneWizard"],
        "tag": "Magma & Venom Swarm Escalation",
    },
    {
        "id": 25, "title": "LEVEL 25: VAST PIXEL VISTA", "short_name": "PIXEL VISTA",
        "environment": "Vast Pixel Vista", "bg_attr": "bonus_bg_6",
        "difficulty": "HARD", "stars": 3, "arena_w": 2560, "theme": "gauntlet",
        "waves": 5, "base_per_wave": 8, "stagger": 800, "elite_every": 3,
        "roster": ["NeonPhantom", "MetalBladekeeper", "WraithEnemy", "ForestRangerEnemy"],
        "miniboss": ("NeonPhantom", "Zero-Frame Spectre", 1.3, 2.3, 1.25, ["dash_strike", "shadow_orb", "ground_root"]),
        "boss_escorts": [
            ("WraithEnemy",       0.12, 3500, False),
            ("MetalBladekeeper",  0.90, 9000, False),
            ("ForestRangerEnemy", 0.10, 15000, False),
        ],
        "tag": "Mini-Boss: Zero-Frame Spectre (2560px)",
    },
    {
        "id": 26, "title": "LEVEL 26: RETRO HORIZON", "short_name": "RETRO HORIZON",
        "environment": "Retro Pixel Horizon", "bg_attr": "gif_pixel_art_bg",
        "difficulty": "NORMAL", "stars": 2, "arena_w": 1920, "theme": "tiered",
        "waves": 5, "base_per_wave": 8, "stagger": 800, "elite_every": 3,
        "roster": ["CrystalMauler", "CinderJuggernaut", "TideAcolyte", "GroundMonk"],
        "tag": "Sustained Tank & Healer Brawl",
    },
    {
        "id": 27, "title": "LEVEL 27: PIXEL DUSK OVERLOOK", "short_name": "DUSK OVERLOOK",
        "environment": "Pixel Dusk Overlook", "bg_attr": "gif_pixelated",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "slippery_ridge",
        "waves": 5, "base_per_wave": 8, "stagger": 780, "elite_every": 3,
        "roster": ["ArcaneWizard", "BlueWitch", "GaleStalker", "TideAcolyte"],
        "tag": "Elemental Storm on Ice Ridges",
    },
    {
        "id": 28, "title": "LEVEL 28: PIXEL HORIZON III", "short_name": "PIXEL HORIZON III",
        "environment": "Pixel Horizon III", "bg_attr": "pixel_bg_3",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "moving_bridge",
        "waves": 5, "base_per_wave": 9, "stagger": 780, "elite_every": 3,
        "roster": ["MetalBladekeeper", "NeonPhantom", "GaleStalker", "WraithEnemy"],
        "tag": "Elite Blade & Shadow Syndicate",
    },
    {
        "id": 29, "title": "LEVEL 29: ARCADE CRUCIBLE I", "short_name": "ARCADE CRUCIBLE",
        "environment": "Arcade Stage I", "bg_attr": "arcade_stage_13",
        "difficulty": "HARD", "stars": 3, "arena_w": 2560, "theme": "gauntlet",
        "waves": 5, "base_per_wave": 9, "stagger": 780, "elite_every": 3,
        "roster": ["CinderJuggernaut", "CrystalMauler", "TideAcolyte", "ArcaneWizard"],
        "tag": "Iron Phalanx & Shield Wall",
    },
    {
        "id": 30, "title": "LEVEL 30: VAST PIXEL CITADEL", "short_name": "PIXEL CITADEL",
        "environment": "Vast Pixel Citadel", "bg_attr": "bonus_bg_7",
        "difficulty": "HARD", "stars": 3, "arena_w": 2560, "theme": "citadel", "is_boss": True,
        "waves": 5, "base_per_wave": 8, "stagger": 780, "elite_every": 3,
        "roster": ["WraithEnemy", "NeonPhantom", "BlueWitch", "CinderJuggernaut"],
        "boss": ("VoidReaver", "Citadel Harbinger", 1.1, 1.95, 1.28, ["shadow_orb", "ground_slow", "summon_minions", "dash_strike"]),
        "boss_escorts": [
            ("WraithEnemy",      0.14, 4500, False),
            ("CinderJuggernaut", 0.72, 10000, False),
            ("BlueWitch",        0.92, 16000, False),
            ("NeonPhantom",      0.10, 22000, True),
        ],
        "tag": "Act III Boss: Citadel Harbinger",
    },

    # ── Page 2: Act IV (L31..40) ──
    {
        "id": 31, "title": "LEVEL 31: PIXEL HORIZON IV", "short_name": "PIXEL HORIZON IV",
        "environment": "Pixel Horizon IV", "bg_attr": "pixel_bg_4",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "tiered",
        "waves": 5, "base_per_wave": 9, "stagger": 760, "elite_every": 3,
        "roster": ["WraithEnemy", "NeonPhantom", "ArcaneWizard", "MetalBladekeeper"],
        "tag": "Act IV: 8 Item Slots Unlocked",
    },
    {
        "id": 32, "title": "LEVEL 32: SHATTERED SPIRE", "short_name": "SHATTERED SPIRE",
        "environment": "Shattered Spire", "bg_attr": "gif_hd_5927911",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "bouncy_aerial",
        "waves": 5, "base_per_wave": 9, "stagger": 760, "elite_every": 3,
        "roster": ["GaleStalker", "MetalBladekeeper", "NeonPhantom", "TideAcolyte"],
        "tag": "High-Altitude Aerial Duelists",
    },
    {
        "id": 33, "title": "LEVEL 33: ASTRAL OBSERVATORY", "short_name": "ASTRAL OBSERVATORY",
        "environment": "Astral Observatory", "bg_attr": "gif_hd_6604090",
        "difficulty": "HARD", "stars": 3, "arena_w": 2400, "theme": "citadel",
        "waves": 5, "base_per_wave": 9, "stagger": 760, "elite_every": 3,
        "roster": ["ArcaneWizard", "BlueWitch", "WraithEnemy", "TideAcolyte", "CinderJuggernaut"],
        "tag": "Astral Mage & Healer Conclave",
    },
    {
        "id": 34, "title": "LEVEL 34: ABYSSAL CAUSEWAY", "short_name": "ABYSSAL CAUSEWAY",
        "environment": "Abyssal Causeway", "bg_attr": "gif_hd_6640411",
        "difficulty": "HARD", "stars": 3, "arena_w": 2560, "theme": "gauntlet",
        "waves": 5, "base_per_wave": 10, "stagger": 740, "elite_every": 3,
        "roster": ["GreenSlime", "MagmaSlime", "GaleStalker", "GroundMonk", "NeonPhantom"],
        "tag": "2560px Abyssal Swarm Gauntlet",
    },
    {
        "id": 35, "title": "LEVEL 35: OBSIDIAN BASTION", "short_name": "OBSIDIAN BASTION",
        "environment": "Obsidian Bastion", "bg_attr": "gif_hd_7270382",
        "difficulty": "HARD", "stars": 3, "arena_w": 2560, "theme": "cavern_cover",
        "waves": 5, "base_per_wave": 9, "stagger": 760, "elite_every": 3,
        "roster": ["CinderJuggernaut", "TideAcolyte", "MagmaSlime", "ArcaneWizard"],
        "miniboss": ("DemonSlimeBoss", "Abyssal Behemoth", 1.2, 1.95, 1.28, ["ground_slam", "fireball", "summon_minions"]),
        "boss_escorts": [
            ("TideAcolyte",      0.92, 4000, False),
            ("ArcaneWizard",     0.12, 10000, False),
            ("CinderJuggernaut", 0.18, 16000, False),
            ("MagmaSlime",       0.88, 22500, False),
        ],
        "tag": "Mini-Boss: Abyssal Behemoth (+6 Forge)",
    },
    {
        "id": 36, "title": "LEVEL 36: PHANTOM ARENA", "short_name": "PHANTOM ARENA",
        "environment": "Phantom Arena", "bg_attr": "arcade_stage_17",
        "difficulty": "HARD", "stars": 3, "arena_w": 2240, "theme": "moving_bridge",
        "waves": 5, "base_per_wave": 9, "stagger": 740, "elite_every": 3,
        "roster": ["NeonPhantom", "GaleStalker", "MetalBladekeeper", "WraithEnemy"],
        "tag": "Assassin Trial — High Mobility",
    },
    {
        "id": 37, "title": "LEVEL 37: CRIMSON RIFT", "short_name": "CRIMSON RIFT",
        "environment": "Crimson Rift", "bg_attr": "gif_hd_7824075",
        "difficulty": "HARD", "stars": 3, "arena_w": 2560, "theme": "slippery_ridge",
        "waves": 5, "base_per_wave": 9, "stagger": 740, "elite_every": 3,
        "roster": ["ArcaneWizard", "BlueWitch", "CinderJuggernaut", "TideAcolyte", "MagmaSlime"],
        "tag": "Rift Cataclysm & Mixed Casters",
    },
    {
        "id": 38, "title": "LEVEL 38: ETERNAL PANORAMA", "short_name": "ETERNAL PANORAMA",
        "environment": "Wide Panorama Arena", "bg_attr": "gif_hd_8351295",
        "difficulty": "HARD", "stars": 3, "arena_w": 2880, "theme": "gauntlet",
        "waves": 6, "base_per_wave": 9, "stagger": 740, "elite_every": 3,
        "roster": ["CinderJuggernaut", "ArcaneWizard", "NeonPhantom", "TideAcolyte", "GaleStalker", "WraithEnemy"],
        "tag": "6 Waves Across 2880px Ultra-Wide",
    },
    {
        "id": 39, "title": "LEVEL 39: GATE OF OBLIVION", "short_name": "GATE OF OBLIVION",
        "environment": "Gate of Oblivion", "bg_attr": "arcade_stage_22",
        "difficulty": "HARD", "stars": 3, "arena_w": 2560, "theme": "citadel",
        "waves": 6, "base_per_wave": 9, "stagger": 740, "elite_every": 3,
        "roster": ["WraithEnemy", "MetalBladekeeper", "NeonPhantom", "CinderJuggernaut", "TideAcolyte"],
        "miniboss": ("VoidReaver", "Void Echo", 1.1, 1.95, 1.28, ["shadow_orb", "ground_root", "dash_strike"]),
        "boss_escorts": [
            ("NeonPhantom",      0.14, 4000, True),
            ("TideAcolyte",      0.92, 9500, False),
            ("WraithEnemy",      0.12, 15500, False),
            ("MetalBladekeeper", 0.88, 21500, False),
        ],
        "tag": "Pre-Finale Gauntlet & Void Echo",
    },
    {
        "id": 40, "title": "LEVEL 40: THRONE OF THE ECLIPSE", "short_name": "ECLIPSE THRONE",
        "environment": "Throne of the Eclipse", "bg_attr": "gif_hd_8351324",
        "difficulty": "HARD", "stars": 3, "arena_w": 2880, "theme": "citadel", "is_boss": True,
        "waves": 6, "base_per_wave": 9, "stagger": 740, "elite_every": 3,
        "roster": ["CinderJuggernaut", "NeonPhantom", "ArcaneWizard", "WraithEnemy", "TideAcolyte", "GaleStalker"],
        "twin_boss": [
            ("DemonSlimeBoss", "Eclipse Colossus", 1.25, 2.3, 1.35, ["ground_slam", "fireball", "summon_minions", "shield_guard"]),
            ("VoidReaver", "Eternal Sovereign", 1.2, 2.2, 1.35, ["shadow_orb", "ground_root", "dash_strike", "summon_minions", "ground_slow"]),
        ],
        "boss_escorts": [
            ("TideAcolyte",  0.92, 12000, False),
            ("GaleStalker",  0.12, 19500, True),
            ("WraithEnemy",  0.90, 27500, False),
            ("ArcaneWizard", 0.10, 35000, False),
        ],
        "tag": "Grand Finale: Twin Apex Bosses",
    },
]


def _make_builtin_updated(lid: int) -> dict:
    d = cld.get_builtin_level_dict(lid)
    slots, abs_cnt, forge = compute_slot_and_forge_caps(lid)
    gain = compute_point_gain(lid)
    d["arena_width"] = cld.ARENA_WIDTH
    d["parallax_speed"] = 0.40
    d["max_item_slots"] = slots
    d["max_ability_items"] = abs_cnt
    d["upgrade_points_gain"] = gain
    d["hero_upgrade_points_gain"] = gain
    d["item_upgrade_points_gain"] = gain
    d["max_item_upgrade_rank"] = forge
    d["level_enemy_mults"] = compute_level_enemy_mults(lid)
    d["is_boss"] = False
    return cld.normalize_level_data(d, normalize_anchor=True)


def _build_stage(spec: dict) -> dict:
    lid = int(spec["id"])
    aw = int(spec["arena_w"])
    slots, abs_cnt, forge = compute_slot_and_forge_caps(lid)
    gain = compute_point_gain(lid)
    n_waves = int(spec["waves"])
    base_per_w = int(spec["base_per_wave"])
    stagger = int(spec["stagger"])
    elite_every = int(spec.get("elite_every", 0))

    waves = []
    for wi in range(n_waves):
        is_last = (wi == n_waves - 1)
        is_boss_wave = is_last and bool(spec.get("boss") or spec.get("miniboss") or spec.get("twin_boss"))
        # Slightly escalate wave-internal HP/DMG toward final wave
        w_hp = 1.0 + wi * 0.04
        w_dmg = 1.0 + wi * 0.03

        if is_boss_wave:
            # Dedicated Boss Encounter Wave: Boss(es) + curated staggered escorts only (no mob clutter!)
            boss_entries = []
            if spec.get("twin_boss"):
                wname = "Final Wave — Twin Apex Bosses"
                for bi, (bt, bname, bscale, bhp, bdmg, babs) in enumerate(spec["twin_boss"]):
                    frac = 0.72 if bi == 0 else 0.88
                    boss_entries.append(_enemy(
                        bt, frac, aw, bi * 6000,
                        hp=bhp, dmg=bdmg, speed=1.05, elite=True,
                        scale=bscale, custom_name=bname, is_boss=True, abilities=babs,
                    ))
            elif spec.get("boss"):
                bt, bname, bscale, bhp, bdmg, babs = spec["boss"]
                wname = f"Boss Wave — {bname}"
                boss_entries.append(_enemy(
                    bt, 0.84, aw, 0,
                    hp=bhp, dmg=bdmg, speed=1.02, elite=True,
                    scale=bscale, custom_name=bname, is_boss=True, abilities=babs,
                ))
            else:
                bt, bname, bscale, bhp, bdmg, babs = spec["miniboss"]
                wname = f"Climax — {bname}"
                boss_entries.append(_enemy(
                    bt, 0.84, aw, 0,
                    hp=bhp, dmg=bdmg, speed=1.04, elite=True,
                    scale=bscale, custom_name=bname, is_boss=True, abilities=babs,
                ))

            for etype, efrac, edelay, e_elite in (spec.get("boss_escorts") or ()):
                boss_entries.append(_enemy(
                    etype, efrac, aw, edelay,
                    hp=w_hp * (1.18 if e_elite else 1.0),
                    dmg=w_dmg * (1.10 if e_elite else 1.0),
                    speed=1.0,
                    elite=bool(e_elite),
                ))
            boss_entries.sort(key=lambda e: int(e.get("delay", 0)))
            waves.append({
                "name": wname,
                "reward": _REWARD_CYCLE[wi % len(_REWARD_CYCLE)],
                "enemies": boss_entries,
            })
            continue

        count = base_per_w + min(3, wi)
        wname = "Opening Assault" if wi == 0 else ("Final Surge" if is_last else f"Wave {wi + 1}")
        waves.append(_populate_wave(
            wi, wname, spec["roster"], count, aw, stagger,
            elite_every=elite_every,
            hp_boost=w_hp, dmg_boost=w_dmg,
        ))

    plats = build_platforms_for_theme(spec["theme"], aw, cld.GROUND_Y)
    total_enemies = sum(len(w["enemies"]) for w in waves)
    arena_note = f"{aw}px Parallax Arena" if aw > cld.ARENA_WIDTH else f"{aw}px Standard Arena"
    highlights = [
        f"{n_waves} Waves | {total_enemies} Base Enemies",
        f"{arena_note} | {slots} Slots (+{gain} Pt{'s' if gain != 1 else ''})",
        spec["tag"],
    ]

    raw = {
        "schema_version": 1,
        "id": lid,
        "title": spec["title"],
        "short_name": spec["short_name"],
        "environment": spec["environment"],
        "bg_attr": spec["bg_attr"],
        "difficulty": spec["difficulty"],
        "difficulty_stars": spec["stars"],
        "is_boss": bool(spec.get("is_boss", False)),
        "arena_width": aw,
        "parallax_speed": compute_parallax_speed(aw, spec["bg_attr"]),
        "max_item_slots": slots,
        "max_ability_items": abs_cnt,
        "upgrade_points_gain": gain,
        "hero_upgrade_points_gain": gain,
        "item_upgrade_points_gain": gain,
        "max_item_upgrade_rank": forge,
        "level_enemy_mults": compute_level_enemy_mults(lid),
        "highlights": highlights,
        "hero_spawn": {"x": 260 if aw <= 1280 else 280, "y": cld.GROUND_Y},
        "platforms": plats,
        "waves": waves,
    }
    return cld.normalize_level_data(raw, normalize_anchor=True)


def generate_all(output_dir: str = None) -> dict[int, dict]:
    target_dir = output_dir or cld.get_campaign_levels_dir()
    os.makedirs(target_dir, exist_ok=True)

    levels: dict[int, dict] = {}
    levels[1] = _make_builtin_updated(1)
    levels[2] = _make_builtin_updated(2)
    for spec in _STAGE_SPECS:
        levels[int(spec["id"])] = _build_stage(spec)

    seen_bgs: dict[str, int] = {}
    for lid in range(1, 41):
        lvl = levels[lid]
        bg = lvl["bg_attr"]
        assert bg in cld.BACKGROUND_CATALOG, f"L{lid}: unknown background '{bg}'"
        assert bg not in seen_bgs, f"L{lid}: duplicate background '{bg}' already used by L{seen_bgs[bg]}"
        seen_bgs[bg] = lid

        issues = cld.validate_level_data(lvl)
        if issues:
            msg = "; ".join(f"[{i['severity']}] {i['message']}" for i in issues)
            raise AssertionError(f"L{lid} validation failed: {msg}")

        fpath = os.path.join(target_dir, cld.default_level_filename(lid))
        cld.save_level_to_json(lvl, fpath)

    return levels


def main():
    levels = generate_all()
    print(f"Generated {len(levels)} validated campaign levels in {cld.get_campaign_levels_dir()}")
    for lid in (1, 2, 10, 20, 30, 36, 40):
        lvl = levels[lid]
        cum = cld.compute_cumulative_upgrade_points(lid, levels)
        base_n = sum(len(w["enemies"]) for w in lvl["waves"])
        print(
            f"  L{lid:02d} {lvl['short_name']:18s} | bg={lvl['bg_attr']:26s} | "
            f"w={lvl['arena_width']}px | waves={len(lvl['waves'])} enemies={base_n:3d} | "
            f"slots={lvl['max_item_slots']}/{lvl['max_ability_items']}ab forge=+{lvl['max_item_upgrade_rank']} "
            f"pts={cum['total_points']:2d} | mults={lvl['level_enemy_mults']}"
        )


if __name__ == "__main__":
    main()
