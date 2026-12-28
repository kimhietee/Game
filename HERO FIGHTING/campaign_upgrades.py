"""
campaign_upgrades.py — Centralized Campaign Upgrades (Hero Stats + Item Forge),
tailored passive-item forge scaling, Campaign combat caps, and native pixel-art PNG UI.

All UI geometry is strictly bounded for 1280x720 screens so dynamic item slots (1..8,
and legacy custom 9..10) and the Upgrades panel never collide with the Hero Portrait,
Item Picker, START LEVEL button, Hero Selection Grid, Attack/Attribute HUD stats,
or Top Center Boss/Wave HUD.
"""

import copy
import os

import pygame

import campaign_level_data as cld
import global_vars
from global_vars import TEXT_ANTI_ALIASING, gold, white
from path_helper import resource_path


# ──────────────────────────────────────────────────────────────────────────────
#  VERIFIED ZERO-OVERLAP LAYOUT CONSTANTS (1280 x 720)
# ──────────────────────────────────────────────────────────────────────────────
HERO_SELECT_UPGRADE_PANEL_RECT = pygame.Rect(572, 148, 684, 318)
HERO_SELECT_SLOT_TRAY_RECT = pygame.Rect(136, 584, 408, 128)
# Strictly below attribute_stats (y=44..68), above boss_hp_panel (y=110) & special_bar (y=120),
# right of portrait (x=32..118), left of center banner (x=480).
INGAME_ITEM_HUD_BOUNDS = pygame.Rect(128, 70, 272, 39)


# ──────────────────────────────────────────────────────────────────────────────
#  NATIVE PIXEL-ART PNG ASSET HELPERS (Shared with campaign.py)
# ──────────────────────────────────────────────────────────────────────────────
_RAW_IMG_CACHE = {}
_NINE_SLICE_CACHE = {}
_BLANK_BOX_CACHE = {}
_ICON_CACHE = {}


def _load_ui_img(rel_path: str):
    if rel_path in _RAW_IMG_CACHE:
        return _RAW_IMG_CACHE[rel_path]
    try:
        surf = pygame.image.load(resource_path(rel_path)).convert_alpha()
    except Exception:
        surf = None
    _RAW_IMG_CACHE[rel_path] = surf
    return surf


