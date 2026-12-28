"""
dev_mode.py — In-game Developer Mode toolkit, hotkeys, and hoverable guide HUD.

Toggleable from Settings (`global_vars.DEV_MODE`). Automatically disabled during
LAN multiplayer (`global_vars.active_net_client is not None`) so online matches
can never desync or be altered by local dev shortcuts.

Hotkeys use Function keys (F1-F12) + BACKSPACE so they never collide with
P1/P2 movement, skills, dash, or active item keys (1, 2, 9, 0).
"""

import pygame

import global_vars
from global_vars import TEXT_ANTI_ALIASING, width, height

DEV_BADGE_RECT = pygame.Rect(112, 4, 108, 26)
_TOAST_DURATION_MS = 1650

_guide_pinned = False
_toast_text = ""
_toast_color = (255, 224, 115)
_toast_until_ms = 0
_bg_cache = {}


def is_dev_mode_active() -> bool:
    """Return True only when DEV_MODE is ON and we are not in a LAN match."""
    return bool(getattr(global_vars, 'DEV_MODE', False) and global_vars.active_net_client is None)


def reset_dev_toggles():
    """Reset dev-only runtime toggles cleanly when turning Developer Mode OFF."""
    global _guide_pinned, _toast_text, _toast_until_ms
    global_vars.DEV_NO_COOLDOWN = False
    global_vars.DEV_GOD_MODE = False
    global_vars.DEV_FREEZE_ENEMIES = False
    global_vars.DISABLE_HEAL_REGEN = False
    global_vars.DISABLE_MANA_REGEN = False
    global_vars.DISABLE_SPECIAL_REDUCE = False
    _guide_pinned = False
    _toast_text = ""
    _toast_until_ms = 0


def set_toast(message: str, color=(255, 224, 115), duration_ms: int = _TOAST_DURATION_MS):
    global _toast_text, _toast_color, _toast_until_ms
    _toast_text = str(message)
    _toast_color = color
    _toast_until_ms = pygame.time.get_ticks() + duration_ms


def toggle_guide_pin() -> bool:
    global _guide_pinned
    _guide_pinned = not _guide_pinned
    return _guide_pinned


def is_guide_pinned() -> bool:
    return _guide_pinned


# ──────────────────────────────────────────────────────────────────────────────
#  TESTING ACTIONS
# ──────────────────────────────────────────────────────────────────────────────
def _valid_heroes(heroes_list) -> list:
    out = []
    for h in heroes_list or []:
        if h is not None and h not in out:
            out.append(h)
    return out


def refresh_all_cooldowns(heroes_list):
    """Instantly reset all skill, special-skill, basic attack, dash, and item cooldowns."""
    for h in _valid_heroes(heroes_list):
        for atk in getattr(h, 'attacks', []) or []:
            if hasattr(atk, 'reduce_cd'):
                atk.reduce_cd(True)
        for atk in getattr(h, 'attacks_special', []) or []:
            if hasattr(atk, 'reduce_cd'):
                atk.reduce_cd(True)
        if hasattr(h, 'last_basic_attack_time'):
            h.last_basic_attack_time = -999999
        if hasattr(h, 'reset_dash'):
            try:
                h.reset_dash()
            except Exception:
                pass
        if hasattr(h, 'dash_last_used'):
            h.dash_last_used = -999999
        for it in getattr(h, 'items', []) or []:
            cd = getattr(it, 'cooldown', 0)
            if hasattr(it, 'last_used'):
                it.last_used = -cd if cd and cd > 0 else 0


def restore_full_hp_mana(heroes_list):
    """Restore active heroes to 100% max HP and 100% max Mana."""
    for h in _valid_heroes(heroes_list):
        if hasattr(h, 'max_health'):
            h.health = float(h.max_health)
            if hasattr(h, 'white_health_p1') and getattr(h, 'player_type', 1) == 1:
                h.white_health_p1 = h.health
            if hasattr(h, 'white_health_p2') and getattr(h, 'player_type', 1) == 2:
                h.white_health_p2 = h.health
            if hasattr(h, 'last_health'):
                h.last_health = h.health
        if hasattr(h, 'max_mana'):
            h.mana = float(h.max_mana)
            if hasattr(h, 'white_mana_p1') and getattr(h, 'player_type', 1) == 1:
                h.white_mana_p1 = h.mana
            if hasattr(h, 'white_mana_p2') and getattr(h, 'player_type', 1) == 2:
                h.white_mana_p2 = h.mana
            if hasattr(h, 'last_mana'):
                h.last_mana = h.mana


