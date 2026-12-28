"""
campaign_upgrades.py — Campaign Hero Upgrades, Item Forge scaling, and zero-overlap slot UI.

All UI geometry is strictly bounded for 1280x720 screens so dynamic item slots (1..10)
and upgrade panels never collide with the Hero Portrait, Item Picker, START LEVEL button,
Hero Selection Grid, or Top Center Boss/Wave HUD.
"""

import copy

import pygame

import campaign_level_data as cld
import global_vars
from global_vars import TEXT_ANTI_ALIASING, gold, white


# ──────────────────────────────────────────────────────────────────────────────
#  VERIFIED ZERO-OVERLAP LAYOUT CONSTANTS (1280 x 720)
# ──────────────────────────────────────────────────────────────────────────────
HERO_SELECT_UPGRADE_PANEL_RECT = pygame.Rect(572, 148, 684, 318)
HERO_SELECT_SLOT_TRAY_RECT = pygame.Rect(136, 584, 408, 128)
INGAME_ITEM_HUD_BOUNDS = pygame.Rect(130, 14, 254, 102)


def compute_hero_select_slot_rects(max_slots: int, tray_rect: pygame.Rect = None) -> list:
    """
    Compute non-overlapping slot Rects strictly inside `tray_rect` for `max_slots` (1..10).
    Uses 1 centered row for 1..5 slots, or 2 compact rows for 6..10 slots.
    """
    tray = tray_rect or HERO_SELECT_SLOT_TRAY_RECT
    n = max(1, min(10, int(max_slots or 4)))

    inner_x = tray.x + 8
    inner_w = tray.width - 16
    inner_y = tray.y + 22
    inner_h = tray.height - 26

    rects = []
    if n <= 5:
        slot_sz = 54
        gap = min(18, (inner_w - n * slot_sz) // max(1, n - 1)) if n > 1 else 0
        total_w = n * slot_sz + max(0, n - 1) * gap
        start_x = inner_x + (inner_w - total_w) // 2
        row_y = inner_y + (inner_h - slot_sz) // 2
        for i in range(n):
            rects.append(pygame.Rect(start_x + i * (slot_sz + gap), row_y, slot_sz, slot_sz))
        return rects

    cols = (n + 1) // 2
    slot_sz = 44
    h_gap = min(14, (inner_w - cols * slot_sz) // max(1, cols - 1))
    v_gap = 8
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
    Return center (x, y) coordinates for up to 10 equipped item icons in campaign_game() HUD.
    Every 25x25 icon + cooldown label stays strictly inside INGAME_ITEM_HUD_BOUNDS (130, 14, 254, 102).
    """
    n = max(0, min(10, int(item_count or 0)))
    centers = []
    if n <= 5:
        for i in range(n):
            centers.append((148 + i * 48, 88))
        return centers

    for i in range(n):
        row = i // 5
        col = i % 5
        cy = 44 if row == 0 else 94
        centers.append((148 + col * 48, cy))
    return centers


def get_hero_stat_definitions() -> list:
    """Return ordered list of hero upgrade stat configs from UPGRADES_CONFIG."""
    cfg = cld.UPGRADES_CONFIG or {}
    stats = cfg.get("hero_stats") or []
    return list(stats)


def get_item_forge_config() -> dict:
    """Return item forge scaling rules from UPGRADES_CONFIG."""
    cfg = cld.UPGRADES_CONFIG or {}
    forge = dict(cfg.get("item_forge") or {})
    forge.setdefault("bonus_scale_per_rank", 0.18)
    forge.setdefault("default_max_rank", 5)
    forge.setdefault("drawback_types", ["dmg_increase_per", "health_cost_per"])
    forge.setdefault("non_scaling_types", ["immortality", "spawn_flame", "disable_guard"])
    return forge


# ──────────────────────────────────────────────────────────────────────────────
#  ITEM FORGE SCALING
# ──────────────────────────────────────────────────────────────────────────────
def clone_and_upgrade_item(base_item, rank: int):
    """
    Clone `base_item` without mutating it and apply Item Forge `rank` (+0..+N).
    Only beneficial positive numeric bonuses scale; negative penalties and pure
    drawbacks (`dmg_increase_per`, `health_cost_per`) are never amplified.
    """
    r = max(0, int(rank or 0))
    cloned = copy.copy(base_item)
    base_name = getattr(base_item, "base_name", base_item.name)
    cloned.base_name = base_name
    cloned.upgrade_rank = r
    cloned.bonus_type = list(getattr(base_item, "bonus_type", ()))
    cloned.bonus_value = [float(v) for v in getattr(base_item, "bonus_value", ())]
    cloned.raw_data = copy.deepcopy(getattr(base_item, "raw_data", {}) or {})
    cloned._tooltip_bubble = None
    cloned._tooltip_cache_key = None

    if r > 0:
        f_cfg = get_item_forge_config()
        scale_per = float(f_cfg.get("bonus_scale_per_rank", 0.18))
        drawbacks = set(f_cfg.get("drawback_types") or ())
        non_scaling = set(f_cfg.get("non_scaling_types") or ())
        mult = 1.0 + r * scale_per

        scaled_vals = []
        for typ, val in zip(cloned.bonus_type, cloned.bonus_value):
            if val > 0.0 and typ not in drawbacks and typ not in non_scaling:
                scaled_vals.append(round(val * mult, 4))
            else:
                scaled_vals.append(val)
        cloned.bonus_value = scaled_vals
        cloned.name = f"{base_name} +{r}"
    else:
        cloned.name = base_name

    cloned.info = {t: v for t, v in zip(cloned.bonus_type, cloned.bonus_value)}
    if hasattr(cloned, "generate_display_info"):
        cloned.display_info = cloned.generate_display_info()
    return cloned


def summarize_item_forge_delta(base_item, rank: int) -> str:
    """Short preview text for the Item Forge card."""
    r = max(0, int(rank or 0))
    f_cfg = get_item_forge_config()
    scale_per = float(f_cfg.get("bonus_scale_per_rank", 0.18))
    if r == 0:
        return f"Next: +{int(round(scale_per * 100))}% stats"
    return f"+{int(round(r * scale_per * 100))}% positive stats"


# ──────────────────────────────────────────────────────────────────────────────
#  CAMPAIGN HERO STAT UPGRADE APPLICATION
# ──────────────────────────────────────────────────────────────────────────────
def apply_campaign_hero_upgrades(hero, hero_alloc: dict, level_bonuses: dict = None) -> dict:
    """
    Apply spent Hero Upgrade Points (and optional per-level `hero_stat_bonuses`)
    cleanly on top of `hero.apply_item_bonuses()`. Campaign-only; never called in PvP.
    """
    stat_defs = {entry["id"]: entry for entry in get_hero_stat_definitions() if isinstance(entry, dict) and entry.get("id")}
    agg = {}

    for stat_id, pts_raw in (hero_alloc or {}).items():
        sdef = stat_defs.get(stat_id)
        if not sdef:
            continue
        pts = max(0, min(int(sdef.get("max_rank", 15)), int(pts_raw or 0)))
        if pts <= 0:
            continue
        for k, v in (sdef.get("effects") or {}).items():
            agg[k] = agg.get(k, 0.0) + float(v) * pts

    for k, v in (level_bonuses or {}).items():
        try:
            agg[str(k)] = agg.get(str(k), 0.0) + float(v)
        except (TypeError, ValueError):
            pass

    if not agg:
        hero.campaign_upgrade_summary = {}
        return {}

    prev_max_hp = float(hero.max_health)
    was_full_hp = abs(hero.health - prev_max_hp) < 1e-6
    prev_max_mp = float(hero.max_mana)
    was_full_mp = abs(hero.mana - prev_max_mp) < 1e-6

    # HP flat & %
    hp_flat = agg.get("hp_flat", 0.0)
    hp_per = agg.get("hp_per", 0.0)
    if hp_flat != 0.0 or hp_per != 0.0:
        hero.max_health = max(1.0, (hero.max_health + hp_flat) * max(0.1, 1.0 + hp_per))

    # Basic attack flat & %
    atk_flat = agg.get("atk_flat", 0.0)
    atk_per = agg.get("atk_per", 0.0)
    if atk_flat != 0.0 or atk_per != 0.0:
        hero.basic_attack_damage = max(0.0, (hero.basic_attack_damage + atk_flat) * max(0.0, 1.0 + atk_per))
        if hasattr(hero, "arrow_stuck_damage"):
            hero.arrow_stuck_damage = max(0.0, (hero.basic_attack_damage * 0.3) - 0.05)

    # Spell Power (additive total scaling over existing spell_power)
    sp_add = agg.get("spell_power_per", 0.0)
    if sp_add != 0.0 and hasattr(hero, "_scale_spell_power"):
        old_sp = float(getattr(hero, "spell_power", 0.0) or 0.0)
        new_sp = old_sp + sp_add
        ratio = (1.0 + new_sp) / max(0.05, 1.0 + old_sp)
        hero.spell_power = new_sp
        hero._scale_spell_power(ratio)

    # Mana & Regen
    mp_flat = agg.get("mana_flat", 0.0)
    mp_per = agg.get("mana_per", 0.0)
    if mp_flat != 0.0 or mp_per != 0.0:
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
        hero.attack_speed = hero.calculate_effective_as()
        hero.basic_attack_cooldown = max(0.2, hero.calculate_basic_attack_interval())
        hero.basic_attack_animation_speed = max(20, hero.calculate_attack_animation_speed())
        hero.get_current_atk_speed = hero.basic_attack_animation_speed
        if len(getattr(hero, "attacks", [])) > 4:
            hero.attacks[4].cooldown = hero.basic_attack_cooldown
        if len(getattr(hero, "attacks_special", [])) > 4:
            hero.attacks_special[4].cooldown = hero.basic_attack_cooldown

    # Defense / DR (respect Campaign 55% ceiling)
    dr_add = agg.get("dmg_reduce_per", 0.0)
    if dr_add > 0.0:
        hero.damage_reduce = min(0.55, float(getattr(hero, "damage_reduce", 0.0)) + dr_add)

    # Special Gain & CDR (respect Campaign 50% CDR cap)
    sp_gain_add = agg.get("sp_increase_per", 0.0)
    if sp_gain_add != 0.0:
        hero.special_increase = float(getattr(hero, "special_increase", 0.0)) + sp_gain_add

    cdr_add = agg.get("cd_reduce_per", 0.0)
    if cdr_add > 0.0:
        prev_cdr = float(getattr(hero, "cd_reduce_effective", 0.0) or 0.0)
        new_cdr = max(prev_cdr, min(0.50, prev_cdr + cdr_add))
        if new_cdr > prev_cdr:
            cdr_ratio = (1.0 - new_cdr) / max(0.1, 1.0 - prev_cdr)
            hero.cd_reduce_effective = new_cdr
            skill_count = min(4, len(getattr(hero, "attacks", [])), len(getattr(hero, "attacks_special", [])))
            for i in range(skill_count):
                hero.attacks[i].cooldown = int(hero.attacks[i].cooldown * cdr_ratio)
                hero.attacks_special[i].cooldown = int(hero.attacks_special[i].cooldown * cdr_ratio)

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
#  CAMPAIGN HERO SELECT UPGRADES PANEL (Upper-Right Panel: 572, 148, 684, 318)
# ──────────────────────────────────────────────────────────────────────────────
class CampaignUpgradesPanel:
    """Interactive Campaign Upgrades widget (Hero Stats + Item Forge tabs)."""

    def __init__(self, hero_points: int = 0, item_points: int = 0,
                 max_item_rank: int = None, max_slots: int = 4,
                 initial_hero_alloc: dict = None, initial_item_alloc: dict = None):
        self.rect = HERO_SELECT_UPGRADE_PANEL_RECT.copy()
        self.hero_points_total = max(0, int(hero_points or 0))
        self.item_points_total = max(0, int(item_points or 0))
        forge_cfg = get_item_forge_config()
        self.max_item_rank = max(1, int(max_item_rank or forge_cfg.get("default_max_rank", 5)))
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

        # Interactive rects computed cleanly inside self.rect
        self.tab_hero_rect = pygame.Rect(self.rect.x + 10, self.rect.y + 8, 224, 28)
        self.tab_item_rect = pygame.Rect(self.rect.x + 242, self.rect.y + 8, 224, 28)
        self.reset_rect = pygame.Rect(self.rect.right - 92, self.rect.y + 8, 82, 28)

        self._hero_btn_rects = []  # [(stat_id, minus_rect, plus_rect, row_rect)]
        self._rebuild_hero_row_rects()
        self._item_btn_rects = []  # [(item_name, minus_rect, plus_rect, card_rect)]
        self._icon_cache = {}

    def _load_initial_allocations(self, hero_raw: dict, item_raw: dict):
        # Restore prior hero allocation up to current hero_points_total
        rem_h = self.hero_points_total
        max_by_id = {s["id"]: int(s.get("max_rank", 15)) for s in self.stat_defs}
        for sid, val in (hero_raw or {}).items():
            if sid in max_by_id and rem_h > 0:
                amt = max(0, min(int(val or 0), max_by_id[sid], rem_h))
                if amt > 0:
                    self.hero_alloc[sid] = amt
                    rem_h -= amt

        rem_i = self.item_points_total
        for iname, val in (item_raw or {}).items():
            if rem_i > 0:
                amt = max(0, min(int(val or 0), self.max_item_rank, rem_i))
                if amt > 0:
                    self.item_alloc[str(iname)] = amt
                    rem_i -= amt

    def _rebuild_hero_row_rects(self):
        self._hero_btn_rects = []
        top_y = self.rect.y + 44
        row_h = 34
        row_gap = 4
        row_w = self.rect.width - 20
        rx = self.rect.x + 10
        for idx, sdef in enumerate(self.stat_defs[:7]):
            ry = top_y + idx * (row_h + row_gap)
            row_rect = pygame.Rect(rx, ry, row_w, row_h)
            plus_rect = pygame.Rect(row_rect.right - 34, ry + 4, 26, 26)
            minus_rect = pygame.Rect(plus_rect.x - 32, ry + 4, 26, 26)
            self._hero_btn_rects.append((sdef["id"], minus_rect, plus_rect, row_rect))

    @property
    def hero_points_spent(self) -> int:
        return sum(self.hero_alloc.values())

    @property
    def hero_points_remaining(self) -> int:
        return max(0, self.hero_points_total - self.hero_points_spent)

    @property
    def item_points_spent(self) -> int:
        return sum(self.item_alloc.values())

    @property
    def item_points_remaining(self) -> int:
        return max(0, self.item_points_total - self.item_points_spent)

    def get_item_rank(self, item_name: str) -> int:
        return max(0, min(self.max_item_rank, int(self.item_alloc.get(item_name, 0) or 0)))

    def sync_equipped_items(self, equipped_items: list):
        """Drop ranks for any unequipped items and clamp spent points to budget."""
        equipped_names = {getattr(it, "base_name", it.name) for it in (equipped_items or [])}
        for name in list(self.item_alloc.keys()):
            if name not in equipped_names or self.item_alloc[name] <= 0:
                self.item_alloc.pop(name, None)

        # Ensure spent never exceeds item_points_total (if carried across levels)
        while self.item_points_spent > self.item_points_total and self.item_alloc:
            last_k = next(reversed(self.item_alloc))
            self.item_alloc[last_k] -= 1
            if self.item_alloc[last_k] <= 0:
                del self.item_alloc[last_k]

    def _compute_item_cards(self, equipped_items: list) -> list:
        cards = []
        top_y = self.rect.y + 46
        left_x = self.rect.x + 10
        col_w = 326
        col_gap = 12
        card_h = 48
        row_gap = 5
        for idx, item in enumerate((equipped_items or [])[:10]):
            col = idx % 2
            row = idx // 2
            cx = left_x + col * (col_w + col_gap)
            cy = top_y + row * (card_h + row_gap)
            card_rect = pygame.Rect(cx, cy, col_w, card_h)
            plus_rect = pygame.Rect(card_rect.right - 30, cy + 11, 24, 26)
            minus_rect = pygame.Rect(plus_rect.x - 28, cy + 11, 24, 26)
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
                max_r = int(stat_by_id[sid].get("max_rank", 15))
                if plus_r.collidepoint(pos):
                    if self.hero_points_remaining > 0 and cur < max_r:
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
                if self.item_points_remaining > 0 and cur < self.max_item_rank:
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

    def _draw_small_btn(self, surface: pygame.Surface, rect: pygame.Rect, label: str, enabled: bool, mouse_pos: tuple):
        hov = enabled and rect.collidepoint(mouse_pos)
        bg = (48, 56, 74) if hov else ((28, 34, 46) if enabled else (18, 20, 26))
        bd = (245, 205, 90) if hov else ((120, 145, 175) if enabled else (55, 58, 66))
        fg = (255, 232, 145) if enabled else (90, 95, 105)
        pygame.draw.rect(surface, bg, rect, border_radius=3)
        pygame.draw.rect(surface, bd, rect, 1, border_radius=3)
        txt = self._title_font.render(label, TEXT_ANTI_ALIASING, fg)
        surface.blit(txt, txt.get_rect(center=rect.center))

    def draw(self, surface: pygame.Surface, mouse_pos: tuple, equipped_items: list):
        self.sync_equipped_items(equipped_items)

        # Panel backdrop
        panel = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        panel.fill((14, 17, 25, 218))
        surface.blit(panel, self.rect.topleft)
        pygame.draw.rect(surface, (175, 142, 62), self.rect, 2, border_radius=6)

        # Tabs + Reset + Slot indicator
        for tab_id, rect, label, pts_rem, pts_tot, accent in (
            ("hero", self.tab_hero_rect, "HERO STATS", self.hero_points_remaining, self.hero_points_total, (110, 240, 165)),
            ("item", self.tab_item_rect, "ITEM FORGE", self.item_points_remaining, self.item_points_total, (110, 215, 255)),
        ):
            is_act = (self.active_tab == tab_id)
            is_hov = rect.collidepoint(mouse_pos)
            bg = (36, 42, 58) if is_act else ((26, 30, 42) if is_hov else (18, 21, 30))
            bd = accent if is_act else ((180, 175, 155) if is_hov else (72, 76, 88))
            pygame.draw.rect(surface, bg, rect, border_radius=4)
            pygame.draw.rect(surface, bd, rect, 2 if is_act else 1, border_radius=4)
            full_lbl = f"{label} [{pts_rem}/{pts_tot}]"
            ts = self._row_font.render(full_lbl, TEXT_ANTI_ALIASING, accent if is_act else (210, 214, 222))
            surface.blit(ts, ts.get_rect(center=rect.center))

        # Reset button
        can_reset = (self.hero_points_spent > 0) if self.active_tab == "hero" else (self.item_points_spent > 0)
        self._draw_small_btn(surface, self.reset_rect, "RESET", can_reset, mouse_pos)

        # Slots pill between Item tab and Reset button
        slots_str = f"SLOTS {len(equipped_items or [])}/{self.max_slots}"
        slots_s = self._small_font.render(slots_str, TEXT_ANTI_ALIASING, (255, 220, 120))
        slots_cx = (self.tab_item_rect.right + self.reset_rect.left) // 2
        surface.blit(slots_s, slots_s.get_rect(center=(slots_cx, self.reset_rect.centery)))

        pygame.draw.line(surface, (82, 74, 46), (self.rect.x + 10, self.rect.y + 40), (self.rect.right - 10, self.rect.y + 40), 1)

        if self.active_tab == "hero":
            stat_by_id = {s["id"]: s for s in self.stat_defs}
            for sid, minus_r, plus_r, row_r in self._hero_btn_rects:
                sdef = stat_by_id[sid]
                cur = int(self.hero_alloc.get(sid, 0))
                max_r = int(sdef.get("max_rank", 15))
                hov = row_r.collidepoint(mouse_pos)
                row_bg = (30, 36, 50) if cur > 0 else ((24, 28, 38) if hov else (19, 22, 31))
                pygame.draw.rect(surface, row_bg, row_r, border_radius=4)
                pygame.draw.rect(surface, (95, 130, 110) if cur > 0 else (52, 58, 72), row_r, 1, border_radius=4)

                name_s = self._row_font.render(sdef["label"], TEXT_ANTI_ALIASING, (240, 240, 245) if cur == 0 else (140, 250, 180))
                surface.blit(name_s, (row_r.x + 10, row_r.y + 9))

                desc_s = self._small_font.render(sdef.get("short_desc", ""), TEXT_ANTI_ALIASING, (170, 185, 205))
                surface.blit(desc_s, (row_r.x + 185, row_r.y + 11))

                rank_s = self._row_font.render(f"{cur}/{max_r}", TEXT_ANTI_ALIASING, gold if cur > 0 else (165, 170, 180))
                surface.blit(rank_s, rank_s.get_rect(midright=(minus_r.x - 12, row_r.centery)))

                self._draw_small_btn(surface, minus_r, "-", cur > 0, mouse_pos)
                self._draw_small_btn(surface, plus_r, "+", self.hero_points_remaining > 0 and cur < max_r, mouse_pos)
            return

        # Item Forge tab
        cards = self._compute_item_cards(equipped_items)
        if not cards:
            msg = self._row_font.render("Equip items from the left panel to upgrade them here.", TEXT_ANTI_ALIASING, (190, 195, 208))
            surface.blit(msg, msg.get_rect(center=(self.rect.centerx, self.rect.y + 165)))
            sub = self._small_font.render(
                f"Available Item Points: {self.item_points_remaining}   |   Max Forge Rank: +{self.max_item_rank}",
                TEXT_ANTI_ALIASING,
                (145, 220, 255),
            )
            surface.blit(sub, sub.get_rect(center=(self.rect.centerx, self.rect.y + 195)))
            return

        for item, minus_r, plus_r, card_r in cards:
            iname = getattr(item, "base_name", item.name)
            rank = self.get_item_rank(iname)
            hov = card_r.collidepoint(mouse_pos)
            c_bg = (30, 38, 54) if rank > 0 else ((24, 28, 40) if hov else (19, 22, 31))
            pygame.draw.rect(surface, c_bg, card_r, border_radius=4)
            pygame.draw.rect(surface, (235, 195, 85) if rank > 0 else (56, 62, 76), card_r, 1, border_radius=4)

            ic_surf = self._icon_cache.get(iname)
            if ic_surf is None and getattr(item, "image", None) is not None:
                ic_surf = pygame.transform.smoothscale(item.image, (34, 34))
                self._icon_cache[iname] = ic_surf
            if ic_surf is not None:
                surface.blit(ic_surf, (card_r.x + 7, card_r.y + 7))
                if hasattr(item, "get_border_color"):
                    pygame.draw.rect(surface, item.get_border_color(), pygame.Rect(card_r.x + 7, card_r.y + 7, 34, 34), 1)

            disp_name = f"{iname} +{rank}" if rank > 0 else iname
            if len(disp_name) > 22:
                disp_name = disp_name[:20] + ".."
            ns = self._row_font.render(disp_name, TEXT_ANTI_ALIASING, (255, 225, 120) if rank > 0 else white)
            surface.blit(ns, (card_r.x + 48, card_r.y + 7))

            delta_txt = summarize_item_forge_delta(item, rank) if rank < self.max_item_rank else f"MAX (+{rank})"
            ds = self._small_font.render(delta_txt, TEXT_ANTI_ALIASING, (135, 225, 255) if rank > 0 else (160, 170, 185))
            surface.blit(ds, (card_r.x + 48, card_r.y + 27))

            self._draw_small_btn(surface, minus_r, "-", rank > 0, mouse_pos)
            self._draw_small_btn(surface, plus_r, "+", self.item_points_remaining > 0 and rank < self.max_item_rank, mouse_pos)
