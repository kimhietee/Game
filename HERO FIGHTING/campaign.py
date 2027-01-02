"""
campaign.py — Campaign Mode UI, level flow, platform arena, and combat loop.

Navigation flow managed by start_campaign():
    Level Select  ->  Hero & Item Select  ->  Campaign Gameplay
                                                ├─ Retry (same level & loadout)
                                                ├─ Next Level (keep loadout)
                                                ├─ Change Hero (same level)
                                                └─ Levels (back to Level Select)
"""

import copy
import os
import sys

import pygame

import Animate_BG
from campaign_bg import get_bg_manager
import campaign_progress
from campaign_level_data import compute_cumulative_upgrade_points
from campaign_upgrades import (
    HERO_SELECT_SLOT_TRAY_RECT,
    CampaignUpgradesPanel,
    apply_campaign_hero_upgrades,
    clone_and_upgrade_item,
    compute_hero_select_slot_rects,
    compute_ingame_item_centers,
    get_blank_pixel_box,
    get_nine_slice_panel,
)
import dev_mode
import global_vars
from global_vars import (
    width, height, FPS, clock, screen,
    PLAYER_1, DEFAULT_Y_POS, MAX_ITEM, TEXT_ANTI_ALIASING,
    attack_display, item_equip_hashmap, text_box_img, menu_button_img,
    font_size, DEFAULT_WIDTH, DEFAULT_HEIGHT, white, gold,
)
import heroes as main
from button import ImageButton, RectButton, create_title, create_bordered_title, draw_black_screen
from arena_platform import (
    clear_platforms,
    draw_platforms,
    load_platforms_from_list,
    shift_platform_timers,
    update_platforms,
)
from wave_manager import (
    CAMPAIGN_DIFFICULTY_TIERS,
    CAMPAIGN_LEVELS,
    CAMPAIGN_LEVELS_PER_PAGE,
    MAX_CAMPAIGN_LEVEL,
    WaveManager,
    build_level_platforms,
    get_level_base_enemy_count,
    get_level_difficulty_enemy_counts,
    get_level_info,
    get_level_stars,
    get_level_wave_counts,
    get_next_campaign_level,
    is_boss_level,
    reload_custom_levels,
)


# ──────────────────────────────────────────────────────────────────────────────
#  SHARED UI BUTTONS
# ──────────────────────────────────────────────────────────────────────────────
def _make_text_button(pos, text, scale=0.82):
    return ImageButton(
        image_path=text_box_img,
        pos=pos,
        scale=scale,
        text=text,
        font_path=global_vars.FONT_PATH,
        font_size=font_size,
        text_color='white',
        text_anti_alias=TEXT_ANTI_ALIASING,
    )


campaign_back_button = ImageButton(
    image_path=menu_button_img,
    pos=(60, 25),
    scale=0.9,
    text='',
    font_path=global_vars.FONT_PATH,
    font_size=font_size,
    text_color='white',
    text_anti_alias=TEXT_ANTI_ALIASING,
)

campaign_ingame_button = ImageButton(
    image_path=menu_button_img,
    pos=(50, 15),
    scale=0.9,
    text='',
    font_path=global_vars.FONT_PATH,
    font_size=font_size,
    text_color='white',
    text_anti_alias=TEXT_ANTI_ALIASING,
)

campaign_start_button = _make_text_button((width / 2, height * 0.90), 'START LEVEL', scale=0.85)

campaign_slot_button = ImageButton(
    image_path=global_vars.resource_path('assets/UI/slot.png'),
    pos=(400, height - 20),
    scale=1,
    text='',
    font_path=global_vars.FONT_PATH,
    font_size=font_size,
    text_color='white',
    text_anti_alias=TEXT_ANTI_ALIASING,
    hover_move=0,
)


# ──────────────────────────────────────────────────────────────────────────────
#  HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def get_hero_display_name(class_name: str) -> str:
    return ' '.join(class_name.split('_'))


def _clear_attacks():
    """Cleanly remove every active Attack_Display (releasing any CC statuses)."""
    for atk in list(attack_display):
        if hasattr(atk, 'kill_self'):
            atk.kill_self()
        else:
            atk.kill()
    attack_display.empty()


def _shift_attack_timers(dt: int):
    """Freeze Attack_Display delays and animation ticks across a pause."""
    for atk in attack_display:
        if hasattr(atk, 'shift_timers'):
            atk.shift_timers(dt)


def _format_clock(seconds: int) -> str:
    mins = max(0, int(seconds)) // 60
    secs = max(0, int(seconds)) % 60
    return f"{mins:02d}:{secs:02d}"


def _build_overlay_buttons(specs):
    """Build horizontally centered buttons from a list of (action_id, label) tuples."""
    n = len(specs)
    spacing = int(width * 0.175)
    start_x = width / 2 - spacing * (n - 1) / 2
    y = int(height * 0.62)
    return [(action, _make_text_button((start_x + i * spacing, y), label, scale=0.78))
            for i, (action, label) in enumerate(specs)]


# ──────────────────────────────────────────────────────────────────────────────
#  SCREEN 1: LEVEL SELECT  (Pixel-Art Grid + Star Difficulty Tooltip)
# ──────────────────────────────────────────────────────────────────────────────
GRID_COLS = 5
GRID_ROWS = 4
LEVELS_PER_PAGE = CAMPAIGN_LEVELS_PER_PAGE  # 20 levels per page; 20th is Boss

BOX_SIZE = 72
NAME_BAR_SIZE = (188, 30)
STAR_TILE_SIZE = (20, 19)
STAR_TILE_GAP = 4
STAR_TOOLTIP_SIZE = (16, 15)
STAR_TOOLTIP_GAP = 3

GRID_ORIGIN_X = 200
GRID_COL_PITCH = 220
GRID_ORIGIN_Y = 160
GRID_ROW_PITCH = 134

_UI_ASSET_CACHE = {}


def _clean_matte_shadow(surf: pygame.Surface) -> pygame.Surface:
    """Convert flattened white-matte outer grey shadow pixels (e.g. 1.png) into true alpha shadow."""
    cleaned = surf.copy()
    w, h = cleaned.get_size()
    for y in range(h):
        for x in range(w):
            r, g, b, a = cleaned.get_at((x, y))
            if a == 255 and r == g == b >= 100 and (x < 3 or x >= w - 3 or y < 3 or y >= h - 3):
                cleaned.set_at((x, y), (0, 0, 0, max(0, min(255, 255 - r))))
    return cleaned


def _load_ui_surface(rel_path: str, clean_shadow: bool = False) -> pygame.Surface:
    key = (rel_path, clean_shadow)
    cached = _UI_ASSET_CACHE.get(key)
    if cached is not None:
        return cached
    surf = pygame.image.load(global_vars.resource_path(rel_path)).convert_alpha()
    if clean_shadow:
        surf = _clean_matte_shadow(surf)
    _UI_ASSET_CACHE[key] = surf
    return surf


def _nine_slice(surf: pygame.Surface, target_size: tuple, border: int) -> pygame.Surface:
    """Stretch a bordered pixel panel cleanly without distorting its frame edges."""
    tw, th = int(target_size[0]), int(target_size[1])
    sw, sh = surf.get_size()
    b = max(1, min(border, sw // 3, sh // 3, tw // 2, th // 2))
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

    # Center fill
    out.blit(pygame.transform.scale(surf.subsurface((b, b, mid_sw, mid_sh)), (mid_tw, mid_th)), (b, b))
    return out


def _get_blank_box_52() -> pygame.Surface:
    """Build a crisp 52x52 dark/gold blank frame derived from assets/UI/more/2.png."""
    cached = _UI_ASSET_CACHE.get('_blank_box_52')
    if cached is not None:
        return cached
    base = _load_ui_surface('assets/UI/more/2.png').copy()
    # Copy the clean 1px interior vertical strip (x=7, y=4..45) across the entire interior
    strip = base.subsurface((7, 4, 1, 42)).copy()
    for x in range(6, 48):
        base.blit(strip, (x, 4))
    _UI_ASSET_CACHE['_blank_box_52'] = base
    return base


def _tint_arrow_surface(surf: pygame.Surface, gold_color: tuple) -> pygame.Surface:
    """Lift dark-olive arrow pixels to warm gold while preserving alpha drop shadow."""
    out = surf.copy()
    w, h = out.get_size()
    for y in range(h):
        for x in range(w):
            r, g, b, a = out.get_at((x, y))
            if a == 255 and max(r, g, b) > 40:
                out.set_at((x, y), (*gold_color, 255))
    return out


def _fit_pixel_text(text: str, max_width: int, color: tuple, sizes=(16, 14, 12, 8)) -> pygame.Surface:
    """Render pixel text scaled cleanly inside max_width without overflowing."""
    for sz in sizes:
        f = global_vars.get_font(sz)
        surf = f.render(text, TEXT_ANTI_ALIASING, color)
        if surf.get_width() <= max_width:
            return surf
    f = global_vars.get_font(sizes[-1])
    trimmed = text
    while len(trimmed) > 3 and f.size(trimmed + '..')[0] > max_width:
        trimmed = trimmed[:-1]
    return f.render(trimmed + '..' if trimmed != text else trimmed, TEXT_ANTI_ALIASING, color)


def _draw_bordered_text(surface: pygame.Surface, text: str, font, color: tuple, center_pos: tuple,
                        border_color=(20, 20, 30), border_thickness: int = 2):
    """Draw crisp bordered text directly onto any target surface."""
    main_surf = font.render(str(text), TEXT_ANTI_ALIASING, color)
    border_surf = font.render(str(text), TEXT_ANTI_ALIASING, border_color)
    rect = main_surf.get_rect(center=center_pos)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)):
        surface.blit(border_surf, (rect.x + dx * border_thickness, rect.y + dy * border_thickness))
    surface.blit(main_surf, rect)