def adjust_hp_mana(heroes_list, hp_delta: float, mana_delta: float):
    """Add or subtract HP and Mana cleanly (clamped to [1, max_health] and [0, max_mana])."""
    for h in _valid_heroes(heroes_list):
        if getattr(h, 'is_dead', lambda: False)():
            continue
        if hasattr(h, 'health') and hasattr(h, 'max_health'):
            h.health = max(1.0, min(float(h.max_health), float(h.health) + hp_delta))
        if hasattr(h, 'mana') and hasattr(h, 'max_mana'):
            h.mana = max(0.0, min(float(h.max_mana), float(h.mana) + mana_delta))


def set_special(heroes_list, fill: bool = True):
    """Fill Special meter to max or empty it to 0."""
    for h in _valid_heroes(heroes_list):
        if not hasattr(h, 'special'):
            continue
        if fill:
            h.special = float(getattr(h, 'max_special', global_vars.MAX_SPECIAL))
        else:
            h.special = 0.0
            if hasattr(h, 'special_active'):
                h.special_active = False


def clear_all_statuses(heroes_list):
    """Clear crowd-control statuses (freeze, root, stun, slow, silence) on active heroes."""
    for h in _valid_heroes(heroes_list):
        for attr in ('_freeze_sources', '_root_sources', '_slow_sources', '_silence_sources'):
            if hasattr(h, attr):
                setattr(h, attr, [])
        for attr in ('freeze_sources', 'root_sources'):
            if hasattr(h, attr):
                setattr(h, attr, set())
        for flag in ('frozen', 'rooted', 'stunned', 'slowed', 'silenced'):
            if hasattr(h, flag):
                setattr(h, flag, False)
        if hasattr(h, 'remove_movement_status'):
            for st_type in (1, 2, 3, 4):
                try:
                    h.remove_movement_status(st_type, source=None)
                except Exception:
                    pass


def clear_campaign_wave(wave_manager):
    """Kill all active and queued enemies in the current campaign wave."""
    if wave_manager is None:
        return 0
    cleared = 0
    if hasattr(wave_manager, '_spawn_queue'):
        cleared += len(wave_manager._spawn_queue)
        wave_manager._spawn_queue.clear()
    for enemy in list(getattr(wave_manager, 'enemy_group', []) or []):
        if hasattr(enemy, 'is_dead') and not enemy.is_dead():
            if hasattr(enemy, 'take_damage'):
                enemy.take_damage(999999)
            else:
                enemy.health = 0
            cleared += 1
    return cleared


def apply_dev_frame_effects(heroes_list):
    """Apply continuous per-frame Developer Mode effects when active."""
    if not is_dev_mode_active():
        return
    if getattr(global_vars, 'DEV_NO_COOLDOWN', False):
        refresh_all_cooldowns(heroes_list)


# ──────────────────────────────────────────────────────────────────────────────
#  INPUT HANDLING (Rising-Edge KEYDOWN + Badge Click)
# ──────────────────────────────────────────────────────────────────────────────
def handle_dev_click(pos: tuple) -> bool:
    """Click the DEV [?] badge to pin/unpin the hotkey guide. Returns True if consumed."""
    if not is_dev_mode_active():
        return False
    if DEV_BADGE_RECT.collidepoint(pos):
        pinned = toggle_guide_pin()
        set_toast("DEV Guide PINNED (F12 to hide)" if pinned else "DEV Guide UNPINNED")
        return True
    return False


