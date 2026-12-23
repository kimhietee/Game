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
    is_boss_level,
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
    and per-tier enemy counts (Easy / Normal / Hard) right beside stars.
    """

    def __init__(self, level_id: int, cfg: dict, base_enemies: int, wave_counts: list, stars: int, is_boss: bool):
        self.level_id = level_id
        self.cfg = cfg
        self.base_enemies = base_enemies
        self.wave_counts = wave_counts
        self.stars = stars
        self.is_boss = is_boss
        self.surface = self._build_surface()

    def _build_surface(self) -> pygame.Surface:
        # Silkscreen (slkscr.ttf) is an 8px pixel font: 16px = 2x crisp integer pixels
        title_font = global_vars.get_font(16)
        body_font = global_vars.get_font(16)
        sub_font = global_vars.get_font(16)
        note_font = global_vars.get_font(12)

        star_img = pygame.transform.scale(
            _load_ui_surface('assets/UI/more/Star.png'),
            STAR_TOOLTIP_SIZE,
        )

        pad_x, pad_y = 18, 16
        title_str = self.cfg.get('title', f'LEVEL {self.level_id}')
        title_surf = title_font.render(title_str, TEXT_ANTI_ALIASING, (255, 224, 115))
        boss_surf = sub_font.render('[BOSS]', TEXT_ANTI_ALIASING, (255, 105, 95)) if self.is_boss else None

        env_str = self.cfg.get('environment', 'Unknown Arena')
        wave_num = len(self.wave_counts) if self.wave_counts else int(self.cfg.get('waves', 3))
        meta_surf = note_font.render(f"{env_str}  |  {wave_num} Waves", TEXT_ANTI_ALIASING, (182, 206, 228))

        if self.wave_counts:
            wave_split = " / ".join(str(c) for c in self.wave_counts)
            enemy_label = f"Base Enemies: {self.base_enemies} ({wave_split})"
        else:
            enemy_label = f"Base Enemies: {self.base_enemies}"
        enemy_surf = body_font.render(enemy_label, TEXT_ANTI_ALIASING, (255, 236, 155))

        diff_name = str(self.cfg.get('difficulty', 'NORMAL')).upper()
        tier_header = body_font.render("STAR DIFFICULTY", TEXT_ANTI_ALIASING, (245, 205, 85))
        rating_color = (110, 235, 140) if self.stars == 1 else ((255, 225, 115) if self.stars == 2 else (255, 125, 105))
        rating_surf = note_font.render(f"Rating: {diff_name} ({self.stars}/3)", TEXT_ANTI_ALIASING, rating_color)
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
            meta_surf.get_width(),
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
            + meta_surf.get_height() + 6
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

        panel.blit(meta_surf, (pad_x, y))
        y += meta_surf.get_height() + 6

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


class CampaignLevelTile:
    """Single campaign level slot: stars on top, numbered box in center, NAME plaque below."""

    def __init__(self, level_id: int, cfg: dict, box_center: tuple):
        self.level_id = level_id
        self.cfg = cfg
        self.stars = get_level_stars(level_id, {level_id: cfg})
        self.is_boss = is_boss_level(level_id, {level_id: cfg})
        self.base_enemies = get_level_base_enemy_count(level_id, {level_id: cfg})
        self.wave_counts = get_level_wave_counts(level_id)

        self.box_center = box_center
        self.box_surf = _build_level_box_surface(level_id, boss=self.is_boss)
        self.box_rect = self.box_surf.get_rect(center=box_center)

        short_name = cfg.get('short_name') or cfg.get('title', f'LEVEL {level_id}')
        self.name_idle = _build_name_bar_surface(short_name, hovered=False)
        self.name_hover = _build_name_bar_surface(short_name, hovered=True)
        self.name_rect = self.name_idle.get_rect(midtop=(box_center[0], self.box_rect.bottom + 5))

        self.star_surf = pygame.transform.scale(
            _load_ui_surface('assets/UI/more/Star.png'),
            STAR_TILE_SIZE,
        )
        total_star_w = self.stars * STAR_TILE_SIZE[0] + max(0, self.stars - 1) * STAR_TILE_GAP
        star_start_x = box_center[0] - total_star_w // 2
        star_y = self.box_rect.top - 5 - STAR_TILE_SIZE[1]
        self.star_positions = [
            (star_start_x + i * (STAR_TILE_SIZE[0] + STAR_TILE_GAP), star_y)
            for i in range(self.stars)
        ]

        stars_rect = pygame.Rect(
            star_start_x, star_y, max(1, total_star_w), STAR_TILE_SIZE[1]
        )
        self.union_rect = self.box_rect.union(self.name_rect).union(stars_rect)
        self.tooltip = CampaignLevelTooltip(
            level_id=level_id,
            cfg=cfg,
            base_enemies=self.base_enemies,
            wave_counts=self.wave_counts,
            stars=self.stars,
            is_boss=self.is_boss,
        )

    def contains(self, pos: tuple) -> bool:
        return self.box_rect.collidepoint(pos) or self.name_rect.collidepoint(pos)

    def draw(self, surface: pygame.Surface, hovered: bool):
        lift = -2 if hovered else 0
        for sx, sy in self.star_positions:
            surface.blit(self.star_surf, (sx, sy + lift))

        box_pos = (self.box_rect.x, self.box_rect.y + lift)
        surface.blit(self.box_surf, box_pos)
        if hovered:
            hl_rect = pygame.Rect(box_pos[0] + 3, box_pos[1], BOX_SIZE - 3, BOX_SIZE - 3)
            pygame.draw.rect(surface, (250, 212, 95), hl_rect, 2)

        surface.blit(self.name_hover if hovered else self.name_idle, self.name_rect)


class CampaignLevelSelectView:
    """Paginated 5x4 Campaign Level Select view (20 levels/page, 20th = Boss)."""

    def __init__(self, levels_dict=None, difficulty: str = None):
        self.levels_dict = levels_dict if levels_dict is not None else CAMPAIGN_LEVELS
        self.level_ids = sorted(self.levels_dict.keys())
        self.page = 0
        self._page_tiles_cache = {}
        init_diff = (difficulty or getattr(global_vars, 'campaign_difficulty', 'NORMAL')).upper()
        self.selected_difficulty = init_diff if init_diff in ('EASY', 'NORMAL', 'HARD') else 'NORMAL'
        global_vars.campaign_difficulty = self.selected_difficulty

        self.title_font = global_vars.get_font(48)
        self.page_font = global_vars.get_font(16)
        self.diff_font = global_vars.get_font(16)

        self._next_enabled_btn = _build_arrow_button('right', (width - 88, height - 48), enabled=True)
        self._next_disabled_btn = _build_arrow_button('right', (width - 88, height - 48), enabled=False)
        self._prev_enabled_btn = _build_arrow_button('left', (width - 248, height - 48), enabled=True)
        self._prev_disabled_btn = _build_arrow_button('left', (width - 248, height - 48), enabled=False)

        # Bottom-left clickable difficulty buttons: EASY / NORMAL / HARD
        self.difficulty_buttons = []
        btn_w, btn_h = 152, 42
        start_x = 175
        btn_y = height - 48 - btn_h // 2
        for idx, (d_key, d_label, d_stars, _mult, d_mod, d_color) in enumerate(CAMPAIGN_DIFFICULTY_TIERS):
            rect = pygame.Rect(start_x + idx * (btn_w + 14), btn_y, btn_w, btn_h)
            self.difficulty_buttons.append((d_key, d_label, d_stars, d_mod, d_color, rect))

    @property
    def total_pages(self) -> int:
        return max(1, (len(self.level_ids) + LEVELS_PER_PAGE - 1) // LEVELS_PER_PAGE)

    def current_page_level_ids(self) -> list:
        start = self.page * LEVELS_PER_PAGE
        return self.level_ids[start:start + LEVELS_PER_PAGE]

    def get_tiles(self) -> list:
        tiles = self._page_tiles_cache.get(self.page)
        if tiles is not None:
            return tiles
        tiles = []
        for idx, lid in enumerate(self.current_page_level_ids()):
            col = idx % GRID_COLS
            row = idx // GRID_COLS
            cx = GRID_ORIGIN_X + col * GRID_COL_PITCH
            cy = GRID_ORIGIN_Y + row * GRID_ROW_PITCH
            tiles.append(CampaignLevelTile(lid, self.levels_dict[lid], (cx, cy)))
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
        for d_key, _label, _stars, _mod, _col, rect in self.difficulty_buttons:
            if rect.collidepoint(pos):
                self.selected_difficulty = d_key
                global_vars.campaign_difficulty = d_key
                return 'difficulty_changed'
        if self._active_next_btn().is_clicked(pos) and self.next_page():
            return 'page_changed'
        if self.total_pages > 1 and self._active_prev_btn().is_clicked(pos) and self.prev_page():
            return 'page_changed'
        for tile in self.get_tiles():
            if tile.contains(pos):
                return tile.level_id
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

        # Difficulty selector bar (bottom-left)
        lbl_surf = self.diff_font.render("DIFFICULTY:", TEXT_ANTI_ALIASING, (235, 225, 195))
        surface.blit(lbl_surf, (26, height - 48 - lbl_surf.get_height() // 2))
        for d_key, d_label, _d_stars, d_mod, d_color, rect in self.difficulty_buttons:
            is_sel = (self.selected_difficulty == d_key)
            is_hov = rect.collidepoint(mouse_pos)
            bg_col = (38, 42, 52) if is_sel else ((30, 32, 40) if is_hov else (18, 20, 26))
            border_col = d_color if is_sel else ((220, 210, 175) if is_hov else (85, 82, 74))
            pygame.draw.rect(surface, bg_col, rect, border_radius=4)
            pygame.draw.rect(surface, border_col, rect, 2 if is_sel else 1, border_radius=4)
            txt = f"{d_label.upper()} ({d_mod})"
            t_surf = _fit_pixel_text(txt, rect.width - 14, d_color if is_sel else (225, 225, 230), sizes=(14, 12, 10))
            surface.blit(t_surf, t_surf.get_rect(center=rect.center))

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
def campaign_hero_select(level: int, difficulty: str = None):
    """
    Player 1 hero, difficulty, and item selection screen for Campaign Mode.
    Returns (selected_hero_class, equipped_items_list, selector_ref, selected_difficulty) or 'back_to_levels'.
    """
    font = global_vars.get_font(46)
    default_size = (((width * 0.2) * DEFAULT_HEIGHT) / ((height * 0.2) * DEFAULT_WIDTH))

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

    addd = int(width * 0.0079)
    yposlower = int(height * 0.10417)
    yposupper = int(height * 0.2778)

    xpos1 = width - int(yposlower * 7) + addd
    xpos2 = width - int(yposlower * 5.5) + addd
    xpos3 = width - int(yposlower * 4) + addd
    xpos4 = width - int(yposlower * 2.5) + addd
    xpos5 = width - int(yposlower) + addd

    p1_select = [
        main.PlayerSelector(main.fire_wizard_icon, (xpos1, height - yposlower), main.Fire_Wizard),
        main.PlayerSelector(main.wanderer_magician_icon, (xpos2, height - yposlower), main.Wanderer_Magician),
        main.PlayerSelector(main.fire_knight_icon, (xpos3, height - yposlower), main.Fire_Knight),
        main.PlayerSelector(main.phantom_assassin_icon, (xpos4, height - yposlower), main.Phantom_Assassin),
        main.PlayerSelector(main.chthulu_icon, (xpos5, height - yposlower), main.Chthulu),
        main.PlayerSelector(main.wind_hashashin_icon, (xpos3, height - yposupper), main.Wind_Hashashin),
        main.PlayerSelector(main.water_princess_icon, (xpos2, height - yposupper), main.Water_Princess),
        main.PlayerSelector(main.forest_ranger_icon, (xpos1, height - yposupper), main.Forest_Ranger),
        main.PlayerSelector(main.yurei_icon, (xpos4, height - yposupper), main.Yurei),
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

    equipped_items = main.EquippedItem(p1_items)
    next_page_button = RectButton((width / 3.5), height * 0.75, global_vars.FONT_PATH,
                                  int(height * 0.025), (0, 255, 0), ">", height_position=0)
    back_page_button = RectButton((width / 6), height * 0.75, global_vars.FONT_PATH,
                                  int(height * 0.025), (0, 255, 0), "<", height_position=0)

    selected_hero_class = None
    selected_selector_ref = None

    main.paginating(False, True)
    level_name = get_level_info(level)['short_name']

    while True:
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
                if selected_hero_class is not None:
                    if next_page_button.is_clicked(event.pos):
                        main.paginating(True)
                    if back_page_button.is_clicked(event.pos):
                        main.paginating(False)
                    if campaign_start_button.is_clicked(event.pos):
                        start_triggered = True

        screen.fill((0, 0, 0))
        Animate_BG.waterfall_night_bg.display(screen, speed=50)

        create_bordered_title(f"CAMPAIGN LEVEL {level} - {level_name}", font, default_size * 0.75, int(height * 0.065))
        if selected_hero_class is None:
            create_title("CHOOSE DIFFICULTY & HERO", font, default_size * 0.48, int(height * 0.13), color=(255, 220, 100))
        else:
            hero_name = get_hero_display_name(selected_hero_class.__name__)
            create_title(f"HERO: {hero_name} | CHOOSE ITEMS", font, default_size * 0.48, int(height * 0.13), color=(100, 255, 180))

        # Draw Easy / Normal / Hard clickable difficulty selector
        for d_key, d_label, d_mod, d_color, d_rect in diff_btn_rects:
            is_sel = (selected_difficulty == d_key)
            is_hov = d_rect.collidepoint(mouse_pos)
            bg_c = (38, 42, 54) if is_sel else ((28, 30, 40) if is_hov else (16, 18, 24))
            bd_c = d_color if is_sel else ((220, 210, 175) if is_hov else (85, 82, 74))
            pygame.draw.rect(screen, bg_c, d_rect, border_radius=4)
            pygame.draw.rect(screen, bd_c, d_rect, 2 if is_sel else 1, border_radius=4)
            cnt = tier_info.get(d_key, {}).get('enemies', base_enemies)
            txt_s = _fit_pixel_text(f"{d_label.upper()} ({cnt})", d_rect.width - 12, d_color if is_sel else (225, 225, 230), sizes=(14, 12, 10))
            screen.blit(txt_s, txt_s.get_rect(center=d_rect.center))

        campaign_back_button.draw(screen, mouse_pos)
        campaign_slot_button.draw(screen, mouse_pos)

        # Update all hero selectors
        for selector in p1_select:
            selector.update(mouse_pos, mouse_press, p1_select, max_selected=1)

        selected_selector_ref = next((s for s in p1_select if s.is_selected()), None)
        selected_hero_class = selected_selector_ref.get_associated() if selected_selector_ref is not None else None

        # Draw item picker when a hero is chosen
        if selected_selector_ref is not None:
            create_title(f"Page {main.item_page}", font, 0.45, height * 0.78, modify_xpos=width * 0.22)
            next_page_button.update(mouse_pos, next_page_button.is_clicked(mouse_pos) and mouse_press[0])
            next_page_button.draw(screen, TEXT_ANTI_ALIASING)

            back_page_button.update(mouse_pos, back_page_button.is_clicked(mouse_pos) and mouse_press[0])
            back_page_button.draw(screen, TEXT_ANTI_ALIASING)

            selected_selector_ref.set_position((75, int(height - (height * 0.07))))

            for item in p1_items:
                item.update(mouse_pos, mouse_press, p1_items, max_selected=MAX_ITEM)
                if item.selected and item not in equipped_items.item:
                    indexed = len(equipped_items.item)
                    if indexed < len(item_equip_hashmap):
                        item.set_position((item_equip_hashmap[indexed], int(height - (height * 0.139))))
                        equipped_items.add(item)
            equipped_items.update()

            for item in p1_items:
                item.draw()

            campaign_start_button.draw(screen, mouse_pos)

        # Hover tooltips drawn on top of everything
        for selector in p1_select:
            if selector.hovered:
                selector.show_hover_tooltip(mouse_pos)
        if selected_selector_ref is not None:
            for item in p1_items:
                if item.hovered:
                    item.class_item.update(mouse_pos)

        if start_triggered and selected_hero_class is not None:
            return selected_hero_class, list(equipped_items.item), selected_selector_ref, selected_difficulty

        pygame.display.update()
        clock.tick(FPS)


# ──────────────────────────────────────────────────────────────────────────────
#  SCREEN 3: IN-GAME COMBAT SCENE
# ──────────────────────────────────────────────────────────────────────────────
def campaign_game(level: int, hero_class, equipped_items_list, selector_ref=None, difficulty: str = None):
    """
    Run a single campaign level attempt.
    Returns one of: 'retry', 'next_level', 'change_hero', 'back_to_levels'.
    """
    active_diff = (difficulty or getattr(global_vars, 'campaign_difficulty', 'NORMAL')).upper()
    if active_diff not in ('EASY', 'NORMAL', 'HARD'):
        active_diff = 'NORMAL'
    level_cfg = get_level_info(level)
    bg = getattr(Animate_BG, level_cfg['bg_attr'], Animate_BG.waterfall_bg)
    level_name = f"{level_cfg['title']} [{active_diff}]"

    # Build fresh hero instance
    hero1 = hero_class(PLAYER_1, [])
    hero1.is_campaign = True
    hero1.items = []
    for item_sel in equipped_items_list:
        try:
            hero1.items.append(copy.copy(item_sel.get_associated()))
        except Exception:
            pass
    hero1.apply_item_bonuses()

    # Bind hero globals cleanly (clear any leftover PvP heroes)
    main.hero1 = hero1
    main.hero2 = None
    if hasattr(main, 'hero3'):
        main.hero3 = None
    main.hero1_group = pygame.sprite.Group(hero1)
    main.hero2_group = pygame.sprite.Group()

    # Reset match/pause globals and hero cooldowns, then apply campaign spawn pos
    main.reset_all()
    hero1.x_pos = int(width * 0.25)
    hero1.y_pos = DEFAULT_Y_POS
    hero1.on_platform = None
    hero1.campaign_damage_mult = 1.0
    hero1.rect.midbottom = (int(hero1.x_pos), int(hero1.y_pos))
    hero1.update_hitbox()

    _clear_attacks()
    clear_platforms()
    load_platforms_from_list(build_level_platforms(level, width, DEFAULT_Y_POS))

    wm = WaveManager(level=level, hero=hero1, screen_width=width, ground_y=DEFAULT_Y_POS, difficulty=active_diff)
    hero1.enemy = [e for e in wm.enemy_group if not e.is_dead()]

    ground_rect = pygame.Rect(0, int(DEFAULT_Y_POS), width, height - int(DEFAULT_Y_POS))

    # Fonts
    timer_font = global_vars.get_font(26)
    banner_font = global_vars.get_font(22)
    overlay_title_font = global_vars.get_font(54)
    overlay_sub_font = global_vars.get_font(22)
    default_size = ((width * DEFAULT_HEIGHT) / (height * DEFAULT_WIDTH))

    # Overlay buttons
    pause_buttons = _build_overlay_buttons([
        ('resume', 'Resume'),
        ('retry', 'Retry'),
        ('back_to_levels', 'Levels'),
    ])
    victory_specs = []
    if level < MAX_CAMPAIGN_LEVEL:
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

                if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    if outcome is not None:
                        return 'back_to_levels'
                    if paused:
                        _exit_pause(now)
                    else:
                        _enter_pause(now)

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
                                else:
                                    return action
                    else:
                        if campaign_ingame_button.is_clicked(event.pos):
                            _enter_pause(now)

            # Active gameplay frame
            if not paused and outcome is None:
                # 1. Background, top HUD backdrop, ground, and platforms
                bg.display(screen, speed=60)
                draw_black_screen(0.35, size=(0, 0, width, int(height * 0.165)))
                pygame.draw.rect(screen, (22, 22, 22), ground_rect)
                pygame.draw.line(screen, (55, 65, 60), (0, int(DEFAULT_Y_POS)), (width, int(DEFAULT_Y_POS)), 2)

                update_platforms()
                draw_platforms(screen)

                # 2. Sync hero enemy list in-place before updating enemies & hero
                if isinstance(getattr(hero1, 'enemy', None), list):
                    hero1.enemy[:] = [e for e in wm.enemy_group if not e.is_dead()]
                else:
                    hero1.enemy = [e for e in wm.enemy_group if not e.is_dead()]

                # 3. Enemies: update AI/physics then draw sprites + mini HUD
                wm.update()
                wm.draw(screen)

                # 4. Hero: draw sprite then update (inputs, physics, platform landing, bars)
                main.hero1_group.draw(screen)
                main.hero1_group.update()

                # 4b. Active summons (no-op when empty)
                if global_vars.summon_display:
                    from summon import SummonManager
                    SummonManager.sync_enemy_lists([hero1] + list(wm.enemy_group))
                    SummonManager.update(screen)
                    SummonManager.draw(screen)

                # 5. Active attacks: update collisions/animations then draw on top of entities
                attack_display.update()
                attack_display.draw(screen)

                # 6. Hero profile icon, equipped items, HP/Mana icons, skill tooltips
                if selector_ref is not None:
                    selector_ref.draw_icon(center_pos=(75, 75), hero_sp=hero1.is_special_active())
                for i, it in enumerate(hero1.items):
                    it.draw_icon((150 + (50 * i), 100), small='smallest')
                screen.blit(main.hp_icon, main.hp_icon_p1_rect)
                screen.blit(main.mana_icon, main.mana_icon_p1_rect)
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

                # 8. Check win / loss transitions
                if wm.is_complete():
                    final_elapsed_sec = elapsed_sec
                    outcome = 'victory'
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

        while True:
            hero_res = campaign_hero_select(level)
            if hero_res == 'back_to_levels':
                break

            selected_hero_class, equipped_items, selector_ref, selected_difficulty = hero_res

            while True:
                game_res = campaign_game(level, selected_hero_class, equipped_items, selector_ref, difficulty=selected_difficulty)
                if game_res == 'retry':
                    continue
                if game_res == 'next_level' and level < MAX_CAMPAIGN_LEVEL:
                    level += 1
                    continue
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