def _build_level_box_surface(level_id: int, boss: bool = False) -> pygame.Surface:
    """Load assets/UI/more/{level_id}.png if present or synthesize a matching gold-numbered tile."""
    cache_key = ('level_box', level_id, boss)
    cached = _UI_ASSET_CACHE.get(cache_key)
    if cached is not None:
        return cached

    rel_tile = f'assets/UI/more/{level_id}.png'
    abs_tile = global_vars.resource_path(rel_tile)
    if os.path.isfile(abs_tile):
        frame_52 = _load_ui_surface(rel_tile, clean_shadow=True).copy()
    else:
        frame_52 = _get_blank_box_52().copy()
        num_font = global_vars.get_font(22 if level_id < 10 else 18)
        num_text = str(level_id)
        shadow_surf = num_font.render(num_text, False, (8, 6, 4))
        num_surf = num_font.render(num_text, False, (195, 145, 24))
        # Center within the inner frame box (x=6..48 -> cx=27, y=4..46 -> cy=25)
        num_rect = num_surf.get_rect(center=(27, 25))
        frame_52.blit(shadow_surf, (num_rect.x + 1, num_rect.y + 1))
        frame_52.blit(num_surf, num_rect)

    scaled = pygame.transform.scale(frame_52, (BOX_SIZE, BOX_SIZE))
    if boss:
        # Crimson-gold boss frame accent + compact BOSS badge
        pygame.draw.rect(scaled, (205, 58, 52), pygame.Rect(3, 0, BOX_SIZE - 3, BOX_SIZE - 3), 2)
        pygame.draw.rect(scaled, (245, 200, 80), pygame.Rect(6, 3, BOX_SIZE - 9, BOX_SIZE - 9), 1)
        badge_font = global_vars.get_font(8)
        badge_txt = badge_font.render("BOSS", False, (255, 225, 120))
        bw, bh = badge_txt.get_width() + 8, badge_txt.get_height() + 4
        badge_rect = pygame.Rect(BOX_SIZE - bw - 5, BOX_SIZE - bh - 6, bw, bh)
        pygame.draw.rect(scaled, (135, 24, 30), badge_rect)
        pygame.draw.rect(scaled, (245, 200, 80), badge_rect, 1)
        scaled.blit(badge_txt, badge_txt.get_rect(center=badge_rect.center))

    _UI_ASSET_CACHE[cache_key] = scaled
    return scaled