def handle_dev_keydown(event, heroes_list, reset_callback=None, wave_manager=None) -> bool:
    """
    Process a pygame.KEYDOWN event for Developer Mode testing shortcuts.
    Returns True if a Developer Mode shortcut was handled.
    """
    if not is_dev_mode_active():
        return False
    if event.type != pygame.KEYDOWN:
        return False

    key_code = event.key
    mods = getattr(event, 'mod', 0)
    shift = bool(mods & pygame.KMOD_SHIFT)
    heroes = _valid_heroes(heroes_list)

    if key_code == pygame.K_F1:
        refresh_all_cooldowns(heroes)
        set_toast("DEV: All Cooldowns Refreshed!", (120, 240, 165))
        return True

    if key_code == pygame.K_F2:
        global_vars.DEV_NO_COOLDOWN = not getattr(global_vars, 'DEV_NO_COOLDOWN', False)
        if global_vars.DEV_NO_COOLDOWN:
            refresh_all_cooldowns(heroes)
        state = "ON" if global_vars.DEV_NO_COOLDOWN else "OFF"
        set_toast(f"DEV: No-Cooldown Mode {state}", (120, 240, 165) if global_vars.DEV_NO_COOLDOWN else (220, 220, 225))
        return True

    if key_code == pygame.K_F3:
        if shift:
            clear_all_statuses(heroes)
            set_toast("DEV: Cleared All CC / Statuses!", (130, 220, 255))
        else:
            restore_full_hp_mana(heroes)
            set_toast("DEV: Restored 100% HP & Mana!", (115, 245, 145))
        return True

    if key_code == pygame.K_F4:
        if shift:
            adjust_hp_mana(heroes, -50.0, -50.0)
            set_toast("DEV: -50 HP & -50 Mana", (255, 130, 115))
        else:
            adjust_hp_mana(heroes, 50.0, 50.0)
            set_toast("DEV: +50 HP & +50 Mana", (115, 245, 145))
        return True

    if key_code == pygame.K_F5:
        if shift:
            set_special(heroes, fill=False)
            set_toast("DEV: Special Emptied (0%)", (220, 200, 150))
        else:
            set_special(heroes, fill=True)
            set_toast("DEV: Special Filled (100%)!", (255, 220, 90))
        return True

    if key_code == pygame.K_F6:
        global_vars.DISABLE_SPECIAL_REDUCE = not getattr(global_vars, 'DISABLE_SPECIAL_REDUCE', False)
        state = "ON" if global_vars.DISABLE_SPECIAL_REDUCE else "OFF"
        set_toast(f"DEV: Freeze Special Drain {state}", (255, 220, 90) if global_vars.DISABLE_SPECIAL_REDUCE else (220, 220, 225))
        return True

    if key_code == pygame.K_F7:
        global_vars.DISABLE_HEAL_REGEN = not getattr(global_vars, 'DISABLE_HEAL_REGEN', False)
        state = "DISABLED" if global_vars.DISABLE_HEAL_REGEN else "ENABLED"
        set_toast(f"DEV: HP Regen {state}", (255, 140, 120) if global_vars.DISABLE_HEAL_REGEN else (115, 245, 145))
        return True

    if key_code == pygame.K_F8:
        global_vars.DISABLE_MANA_REGEN = not getattr(global_vars, 'DISABLE_MANA_REGEN', False)
        state = "DISABLED" if global_vars.DISABLE_MANA_REGEN else "ENABLED"
        set_toast(f"DEV: Mana Regen {state}", (255, 140, 120) if global_vars.DISABLE_MANA_REGEN else (110, 225, 255))
        return True

    if key_code == pygame.K_F9:
        global_vars.DEV_GOD_MODE = not getattr(global_vars, 'DEV_GOD_MODE', False)
        state = "ON" if global_vars.DEV_GOD_MODE else "OFF"
        set_toast(f"DEV: God Mode (P1) {state}", (255, 220, 90) if global_vars.DEV_GOD_MODE else (220, 220, 225))
        return True

    if key_code == pygame.K_F10:
        if shift:
            global_vars.SHOW_GRID = not getattr(global_vars, 'SHOW_GRID', False)
            state = "ON" if global_vars.SHOW_GRID else "OFF"
            set_toast(f"DEV: Screen Grid {state}", (140, 215, 255))
        else:
            new_val = not (getattr(global_vars, 'SHOW_HITBOX', False) and getattr(global_vars, 'DRAW_DISTANCE', False))
            global_vars.SHOW_HITBOX = new_val
            global_vars.DRAW_DISTANCE = new_val
            state = "ON" if new_val else "OFF"
            set_toast(f"DEV: Hitbox & Distance {state}", (140, 215, 255))
        return True

    if key_code == pygame.K_F11:
        global_vars.DEV_FREEZE_ENEMIES = not getattr(global_vars, 'DEV_FREEZE_ENEMIES', False)
        state = "ON (Training Dummy)" if global_vars.DEV_FREEZE_ENEMIES else "OFF"
        set_toast(f"DEV: Freeze Bot/Enemies {state}", (155, 210, 255) if global_vars.DEV_FREEZE_ENEMIES else (220, 220, 225))
        return True

    if key_code == pygame.K_F12:
        pinned = toggle_guide_pin()
        set_toast("DEV: Guide PINNED" if pinned else "DEV: Guide UNPINNED")
        return True

    if key_code == pygame.K_BACKSPACE:
        if wave_manager is not None and not shift:
            cnt = clear_campaign_wave(wave_manager)
            set_toast(f"DEV: Cleared Wave ({cnt} enemies)", (255, 185, 95))
            return True
        if callable(reset_callback):
            reset_callback()
            set_toast("DEV: Match Reset!", (255, 200, 95))
            return True
        if wave_manager is not None and shift:
            restore_full_hp_mana(heroes)
            refresh_all_cooldowns(heroes)
            clear_all_statuses(heroes)
            set_toast("DEV: Hero Fully Reset!", (120, 240, 165))
            return True

    return False