def get_nine_slice_panel(rel_path: str, size: tuple, border: int = 8) -> pygame.Surface:
    """Stretch a pixel-art bordered PNG (e.g. Button BG.png) without distorting frame edges."""
    tw = max(4, int(size[0]))
    th = max(4, int(size[1]))
    key = (rel_path, tw, th, int(border))
    cached = _NINE_SLICE_CACHE.get(key)
    if cached is not None:
        return cached

    surf = _load_ui_img(rel_path)
    if surf is None:
        out = pygame.Surface((tw, th), pygame.SRCALPHA)
        out.fill((18, 18, 18, 225))
        _NINE_SLICE_CACHE[key] = out
        return out

    sw, sh = surf.get_size()
    b = max(1, min(int(border), sw // 3, sh // 3, tw // 2, th // 2))
    out = pygame.Surface((tw, th), pygame.SRCALPHA)

    mid_sw = max(1, sw - 2 * b)
    mid_sh = max(1, sh - 2 * b)
    mid_tw = max(1, tw - 2 * b)
    mid_th = max(1, th - 2 * b)

    # Corners
    out.blit(surf.subsurface((0, 0, b, b)), (0, 0))
    out.blit(surf.subsurface((sw - b, 0, b, b)), (tw - b, 0))
    out.blit(surf.subsurface((0, sh - b, b, b)), (0, th - b))
    out.blit(surf.subsurface((sw - b, sh - b, b, b)), (tw - b, th - b))

    # Edges
    out.blit(pygame.transform.scale(surf.subsurface((b, 0, mid_sw, b)), (mid_tw, b)), (b, 0))
    out.blit(pygame.transform.scale(surf.subsurface((b, sh - b, mid_sw, b)), (mid_tw, b)), (b, th - b))
    out.blit(pygame.transform.scale(surf.subsurface((0, b, b, mid_sh)), (b, mid_th)), (0, b))
    out.blit(pygame.transform.scale(surf.subsurface((sw - b, b, b, mid_sh)), (b, mid_th)), (tw - b, b))

    # Center
    out.blit(pygame.transform.scale(surf.subsurface((b, b, mid_sw, mid_sh)), (mid_tw, mid_th)), (b, b))
    _NINE_SLICE_CACHE[key] = out
    return out


def get_blank_pixel_box(size: tuple) -> pygame.Surface:
    """Build a crisp dark/gold square frame derived from assets/UI/more/2.png."""
    tw = max(8, int(size[0]))
    th = max(8, int(size[1]))
    key = (tw, th)
    cached = _BLANK_BOX_CACHE.get(key)
    if cached is not None:
        return cached

    base52 = _BLANK_BOX_CACHE.get("_base52")
    if base52 is None:
        raw = _load_ui_img("assets/UI/more/2.png")
        if raw is not None:
            base52 = raw.copy()
            strip = base52.subsurface((7, 4, 1, 42)).copy()
            for x in range(6, 48):
                base52.blit(strip, (x, 4))
        else:
            base52 = get_nine_slice_panel("assets/UI/buttons/Button BG.png", (52, 52), border=6)
        _BLANK_BOX_CACHE["_base52"] = base52

    if (tw, th) == base52.get_size():
        out = base52
    else:
        out = pygame.transform.scale(base52, (tw, th))
    _BLANK_BOX_CACHE[key] = out
    return out


def _get_scaled_icon(rel_path: str, size: int) -> pygame.Surface:
    if not rel_path:
        return None
    key = (rel_path, int(size))
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    raw = _load_ui_img(rel_path)
    if raw is None:
        _ICON_CACHE[key] = None
        return None
    # Preserve aspect ratio inside square `size x size`
    rw, rh = raw.get_size()
    scale = min(size / max(1, rw), size / max(1, rh))
    nw = max(1, int(round(rw * scale)))
    nh = max(1, int(round(rh * scale)))
    scaled = pygame.transform.smoothscale(raw, (nw, nh)) if max(rw, rh) > size * 2 else pygame.transform.scale(raw, (nw, nh))
    canvas = pygame.Surface((size, size), pygame.SRCALPHA)
    canvas.blit(scaled, ((size - nw) // 2, (size - nh) // 2))
    _ICON_CACHE[key] = canvas
    return canvas


def _blit_tinted_overlay(surface: pygame.Surface, rect: pygame.Rect, rgba: tuple):
    """Subtle inner highlight without harsh synthetic neon outlines."""
    inner = rect.inflate(-4, -4)
    if inner.width <= 0 or inner.height <= 0:
        return
    ov = pygame.Surface(inner.size, pygame.SRCALPHA)
    ov.fill(rgba)
    surface.blit(ov, inner.topleft)


# ──────────────────────────────────────────────────────────────────────────────
#  SLOT & HUD GEOMETRY
# ──────────────────────────────────────────────────────────────────────────────
def compute_hero_select_slot_rects(max_slots: int, tray_rect: pygame.Rect = None) -> list:
    """
    Compute non-overlapping slot Rects strictly inside `tray_rect` for `max_slots` (1..10).
    Uses 1 centered row for 1..4 slots, or 2 crisp rows for 5..10 slots (e.g. 2x4 for 8 slots).
    """
    tray = tray_rect or HERO_SELECT_SLOT_TRAY_RECT
    n = max(1, min(10, int(max_slots or 4)))

    inner_x = tray.x + 10
    inner_w = tray.width - 20
    inner_y = tray.y + 24
    inner_h = tray.height - 30

    rects = []
    if n <= 4:
        slot_sz = 56
        gap = min(22, (inner_w - n * slot_sz) // max(1, n - 1)) if n > 1 else 0
        total_w = n * slot_sz + max(0, n - 1) * gap
        start_x = inner_x + (inner_w - total_w) // 2
        row_y = inner_y + (inner_h - slot_sz) // 2
        for i in range(n):
            rects.append(pygame.Rect(start_x + i * (slot_sz + gap), row_y, slot_sz, slot_sz))
        return rects

    cols = (n + 1) // 2
    slot_sz = 44
    h_gap = min(18, (inner_w - cols * slot_sz) // max(1, cols - 1))
    v_gap = 6
    total_h = 2 * slot_sz + v_gap
    top_y = inner_y + (inner_h - total_h) // 2

    rows_counts = [cols, n - cols]
    for r_idx, count in enumerate(rows_counts):
        row_w = count * slot_sz + max(0, count - 1) * h_gap
        start_x = inner_x + (inner_w - row_w) // 2
        ry = top_y + r_idx * (slot_sz + v_gap)
        for c_idx in range(count):
            rects.append(pygame.Rect(start_x + c_idx * (slot_sz + h_gap), ry, slot_sz, slot_sz))
    return rects


def compute_ingame_item_centers(item_count: int) -> list:
    """
    Return center (x, y) coordinates for up to 8 (or legacy custom 9..10) equipped item icons
    in a single clean row strictly inside INGAME_ITEM_HUD_BOUNDS (128, 70, 272, 39) so items
    never collide with attack_stats (y=14..38), attribute_stats (y=44..68), portrait, or Boss HP.
    """
    n = max(0, min(10, int(item_count or 0)))
    if n == 0:
        return []
    cy = 95
    if n <= 4:
        pitch = 42
        start_x = 146
    elif n <= 8:
        pitch = 33
        start_x = 144
    else:
        pitch = 27
        start_x = 141
    return [(start_x + i * pitch, cy) for i in range(n)]


# ──────────────────────────────────────────────────────────────────────────────
#  CONFIG ACCESSORS
# ──────────────────────────────────────────────────────────────────────────────
def get_hero_stat_definitions() -> list:
    """Return ordered list of hero upgrade stat configs from UPGRADES_CONFIG."""
    cfg = cld.UPGRADES_CONFIG or {}
    stats = cfg.get("hero_stats") or []
    return list(stats)


def get_item_forge_config() -> dict:
    """Return item forge scaling rules & Campaign caps from UPGRADES_CONFIG."""
    cfg = cld.UPGRADES_CONFIG or {}
    forge = dict(cfg.get("item_forge") or {})
    forge.setdefault("bonus_scale_per_rank", 0.15)
    forge.setdefault("spell_scale_per_rank", 0.24)
    forge.setdefault("volatile_scale_per_rank", 0.08)
    forge.setdefault("cooldown_reduce_per_rank", 0.03)
    forge.setdefault("default_max_rank", 6)
    forge.setdefault("volatile_types", [
        "crit_chance_per", "crit_dmg_per", "lifesteal_per", "spell_lifesteal_per",
        "execute_basic_atk", "outgoing_damage_per", "cd_reduce_per", "mana_reduce_per",
        "dmg_reduce_per", "max_hp_on_hit", "dr_pierce_per", "shatter_cleaver",
        "shatter_cleaver_base", "heal_received_per", "mana_restore_per",
    ])
    forge.setdefault("spell_types", ["spell_power_per", "spell_dmg_per"])
    forge.setdefault("drawback_types", ["dmg_increase_per", "health_cost_per"])
    forge.setdefault("non_scaling_types", ["immortality", "spawn_flame", "disable_guard", "unbound_shackle"])
    caps = dict(forge.get("campaign_caps") or {})
    caps.setdefault("dmg_reduce_per", 0.40)
    caps.setdefault("cd_reduce_per", 0.45)
    caps.setdefault("mana_reduce_per", 0.45)
    caps.setdefault("crit_chance_per", 0.65)
    caps.setdefault("crit_dmg_per", 2.00)
    caps.setdefault("lifesteal_per", 0.32)
    caps.setdefault("spell_lifesteal_per", 0.28)
    caps.setdefault("attack_speed", 480.0)
    forge["campaign_caps"] = caps
    return forge


def get_campaign_caps() -> dict:
    """Return Campaign-only combat caps (never applied in PvP)."""
    return dict(get_item_forge_config().get("campaign_caps") or {})


# ──────────────────────────────────────────────────────────────────────────────
#  ITEM FORGE SCALING (3-Tier Stats + Passive Ability Cooldown & Effect Scaling)
# ──────────────────────────────────────────────────────────────────────────────
def clone_and_upgrade_item(base_item, rank: int):
    """
    Clone `base_item` without mutating it and apply Item Forge `rank` (+0..+N).
    - Core/flat stats scale by +15%/rank.
    - Spell power bonuses scale by +24%/rank (keeping caster forging competitive).
    - Volatile multipliers (crit, lifesteal, Flintlock, CDR, DR, etc.) scale by +8%/rank.
    - Drawbacks and pure flags are never worsened/amplified.
    - Passive ability items also gain -3% cooldown per rank and tailored passive scaling
      (Burning Fury flame dmg, Ancient Elixir revive HP %, Wrench/Orb shield caps,
      Unwavering Banner regen & delay, Titan's Fang non-hero cap, while keeping
      Unbound Shackle's self-lock duration fixed at 1.5s).
    """
    r = max(0, int(rank or 0))
    cloned = copy.copy(base_item)
    base_name = getattr(base_item, "base_name", base_item.name)
    cloned.base_name = base_name
    cloned.upgrade_rank = r
    cloned.bonus_type = list(getattr(base_item, "bonus_type", ()))
    cloned.bonus_value = [float(v) for v in getattr(base_item, "bonus_value", ())]
    cloned.raw_data = copy.deepcopy(getattr(base_item, "raw_data", {}) or {})
    base_cd = float(getattr(base_item, "base_cooldown", getattr(base_item, "cooldown", 0)) or 0)
    cloned.base_cooldown = base_cd
    cloned.cooldown = base_cd
    cloned._tooltip_bubble = None
    cloned._tooltip_cache_key = None

    # Default passive-forge metadata (overridden below when r > 0)
    cloned.forge_flame_dmg_mult = 1.0
    cloned.forge_revive_hp_ratio = None
    cloned.forge_shield_cap_mult = 1.0
    cloned.forge_barrier_cap_mult = 1.0
    cloned.forge_banner_regen_mult = 1.0
    cloned.forge_banner_delay = None
    cloned.forge_titans_boss_cap = None

    bset = set(cloned.bonus_type)
    if r > 0:
        f_cfg = get_item_forge_config()
        core_per = float(f_cfg.get("bonus_scale_per_rank", 0.15))
        spell_per = float(f_cfg.get("spell_scale_per_rank", 0.24))
        vol_per = float(f_cfg.get("volatile_scale_per_rank", 0.08))
        cd_per = float(f_cfg.get("cooldown_reduce_per_rank", 0.03))
        volatile = set(f_cfg.get("volatile_types") or ())
        spell_types = set(f_cfg.get("spell_types") or ())
        drawbacks = set(f_cfg.get("drawback_types") or ())
        non_scaling = set(f_cfg.get("non_scaling_types") or ())

        scaled_vals = []
        for typ, val in zip(cloned.bonus_type, cloned.bonus_value):
            if val > 0.0 and typ not in drawbacks and typ not in non_scaling:
                if typ in spell_types:
                    step = spell_per
                elif typ in volatile:
                    step = vol_per
                else:
                    step = core_per
                scaled_vals.append(round(val * (1.0 + r * step), 4))
            else:
                scaled_vals.append(val)
        cloned.bonus_value = scaled_vals
        cloned.name = f"{base_name} +{r}"

        # Cooldown scaling for passive / active ability items
        if base_cd > 0.0:
            cd_mult = max(0.50, 1.0 - r * cd_per)
            cloned.cooldown = round(max(1.0, base_cd * cd_mult), 1)

        # Tailored passive-ability improvements so passive items are rewarding to forge
        core_mult = round(1.0 + r * core_per, 4)
        if "spawn_flame" in bset:
            cloned.forge_flame_dmg_mult = core_mult
        if "immortality" in bset:
            cloned.forge_revive_hp_ratio = round(min(0.60, 0.35 + r * 0.03), 4)
        if "temp_hp_increase" in bset:
            cloned.forge_shield_cap_mult = core_mult
        if "physical_barrier_increase" in bset or "spell_barrier_increase" in bset:
            cloned.forge_barrier_cap_mult = core_mult
        if "banner_temp_hp" in bset:
            cloned.forge_banner_regen_mult = core_mult
            cloned.forge_banner_delay = round(max(3.0, 6.0 * max(0.50, 1.0 - r * cd_per)), 1)
        if "max_hp_on_hit" in bset:
            cloned.forge_titans_boss_cap = round(5.0 + r * 1.5, 2)
    else:
        cloned.name = base_name

    cloned.info = {t: v for t, v in zip(cloned.bonus_type, cloned.bonus_value)}
    if hasattr(cloned, "generate_display_info"):
        cloned.display_info = cloned.generate_display_info()
    return cloned


def summarize_item_forge_delta(base_item, rank: int) -> str:
    """Short preview text for the Item Forge card (reflects passive CD & ability gains)."""
    r = max(0, int(rank or 0))
    f_cfg = get_item_forge_config()
    core_pct = int(round(float(f_cfg.get("bonus_scale_per_rank", 0.15)) * 100))
    vol_pct = int(round(float(f_cfg.get("volatile_scale_per_rank", 0.08)) * 100))
    spell_pct = int(round(float(f_cfg.get("spell_scale_per_rank", 0.24)) * 100))
    cd_per = float(f_cfg.get("cooldown_reduce_per_rank", 0.03))

    btypes = set(getattr(base_item, "bonus_type", ()) or ())
    base_cd = float(getattr(base_item, "base_cooldown", getattr(base_item, "cooldown", 0)) or 0)
    next_r = r + 1 if r == 0 else r
    cd_val = round(max(1.0, base_cd * max(0.50, 1.0 - next_r * cd_per)), 1) if base_cd > 0 else 0.0

    if "spawn_flame" in btypes:
        dmg = round(18.0 * (1.0 + next_r * float(f_cfg.get("bonus_scale_per_rank", 0.15))), 1)
        return f"Next: {dmg:g} Dmg, {cd_val:g}s CD" if r == 0 else f"{dmg:g} Flame Dmg | {cd_val:g}s CD"
    if "immortality" in btypes:
        rev = int(round(min(0.60, 0.35 + next_r * 0.03) * 100))
        return f"Next: {rev}% Revive, {cd_val:g}s CD" if r == 0 else f"{rev}% Revive HP | {cd_val:g}s CD"
    if "temp_hp_increase" in btypes:
        cap = round(18.0 * (1.0 + next_r * float(f_cfg.get("bonus_scale_per_rank", 0.15))), 1)
        return f"Next: {cap:g} Cap, {cd_val:g}s CD" if r == 0 else f"Cap {cap:g} | {cd_val:g}s CD"
    if "physical_barrier_increase" in btypes or "spell_barrier_increase" in btypes:
        cap = round(20.0 * (1.0 + next_r * float(f_cfg.get("bonus_scale_per_rank", 0.15))), 1)
        return f"Next: {cap:g} Cap, {cd_val:g}s CD" if r == 0 else f"Cap {cap:g} | {cd_val:g}s CD"
    if "banner_temp_hp" in btypes:
        reg = round(1.2 * (1.0 + next_r * float(f_cfg.get("bonus_scale_per_rank", 0.15))), 2)
        return f"Next: +{core_pct}% Shield, {cd_val:g}s" if r == 0 else f"+{r*core_pct}% Shd | {reg:g}/s"
    if "unbound_shackle" in btypes:
        return f"Next: +{core_pct}% HP/MS, {cd_val:g}s CD" if r == 0 else f"+{r*core_pct}% Stats | {cd_val:g}s CD"
    if "heal_when_low" in btypes:
        return f"Next: +{core_pct}% Heal, {cd_val:g}s CD" if r == 0 else f"+{r*core_pct}% Heal | {cd_val:g}s CD"
    if "elixir_restore_hp" in btypes:
        return f"Next: +{core_pct}% Rest, {cd_val:g}s CD" if r == 0 else f"+{r*core_pct}% Rest | {cd_val:g}s CD"
    if "max_hp_on_hit" in btypes:
        bcap = round(5.0 + next_r * 1.5, 1)
        return f"Next: Cap {bcap:g}, +{core_pct}% AS" if r == 0 else f"Cap {bcap:g} | +{r*vol_pct}% %HP"
    if btypes & set(f_cfg.get("spell_types") or ()):
        return f"Next: +{spell_pct}% Spell Power" if r == 0 else f"+{r*spell_pct}% Spell Power"

    volatile = set(f_cfg.get("volatile_types") or ())
    if btypes and btypes.issubset(volatile | set(f_cfg.get("drawback_types") or ())):
        return f"Next: +{vol_pct}% bonus" if r == 0 else f"+{r*vol_pct}% bonus"
    if btypes & volatile:
        return f"Next: +{core_pct}% / +{vol_pct}% mod" if r == 0 else f"+{r*core_pct}% / +{r*vol_pct}% mod"
    return f"Next: +{core_pct}% stats" if r == 0 else f"+{r*core_pct}% stats"


# ──────────────────────────────────────────────────────────────────────────────
#  CAMPAIGN HERO STAT UPGRADE APPLICATION (Additive + Spell Boost + Hard Caps)
# ──────────────────────────────────────────────────────────────────────────────
def apply_campaign_hero_upgrades(hero, hero_alloc: dict, level_bonuses: dict = None) -> dict:
    """
    Apply spent Hero Upgrade Points (and optional per-level `hero_stat_bonuses`)
    cleanly alongside `hero.apply_item_bonuses()`. Campaign-only; never called in PvP.

    Key balance guarantees:
      - Max Health, Basic ATK, and Max Mana % upgrades stack ADDITIVELY with item %
        bonuses (no double-multiplication after items).
      - Hero Spell Power upgrades scale multiplicatively over item Spell Power so
        spellcasters keep pace with multi-axis basic-attack builds.
      - Enforces Campaign hard caps (DR 40%, CDR 45%, MCR 45%, Crit 65%/300%,
        Lifesteal 32%, Spell Lifesteal 28%, AS 480).
    """
    stat_defs = {entry["id"]: entry for entry in get_hero_stat_definitions() if isinstance(entry, dict) and entry.get("id")}
    agg = {}

    for stat_id, pts_raw in (hero_alloc or {}).items():
        sdef = stat_defs.get(stat_id)
        if not sdef:
            continue
        pts = max(0, min(int(sdef.get("max_rank", 10)), int(pts_raw or 0)))
        if pts <= 0:
            continue
        for k, v in (sdef.get("effects") or {}).items():
            agg[k] = agg.get(k, 0.0) + float(v) * pts

    for k, v in (level_bonuses or {}).items():
        try:
            agg[str(k)] = agg.get(str(k), 0.0) + float(v)
        except (TypeError, ValueError):
            pass

    caps = get_campaign_caps()

    prev_max_hp = float(hero.max_health)
    was_full_hp = abs(hero.health - prev_max_hp) < 1e-6
    prev_max_mp = float(hero.max_mana)
    was_full_mp = abs(hero.mana - prev_max_mp) < 1e-6

    if agg:
        # HP flat & % (additive with item % bonuses!)
        hp_flat = agg.get("hp_flat", 0.0)
        hp_per = agg.get("hp_per", 0.0)
        if hp_flat != 0.0 or hp_per != 0.0:
            if hasattr(hero, "_str_derived_max_health"):
                base_hp = float(hero._str_derived_max_health)
                item_hp_flat = float(getattr(hero, "_item_hp_flat", 0.0))
                item_hp_per = float(getattr(hero, "_item_hp_per", 0.0))
                hero.max_health = max(1.0, (base_hp + item_hp_flat + hp_flat) * max(0.1, 1.0 + item_hp_per + hp_per))
            else:
                hero.max_health = max(1.0, (hero.max_health + hp_flat) * max(0.1, 1.0 + hp_per))

        # Basic attack flat & % (additive with item % bonuses!)
        atk_flat = agg.get("atk_flat", 0.0)
        atk_per = agg.get("atk_per", 0.0)
        if atk_flat != 0.0 or atk_per != 0.0:
            if hasattr(hero, "_agi_derived_atk_dmg"):
                base_ad = float(hero._agi_derived_atk_dmg)
                item_ad_flat = float(getattr(hero, "_item_atk_flat", 0.0))
                item_ad_per = float(getattr(hero, "_item_atk_per", 0.0))
                hero.basic_attack_damage = max(0.0, (base_ad + item_ad_flat + atk_flat) * max(0.0, 1.0 + item_ad_per + atk_per))
            else:
                hero.basic_attack_damage = max(0.0, (hero.basic_attack_damage + atk_flat) * max(0.0, 1.0 + atk_per))
            if hasattr(hero, "arrow_stuck_damage"):
                hero.arrow_stuck_damage = max(0.0, (hero.basic_attack_damage * 0.3) - 0.05)

        # Spell Power (multiplicative over item spell_power so casters scale with AD*AS*Crit carries)
        sp_add = agg.get("spell_power_per", 0.0)
        if sp_add != 0.0 and hasattr(hero, "_scale_spell_power"):
            old_sp = float(getattr(hero, "spell_power", 0.0) or 0.0)
            ratio = max(0.05, 1.0 + sp_add)
            hero.spell_power = (1.0 + old_sp) * ratio - 1.0
            hero._scale_spell_power(ratio)

        # Mana & Regen (additive with item % mana)
        mp_flat = agg.get("mana_flat", 0.0)
        mp_per = agg.get("mana_per", 0.0)
        if mp_flat != 0.0 or mp_per != 0.0:
            if hasattr(hero, "_int_derived_max_mana"):
                base_mp = float(hero._int_derived_max_mana)
                item_mp_flat = float(getattr(hero, "_item_mana_flat", 0.0))
                item_mp_per = float(getattr(hero, "_item_mana_per", 0.0))
                hero.max_mana = max(1.0, (base_mp + item_mp_flat + mp_flat) * max(0.1, 1.0 + item_mp_per + mp_per))
            else:
                hero.max_mana = max(1.0, (hero.max_mana + mp_flat) * max(0.1, 1.0 + mp_per))
        if agg.get("mana_regen_per", 0.0) != 0.0:
            hero.mana_regen = max(0.0, hero.mana_regen * max(0.0, 1.0 + agg["mana_regen_per"]))
        if agg.get("hp_regen_flat", 0.0) != 0.0 and hasattr(hero, "regen_per_second"):
            hero.health_regen += hero.regen_per_second(agg["hp_regen_flat"])

        # Speed & Attack Speed
        ms_per = agg.get("move_speed_per", 0.0)
        if ms_per != 0.0:
            hero.speed = max(0.5, hero.speed * max(0.1, 1.0 + ms_per))
            hero.default_speed = hero.speed
            hero.running_animation_speed += 10.0 * ms_per
        as_flat = agg.get("atk_speed_flat", 0.0)
        if as_flat != 0.0:
            hero.bonus_attack_speed_flat = float(getattr(hero, "bonus_attack_speed_flat", 0.0)) + as_flat

        # Defense / DR
        dr_add = agg.get("dmg_reduce_per", 0.0)
        if dr_add > 0.0:
            hero.damage_reduce = float(getattr(hero, "damage_reduce", 0.0)) + dr_add

        # Special Gain & CDR
        sp_gain_add = agg.get("sp_increase_per", 0.0)
        if sp_gain_add != 0.0:
            hero.special_increase = float(getattr(hero, "special_increase", 0.0)) + sp_gain_add

        cdr_add = agg.get("cd_reduce_per", 0.0)
        if cdr_add > 0.0:
            cdr_cap = float(caps.get("cd_reduce_per", 0.45))
            prev_cdr = float(getattr(hero, "cd_reduce_effective", 0.0) or 0.0)
            new_cdr = max(prev_cdr, min(cdr_cap, prev_cdr + cdr_add))
            if new_cdr > prev_cdr:
                cdr_ratio = (1.0 - new_cdr) / max(0.1, 1.0 - prev_cdr)
                hero.cd_reduce_effective = new_cdr
                skill_count = min(4, len(getattr(hero, "attacks", [])), len(getattr(hero, "attacks_special", [])))
                for i in range(skill_count):
                    hero.attacks[i].cooldown = int(hero.attacks[i].cooldown * cdr_ratio)
                    hero.attacks_special[i].cooldown = int(hero.attacks_special[i].cooldown * cdr_ratio)

    # Always enforce Campaign combat caps cleanly even when hero_alloc is empty (e.g. pure forged items)
    dr_cap = float(caps.get("dmg_reduce_per", 0.40))
    hero.damage_reduce = min(dr_cap, float(getattr(hero, "damage_reduce", 0.0)))
    hero.armor_per = min(dr_cap, float(getattr(hero, "armor_per", 0.0)))
    hero.magic_resist_per = min(dr_cap, float(getattr(hero, "magic_resist_per", 0.0)))
    hero.crit_chance = min(float(caps.get("crit_chance_per", 0.65)), float(getattr(hero, "crit_chance", 0.0)))
    hero.crit_damage = min(float(caps.get("crit_dmg_per", 2.00)), float(getattr(hero, "crit_damage", 0.0)))
    hero.lifesteal = min(float(caps.get("lifesteal_per", 0.32)), float(getattr(hero, "lifesteal", 0.0)))
    hero.spell_lifesteal = min(float(caps.get("spell_lifesteal_per", 0.28)), float(getattr(hero, "spell_lifesteal", 0.0)))

    # Recompute Attack Speed & Cooldowns respecting Campaign AS cap
    hero.attack_speed = hero.calculate_effective_as()
    hero.basic_attack_cooldown = max(0.2, hero.calculate_basic_attack_interval())
    hero.basic_attack_animation_speed = max(20, hero.calculate_attack_animation_speed())
    hero.get_current_atk_speed = hero.basic_attack_animation_speed
    if len(getattr(hero, "attacks", [])) > 4:
        hero.attacks[4].cooldown = hero.basic_attack_cooldown
    if len(getattr(hero, "attacks_special", [])) > 4:
        hero.attacks_special[4].cooldown = hero.basic_attack_cooldown

    # Sync bars & hero pools
    hero.health = hero.max_health if was_full_hp else min(hero.health + max(0.0, hero.max_health - prev_max_hp), hero.max_health)
    hero.mana = hero.max_mana if was_full_mp else min(hero.mana + max(0.0, hero.max_mana - prev_max_mp), hero.max_mana)
    hero.last_health = hero.health
    hero.last_mana = hero.mana
    hero.white_health_p1 = hero.health
    hero.white_mana_p1 = hero.mana
    hero.last_health_regen = hero.health_regen
    if hasattr(hero, "base_max_mana"):
        hero.base_max_mana = hero.max_mana
    if hasattr(hero, "special_bonus_mana"):
        hero.special_bonus_mana = hero.max_mana + 60
    if hasattr(hero, "bind_skill_hero_refs"):
        hero.bind_skill_hero_refs()

    hero.campaign_upgrade_summary = agg
    return agg


# ──────────────────────────────────────────────────────────────────────────────
#  CAMPAIGN HERO SELECT UPGRADES PANEL (Native Pixel-Art PNG Styling)
# ──────────────────────────────────────────────────────────────────────────────
class CampaignUpgradesPanel:
    """
    Interactive Campaign Upgrades widget with a CENTRALIZED shared point pool:
    players freely split their Upgrade Points between Hero Stats and Item Forge.
    Styled exclusively with the game's native pixel-art PNG assets (Button BG.png,
    Button BG shadow.png, 2.png blank slot frames, and assets/icons/*).
    """

    PANEL_BG_PNG = "assets/UI/buttons/Button BG.png"
    BUTTON_BG_PNG = "assets/UI/more/Button BG shadow.png"

    def __init__(self, total_points: int = None, hero_points: int = 0, item_points: int = 0,
                 max_item_rank: int = None, max_slots: int = 4,
                 initial_hero_alloc: dict = None, initial_item_alloc: dict = None):
        self.rect = HERO_SELECT_UPGRADE_PANEL_RECT.copy()
        if total_points is not None:
            self.total_points = max(0, int(total_points))
        else:
            self.total_points = max(0, max(int(hero_points or 0), int(item_points or 0)))
        # Legacy aliases kept synced for callers/tests
        self.hero_points_total = self.total_points
        self.item_points_total = self.total_points

        forge_cfg = get_item_forge_config()
        self.max_item_rank = max(1, int(max_item_rank or forge_cfg.get("default_max_rank", 6)))
        self.max_slots = max(1, min(10, int(max_slots or 4)))
        self.active_tab = "hero"  # "hero" | "item"

        self.stat_defs = get_hero_stat_definitions()
        self.hero_alloc = {}
        self.item_alloc = {}
        self._load_initial_allocations(initial_hero_alloc, initial_item_alloc)

        # Fonts
        self._title_font = global_vars.get_font(14)
        self._row_font = global_vars.get_font(12)
        self._small_font = global_vars.get_font(10)

        # Interactive rects inside self.rect
        self.tab_hero_rect = pygame.Rect(self.rect.x + 12, self.rect.y + 10, 178, 28)
        self.tab_item_rect = pygame.Rect(self.rect.x + 198, self.rect.y + 10, 178, 28)
        self.reset_rect = pygame.Rect(self.rect.right - 88, self.rect.y + 10, 76, 28)

        self._hero_btn_rects = []  # [(stat_id, minus_rect, plus_rect, row_rect)]
        self._rebuild_hero_row_rects()
        self._item_btn_rects = []  # [(item_name, minus_rect, plus_rect, card_rect)]
        self._icon_cache = {}

    def _load_initial_allocations(self, hero_raw: dict, item_raw: dict):
        rem = self.total_points
        max_by_id = {s["id"]: int(s.get("max_rank", 10)) for s in self.stat_defs}
        for sid, val in (hero_raw or {}).items():
            if sid in max_by_id and rem > 0:
                amt = max(0, min(int(val or 0), max_by_id[sid], rem))
                if amt > 0:
                    self.hero_alloc[sid] = amt
                    rem -= amt

        for iname, val in (item_raw or {}).items():
            if rem > 0:
                amt = max(0, min(int(val or 0), self.max_item_rank, rem))
                if amt > 0:
                    self.item_alloc[str(iname)] = amt
                    rem -= amt

    def _rebuild_hero_row_rects(self):
        self._hero_btn_rects = []
        top_y = self.rect.y + 48
        row_h = 34
        row_gap = 4
        row_w = self.rect.width - 24
        rx = self.rect.x + 12
        for idx, sdef in enumerate(self.stat_defs[:7]):
            ry = top_y + idx * (row_h + row_gap)
            row_rect = pygame.Rect(rx, ry, row_w, row_h)
            plus_rect = pygame.Rect(row_rect.right - 32, ry + 4, 26, 26)
            minus_rect = pygame.Rect(plus_rect.x - 30, ry + 4, 26, 26)
            self._hero_btn_rects.append((sdef["id"], minus_rect, plus_rect, row_rect))

    @property
    def hero_points_spent(self) -> int:
        return sum(self.hero_alloc.values())

    @property
    def item_points_spent(self) -> int:
        return sum(self.item_alloc.values())

    @property
    def points_spent(self) -> int:
        return self.hero_points_spent + self.item_points_spent

    @property
    def points_remaining(self) -> int:
        return max(0, self.total_points - self.points_spent)

    @property
    def hero_points_remaining(self) -> int:
        return self.points_remaining

    @property
    def item_points_remaining(self) -> int:
        return self.points_remaining

    def get_item_rank(self, item_name: str) -> int:
        return max(0, min(self.max_item_rank, int(self.item_alloc.get(item_name, 0) or 0)))

    def sync_equipped_items(self, equipped_items: list):
        """Drop ranks for any unequipped items and clamp total spent points to shared budget."""
        equipped_names = {getattr(it, "base_name", it.name) for it in (equipped_items or [])}
        for name in list(self.item_alloc.keys()):
            if name not in equipped_names or self.item_alloc[name] <= 0:
                self.item_alloc.pop(name, None)
            elif self.item_alloc[name] > self.max_item_rank:
                self.item_alloc[name] = self.max_item_rank

        while self.points_spent > self.total_points and self.item_alloc:
            last_k = next(reversed(self.item_alloc))
            self.item_alloc[last_k] -= 1
            if self.item_alloc[last_k] <= 0:
                del self.item_alloc[last_k]

        while self.points_spent > self.total_points and self.hero_alloc:
            last_k = next(reversed(self.hero_alloc))
            self.hero_alloc[last_k] -= 1
            if self.hero_alloc[last_k] <= 0:
                del self.hero_alloc[last_k]

    def _compute_item_cards(self, equipped_items: list) -> list:
        cards = []
        items_list = list(equipped_items or [])[:10]
        rows = max(1, (len(items_list) + 1) // 2)
        top_y = self.rect.y + 50
        left_x = self.rect.x + 12
        col_w = 324
        col_gap = 12
        card_h = 56 if rows <= 4 else 48
        row_gap = 8 if rows <= 4 else 5
        for idx, item in enumerate(items_list):
            col = idx % 2
            row = idx // 2
            cx = left_x + col * (col_w + col_gap)
            cy = top_y + row * (card_h + row_gap)
            card_rect = pygame.Rect(cx, cy, col_w, card_h)
            btn_y = cy + (card_h - 26) // 2
            plus_rect = pygame.Rect(card_rect.right - 30, btn_y, 24, 26)
            minus_rect = pygame.Rect(plus_rect.x - 28, btn_y, 24, 26)
            cards.append((item, minus_rect, plus_rect, card_rect))
        self._item_btn_rects = cards
        return cards

    def handle_click(self, pos: tuple, equipped_items: list) -> bool:
        """Process a left click inside the panel. Returns True if UI state changed."""
        if not self.rect.collidepoint(pos):
            return False

        if self.tab_hero_rect.collidepoint(pos):
            self.active_tab = "hero"
            return True
        if self.tab_item_rect.collidepoint(pos):
            self.active_tab = "item"
            return True
        if self.reset_rect.collidepoint(pos):
            if self.active_tab == "hero":
                self.hero_alloc.clear()
            else:
                self.item_alloc.clear()
            return True

        if self.active_tab == "hero":
            stat_by_id = {s["id"]: s for s in self.stat_defs}
            for sid, minus_r, plus_r, _row_r in self._hero_btn_rects:
                cur = int(self.hero_alloc.get(sid, 0))
                max_r = int(stat_by_id[sid].get("max_rank", 10))
                if plus_r.collidepoint(pos):
                    if self.points_remaining > 0 and cur < max_r:
                        self.hero_alloc[sid] = cur + 1
                    return True
                if minus_r.collidepoint(pos):
                    if cur > 0:
                        if cur == 1:
                            self.hero_alloc.pop(sid, None)
                        else:
                            self.hero_alloc[sid] = cur - 1
                    return True
            return False

        # Item Forge tab
        self.sync_equipped_items(equipped_items)
        for item, minus_r, plus_r, _card_r in self._compute_item_cards(equipped_items):
            iname = getattr(item, "base_name", item.name)
            cur = self.get_item_rank(iname)
            if plus_r.collidepoint(pos):
                if self.points_remaining > 0 and cur < self.max_item_rank:
                    self.item_alloc[iname] = cur + 1
                return True
            if minus_r.collidepoint(pos):
                if cur > 0:
                    if cur == 1:
                        self.item_alloc.pop(iname, None)
                    else:
                        self.item_alloc[iname] = cur - 1
                return True
        return False

    def _draw_png_btn(self, surface: pygame.Surface, rect: pygame.Rect, label: str, enabled: bool, mouse_pos: tuple, square: bool = False):
        hov = enabled and rect.collidepoint(mouse_pos)
        bg = get_blank_pixel_box(rect.size) if square else get_nine_slice_panel(self.BUTTON_BG_PNG, rect.size, border=6)
        surface.blit(bg, rect.topleft)
        if not enabled:
            _blit_tinted_overlay(surface, rect, (0, 0, 0, 125))
        elif hov:
            _blit_tinted_overlay(surface, rect, (235, 195, 90, 42))
        fg = (255, 228, 130) if hov else ((238, 226, 190) if enabled else (95, 92, 85))
        font = self._title_font if square else self._small_font
        txt = font.render(label, TEXT_ANTI_ALIASING, fg)
        surface.blit(txt, txt.get_rect(center=rect.center))

    def draw(self, surface: pygame.Surface, mouse_pos: tuple, equipped_items: list):
        self.sync_equipped_items(equipped_items)

        # Native 9-sliced pixel-art panel backdrop (matches tooltips & buttons across the game)
        surface.blit(get_nine_slice_panel(self.PANEL_BG_PNG, self.rect.size, border=10), self.rect.topleft)

        # Tabs (Hero Stats & Item Forge — showing spent count per tab)
        for tab_id, rect, label, spent_here in (
            ("hero", self.tab_hero_rect, "HERO STATS", self.hero_points_spent),
            ("item", self.tab_item_rect, "ITEM FORGE", self.item_points_spent),
        ):
            is_act = (self.active_tab == tab_id)
            is_hov = rect.collidepoint(mouse_pos)
            surface.blit(get_nine_slice_panel(self.BUTTON_BG_PNG, rect.size, border=6), rect.topleft)
            if is_act:
                _blit_tinted_overlay(surface, rect, (225, 185, 78, 48))
            elif is_hov:
                _blit_tinted_overlay(surface, rect, (200, 185, 140, 26))
            full_lbl = f"{label} ({spent_here})"
            fg = (255, 225, 118) if is_act else ((235, 228, 210) if is_hov else (175, 170, 158))
            ts = self._row_font.render(full_lbl, TEXT_ANTI_ALIASING, fg)
            surface.blit(ts, ts.get_rect(center=rect.center))

        # Centralized Upgrade Points + Slots readout between Item tab and Reset button
        mid_cx = (self.tab_item_rect.right + self.reset_rect.left) // 2
        pts_col = (145, 245, 155) if self.points_remaining > 0 else (200, 192, 168)
        pts_s = self._row_font.render(f"PTS {self.points_remaining}/{self.total_points}", TEXT_ANTI_ALIASING, pts_col)
        slots_s = self._small_font.render(f"SLOTS {len(equipped_items or [])}/{self.max_slots} | MAX +{self.max_item_rank}", TEXT_ANTI_ALIASING, (225, 200, 130))
        surface.blit(pts_s, pts_s.get_rect(center=(mid_cx, self.rect.y + 17)))
        surface.blit(slots_s, slots_s.get_rect(center=(mid_cx, self.rect.y + 32)))

        # Reset button
        can_reset = (self.hero_points_spent > 0) if self.active_tab == "hero" else (self.item_points_spent > 0)
        self._draw_png_btn(surface, self.reset_rect, "RESET", can_reset, mouse_pos, square=False)

        if self.active_tab == "hero":
            stat_by_id = {s["id"]: s for s in self.stat_defs}
            for sid, minus_r, plus_r, row_r in self._hero_btn_rects:
                sdef = stat_by_id[sid]
                cur = int(self.hero_alloc.get(sid, 0))
                max_r = int(sdef.get("max_rank", 10))
                hov = row_r.collidepoint(mouse_pos)

                surface.blit(get_nine_slice_panel(self.BUTTON_BG_PNG, row_r.size, border=5), row_r.topleft)
                if cur > 0:
                    _blit_tinted_overlay(surface, row_r, (195, 160, 72, 26))
                elif hov:
                    _blit_tinted_overlay(surface, row_r, (200, 190, 165, 18))

                # Native pixel icon for the stat row
                ic = _get_scaled_icon(sdef.get("icon"), 20)
                text_x = row_r.x + 10
                if ic is not None:
                    surface.blit(ic, (row_r.x + 8, row_r.y + (row_r.height - 20) // 2))
                    text_x = row_r.x + 34

                name_s = self._row_font.render(sdef["label"], TEXT_ANTI_ALIASING, (255, 228, 128) if cur > 0 else (235, 230, 218))
                surface.blit(name_s, (text_x, row_r.y + 9))

                desc_s = self._small_font.render(sdef.get("short_desc", ""), TEXT_ANTI_ALIASING, (186, 182, 168))
                surface.blit(desc_s, (row_r.x + 196, row_r.y + 11))

                rank_s = self._row_font.render(f"{cur}/{max_r}", TEXT_ANTI_ALIASING, gold if cur > 0 else (165, 160, 148))
                surface.blit(rank_s, rank_s.get_rect(midright=(minus_r.x - 10, row_r.centery)))

                self._draw_png_btn(surface, minus_r, "-", cur > 0, mouse_pos, square=True)
                self._draw_png_btn(surface, plus_r, "+", self.points_remaining > 0 and cur < max_r, mouse_pos, square=True)
            return

        # Item Forge tab
        cards = self._compute_item_cards(equipped_items)
        if not cards:
            msg = self._row_font.render("Equip items from the left panel to forge them here.", TEXT_ANTI_ALIASING, (215, 208, 190))
            surface.blit(msg, msg.get_rect(center=(self.rect.centerx, self.rect.y + 162)))
            sub = self._small_font.render(
                f"Shared Points Available: {self.points_remaining}/{self.total_points}   |   Max Forge Rank: +{self.max_item_rank}",
                TEXT_ANTI_ALIASING,
                (235, 205, 120),
            )
            surface.blit(sub, sub.get_rect(center=(self.rect.centerx, self.rect.y + 192)))
            return

        for item, minus_r, plus_r, card_r in cards:
            iname = getattr(item, "base_name", item.name)
            rank = self.get_item_rank(iname)
            hov = card_r.collidepoint(mouse_pos)

            surface.blit(get_nine_slice_panel(self.BUTTON_BG_PNG, card_r.size, border=5), card_r.topleft)
            if rank > 0:
                _blit_tinted_overlay(surface, card_r, (210, 170, 72, 28))
            elif hov:
                _blit_tinted_overlay(surface, card_r, (200, 190, 165, 18))

            ic_sz = 38 if card_r.height >= 54 else 34
            ic_y = card_r.y + (card_r.height - ic_sz) // 2
            slot_box = get_blank_pixel_box((ic_sz + 4, ic_sz + 4))
            surface.blit(slot_box, (card_r.x + 6, ic_y - 2))

            ic_key = (iname, ic_sz)
            ic_surf = self._icon_cache.get(ic_key)
            if ic_surf is None and getattr(item, "image", None) is not None:
                ic_surf = pygame.transform.smoothscale(item.image, (ic_sz, ic_sz))
                self._icon_cache[ic_key] = ic_surf
            if ic_surf is not None:
                surface.blit(ic_surf, (card_r.x + 8, ic_y))

            disp_name = f"{iname} +{rank}" if rank > 0 else iname
            if len(disp_name) > 21:
                disp_name = disp_name[:19] + ".."
            ns = self._row_font.render(disp_name, TEXT_ANTI_ALIASING, (255, 226, 122) if rank > 0 else white)
            surface.blit(ns, (card_r.x + ic_sz + 14, ic_y + 2))

            delta_txt = summarize_item_forge_delta(item, rank) if rank < self.max_item_rank else f"MAX (+{rank}) | {summarize_item_forge_delta(item, rank)}"
            if len(delta_txt) > 28:
                delta_txt = summarize_item_forge_delta(item, rank)
            ds = self._small_font.render(delta_txt, TEXT_ANTI_ALIASING, (190, 225, 170) if rank > 0 else (172, 168, 156))
            surface.blit(ds, (card_r.x + ic_sz + 14, ic_y + 21))

            self._draw_png_btn(surface, minus_r, "-", rank > 0, mouse_pos, square=True)
            self._draw_png_btn(surface, plus_r, "+", self.points_remaining > 0 and rank < self.max_item_rank, mouse_pos, square=True)