def _build_name_bar_surface(short_name: str, hovered: bool = False) -> pygame.Surface:
    cache_key = ('name_bar', short_name, hovered)
    cached = _UI_ASSET_CACHE.get(cache_key)
    if cached is not None:
        return cached

    bg_raw = _load_ui_surface('assets/UI/more/Button BG shadow.png')
    panel = _nine_slice(bg_raw, NAME_BAR_SIZE, border=7)
    if hovered:
        pygame.draw.rect(panel, (245, 205, 90), pygame.Rect(3, 0, NAME_BAR_SIZE[0] - 3, NAME_BAR_SIZE[1] - 3), 2)

    text_color = (255, 232, 145) if hovered else (238, 238, 242)
    label_surf = _fit_pixel_text(short_name.upper(), NAME_BAR_SIZE[0] - 18, text_color)
    # Center inside the bordered plaque area (excluding 3px left/bottom shadow)
    label_rect = label_surf.get_rect(center=(3 + (NAME_BAR_SIZE[0] - 3) // 2, (NAME_BAR_SIZE[1] - 3) // 2))
    panel.blit(label_surf, label_rect)

    _UI_ASSET_CACHE[cache_key] = panel
    return panel


def _build_arrow_button(direction: str, pos: tuple, enabled: bool = True) -> ImageButton:
    """Create a 54x54 dark/gold square pagination button using Arrow Right/Left.png."""
    frame_52 = _get_blank_box_52().copy()
    arrow_path = 'assets/UI/more/Arrow Right.png' if direction == 'right' else 'assets/UI/more/Arrow Left.png'
    arrow_raw = _load_ui_surface(arrow_path)
    arrow_tinted = _tint_arrow_surface(arrow_raw, (220, 178, 65) if enabled else (120, 102, 55))
    arrow_scaled = pygame.transform.scale(arrow_tinted, (18, 32))
    arrow_rect = arrow_scaled.get_rect(center=(27, 25))
    frame_52.blit(arrow_scaled, arrow_rect)
    btn_surf = pygame.transform.scale(frame_52, (54, 54))
    return ImageButton(
        image_path=btn_surf,
        pos=pos,
        scale=1,
        text='',
        font_path=global_vars.FONT_PATH,
        font_size=font_size,
        text_color='white',
        hover_move=2 if enabled else 0,
        alpha=(1.0, 1.0) if enabled else (0.62, 0.62),
        text_anti_alias=TEXT_ANTI_ALIASING,
        pixel_scale=True,
    )


class CampaignLevelTooltip:
    """
    Cached dark/gold pixel-art tooltip for Campaign Level tiles.
    Shows enemy count, star difficulty rating, Normal-baseline note,
    per-tier enemy counts, cumulative upgrade points, and lock status.
    """

    def __init__(self, level_id: int, cfg: dict, base_enemies: int, wave_counts: list, stars: int,
                 is_boss: bool, unlocked: bool = True, cumulative_points: dict = None, max_slots: int = 4,
                 progression_budget: dict = None):
        self.level_id = level_id
        self.cfg = cfg
        self.base_enemies = base_enemies
        self.wave_counts = wave_counts
        self.stars = stars
        self.is_boss = is_boss
        self.unlocked = bool(unlocked)
        self.cumulative_points = cumulative_points or {"hero_points": 0, "item_points": 0}
        self.max_slots = int(max_slots or 4)
        self.progression_budget = dict(progression_budget) if isinstance(progression_budget, dict) else None
        self.surface = self._build_surface()

    def _build_surface(self) -> pygame.Surface:
        # Silkscreen (slkscr.ttf) is an 8px pixel font: 16px = 2x crisp integer pixels
        title_font = global_vars.get_font(16)
        body_font = global_vars.get_font(16)
        sub_font = global_vars.get_font(16)
        note_font = global_vars.get_font(14)

        star_img = pygame.transform.scale(
            _load_ui_surface('assets/UI/more/Star.png'),
            STAR_TOOLTIP_SIZE,
        )

        pad_x, pad_y = 18, 16
        title_str = self.cfg.get('title', f'LEVEL {self.level_id}')
        title_surf = title_font.render(title_str, TEXT_ANTI_ALIASING, (255, 224, 115) if self.unlocked else (180, 175, 165))
        boss_surf = sub_font.render('[BOSS]', TEXT_ANTI_ALIASING, (255, 105, 95)) if self.is_boss else None
        lock_surf = note_font.render("LOCKED - Clear previous level to unlock", TEXT_ANTI_ALIASING, (255, 120, 110)) if not self.unlocked else None

        env_str = self.cfg.get('environment', 'Unknown Arena')
        wave_num = len(self.wave_counts) if self.wave_counts else int(self.cfg.get('waves', 3))
        meta_surf = note_font.render(f"{env_str}  |  {wave_num} Waves", TEXT_ANTI_ALIASING, (182, 206, 228))

        tot_pts = int(self.cumulative_points.get('total_points', self.cumulative_points.get('hero_points', 0)) or 0)
        pb = self.progression_budget or {}
        eff_slots = int(pb.get('max_item_slots', self.max_slots) or self.max_slots)
        raw_ab = pb.get('max_ability_items', self.cfg.get('max_ability_items', 2))
        eff_ab = int(2 if raw_ab is None else raw_ab)
        eff_pts = int(pb.get('total_points', tot_pts) or 0)
        eff_forge = int(pb.get('max_item_upgrade_rank', self.cfg.get('max_item_upgrade_rank', 2)) or 2)
        prog_surf = note_font.render(
            f"Loadout: {eff_slots} Slots ({eff_ab} Ab)  |  {eff_pts} Pts  |  Forge +{eff_forge}",
            TEXT_ANTI_ALIASING,
            (145, 232, 255),
        )
        unlock_surf = None
        if self.progression_budget is not None:
            cur_stars = int(pb.get('stars', self.stars) or 0)
            rem_pts = int(pb.get('remaining_star_points', 0) or 0)
            cap_un = pb.get('first_clear_cap_unlocks') or {}
            d_slots = int(cap_un.get('slots', 0) or 0)
            new_ab = int(cap_un.get('ability_items', 0) or 0)
            new_frg = int(cap_un.get('forge_rank', 0) or 0)
            if cur_stars == 0 and (rem_pts > 0 or d_slots > 0 or new_ab > 0 or new_frg > 0):
                parts = ["+1..3 Pts (1-3 Stars)"]
                if d_slots > 0:
                    parts.append(f"+{d_slots} Slot{'s' if d_slots > 1 else ''}")
                if new_ab > 0:
                    parts.append(f"{new_ab} Ab Cap")
                if new_frg > 0:
                    parts.append(f"Forge +{new_frg}")
                unlock_surf = note_font.render("Clear: " + " | ".join(parts), TEXT_ANTI_ALIASING, (135, 245, 165))
            elif cur_stars == 1:
                unlock_surf = note_font.render("Normal/Hard: +1/+2 Pts (2-3 Stars)", TEXT_ANTI_ALIASING, (135, 245, 165))
            elif cur_stars == 2:
                unlock_surf = note_font.render("Hard (3 Stars): +1 Upgrade Pt", TEXT_ANTI_ALIASING, (135, 245, 165))

        if self.wave_counts:
            wave_split = " / ".join(str(c) for c in self.wave_counts)
            enemy_label = f"Base Enemies: {self.base_enemies} ({wave_split})"
        else:
            enemy_label = f"Base Enemies: {self.base_enemies}"
        enemy_surf = body_font.render(enemy_label, TEXT_ANTI_ALIASING, (255, 236, 155))

        diff_name = str(self.cfg.get('difficulty', 'NORMAL')).upper()
        tier_header = body_font.render("STAR DIFFICULTY", TEXT_ANTI_ALIASING, (245, 205, 85))
        rating_color = (165, 170, 180) if self.stars == 0 else ((110, 235, 140) if self.stars == 1 else ((255, 225, 115) if self.stars == 2 else (255, 125, 105)))
        rating_label = f"Cleared: {self.stars}/3 Stars" if self.stars > 0 else f"Not Cleared (0/3) - Base: {diff_name}"
        rating_surf = note_font.render(rating_label, TEXT_ANTI_ALIASING, rating_color)
        baseline_note = note_font.render("Normal is the baseline for all levels", TEXT_ANTI_ALIASING, (180, 178, 170))

        tier_rows = []
        star_col_w = 3 * STAR_TOOLTIP_SIZE[0] + 2 * STAR_TOOLTIP_GAP
        for tier in get_level_difficulty_enemy_counts(self.base_enemies):
            unit = "enemy" if tier['enemies'] == 1 else "enemies"
            row_txt = f"{tier['label']}: {tier['enemies']} {unit} ({tier['modifier']})"
            is_active = (tier['stars'] == self.stars)
            txt_color = tier['color'] if is_active else (225, 225, 230)
            txt_surf = sub_font.render(row_txt, TEXT_ANTI_ALIASING, txt_color)
            tier_rows.append((tier['stars'], txt_surf, is_active, tier['color']))

        highlight_surfs = [
            note_font.render(f"- {line}", TEXT_ANTI_ALIASING, (212, 216, 222))
            for line in self.cfg.get('highlights', [])[:3]
        ]

        # Measure panel dimensions cleanly
        title_w = title_surf.get_width() + (8 + boss_surf.get_width() if boss_surf else 0)
        tier_hdr_w = tier_header.get_width() + 14 + rating_surf.get_width()
        rows_max_w = max((star_col_w + 10 + r[1].get_width() + 12) for r in tier_rows)
        hi_max_w = max((s.get_width() for s in highlight_surfs), default=0)

        content_w = max(
            title_w,
            lock_surf.get_width() if lock_surf else 0,
            meta_surf.get_width(),
            prog_surf.get_width() if prog_surf else 0,
            unlock_surf.get_width() if unlock_surf else 0,
            enemy_surf.get_width(),
            tier_hdr_w,
            baseline_note.get_width(),
            rows_max_w,
            hi_max_w,
            290,
        )

        row_h = max(STAR_TOOLTIP_SIZE[1] + 6, 22)
        content_h = (
            title_surf.get_height() + 4
            + (lock_surf.get_height() + 4 if lock_surf else 0)
            + meta_surf.get_height() + 6
            + (prog_surf.get_height() + 5 if prog_surf else 0)
            + (unlock_surf.get_height() + 5 if unlock_surf else 0)
            + enemy_surf.get_height() + 10
            + 2 + 8  # divider 1
            + tier_header.get_height() + 4
            + baseline_note.get_height() + 7
            + len(tier_rows) * (row_h + 3)
        )
        if highlight_surfs:
            content_h += 8 + 2 + 8 + sum(s.get_height() + 4 for s in highlight_surfs)

        panel_w = content_w + pad_x * 2
        panel_h = content_h + pad_y * 2

        bg_raw = _load_ui_surface('assets/UI/buttons/Button BG.png')
        panel = _nine_slice(bg_raw, (panel_w, panel_h), border=5)
        # Subtle inner dark veil so tooltip text stays crisp over bright areas
        veil = pygame.Surface((panel_w - 10, panel_h - 10), pygame.SRCALPHA)
        veil.fill((10, 10, 12, 165))
        panel.blit(veil, (5, 5))

        y = pad_y
        panel.blit(title_surf, (pad_x, y))
        if boss_surf:
            panel.blit(boss_surf, (pad_x + title_surf.get_width() + 8, y + 2))
        y += title_surf.get_height() + 4

        if lock_surf:
            panel.blit(lock_surf, (pad_x, y))
            y += lock_surf.get_height() + 4

        panel.blit(meta_surf, (pad_x, y))
        y += meta_surf.get_height() + 6

        if prog_surf:
            panel.blit(prog_surf, (pad_x, y))
            y += prog_surf.get_height() + 5

        if unlock_surf:
            panel.blit(unlock_surf, (pad_x, y))
            y += unlock_surf.get_height() + 5

        panel.blit(enemy_surf, (pad_x, y))
        y += enemy_surf.get_height() + 10

        pygame.draw.line(panel, (98, 84, 42), (pad_x, y), (panel_w - pad_x, y), 1)
        y += 10

        panel.blit(tier_header, (pad_x, y))
        panel.blit(rating_surf, (panel_w - pad_x - rating_surf.get_width(), y + 1))
        y += tier_header.get_height() + 4

        panel.blit(baseline_note, (pad_x, y))
        y += baseline_note.get_height() + 7

        for star_cnt, txt_surf, is_active, tier_color in tier_rows:
            row_rect = pygame.Rect(pad_x - 4, y, content_w + 8, row_h)
            if is_active:
                hl = pygame.Surface((row_rect.width, row_rect.height), pygame.SRCALPHA)
                hl.fill((*tier_color[:3], 34))
                panel.blit(hl, row_rect.topleft)
                pygame.draw.rect(panel, (*tier_color[:3], 180), row_rect, 1)

            for s_idx in range(star_cnt):
                sx = pad_x + 2 + s_idx * (STAR_TOOLTIP_SIZE[0] + STAR_TOOLTIP_GAP)
                sy = y + (row_h - STAR_TOOLTIP_SIZE[1]) // 2
                panel.blit(star_img, (sx, sy))

            ty = y + (row_h - txt_surf.get_height()) // 2
            panel.blit(txt_surf, (pad_x + 2 + star_col_w + 10, ty))
            y += row_h + 3

        if highlight_surfs:
            y += 6
            pygame.draw.line(panel, (98, 84, 42), (pad_x, y), (panel_w - pad_x, y), 1)
            y += 9
            for hs in highlight_surfs:
                panel.blit(hs, (pad_x, y))
                y += hs.get_height() + 4

        return panel

    def draw(self, surface: pygame.Surface, anchor_rect: pygame.Rect):
        pw, ph = self.surface.get_size()
        sw, sh = surface.get_size()
        x = anchor_rect.right + 14
        if x + pw > sw - 16:
            x = anchor_rect.left - 14 - pw
        x = max(16, min(sw - 16 - pw, x))
        y = max(16, min(sh - 16 - ph, anchor_rect.top - 8))
        surface.blit(self.surface, (x, y))


def get_earned_level_stars(level_id: int) -> int:
    """Return earned stars (0..3) for a campaign level (persisted + session)."""
    return campaign_progress.get_earned_stars(level_id)


def record_campaign_level_clear(level_id: int, difficulty: str):
    """Persist earned stars (Easy=1, Normal=2, Hard=3) and unlock the next campaign level."""
    next_id = get_next_campaign_level(level_id)
    campaign_progress.record_level_clear(level_id, difficulty, next_level_id=next_id)


class CampaignLevelTile:
    """Single campaign level slot: earned stars on top, numbered box in center, NAME plaque below."""

    def __init__(self, level_id: int, cfg: dict, box_center: tuple, unlocked: bool = True, levels_dict: dict = None):
        self.level_id = level_id
        self.cfg = cfg
        self.unlocked = bool(unlocked)
        self.stars = get_earned_level_stars(level_id)
        self.is_boss = is_boss_level(level_id, {level_id: cfg})
        self.base_enemies = get_level_base_enemy_count(level_id, {level_id: cfg})
        self.wave_counts = get_level_wave_counts(level_id)
        self.progression_budget = campaign_progress.get_effective_progression_budget(
            level_id, levels_dict or CAMPAIGN_LEVELS
        )
        pts_val = self.progression_budget['total_points']
        self.cumulative_points = {"total_points": pts_val, "hero_points": pts_val, "item_points": pts_val}
        self.max_slots = self.progression_budget['max_item_slots']

        self.box_center = box_center
        self.box_surf = _build_level_box_surface(level_id, boss=self.is_boss).copy()
        if not self.unlocked:
            dim = pygame.Surface(self.box_surf.get_size(), pygame.SRCALPHA)
            dim.fill((90, 90, 100, 175))
            self.box_surf.blit(dim, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            lf = global_vars.get_font(9)
            ls = lf.render("LOCKED", False, (255, 195, 110))
            lr = pygame.Rect((BOX_SIZE - ls.get_width() - 8) // 2, BOX_SIZE - ls.get_height() - 7, ls.get_width() + 8, ls.get_height() + 4)
            pygame.draw.rect(self.box_surf, (22, 18, 22, 230), lr)
            pygame.draw.rect(self.box_surf, (185, 120, 65), lr, 1)
            self.box_surf.blit(ls, ls.get_rect(center=lr.center))
        self.box_rect = self.box_surf.get_rect(center=box_center)

        short_name = cfg.get('short_name') or cfg.get('title', f'LEVEL {level_id}')
        self.name_idle = _build_name_bar_surface(short_name, hovered=False)
        self.name_hover = _build_name_bar_surface(short_name, hovered=True)
        if not self.unlocked:
            self.name_idle = self.name_idle.copy()
            self.name_idle.set_alpha(150)
            self.name_hover = self.name_idle
        self.name_rect = self.name_idle.get_rect(midtop=(box_center[0], self.box_rect.bottom + 5))

        self.star_surf = pygame.transform.scale(
            _load_ui_surface('assets/UI/more/Star.png'),
            STAR_TILE_SIZE,
        )
        if self.stars > 0:
            total_star_w = self.stars * STAR_TILE_SIZE[0] + max(0, self.stars - 1) * STAR_TILE_GAP
            star_start_x = box_center[0] - total_star_w // 2
            star_y = self.box_rect.top - 5 - STAR_TILE_SIZE[1]
            self.star_positions = [
                (star_start_x + i * (STAR_TILE_SIZE[0] + STAR_TILE_GAP), star_y)
                for i in range(self.stars)
            ]
            stars_rect = pygame.Rect(star_start_x, star_y, max(1, total_star_w), STAR_TILE_SIZE[1])
            self.union_rect = self.box_rect.union(self.name_rect).union(stars_rect)
        else:
            self.star_positions = []
            self.union_rect = self.box_rect.union(self.name_rect)
        self.tooltip = CampaignLevelTooltip(
            level_id=level_id,
            cfg=cfg,
            base_enemies=self.base_enemies,
            wave_counts=self.wave_counts,
            stars=self.stars,
            is_boss=self.is_boss,
            unlocked=self.unlocked,
            cumulative_points=self.cumulative_points,
            max_slots=self.max_slots,
            progression_budget=self.progression_budget,
        )

    def contains(self, pos: tuple) -> bool:
        return self.box_rect.collidepoint(pos) or self.name_rect.collidepoint(pos)

    def draw(self, surface: pygame.Surface, hovered: bool):
        lift = -2 if (hovered and self.unlocked) else 0
        for sx, sy in self.star_positions:
            surface.blit(self.star_surf, (sx, sy + lift))

        box_pos = (self.box_rect.x, self.box_rect.y + lift)
        surface.blit(self.box_surf, box_pos)
        if hovered:
            hl_rect = pygame.Rect(box_pos[0] + 3, box_pos[1], BOX_SIZE - 3, BOX_SIZE - 3)
            pygame.draw.rect(surface, (250, 212, 95) if self.unlocked else (180, 120, 85), hl_rect, 2)

        surface.blit(self.name_hover if (hovered and self.unlocked) else self.name_idle, self.name_rect)


class CampaignLevelSelectView:
    """Paginated 5x4 Campaign Level Select view (20 levels/page, 20th = Boss)."""

    def __init__(self, levels_dict=None, difficulty: str = None):
        self.levels_dict = levels_dict if levels_dict is not None else CAMPAIGN_LEVELS
        self.level_ids = sorted(self.levels_dict.keys())
        self.page = 0
        self._page_tiles_cache = {}
        self._last_unlock_all = bool(getattr(global_vars, 'CAMPAIGN_UNLOCK_ALL_LEVELS', True))
        init_diff = (difficulty or getattr(global_vars, 'campaign_difficulty', 'NORMAL')).upper()
        self.selected_difficulty = init_diff if init_diff in ('EASY', 'NORMAL', 'HARD') else 'NORMAL'
        global_vars.campaign_difficulty = self.selected_difficulty

        self.title_font = global_vars.get_font(48)
        self.page_font = global_vars.get_font(16)

        self._next_enabled_btn = _build_arrow_button('right', (width - 88, height - 48), enabled=True)
        self._next_disabled_btn = _build_arrow_button('right', (width - 88, height - 48), enabled=False)
        self._prev_enabled_btn = _build_arrow_button('left', (width - 248, height - 48), enabled=True)
        self._prev_disabled_btn = _build_arrow_button('left', (width - 248, height - 48), enabled=False)

    @property
    def total_pages(self) -> int:
        return max(1, (len(self.level_ids) + LEVELS_PER_PAGE - 1) // LEVELS_PER_PAGE)

    def current_page_level_ids(self) -> list:
        start = self.page * LEVELS_PER_PAGE
        return self.level_ids[start:start + LEVELS_PER_PAGE]

    def get_tiles(self) -> list:
        cur_unlock_all = bool(getattr(global_vars, 'CAMPAIGN_UNLOCK_ALL_LEVELS', True))
        if cur_unlock_all != self._last_unlock_all:
            self._last_unlock_all = cur_unlock_all
            self._page_tiles_cache.clear()
        tiles = self._page_tiles_cache.get(self.page)
        if tiles is not None:
            return tiles
        tiles = []
        for idx, lid in enumerate(self.current_page_level_ids()):
            col = idx % GRID_COLS
            row = idx // GRID_COLS
            cx = GRID_ORIGIN_X + col * GRID_COL_PITCH
            cy = GRID_ORIGIN_Y + row * GRID_ROW_PITCH
            unlocked = campaign_progress.is_level_unlocked(lid, self.level_ids)
            tiles.append(CampaignLevelTile(
                lid, self.levels_dict[lid], (cx, cy),
                unlocked=unlocked,
                levels_dict=self.levels_dict,
            ))
        self._page_tiles_cache[self.page] = tiles
        return tiles

    def next_page(self) -> bool:
        if self.page < self.total_pages - 1:
            self.page += 1
            return True
        return False

    def prev_page(self) -> bool:
        if self.page > 0:
            self.page -= 1
            return True
        return False

    def _active_next_btn(self) -> ImageButton:
        return self._next_enabled_btn if self.page < self.total_pages - 1 else self._next_disabled_btn

    def _active_prev_btn(self) -> ImageButton:
        return self._prev_enabled_btn if self.page > 0 else self._prev_disabled_btn

    def handle_click(self, pos: tuple):
        if campaign_back_button.is_clicked(pos):
            return 'back_to_menu'
        if self._active_next_btn().is_clicked(pos) and self.next_page():
            return 'page_changed'
        if self.total_pages > 1 and self._active_prev_btn().is_clicked(pos) and self.prev_page():
            return 'page_changed'
        for tile in self.get_tiles():
            if tile.contains(pos):
                return tile.level_id if tile.unlocked else None
        return None

    def draw(self, surface: pygame.Surface, mouse_pos: tuple, draw_bg: bool = True):
        if draw_bg:
            Animate_BG.waterfall_day_bg.display(surface, speed=60)
            veil = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            veil.fill((0, 0, 0, int(255 * 0.38)))
            surface.blit(veil, (0, 0))

        _draw_bordered_text(surface, "CAMPAIGN MODE", self.title_font, white, (width // 2, 46))

        hovered_tile = None
        for tile in self.get_tiles():
            is_hov = tile.contains(mouse_pos)
            if is_hov:
                hovered_tile = tile
            tile.draw(surface, hovered=is_hov)

        # Pagination controls (bottom-right)
        next_btn = self._active_next_btn()
        next_btn.draw(surface, mouse_pos)

        page_label = f"PAGE {self.page + 1}/{self.total_pages}"
        page_surf = self.page_font.render(page_label, TEXT_ANTI_ALIASING, (220, 212, 175))
        if self.total_pages > 1:
            prev_btn = self._active_prev_btn()
            prev_btn.draw(surface, mouse_pos)
            mid_x = (prev_btn.rect.right + next_btn.rect.left) // 2
            surface.blit(page_surf, page_surf.get_rect(center=(mid_x, next_btn.rect.centery)))
        else:
            surface.blit(page_surf, page_surf.get_rect(midright=(next_btn.rect.left - 14, next_btn.rect.centery)))

        campaign_back_button.draw(surface, mouse_pos)

        # Always draw hovered tooltip last so it renders above tiles & buttons
        if hovered_tile is not None:
            hovered_tile.tooltip.draw(surface, hovered_tile.union_rect)


def campaign_level_select():
    """
    Display available campaign missions driven from CAMPAIGN_LEVELS.
    Returns chosen level int (e.g. 1 or 2), or 'back_to_menu'.
    """
    reload_custom_levels()
    view = CampaignLevelSelectView()

    while True:
        mouse_pos = pygame.mouse.get_pos()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return 'back_to_menu'
                if event.key == pygame.K_RIGHT:
                    view.next_page()
                elif event.key == pygame.K_LEFT:
                    view.prev_page()
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                result = view.handle_click(event.pos)
                if result == 'back_to_menu':
                    return 'back_to_menu'
                if isinstance(result, int):
                    return result

        view.draw(screen, mouse_pos, draw_bg=True)

        pygame.display.update()
        clock.tick(FPS)


# ──────────────────────────────────────────────────────────────────────────────
#  SCREEN 2: HERO & ITEM SELECT
# ──────────────────────────────────────────────────────────────────────────────
def _step_item_selector_slide(selector):
    """Smoothly slide an item PlayerSelector toward its target_pos without spawning Deselect."""
    cur_c = selector.profile_rect.center
    tgt = selector.target_pos
    if cur_c == tgt:
        return
    dx = tgt[0] - cur_c[0]
    dy = tgt[1] - cur_c[1]
    if abs(dx) <= 2 and abs(dy) <= 2:
        selector._apply_position(tgt)
    else:
        sx = dx * (selector.move_speed if abs(dx) > 10 else 0.3)
        sy = dy * (selector.move_speed if abs(dy) > 10 else 0.3)
        selector._apply_position((round(cur_c[0] + sx), round(cur_c[1] + sy)))


def _unpack_hero_select_result(res):
    """Normalize 4-tuple or 5-tuple return values from campaign_hero_select()."""
    if not isinstance(res, tuple):
        return None
    if len(res) >= 5:
        hero_cls, items_list, sel_ref, diff, upg = res[:5]
    else:
        hero_cls, items_list, sel_ref, diff = res[:4]
        upg = {}
    h_upg = dict((upg or {}).get("hero_upgrades") or {})
    i_upg = dict((upg or {}).get("item_upgrades") or {})
    return hero_cls, items_list, sel_ref, diff, h_upg, i_upg


def campaign_hero_select(level: int, difficulty: str = None,
                         initial_hero_class=None, initial_equipped_names: list = None,
                         initial_hero_upgrades: dict = None, initial_item_upgrades: dict = None,
                         prev_level: int = None, gained_unlocks: dict = None):
    """
    Player 1 hero, difficulty, dynamic item tray, and Hero/Item upgrade selection screen.
    Persists hero, equipped items, and upgrade allocations across next-level progression.
    Returns (selected_hero_class, equipped_items_list, selector_ref, selected_difficulty, upgrade_payload)
    or 'back_to_levels'.
    """
    pygame.event.clear()
    font = global_vars.get_font(46)
    small_ui_font = global_vars.get_font(13)
    tiny_ui_font = global_vars.get_font(11)
    default_size = (((width * 0.2) * DEFAULT_HEIGHT) / ((height * 0.2) * DEFAULT_WIDTH))

    level_cfg = get_level_info(level)
    prog_budget = campaign_progress.get_effective_progression_budget(level, CAMPAIGN_LEVELS)
    max_slots = prog_budget['max_item_slots']
    max_ability = prog_budget['max_ability_items']
    max_forge_rank = prog_budget['max_item_upgrade_rank']
    total_upgrade_pts = prog_budget['total_points']

    new_points_earned = 0
    level_reward_note = ""
    if prev_level is not None:
        if isinstance(gained_unlocks, dict):
            new_points_earned = max(0, int(gained_unlocks.get('points', 0) or 0))
            d_slots = max(0, int(gained_unlocks.get('slots', 0) or 0))
            new_ab = int(gained_unlocks.get('ability_items', 0) or 0)
            new_forge = int(gained_unlocks.get('forge_rank', 0) or 0)
        else:
            prev_budget = campaign_progress.get_effective_progression_budget(prev_level, CAMPAIGN_LEVELS)
            new_points_earned = max(0, total_upgrade_pts - prev_budget['total_points'])
            d_slots = max(0, max_slots - prev_budget['max_item_slots'])
            new_ab = max_ability if max_ability > prev_budget['max_ability_items'] else 0
            new_forge = max_forge_rank if max_forge_rank > prev_budget['max_item_upgrade_rank'] else 0
        gained_parts = []
        if new_points_earned > 0:
            gained_parts.append(f"+{new_points_earned} PT{'S' if new_points_earned > 1 else ''}")
        if d_slots > 0:
            gained_parts.append(f"+{d_slots} SLOT{'S' if d_slots > 1 else ''}")
        if new_ab > 0:
            gained_parts.append(f"{new_ab} ABILITY")
        if new_forge > 0:
            gained_parts.append(f"FORGE +{new_forge}")
        if gained_parts:
            level_reward_note = f"LVL {prev_level} CLEAR: " + " | ".join(gained_parts)
        else:
            level_reward_note = f"LVL {prev_level} CLEAR - READY FOR LVL {level}"

    saved_loadout = campaign_progress.get_saved_loadout()
    init_h = saved_loadout['hero_upgrades'] if initial_hero_upgrades is None else initial_hero_upgrades
    init_i = saved_loadout['item_upgrades'] if initial_item_upgrades is None else initial_item_upgrades
    init_hero_name = (
        initial_hero_class.__name__
        if initial_hero_class is not None
        else saved_loadout.get('hero_name')
    )
    init_eq_names = list(saved_loadout.get('equipped_items') or ()) if initial_equipped_names is None else list(initial_equipped_names)

    upgrades_panel = CampaignUpgradesPanel(
        total_points=total_upgrade_pts,
        max_item_rank=max_forge_rank,
        max_slots=max_slots,
        initial_hero_alloc=init_h,
        initial_item_alloc=init_i,
        new_points_earned=new_points_earned,
    )

    selected_difficulty = (difficulty or getattr(global_vars, 'campaign_difficulty', 'NORMAL')).upper()
    if selected_difficulty not in ('EASY', 'NORMAL', 'HARD'):
        selected_difficulty = 'NORMAL'
    global_vars.campaign_difficulty = selected_difficulty

    base_enemies = get_level_base_enemy_count(level)
    tier_info = {t['key']: t for t in get_level_difficulty_enemy_counts(base_enemies)}
    diff_btn_rects = []
    db_w, db_h = 160, 34
    db_y = int(height * 0.145)
    db_start_x = width - (3 * db_w + 2 * 12) - 36
    for idx, (d_key, d_label, _stars, _mult, d_mod, d_color) in enumerate(CAMPAIGN_DIFFICULTY_TIERS):
        rect = pygame.Rect(db_start_x + idx * (db_w + 12), db_y, db_w, db_h)
        diff_btn_rects.append((d_key, d_label, d_mod, d_color, rect))

    grid_x_offset = int(width * 0.0079)
    lower_row_offset = int(height * 0.10417)
    upper_row_offset = int(height * 0.2778)

    col_x_1 = width - int(lower_row_offset * 7) + grid_x_offset
    col_x_2 = width - int(lower_row_offset * 5.5) + grid_x_offset
    col_x_3 = width - int(lower_row_offset * 4) + grid_x_offset
    col_x_4 = width - int(lower_row_offset * 2.5) + grid_x_offset
    col_x_5 = width - int(lower_row_offset) + grid_x_offset

    p1_select = [
        main.PlayerSelector(main.fire_wizard_icon, (col_x_1, height - lower_row_offset), main.Fire_Wizard),
        main.PlayerSelector(main.wanderer_magician_icon, (col_x_2, height - lower_row_offset), main.Wanderer_Magician),
        main.PlayerSelector(main.fire_knight_icon, (col_x_3, height - lower_row_offset), main.Fire_Knight),
        main.PlayerSelector(main.phantom_assassin_icon, (col_x_4, height - lower_row_offset), main.Phantom_Assassin),
        main.PlayerSelector(main.chthulu_icon, (col_x_5, height - lower_row_offset), main.Chthulu),
        main.PlayerSelector(main.wind_hashashin_icon, (col_x_3, height - upper_row_offset), main.Wind_Hashashin),
        main.PlayerSelector(main.water_princess_icon, (col_x_2, height - upper_row_offset), main.Water_Princess),
        main.PlayerSelector(main.forest_ranger_icon, (col_x_1, height - upper_row_offset), main.Forest_Ranger),
        main.PlayerSelector(main.yurei_icon, (col_x_4, height - upper_row_offset), main.Yurei),
    ]

    upper = height * 0.76
    item_gap_x = width * 0.05859375
    item_gap_y = 100

    def position_alignment_Y(max_width: int, indexed: int):
        baseline = main.item_max_y * max_width
        indexed = (indexed - 1) % baseline
        new_indexed = 1 + (indexed - max_width * (indexed // max_width))
        return (item_gap_x * new_indexed, height - (upper - (item_gap_y * (indexed // max_width))))

    p1_items = []
    for idx, item_obj in enumerate(main.items):
        pos = position_alignment_Y(main.item_spacing_w, idx + 1)
        p1_items.append(main.PlayerSelector(
            item_obj.image,
            pos,
            item_obj,
            small=True,
            static_pos=(width - (width * 1.1), pos[1]),
        ))

    main.p1_items = p1_items
    main.p2_items = []
    main.item_page = 1

    equipped_entries = []
    equipped_items = main.EquippedItem(p1_items, max_items=max_slots)
    tray_slot_rects = compute_hero_select_slot_rects(max_slots)
    tray_icon_cache = {}
    forge_preview_cache = {}
    notice_msg = ""
    notice_until_ms = 0

    next_page_button = RectButton((width / 3.5), height * 0.75, global_vars.FONT_PATH,
                                  int(height * 0.025), (0, 255, 0), ">", height_position=0)
    back_page_button = RectButton((width / 6), height * 0.75, global_vars.FONT_PATH,
                                  int(height * 0.025), (0, 255, 0), "<", height_position=0)

    selected_hero_class = None
    selected_selector_ref = None

    # Restore persisted hero selection & equipped items (respecting current level slot & ability limits)
    if init_hero_name:
        for sel in p1_select:
            if sel.get_associated().__name__ == init_hero_name:
                sel.selected = True
                sel.can_move = False
                sel.can_move_back = True
                sel.move_variable = False
                sel.move_back_variable = False
                sel.set_position((75, int(height - (height * 0.07))), instant=True)
                selected_selector_ref = sel
                selected_hero_class = sel.get_associated()
                break

    if init_eq_names:
        by_base_name = {
            getattr(getattr(s, 'class_item', s), 'base_name', getattr(getattr(s, 'class_item', s), 'name', '')): s
            for s in p1_items
        }
        for iname in init_eq_names:
            item_sel = by_base_name.get(iname)
            if item_sel is None or item_sel in equipped_entries:
                continue
            raw_it = getattr(item_sel, 'class_item', item_sel)
            is_ab = hasattr(raw_it, 'is_ability_item') and raw_it.is_ability_item()
            ab_cnt = sum(
                1 for e in equipped_entries
                if hasattr(e.class_item, 'is_ability_item') and e.class_item.is_ability_item()
            )
            if len(equipped_entries) < max_slots and ((not is_ab) or ab_cnt < max_ability):
                equipped_entries.append(item_sel)
        equipped_items.item[:] = equipped_entries
        upgrades_panel.sync_equipped_items([e.class_item for e in equipped_entries])

    main.paginating(False, True)
    level_name = level_cfg['short_name']
    diff_star_ic = pygame.transform.scale(_load_ui_surface('assets/UI/more/Star.png'), (12, 11))

    while True:
        now_ms = pygame.time.get_ticks()
        mouse_pos = pygame.mouse.get_pos()
        mouse_press = pygame.mouse.get_pressed()

        start_triggered = False

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return 'back_to_levels'
                if event.key in (pygame.K_RETURN, pygame.K_SPACE) and selected_hero_class is not None:
                    start_triggered = True
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if campaign_back_button.is_clicked(event.pos):
                    return 'back_to_levels'
                for d_key, _lbl, _mod, _col, d_rect in diff_btn_rects:
                    if d_rect.collidepoint(event.pos):
                        selected_difficulty = d_key
                        global_vars.campaign_difficulty = d_key

                # Upper-right Campaign Upgrades Panel (Hero Stats & Item Forge tabs)
                if upgrades_panel.handle_click(event.pos, [e.class_item for e in equipped_entries]):
                    continue

                if selected_hero_class is not None:
                    if next_page_button.is_clicked(event.pos):
                        main.paginating(True)
                    elif back_page_button.is_clicked(event.pos):
                        main.paginating(False)
                    elif campaign_start_button.is_clicked(event.pos):
                        start_triggered = True
                    else:
                        # Check Equipped Tray click (remove item from slot)
                        removed_from_tray = False
                        for s_idx, s_rect in enumerate(tray_slot_rects):
                            if s_idx < len(equipped_entries) and s_rect.collidepoint(event.pos):
                                equipped_entries.pop(s_idx)
                                equipped_items.item[:] = equipped_entries
                                upgrades_panel.sync_equipped_items([e.class_item for e in equipped_entries])
                                removed_from_tray = True
                                break

                        # Check Item Picker click (toggle equip / unequip)
                        if not removed_from_tray:
                            for item_sel in p1_items:
                                if item_sel.decor_rect.left >= 0 and item_sel.decor_rect.collidepoint(event.pos):
                                    if item_sel in equipped_entries:
                                        equipped_entries.remove(item_sel)
                                        notice_msg = ""
                                    else:
                                        raw_it = getattr(item_sel, 'class_item', item_sel)
                                        is_ab = hasattr(raw_it, 'is_ability_item') and raw_it.is_ability_item()
                                        ab_cnt = sum(
                                            1 for e in equipped_entries
                                            if hasattr(e.class_item, 'is_ability_item') and e.class_item.is_ability_item()
                                        )
                                        if len(equipped_entries) >= max_slots:
                                            notice_msg = f"All {max_slots} item slots full!"
                                            notice_until_ms = now_ms + 1800
                                        elif is_ab and ab_cnt >= max_ability:
                                            notice_msg = f"Max {max_ability} ability items!"
                                            notice_until_ms = now_ms + 1800
                                        else:
                                            equipped_entries.append(item_sel)
                                            notice_msg = ""
                                    equipped_items.item[:] = equipped_entries
                                    upgrades_panel.sync_equipped_items([e.class_item for e in equipped_entries])
                                    break

        screen.fill((0, 0, 0))
        Animate_BG.waterfall_night_bg.display(screen, speed=50)

        create_bordered_title(f"CAMPAIGN LEVEL {level} - {level_name}", font, default_size * 0.75, int(height * 0.065))
        if selected_hero_class is None:
            sub_str = level_reward_note if level_reward_note else "CHOOSE DIFFICULTY & HERO"
            create_title(sub_str, font, default_size * 0.45, int(height * 0.13), color=(255, 220, 100))
        else:
            hero_name = get_hero_display_name(selected_hero_class.__name__)
            if level_reward_note:
                create_title(f"{hero_name} | {level_reward_note}", font, default_size * 0.41, int(height * 0.13), color=(115, 255, 175))
            else:
                create_title(f"HERO: {hero_name} | CHOOSE ITEMS & UPGRADES", font, default_size * 0.45, int(height * 0.13), color=(100, 255, 180))

        # Draw Easy / Normal / Hard clickable difficulty selector using native pixel-art PNGs + stars
        for d_idx, (d_key, d_label, d_mod, d_color, d_rect) in enumerate(diff_btn_rects):
            is_sel = (selected_difficulty == d_key)
            is_hov = d_rect.collidepoint(mouse_pos)
            screen.blit(get_nine_slice_panel('assets/UI/more/Button BG shadow.png', d_rect.size, border=6), d_rect.topleft)
            if is_sel:
                ov = pygame.Surface((max(1, d_rect.width - 4), max(1, d_rect.height - 4)), pygame.SRCALPHA)
                ov.fill((*d_color[:3], 42))
                screen.blit(ov, (d_rect.x + 2, d_rect.y + 2))
            elif is_hov:
                ov = pygame.Surface((max(1, d_rect.width - 4), max(1, d_rect.height - 4)), pygame.SRCALPHA)
                ov.fill((220, 200, 150, 26))
                screen.blit(ov, (d_rect.x + 2, d_rect.y + 2))

            cnt = tier_info.get(d_key, {}).get('enemies', base_enemies)
            n_stars = d_idx + 1
            stars_w = n_stars * 13
            txt_s = _fit_pixel_text(f"{d_label.upper()} ({cnt})", d_rect.width - stars_w - 14, d_color if is_sel else (225, 218, 202), sizes=(16, 14, 13, 12))
            total_w = stars_w + 4 + txt_s.get_width()
            sx = d_rect.centerx - total_w // 2
            sy = d_rect.centery - diff_star_ic.get_height() // 2
            for si in range(n_stars):
                screen.blit(diff_star_ic, (sx + si * 13, sy))
            screen.blit(txt_s, (sx + stars_w + 4, d_rect.centery - txt_s.get_height() // 2))

        campaign_back_button.draw(screen, mouse_pos)

        # Upper-right Upgrades Panel (Hero Stats & Item Forge)
        upgrades_panel.draw(screen, mouse_pos, [e.class_item for e in equipped_entries])

        # Update all hero selectors
        for selector in p1_select:
            selector.update(mouse_pos, mouse_press, p1_select, max_selected=1)

        selected_selector_ref = next((s for s in p1_select if s.is_selected()), None)
        selected_hero_class = selected_selector_ref.get_associated() if selected_selector_ref is not None else None

        hovered_tray_slot = None
        if selected_selector_ref is not None:
            create_title(f"Page {main.item_page}", font, 0.45, height * 0.78, modify_xpos=width * 0.22)
            next_page_button.update(mouse_pos, next_page_button.is_clicked(mouse_pos) and mouse_press[0])
            next_page_button.draw(screen, TEXT_ANTI_ALIASING)

            back_page_button.update(mouse_pos, back_page_button.is_clicked(mouse_pos) and mouse_press[0])
            back_page_button.draw(screen, TEXT_ANTI_ALIASING)

            selected_selector_ref.set_position((75, int(height - (height * 0.07))))

            # Item Picker grid (7x4 left panel: native blank frame + item category border)
            for item_sel in p1_items:
                _step_item_selector_slide(item_sel)
                is_eq = item_sel in equipped_entries
                item_sel.hovered = (item_sel.decor_rect.left >= 0 and item_sel.decor_rect.collidepoint(mouse_pos))
                screen.blit(get_blank_pixel_box(item_sel.decor_rect.size), item_sel.decor_rect.topleft)
                screen.blit(item_sel.profile, item_sel.profile_rect)
                if hasattr(item_sel.class_item, 'get_border_color'):
                    pygame.draw.rect(screen, item_sel.class_item.get_border_color(), item_sel.profile_rect, 2)
                if item_sel.hovered:
                    ov = pygame.Surface(item_sel.profile_rect.size, pygame.SRCALPHA)
                    ov.fill((255, 225, 130, 50))
                    screen.blit(ov, item_sel.profile_rect.topleft)
                if is_eq:
                    ov = pygame.Surface(item_sel.profile_rect.size, pygame.SRCALPHA)
                    ov.fill((120, 220, 140, 42))
                    screen.blit(ov, item_sel.profile_rect.topleft)
                    eq_badge = tiny_ui_font.render("EQ", False, (255, 228, 120))
                    er = pygame.Rect(item_sel.profile_rect.x + 2, item_sel.profile_rect.y + 2, eq_badge.get_width() + 4, eq_badge.get_height() + 2)
                    pygame.draw.rect(screen, (20, 18, 14), er)
                    screen.blit(eq_badge, (er.x + 2, er.y + 1))

            # Dynamic Equipped Items Tray strictly inside HERO_SELECT_SLOT_TRAY_RECT (native pixel-art PNG)
            screen.blit(
                get_nine_slice_panel('assets/UI/buttons/Button BG.png', HERO_SELECT_SLOT_TRAY_RECT.size, border=10),
                HERO_SELECT_SLOT_TRAY_RECT.topleft,
            )

            if notice_msg and now_ms < notice_until_ms:
                hdr_txt, hdr_col = notice_msg, (255, 165, 105)
            else:
                ab_used = sum(
                    1 for e in equipped_entries
                    if hasattr(e.class_item, 'is_ability_item') and e.class_item.is_ability_item()
                )
                hdr_txt = f"EQUIPPED {len(equipped_entries)}/{max_slots} | ABILITY {ab_used}/{max_ability} [Click remove]"
                hdr_col = (232, 220, 185)
            hdr_s = _fit_pixel_text(hdr_txt, HERO_SELECT_SLOT_TRAY_RECT.width - 24, hdr_col, sizes=(13, 12, 11))
            screen.blit(hdr_s, (HERO_SELECT_SLOT_TRAY_RECT.x + 12, HERO_SELECT_SLOT_TRAY_RECT.y + 7))

            for s_idx, s_rect in enumerate(tray_slot_rects):
                has_item = s_idx < len(equipped_entries)
                is_s_hov = has_item and s_rect.collidepoint(mouse_pos)
                if is_s_hov:
                    hovered_tray_slot = (s_idx, s_rect, equipped_entries[s_idx])
                screen.blit(get_blank_pixel_box(s_rect.size), s_rect.topleft)
                if is_s_hov:
                    ov = pygame.Surface((max(1, s_rect.width - 4), max(1, s_rect.height - 4)), pygame.SRCALPHA)
                    ov.fill((245, 205, 95, 45))
                    screen.blit(ov, (s_rect.x + 2, s_rect.y + 2))

                if has_item:
                    it_obj = equipped_entries[s_idx].class_item
                    ic_key = (getattr(it_obj, 'base_name', it_obj.name), s_rect.width - 8)
                    ic_img = tray_icon_cache.get(ic_key)
                    if ic_img is None:
                        ic_img = pygame.transform.smoothscale(it_obj.image, (s_rect.width - 8, s_rect.height - 8))
                        tray_icon_cache[ic_key] = ic_img
                    ic_rect = pygame.Rect(s_rect.x + 4, s_rect.y + 4, s_rect.width - 8, s_rect.height - 8)
                    screen.blit(ic_img, ic_rect.topleft)
                    if hasattr(it_obj, 'get_border_color'):
                        pygame.draw.rect(screen, it_obj.get_border_color(), ic_rect, 2)

                    rank = upgrades_panel.get_item_rank(getattr(it_obj, 'base_name', it_obj.name))
                    if rank > 0:
                        rs = tiny_ui_font.render(f"+{rank}", False, (255, 224, 95))
                        rw, rh = rs.get_width() + 4, rs.get_height() + 2
                        rb = pygame.Rect(s_rect.right - rw - 4, s_rect.bottom - rh - 4, rw, rh)
                        pygame.draw.rect(screen, (16, 15, 18), rb)
                        screen.blit(rs, (rb.x + 2, rb.y + 1))

                    if is_s_hov:
                        xs = tiny_ui_font.render("X", False, (255, 120, 120))
                        xb = pygame.Rect(s_rect.right - 15, s_rect.y + 4, 12, 12)
                        pygame.draw.rect(screen, (36, 14, 18), xb)
                        screen.blit(xs, xs.get_rect(center=xb.center))

            campaign_start_button.draw(screen, mouse_pos)

        def _get_forged_preview(base_it, r):
            iname = getattr(base_it, 'base_name', base_it.name)
            ckey = (iname, int(r))
            prev = forge_preview_cache.get(ckey)
            if prev is None:
                prev = clone_and_upgrade_item(base_it, r)
                forge_preview_cache[ckey] = prev
            return prev

        # Hover tooltips drawn on top of everything (supports Item Forge, Tray, and Picker!)
        for selector in p1_select:
            if selector.hovered:
                selector.show_hover_tooltip(mouse_pos)
        hovered_forge = upgrades_panel.get_hovered_item(mouse_pos, [e.class_item for e in equipped_entries])
        if hovered_forge is not None:
            f_it, card_r = hovered_forge
            iname = getattr(f_it, 'base_name', f_it.name)
            rank = upgrades_panel.get_item_rank(iname)
            preview = _get_forged_preview(f_it, rank)
            preview.update((card_r.left - 10, card_r.top), anchor='topright')
        elif selected_selector_ref is not None:
            if hovered_tray_slot is not None:
                _si, s_rect, eq_sel = hovered_tray_slot
                iname = getattr(eq_sel.class_item, 'base_name', eq_sel.class_item.name)
                rank = upgrades_panel.get_item_rank(iname)
                preview = _get_forged_preview(eq_sel.class_item, rank)
                preview.update((s_rect.right + 10, s_rect.bottom), anchor='bottomleft')
            else:
                for item_sel in p1_items:
                    if item_sel.hovered:
                        iname = getattr(item_sel.class_item, 'base_name', item_sel.class_item.name)
                        rank = upgrades_panel.get_item_rank(iname) if item_sel in equipped_entries else 0
                        if rank > 0:
                            preview = _get_forged_preview(item_sel.class_item, rank)
                            preview.update(mouse_pos)
                        else:
                            item_sel.class_item.update(mouse_pos)

        if start_triggered and selected_hero_class is not None:
            eq_names = [getattr(e.class_item, 'base_name', e.class_item.name) for e in equipped_entries]
            campaign_progress.save_loadout(
                selected_hero_class.__name__,
                eq_names,
                upgrades_panel.hero_alloc,
                upgrades_panel.item_alloc,
            )
            upgrade_payload = {
                "hero_upgrades": dict(upgrades_panel.hero_alloc),
                "item_upgrades": dict(upgrades_panel.item_alloc),
            }
            return selected_hero_class, list(equipped_entries), selected_selector_ref, selected_difficulty, upgrade_payload

        pygame.display.update()
        clock.tick(FPS)


# ──────────────────────────────────────────────────────────────────────────────
#  SCREEN 3: IN-GAME COMBAT SCENE
# ──────────────────────────────────────────────────────────────────────────────
def _draw_offscreen_enemy_indicators(surface: pygame.Surface, enemies, camera_x: float):
    """Show edge arrows (`< N` / `M >`) when living enemies are outside the camera viewport."""
    left_cnt = 0
    left_boss = False
    right_cnt = 0
    right_boss = False
    cam_r = camera_x + width
    for e in enemies or ():
        if hasattr(e, 'is_dead') and e.is_dead():
            continue
        if e.x_pos < camera_x - 16:
            left_cnt += 1
            if getattr(e, 'is_boss', False):
                left_boss = True
        elif e.x_pos > cam_r + 16:
            right_cnt += 1
            if getattr(e, 'is_boss', False):
                right_boss = True

    if left_cnt == 0 and right_cnt == 0:
        return

    ind_font = global_vars.get_font(14)
    cy = int(height * 0.52)
    for is_left, cnt, has_boss in ((True, left_cnt, left_boss), (False, right_cnt, right_boss)):
        if cnt <= 0:
            continue
        txt = f"< {cnt}" if is_left else f"{cnt} >"
        col = (255, 115, 105) if has_boss else (255, 224, 115)
        ts = ind_font.render(txt, TEXT_ANTI_ALIASING, col)
        pw = ts.get_width() + 18
        ph = ts.get_height() + 10
        px = 14 if is_left else (width - 14 - pw)
        rect = pygame.Rect(px, cy - ph // 2, pw, ph)
        surface.blit(get_nine_slice_panel('assets/UI/more/Button BG shadow.png', rect.size, border=5), rect.topleft)
        surface.blit(ts, ts.get_rect(center=rect.center))


def campaign_game(level: int, hero_class, equipped_items_list, selector_ref=None,
                  difficulty: str = None, hero_upgrades: dict = None, item_upgrades: dict = None):
    """
    Run a single campaign level attempt.
    Returns one of: 'retry', 'next_level', 'change_hero', 'back_to_levels'.
    """
    active_diff = (difficulty or getattr(global_vars, 'campaign_difficulty', 'NORMAL')).upper()
    if active_diff not in ('EASY', 'NORMAL', 'HARD'):
        active_diff = 'NORMAL'
    level_cfg = get_level_info(level)
    bg_id = level_cfg.get('bg_attr', 'waterfall_bg')
    bg_manager = get_bg_manager()
    level_name = f"{level_cfg['title']} [{active_diff}]"

    arena_w = max(width, int(level_cfg.get('arena_width', width) or width))
    parallax_speed = float(level_cfg.get('parallax_speed', 0.40))
    is_wide = arena_w > width

    # Build fresh hero instance + forged items + Hero Upgrade stats
    hero1 = hero_class(PLAYER_1, [])
    hero1.is_campaign = True
    hero1.items = []
    item_up_map = dict(item_upgrades or {})
    for item_entry in equipped_items_list:
        try:
            base_it = item_entry.get_associated() if hasattr(item_entry, 'get_associated') else item_entry
            iname = getattr(base_it, 'base_name', getattr(base_it, 'name', ''))
            rank = int(item_up_map.get(iname, 0) or 0)
            hero1.items.append(clone_and_upgrade_item(base_it, rank))
        except Exception:
            pass
    hero1.apply_item_bonuses()
    apply_campaign_hero_upgrades(
        hero1,
        hero_upgrades or {},
        level_bonuses=level_cfg.get('hero_stat_bonuses'),
    )

    # Bind hero globals cleanly (clear any leftover PvP heroes)
    main.hero1 = hero1
    main.hero2 = None
    if hasattr(main, 'hero3'):
        main.hero3 = None
    main.hero1_group = pygame.sprite.Group(hero1)
    main.hero2_group = pygame.sprite.Group()

    # Reset match/pause globals and hero cooldowns, then apply campaign spawn pos & arena bounds
    main.reset_all()
    hero_spawn = level_cfg.get('hero_spawn') or {}
    hero1.limit_movement_left = 0
    hero1.limit_movement_right = arena_w
    hero1.x_pos = max(30.0, min(float(arena_w - 30), float(hero_spawn.get('x', int(width * 0.25)))))
    hero1.y_pos = float(hero_spawn.get('y', DEFAULT_Y_POS))
    hero1.on_platform = None
    hero1.campaign_damage_mult = 1.0
    hero1.rect.midbottom = (int(hero1.x_pos), int(hero1.y_pos))
    hero1.update_hitbox()

    _clear_attacks()
    clear_platforms()
    load_platforms_from_list(build_level_platforms(level, arena_w, DEFAULT_Y_POS))

    wm = WaveManager(level=level, hero=hero1, screen_width=arena_w, ground_y=DEFAULT_Y_POS, difficulty=active_diff)
    hero1.enemy = [e for e in wm.enemy_group if not e.is_dead()]

    camera_x = max(0.0, min(float(arena_w - width), hero1.x_pos - width * 0.5)) if is_wide else 0.0
    world_surf = pygame.Surface((arena_w, height), pygame.SRCALPHA) if is_wide else None
    ground_rect = pygame.Rect(0, int(DEFAULT_Y_POS), arena_w if is_wide else width, height - int(DEFAULT_Y_POS))

    # Fonts
    timer_font = global_vars.get_font(26)
    banner_font = global_vars.get_font(22)
    overlay_title_font = global_vars.get_font(54)
    overlay_sub_font = global_vars.get_font(22)
    overlay_note_font = global_vars.get_font(16)
    default_size = ((width * DEFAULT_HEIGHT) / (height * DEFAULT_WIDTH))

    next_level_id = get_next_campaign_level(level)
    earned_before = campaign_progress.get_earned_progression_budget(CAMPAIGN_LEVELS)
    next_level_reward_hint = ""

    # Overlay buttons
    pause_buttons = _build_overlay_buttons([
        ('resume', 'Resume'),
        ('settings', 'Settings'),
        ('retry', 'Retry'),
        ('back_to_levels', 'Levels'),
    ])
    victory_specs = []
    if get_next_campaign_level(level) is not None:
        victory_specs.append(('next_level', 'Next Level'))
    victory_specs.extend([
        ('retry', 'Retry'),
        ('change_hero', 'Heroes'),
        ('back_to_levels', 'Levels'),
    ])
    victory_buttons = _build_overlay_buttons(victory_specs)
    defeat_buttons = _build_overlay_buttons([
        ('retry', 'Retry'),
        ('change_hero', 'Heroes'),
        ('back_to_levels', 'Levels'),
    ])

    paused = False
    start_time = pygame.time.get_ticks()
    paused_start_time = None
    total_paused_duration = 0
    final_elapsed_sec = None

    outcome = None            # None | 'victory' | 'defeat'
    hero_death_time = None
    DEFEAT_DELAY_MS = 750
    frozen_frame = None

    def _enter_pause(now_ms):
        nonlocal paused, paused_start_time, frozen_frame
        paused = True
        paused_start_time = now_ms
        global_vars.PAUSED = True
        global_vars.PAUSED_START = now_ms
        frozen_frame = screen.copy()

    def _exit_pause(now_ms):
        nonlocal paused, paused_start_time, total_paused_duration, frozen_frame, hero_death_time
        if paused_start_time is not None:
            dt = now_ms - paused_start_time
            total_paused_duration += dt
            wm.shift_timers(dt)
            shift_platform_timers(dt)
            _shift_attack_timers(dt)
            if global_vars.summon_display:
                from summon import SummonManager
                SummonManager.shift_timers(dt)
            if hero_death_time is not None:
                hero_death_time += dt
        paused = False
        paused_start_time = None
        global_vars.PAUSED = False
        global_vars.PAUSED_START = None
        global_vars.PAUSED_TOTAL_DURATION = total_paused_duration
        frozen_frame = None

    try:
        try:
            import gameloop as _gl
            _gl.start_battle_music()
        except Exception:
            pass
        while True:
            global_vars.FRAME_COUNTER += 1
            now = pygame.time.get_ticks()
            mouse_pos = pygame.mouse.get_pos()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    try:
                        pygame.mixer.stop()
                        pygame.mixer.music.stop()
                    except Exception:
                        pass
                    pygame.quit()
                    sys.exit()
                if event.type == pygame.USEREVENT:
                    try:
                        import gameloop as _gl
                        _gl.advance_battle_music_if_needed()
                    except Exception:
                        pass

                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        if outcome is not None:
                            return 'back_to_levels'
                        if paused:
                            _exit_pause(now)
                        else:
                            _enter_pause(now)
                    elif not paused and outcome is None:
                        dev_mode.handle_dev_keydown(event, [hero1], wave_manager=wm)

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    if outcome is not None:
                        active_btns = victory_buttons if outcome == 'victory' else defeat_buttons
                        for action, btn in active_btns:
                            if btn.is_clicked(event.pos):
                                return action
                    elif paused:
                        for action, btn in pause_buttons:
                            if btn.is_clicked(event.pos):
                                if action == 'resume':
                                    _exit_pause(now)
                                elif action == 'settings':
                                    import gameloop as _gl
                                    _gl.settings(in_game=True)
                                else:
                                    return action
                    else:
                        if campaign_ingame_button.is_clicked(event.pos):
                            _enter_pause(now)
                        else:
                            dev_mode.handle_dev_click(event.pos)

            # Active gameplay frame
            if not paused and outcome is None:
                if is_wide:
                    target_cam = max(0.0, min(float(arena_w - width), hero1.x_pos - width * 0.5))
                    camera_x += (target_cam - camera_x) * 0.14
                    if abs(target_cam - camera_x) < 0.5:
                        camera_x = target_cam
                    world_surf.fill((0, 0, 0, 0))
                    global_vars.WORLD_SURFACE = world_surf
                    global_vars.CAMERA_X = camera_x
                    hero1._defer_screen_hud = True
                    render_target = world_surf
                else:
                    global_vars.WORLD_SURFACE = None
                    global_vars.CAMERA_X = 0.0
                    hero1._defer_screen_hud = False
                    render_target = screen

                # 1. Background (with parallax scroll on screen), ground, and platforms
                bg_manager.draw(screen, bg_id, camera_x=camera_x, arena_width=arena_w, parallax_speed=parallax_speed)
                if not is_wide:
                    draw_black_screen(0.35, size=(0, 0, width, int(height * 0.165)))

                pygame.draw.rect(render_target, (22, 22, 22), ground_rect)
                pygame.draw.line(render_target, (55, 65, 60), (0, int(DEFAULT_Y_POS)), (arena_w if is_wide else width, int(DEFAULT_Y_POS)), 2)
                if is_wide:
                    for tx in range(160, arena_w, 160):
                        pygame.draw.line(render_target, (36, 42, 40), (tx, int(DEFAULT_Y_POS) + 2), (tx, int(DEFAULT_Y_POS) + 18), 2)

                update_platforms()
                draw_platforms(render_target)

                # 2. Sync hero enemy list in-place before updating enemies & hero
                if isinstance(getattr(hero1, 'enemy', None), list):
                    hero1.enemy[:] = [e for e in wm.enemy_group if not e.is_dead()]
                else:
                    hero1.enemy = [e for e in wm.enemy_group if not e.is_dead()]

                # 3. Enemies: update AI/physics then draw sprites + mini HUD
                wm.update()
                wm.draw(render_target)

                # 4. Hero: apply Dev Mode per-frame effects, draw sprite then update
                dev_mode.apply_dev_frame_effects([hero1])
                main.hero1_group.draw(render_target)
                main.hero1_group.update()

                # 4b. Active summons (no-op when empty)
                if global_vars.summon_display:
                    from summon import SummonManager
                    SummonManager.sync_enemy_lists([hero1] + list(wm.enemy_group))
                    SummonManager.update(render_target)
                    SummonManager.draw(render_target)

                # 5. Active attacks: update collisions/animations then draw on top of entities
                attack_display.update()
                attack_display.draw(render_target)

                # 5b. Composite scrolled world viewport & render deferred screen-space HUD
                if is_wide:
                    cam_i = int(round(camera_x))
                    screen.blit(world_surf, (0, 0), area=pygame.Rect(cam_i, 0, width, height))
                    draw_black_screen(0.35, size=(0, 0, width, int(height * 0.165)))
                    hero1._draw_screen_hud()
                    _draw_offscreen_enemy_indicators(screen, wm.enemy_group, camera_x)

                # 6. Hero profile icon, equipped items (single-row zero-overlap HUD), HP/Mana icons, status effects & tooltips
                if selector_ref is not None:
                    selector_ref.draw_icon(center_pos=(75, 75), hero_sp=hero1.is_special_active())
                item_centers = compute_ingame_item_centers(len(hero1.items))
                _tight_hud = len(hero1.items) > 4
                for it, cpos in zip(hero1.items, item_centers):
                    it.draw_icon(cpos, small='smallest', cooldown_y_offset=23, compact=_tight_hud)
                screen.blit(main.hp_icon, main.hp_icon_p1_rect)
                screen.blit(main.mana_icon, main.mana_icon_p1_rect)
                # Draw status effect badges BEFORE hover tooltips so tooltips never get occluded!
                hero1.draw_status_effects(screen, mouse_pos)
                hero1.show_skill_info(screen, mouse_pos)
                for it in hero1.items:
                    if getattr(it, 'ingame_rect', None) and it.ingame_rect.collidepoint(mouse_pos):
                        it.update(mouse_pos, anchor='topleft', include_live_cd=True)
                if selector_ref is not None and getattr(selector_ref, 'ingame_rect', None) and selector_ref.ingame_rect.collidepoint(mouse_pos):
                    hero1.show_ingame_hero_tooltip(screen, mouse_pos, anchor='topleft', icon_surface=selector_ref.profile)

                # 7. Pause button, Timer, Level Banner, and Wave HUD
                campaign_ingame_button.draw(screen, mouse_pos)

                if final_elapsed_sec is None:
                    elapsed_sec = (now - start_time - total_paused_duration) // 1000
                else:
                    elapsed_sec = final_elapsed_sec
                timer_surf = timer_font.render(f"[{_format_clock(elapsed_sec)}]", TEXT_ANTI_ALIASING, white)
                screen.blit(timer_surf, (width // 2 - timer_surf.get_width() // 2, 20))

                level_surf = banner_font.render(level_name, TEXT_ANTI_ALIASING, (255, 215, 100))
                screen.blit(level_surf, (width // 2 - level_surf.get_width() // 2, 54))

                wm.draw_hud(screen)
                if getattr(global_vars, 'SHOW_GRID', False):
                    try:
                        import gameloop as _gl
                        _gl.draw_grid(screen)
                    except Exception:
                        pass
                dev_mode.draw_dev_hud(screen, mouse_pos, mode='campaign')

                # 8. Check win / loss transitions
                if wm.is_complete():
                    final_elapsed_sec = elapsed_sec
                    outcome = 'victory'
                    record_campaign_level_clear(level, active_diff)
                    earned_after = campaign_progress.get_earned_progression_budget(CAMPAIGN_LEVELS)
                    d_pts = max(0, earned_after['total_points'] - earned_before['total_points'])
                    d_slots = max(0, earned_after['max_item_slots'] - earned_before['max_item_slots'])
                    d_ab = (
                        earned_after['max_ability_items']
                        if earned_after['max_ability_items'] > earned_before['max_ability_items']
                        else 0
                    )
                    d_frg = (
                        earned_after['max_item_upgrade_rank']
                        if earned_after['max_item_upgrade_rank'] > earned_before['max_item_upgrade_rank']
                        else 0
                    )
                    hints = []
                    if d_pts > 0:
                        hints.append(f"+{d_pts} UPGRADE PT{'S' if d_pts > 1 else ''}")
                    if d_slots > 0:
                        hints.append(f"+{d_slots} ITEM SLOT{'S' if d_slots > 1 else ''}")
                    if d_ab > 0:
                        hints.append(f"{d_ab} ABILITY ITEMS")
                    if d_frg > 0:
                        hints.append(f"FORGE +{d_frg}")
                    if hints:
                        next_level_reward_hint = "UNLOCKED: " + "  |  ".join(hints)
                    elif next_level_id is not None:
                        next_level_reward_hint = f"NEXT: PREPARE LOADOUT FOR LEVEL {next_level_id}"
                    frozen_frame = screen.copy()
                elif hero1.is_dead():
                    if hero_death_time is None:
                        hero_death_time = now
                        final_elapsed_sec = elapsed_sec
                    elif now - hero_death_time >= DEFEAT_DELAY_MS:
                        outcome = 'defeat'
                        frozen_frame = screen.copy()

            elif paused and outcome is None:
                if frozen_frame is not None:
                    screen.blit(frozen_frame, (0, 0))
                draw_black_screen(0.62)
                create_bordered_title("PAUSED", overlay_title_font, default_size, int(height * 0.36))
                sub = overlay_sub_font.render(f"{level_name}  |  {wm.wave_label()}", TEXT_ANTI_ALIASING, (210, 215, 225))
                screen.blit(sub, sub.get_rect(center=(width // 2, int(height * 0.46))))
                for _, btn in pause_buttons:
                    btn.draw(screen, mouse_pos)

            else:
                # Victory or Defeat modal overlay
                if frozen_frame is not None:
                    screen.blit(frozen_frame, (0, 0))
                draw_black_screen(0.66)

                elapsed_display = _format_clock(final_elapsed_sec if final_elapsed_sec is not None else 0)
                if outcome == 'victory':
                    create_bordered_title("LEVEL COMPLETE!", overlay_title_font, default_size,
                                          int(height * 0.33), color=(110, 255, 130))
                    summary = f"{level_name}   |   Time: {elapsed_display}"
                    active_btns = victory_buttons
                else:
                    create_bordered_title("DEFEAT", overlay_title_font, default_size,
                                          int(height * 0.33), color=(255, 85, 85))
                    summary = f"Reached {wm.wave_label()}   |   Survived: {elapsed_display}"
                    active_btns = defeat_buttons

                sum_surf = overlay_sub_font.render(summary, TEXT_ANTI_ALIASING, gold if outcome == 'victory' else (225, 200, 200))
                screen.blit(sum_surf, sum_surf.get_rect(center=(width // 2, int(height * 0.45))))
                if outcome == 'victory' and next_level_reward_hint:
                    hint_s = overlay_note_font.render(next_level_reward_hint, TEXT_ANTI_ALIASING, (135, 255, 175))
                    screen.blit(hint_s, hint_s.get_rect(center=(width // 2, int(height * 0.525))))

                for _, btn in active_btns:
                    btn.draw(screen, mouse_pos)

            pygame.display.update()
            clock.tick(FPS)

    finally:
        try:
            pygame.mixer.stop()
        except Exception:
            pass
        wm.cleanup()
        _clear_attacks()
        if global_vars.summon_display:
            from summon import SummonManager
            SummonManager.clear()
        clear_platforms()
        global_vars.PAUSED = False
        global_vars.PAUSED_START = None
        global_vars.PAUSED_TOTAL_DURATION = 0
        global_vars.WORLD_SURFACE = None
        global_vars.CAMERA_X = 0.0
        hero1._defer_screen_hud = False
        hero1.limit_movement_left = 0
        hero1.limit_movement_right = global_vars.TOTAL_WIDTH
        hero1.on_platform = None
        hero1.campaign_damage_mult = 1.0


# ──────────────────────────────────────────────────────────────────────────────
#  ENTRY POINT
# ──────────────────────────────────────────────────────────────────────────────
def start_campaign():
    """
    Main entry point for Campaign mode called from gameloop.py.
    Manages Level Select -> Hero Select -> Gameplay (with Retry / Next Level).
    """
    while True:
        level_res = campaign_level_select()
        if level_res == 'back_to_menu':
            return 'back_to_menu'

        level = level_res
        carry_hero_class = None
        carry_equipped_names = None
        carry_difficulty = None
        carry_hero_upgrades = None
        carry_item_upgrades = None
        prev_cleared_level = None
        carry_gained_unlocks = None

        while True:
            hero_res = campaign_hero_select(
                level,
                difficulty=carry_difficulty,
                initial_hero_class=carry_hero_class,
                initial_equipped_names=carry_equipped_names,
                initial_hero_upgrades=carry_hero_upgrades,
                initial_item_upgrades=carry_item_upgrades,
                prev_level=prev_cleared_level,
                gained_unlocks=carry_gained_unlocks,
            )
            if hero_res == 'back_to_levels':
                break

            selected_hero_class, equipped_items, selector_ref, selected_difficulty, hero_upgrades, item_upgrades = _unpack_hero_select_result(hero_res)
            carry_hero_class = selected_hero_class
            carry_equipped_names = [getattr(e.class_item, 'base_name', e.class_item.name) for e in equipped_items]
            carry_difficulty = selected_difficulty
            carry_hero_upgrades = dict(hero_upgrades)
            carry_item_upgrades = dict(item_upgrades)
            prev_cleared_level = None
            carry_gained_unlocks = None

            while True:
                earned_before_run = campaign_progress.get_earned_progression_budget(CAMPAIGN_LEVELS)
                game_res = campaign_game(
                    level,
                    selected_hero_class,
                    equipped_items,
                    selector_ref,
                    difficulty=selected_difficulty,
                    hero_upgrades=hero_upgrades,
                    item_upgrades=item_upgrades,
                )
                if game_res == 'retry':
                    continue
                next_lvl = get_next_campaign_level(level)
                if game_res == 'next_level' and next_lvl is not None:
                    # Open Hero/Items/Upgrades prep screen for next level with loadout & upgrades persisted
                    try:
                        import gameloop as _gl
                        _gl.stop_ingame_audio(restore_menu_music=True)
                    except Exception:
                        pass
                    earned_after_run = campaign_progress.get_earned_progression_budget(CAMPAIGN_LEVELS)
                    carry_gained_unlocks = {
                        "points": max(0, earned_after_run["total_points"] - earned_before_run["total_points"]),
                        "slots": max(0, earned_after_run["max_item_slots"] - earned_before_run["max_item_slots"]),
                        "ability_items": (
                            earned_after_run["max_ability_items"]
                            if earned_after_run["max_ability_items"] > earned_before_run["max_ability_items"]
                            else 0
                        ),
                        "forge_rank": (
                            earned_after_run["max_item_upgrade_rank"]
                            if earned_after_run["max_item_upgrade_rank"] > earned_before_run["max_item_upgrade_rank"]
                            else 0
                        ),
                    }
                    prev_cleared_level = level
                    level = next_lvl
                    break
                if game_res == 'change_hero':
                    try:
                        import gameloop as _gl
                        _gl.stop_ingame_audio(restore_menu_music=True)
                    except Exception:
                        pass
                    break
                # 'back_to_levels' or fallback
                try:
                    import gameloop as _gl
                    _gl.stop_ingame_audio(restore_menu_music=True)
                except Exception:
                    pass
                level = None
                break

            if level is None:
                break