# ──────────────────────────────────────────────────────────────────────────────
#  PIXEL-ART UI PANEL HELPERS (Matches Button BG.png + slkscr.ttf)
# ──────────────────────────────────────────────────────────────────────────────
def _get_panel_bg(size: tuple) -> pygame.Surface:
    key = ('panel', int(size[0]), int(size[1]))
    cached = _bg_cache.get(key)
    if cached is not None:
        return cached

    tw, th = int(size[0]), int(size[1])
    raw = _bg_cache.get('_raw_button_bg')
    if raw is None:
        raw = pygame.image.load(global_vars.resource_path('assets/UI/buttons/Button BG.png')).convert_alpha()
        _bg_cache['_raw_button_bg'] = raw

    sw, sh = raw.get_size()
    b = max(1, min(5, sw // 3, sh // 3, tw // 2, th // 2))
    out = pygame.Surface((tw, th), pygame.SRCALPHA)
    mid_sw, mid_sh = max(1, sw - 2 * b), max(1, sh - 2 * b)
    mid_tw, mid_th = max(1, tw - 2 * b), max(1, th - 2 * b)

    out.blit(raw.subsurface((0, 0, b, b)), (0, 0))
    out.blit(raw.subsurface((sw - b, 0, b, b)), (tw - b, 0))
    out.blit(raw.subsurface((0, sh - b, b, b)), (0, th - b))
    out.blit(raw.subsurface((sw - b, sh - b, b, b)), (tw - b, th - b))
    out.blit(pygame.transform.scale(raw.subsurface((b, 0, mid_sw, b)), (mid_tw, b)), (b, 0))
    out.blit(pygame.transform.scale(raw.subsurface((b, sh - b, mid_sw, b)), (mid_tw, b)), (b, th - b))
    out.blit(pygame.transform.scale(raw.subsurface((0, b, b, mid_sh)), (b, mid_th)), (0, b))
    out.blit(pygame.transform.scale(raw.subsurface((sw - b, b, b, mid_sh)), (b, mid_th)), (tw - b, b))
    out.blit(pygame.transform.scale(raw.subsurface((b, b, mid_sw, mid_sh)), (mid_tw, mid_th)), (b, b))

    veil = pygame.Surface((max(1, tw - 8), max(1, th - 8)), pygame.SRCALPHA)
    veil.fill((10, 10, 14, 185))
    out.blit(veil, (4, 4))

    _bg_cache[key] = out
    return out


def _get_hotkey_rows(mode: str = 'pvp') -> list:
    """Return (key_label, description, toggle_state_or_None) tuples for the guide."""
    bs_desc = "Clear Current Wave (Shift: Full Reset)" if mode == 'campaign' else "Quick Reset Match"
    return [
        ("F1",        "Refresh All Cooldowns (Skills/Dash/Items)", None),
        ("F2",        "No-Cooldown Mode (Auto-Refresh)",           bool(getattr(global_vars, 'DEV_NO_COOLDOWN', False))),
        ("F3",        "Restore 100% HP & Mana (Shift: Clear CC)",  None),
        ("F4",        "+50 HP & Mana (Shift: -50 HP & Mana)",      None),
        ("F5",        "Fill Special 100% (Shift: Empty 0%)",       None),
        ("F6",        "Freeze Special Drain",                      bool(getattr(global_vars, 'DISABLE_SPECIAL_REDUCE', False))),
        ("F7",        "Disable HP Regen",                          bool(getattr(global_vars, 'DISABLE_HEAL_REGEN', False))),
        ("F8",        "Disable Mana Regen",                        bool(getattr(global_vars, 'DISABLE_MANA_REGEN', False))),
        ("F9",        "God Mode (P1 Invulnerable)",                bool(getattr(global_vars, 'DEV_GOD_MODE', False))),
        ("F10",       "Hitbox & Distance (Shift: Screen Grid)",    bool(getattr(global_vars, 'SHOW_HITBOX', False) or getattr(global_vars, 'DRAW_DISTANCE', False))),
        ("F11",       "Freeze Bot / Enemies (Training Dummy)",     bool(getattr(global_vars, 'DEV_FREEZE_ENEMIES', False))),
        ("BACKSPACE", bs_desc,                                     None),
        ("F12",       "Pin / Unpin This Guide",                    _guide_pinned),
    ]


def _get_active_pills() -> list:
    pills = []
    if getattr(global_vars, 'DEV_NO_COOLDOWN', False):
        pills.append(("NO-CD", (110, 235, 145)))
    if getattr(global_vars, 'DEV_GOD_MODE', False):
        pills.append(("GOD", (255, 215, 85)))
    if getattr(global_vars, 'DISABLE_SPECIAL_REDUCE', False):
        pills.append(("SP-LOCK", (255, 200, 85)))
    if getattr(global_vars, 'DISABLE_HEAL_REGEN', False):
        pills.append(("NO-HP", (255, 120, 105)))
    if getattr(global_vars, 'DISABLE_MANA_REGEN', False):
        pills.append(("NO-MP", (110, 210, 255)))
    if getattr(global_vars, 'DEV_FREEZE_ENEMIES', False):
        pills.append(("DUMMY", (165, 195, 255)))
    if getattr(global_vars, 'SHOW_HITBOX', False):
        pills.append(("HITBOX", (255, 165, 95)))
    if getattr(global_vars, 'SHOW_GRID', False):
        pills.append(("GRID", (150, 170, 255)))
    return pills


def draw_dev_hud(surface: pygame.Surface, mouse_pos: tuple, mode: str = 'pvp'):
    """Draw the DEV [?] hover badge, live active toggle pills, action toast, and hover guide."""
    if not is_dev_mode_active():
        return

    badge_hovered = DEV_BADGE_RECT.collidepoint(mouse_pos)
    show_guide = badge_hovered or _guide_pinned

    # 1. Compact DEV [?] badge next to top-left MENU button
    badge_bg = _get_panel_bg(DEV_BADGE_RECT.size)
    surface.blit(badge_bg, DEV_BADGE_RECT.topleft)
    border_col = (255, 220, 95) if show_guide else (165, 138, 62)
    pygame.draw.rect(surface, border_col, DEV_BADGE_RECT, 2 if show_guide else 1)

    badge_font = global_vars.get_font(16)
    badge_txt = badge_font.render("DEV [?]", TEXT_ANTI_ALIASING, (255, 224, 105))
    surface.blit(badge_txt, badge_txt.get_rect(center=DEV_BADGE_RECT.center))

    # 2. Active toggle pills beside DEV [?] (max width stops well before center timer)
    pill_font = global_vars.get_font(10)
    px = DEV_BADGE_RECT.right + 6
    py = DEV_BADGE_RECT.top + 4
    max_pill_x = width // 2 - 110
    for label, col in _get_active_pills():
        txt = pill_font.render(label, TEXT_ANTI_ALIASING, col)
        pw = txt.get_width() + 10
        ph = 18
        if px + pw > max_pill_x:
            break
        pill_rect = pygame.Rect(px, py, pw, ph)
        pill_bg = pygame.Surface((pw, ph), pygame.SRCALPHA)
        pill_bg.fill((16, 16, 22, 210))
        surface.blit(pill_bg, pill_rect.topleft)
        pygame.draw.rect(surface, col, pill_rect, 1)
        surface.blit(txt, txt.get_rect(center=pill_rect.center))
        px += pw + 4

    # 3. Hoverable / Pinnable Developer Guide Panel
    guide_rect = _draw_guide_panel(surface, mode=mode) if show_guide else None

    # 4. Floating action toast (always drawn on top; shifts clear of guide when open)
    now_ms = pygame.time.get_ticks()
    if _toast_text and now_ms < _toast_until_ms:
        toast_font = global_vars.get_font(16)
        t_surf = toast_font.render(_toast_text, TEXT_ANTI_ALIASING, _toast_color)
        tw, th = t_surf.get_width() + 26, t_surf.get_height() + 12
        t_rect = pygame.Rect(0, 0, tw, th)
        toast_y = 114 if mode == 'campaign' else 62
        t_rect.midtop = (width // 2, toast_y)
        if guide_rect is not None and t_rect.colliderect(guide_rect):
            shifted_x = guide_rect.right + 14
            if shifted_x + tw <= width - 14:
                t_rect.topleft = (shifted_x, toast_y)
            else:
                t_rect.midtop = (width // 2, min(height - th - 14, guide_rect.bottom + 10))
        surface.blit(_get_panel_bg((tw, th)), t_rect.topleft)
        pygame.draw.rect(surface, _toast_color, t_rect, 1)
        surface.blit(t_surf, t_surf.get_rect(center=t_rect.center))


def _draw_guide_panel(surface: pygame.Surface, mode: str = 'pvp'):
    title_font = global_vars.get_font(16)
    row_font = global_vars.get_font(12)
    note_font = global_vars.get_font(10)

    rows = _get_hotkey_rows(mode=mode)
    pad_x, pad_y = 16, 14
    key_col_w = 96
    status_col_w = 46
    row_h = 20

    title_surf = title_font.render("DEVELOPER MODE GUIDE", TEXT_ANTI_ALIASING, (255, 224, 110))
    pin_str = "[PINNED - F12]" if _guide_pinned else "[CLICK OR F12 TO PIN]"
    pin_surf = note_font.render(pin_str, TEXT_ANTI_ALIASING, (175, 195, 215))

    rendered_rows = []
    max_desc_w = 0
    for k_lbl, desc, state in rows:
        k_surf = row_font.render(k_lbl, TEXT_ANTI_ALIASING, (255, 215, 95))
        d_surf = row_font.render(desc, TEXT_ANTI_ALIASING, (232, 234, 238))
        max_desc_w = max(max_desc_w, d_surf.get_width())
        if state is True:
            s_surf = row_font.render("ON", TEXT_ANTI_ALIASING, (110, 245, 145))
        elif state is False:
            s_surf = row_font.render("OFF", TEXT_ANTI_ALIASING, (145, 145, 155))
        else:
            s_surf = None
        rendered_rows.append((k_surf, d_surf, s_surf, state))

    content_w = max(
        title_surf.get_width() + 18 + pin_surf.get_width(),
        key_col_w + 10 + max_desc_w + 14 + status_col_w,
    )
    content_h = (
        title_surf.get_height() + 8
        + 2 + 8
        + len(rendered_rows) * (row_h + 2)
    )
    panel_w = content_w + pad_x * 2
    panel_h = content_h + pad_y * 2

    sw, sh = surface.get_size()
    px = max(12, min(sw - panel_w - 12, DEV_BADGE_RECT.left))
    py = max(12, min(sh - panel_h - 12, DEV_BADGE_RECT.bottom + 6))

    surface.blit(_get_panel_bg((panel_w, panel_h)), (px, py))
    pygame.draw.rect(surface, (150, 128, 62), pygame.Rect(px, py, panel_w, panel_h), 2)

    y = py + pad_y
    surface.blit(title_surf, (px + pad_x, y))
    surface.blit(pin_surf, (px + panel_w - pad_x - pin_surf.get_width(), y + 4))
    y += title_surf.get_height() + 8

    pygame.draw.line(surface, (98, 84, 42), (px + pad_x, y), (px + panel_w - pad_x, y), 1)
    y += 9

    for k_surf, d_surf, s_surf, state in rendered_rows:
        row_rect = pygame.Rect(px + pad_x - 4, y, content_w + 8, row_h)
        if state is True:
            hl = pygame.Surface((row_rect.width, row_rect.height), pygame.SRCALPHA)
            hl.fill((95, 220, 125, 28))
            surface.blit(hl, row_rect.topleft)

        # Key pill
        k_box = pygame.Rect(px + pad_x, y + 1, key_col_w - 6, row_h - 2)
        pygame.draw.rect(surface, (30, 27, 20), k_box)
        pygame.draw.rect(surface, (118, 98, 48), k_box, 1)
        surface.blit(k_surf, k_surf.get_rect(center=k_box.center))

        # Description
        surface.blit(d_surf, (px + pad_x + key_col_w + 4, y + (row_h - d_surf.get_height()) // 2))

        # Live ON / OFF status
        if s_surf is not None:
            sx = px + panel_w - pad_x - s_surf.get_width()
            surface.blit(s_surf, (sx, y + (row_h - s_surf.get_height()) // 2))

        y += row_h + 2

    return pygame.Rect(px, py, panel_w, panel_h)


def draw_dev_settings_tooltip(surface: pygame.Surface, anchor_rect: pygame.Rect):
    """Draw an informative tooltip when hovering the Developer Mode toggle in Settings."""
    title_font = global_vars.get_font(16)
    body_font = global_vars.get_font(12)

    status_str = "ENABLED" if getattr(global_vars, 'DEV_MODE', False) else "DISABLED"
    status_col = (110, 245, 145) if getattr(global_vars, 'DEV_MODE', False) else (255, 140, 120)

    lines = [
        (title_font, f"DEVELOPER MODE ({status_str})", status_col),
        (body_font, "Adds an in-game DEV [?] hover guide & fast test keys:", (230, 232, 236)),
        (body_font, "- F1 / F2: Refresh CDs & No-Cooldown Mode", (255, 224, 130)),
        (body_font, "- F3 / F4: Full Heal, +50/-50 HP & Mana, Clear CC", (255, 224, 130)),
        (body_font, "- F5 - F8: Special Fill/Lock, Disable HP/Mana Regen", (255, 224, 130)),
        (body_font, "- F9 - F11: God Mode, Hitbox/Grid, Freeze Bot/Enemies", (255, 224, 130)),
        (body_font, "- BACKSPACE: Instant Reset / Clear Campaign Wave", (255, 224, 130)),
        (body_font, "Auto-disabled in LAN multiplayer. Safe to toggle mid-match.", (168, 196, 220)),
    ]

    pad_x, pad_y = 16, 14
    rendered = [f.render(txt, TEXT_ANTI_ALIASING, col) for f, txt, col in lines]
    panel_w = max(s.get_width() for s in rendered) + pad_x * 2
    panel_h = sum(s.get_height() + 5 for s in rendered) + pad_y * 2

    sw, sh = surface.get_size()
    x = max(14, min(sw - panel_w - 14, anchor_rect.centerx - panel_w // 2))
    y = anchor_rect.top - panel_h - 46
    if y < 14:
        y = anchor_rect.bottom + 14
    y = max(14, min(sh - panel_h - 14, y))

    surface.blit(_get_panel_bg((panel_w, panel_h)), (x, y))
    pygame.draw.rect(surface, (165, 138, 62), pygame.Rect(x, y, panel_w, panel_h), 2)

    cy = y + pad_y
    for surf in rendered:
        surface.blit(surf, (x + pad_x, cy))
        cy += surf.get_height() + 5
