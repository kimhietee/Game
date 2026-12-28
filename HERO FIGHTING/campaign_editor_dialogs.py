"""
campaign_editor_dialogs.py — Reusable dialogs, hover tooltips, arena templates,
40-level Campaign Browser, and live Registry Studio for Campaign Level Editor.

Pure Python + Tkinter + Pillow + `campaign_level_data` (ZERO Pygame imports).
"""

import copy
import json
import os
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import campaign_level_data as cld
from path_helper import resource_path

try:
    from PIL import Image, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


# ──────────────────────────────────────────────────────────────────────────────
#  DARK STUDIO THEME CONSTANTS (Shared with campaign_level_editor.py)
# ──────────────────────────────────────────────────────────────────────────────
BG_DARK = "#141821"
BG_PANEL = "#1b212d"
BG_CARD = "#232b3a"
BG_INPUT = "#10141c"
BORDER_CLR = "#333f54"
TEXT_MAIN = "#e8edf5"
TEXT_MUTED = "#94a3b8"
ACCENT_GOLD = "#f5c542"
ACCENT_CYAN = "#4cc9f0"
ACCENT_GREEN = "#52d681"
ACCENT_RED = "#ef5350"
ACCENT_ORANGE = "#fb923c"
ACCENT_PURPLE = "#c084fc"


def _rgb_to_hex(rgb) -> str:
    r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


# ──────────────────────────────────────────────────────────────────────────────
#  HOVER TOOLTIP WIDGET
# ──────────────────────────────────────────────────────────────────────────────
class ToolTip:
    """Dark/gold hover tooltip for Tkinter/ttk controls with automatic screen clamping."""

    def __init__(self, widget, title: str, body: str, shortcut: str = None, delay_ms: int = 350):
        self.widget = widget
        self.title = str(title or "")
        self.body = str(body or "")
        self.shortcut = str(shortcut) if shortcut else None
        self.delay_ms = max(80, int(delay_ms))
        self._after_id = None
        self._tip_win = None
        self._last_rx = None
        self._last_ry = None

        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Motion>", self._on_motion, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        widget.bind("<ButtonPress>", self._on_leave, add="+")
        widget.bind("<Destroy>", self._on_destroy, add="+")

    def _on_enter(self, event):
        self._last_rx = getattr(event, "x_root", None)
        self._last_ry = getattr(event, "y_root", None)
        self._cancel_timer()
        try:
            self._after_id = self.widget.after(self.delay_ms, self.show)
        except tk.TclError:
            pass

    def _on_motion(self, event):
        self._last_rx = getattr(event, "x_root", None)
        self._last_ry = getattr(event, "y_root", None)

    def _on_leave(self, _event=None):
        self._cancel_timer()
        self.hide()

    def _on_destroy(self, _event=None):
        self._cancel_timer()
        self.hide()

    def _cancel_timer(self):
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def show(self):
        self._after_id = None
        if self._tip_win is not None:
            return
        try:
            if not self.widget.winfo_exists() or not self.widget.winfo_viewable():
                return
        except tk.TclError:
            return

        tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        try:
            tw.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        tw.configure(bg=ACCENT_GOLD)

        inner = tk.Frame(tw, bg="#111621", padx=9, pady=6)
        inner.pack(padx=1, pady=1)

        if self.title or self.shortcut:
            hdr = tk.Frame(inner, bg="#111621")
            hdr.pack(fill=tk.X)
            if self.title:
                tk.Label(
                    hdr, text=self.title, bg="#111621", fg=ACCENT_GOLD,
                    font=("Segoe UI", 8, "bold"), anchor="w",
                ).pack(side=tk.LEFT)
            if self.shortcut:
                tk.Label(
                    hdr, text=f"[{self.shortcut}]", bg="#263147", fg=ACCENT_CYAN,
                    font=("Consolas", 7, "bold"), padx=4, pady=1,
                ).pack(side=tk.RIGHT, padx=(8, 0))

        if self.body:
            tk.Label(
                inner, text=self.body, bg="#111621", fg=TEXT_MAIN,
                font=("Segoe UI", 8), justify=tk.LEFT, wraplength=290, anchor="w",
            ).pack(fill=tk.X, pady=(3 if (self.title or self.shortcut) else 0, 0))

        tw.update_idletasks()
        w_req = tw.winfo_reqwidth()
        h_req = tw.winfo_reqheight()
        sw = tw.winfo_screenwidth()
        sh = tw.winfo_screenheight()

        if self._last_rx is not None and self._last_ry is not None:
            px = self._last_rx + 14
            py = self._last_ry + 18
        else:
            px = self.widget.winfo_rootx() + 12
            py = self.widget.winfo_rooty() + self.widget.winfo_height() + 6

        if px + w_req > sw - 8:
            px = max(8, sw - w_req - 8)
        if py + h_req > sh - 8:
            py = max(8, (self._last_ry or self.widget.winfo_rooty()) - h_req - 12)

        tw.wm_geometry(f"+{int(px)}+{int(py)}")
        self._tip_win = tw

    def hide(self):
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except Exception:
                pass
            self._tip_win = None


def attach_tooltip(widget, title: str, body: str, shortcut: str = None):
    """Attach a hover tooltip to `widget` cleanly without disturbing existing bindings."""
    if widget is None:
        return None
    tip = ToolTip(widget, title=title, body=body, shortcut=shortcut)
    widget._editor_tooltip = tip
    return tip


# ──────────────────────────────────────────────────────────────────────────────
#  ARENA TEMPLATES
# ──────────────────────────────────────────────────────────────────────────────
ARENA_TEMPLATES = (
    ("flat_duel", "Flat Duel Arena (1280px)", "Clean ground floor with no obstacles"),
    ("tiered_stone", "Classic Tiered Ledges (1280px)", "3 symmetrical pass-through stone ledges"),
    ("symmetrical_towers", "Dual Towers & High Bridge (1280px)", "Flank ledges, mid bridge, top lookout"),
    ("moving_bridge", "Gliding Sky Bridge (1280px)", "Outer perches with moving center platform"),
    ("bouncy_sky", "Bouncy Aerial Coliseum (1280px)", "Launch pads into high air platforms"),
    ("wide_gauntlet", "Wide Scrolling Gauntlet (2560px)", "Long 2x wide scrolling parallax battlefield"),
)


def build_arena_template(template_id: str, arena_width: int = None, ground_y: int = cld.GROUND_Y) -> dict:
    """Return {'arena_width': int, 'platforms': [...], 'hero_spawn': {'x': int, 'y': int}}."""
    tid = str(template_id or "tiered_stone")
    gy = int(ground_y)

    if tid == "wide_gauntlet":
        aw = max(2560, int(arena_width or 2560))
        plats = [
            cld.make_platform_preset("pass_through", x=300, y=gy - 96),
            cld.make_platform_preset("solid", x=680, y=gy - 110),
            cld.make_platform_preset("bouncy", x=1060, y=gy - 85),
            cld.make_platform_preset("moving", x=1260, y=gy - 180),
            cld.make_platform_preset("pass_through", x=1720, y=gy - 110),
            cld.make_platform_preset("breakable", x=2040, y=gy - 155),
            cld.make_platform_preset("pass_through", x=2240, y=gy - 96),
        ]
        plats[3]["move_path"] = [[1260, gy - 180], [1540, gy - 180]]
        return {
            "arena_width": aw,
            "platforms": plats,
            "hero_spawn": {"x": 220, "y": gy},
        }

    aw = max(cld.ARENA_WIDTH, int(arena_width or cld.ARENA_WIDTH))
    if tid == "flat_duel":
        return {"arena_width": aw, "platforms": [], "hero_spawn": {"x": int(aw * 0.25), "y": gy}}

    if tid == "symmetrical_towers":
        plats = [
            cld.make_default_platform(x=130, y=gy - 95, width=210, height=18, platform_type="pass_through"),
            cld.make_default_platform(x=aw - 340, y=gy - 95, width=210, height=18, platform_type="pass_through"),
            cld.make_default_platform(x=240, y=gy - 185, width=180, height=18, platform_type="pass_through"),
            cld.make_default_platform(x=aw - 420, y=gy - 185, width=180, height=18, platform_type="pass_through"),
            cld.make_default_platform(x=(aw - 300) // 2, y=gy - 140, width=300, height=20, platform_type="solid"),
        ]
        return {"arena_width": aw, "platforms": plats, "hero_spawn": {"x": int(aw * 0.25), "y": gy}}

    if tid == "moving_bridge":
        plats = [
            cld.make_default_platform(x=170, y=gy - 98, width=210, height=18, platform_type="pass_through"),
            cld.make_default_platform(x=aw - 380, y=gy - 98, width=210, height=18, platform_type="pass_through"),
            cld.make_platform_preset("moving", x=395, y=gy - 175),
        ]
        plats[2]["move_path"] = [[395, gy - 175], [aw - 605, gy - 175]]
        return {"arena_width": aw, "platforms": plats, "hero_spawn": {"x": int(aw * 0.25), "y": gy}}

    if tid == "bouncy_sky":
        plats = [
            cld.make_platform_preset("bouncy", x=220, y=gy - 70),
            cld.make_platform_preset("bouncy", x=aw - 380, y=gy - 70),
            cld.make_default_platform(x=(aw - 320) // 2, y=gy - 220, width=320, height=18, platform_type="pass_through"),
            cld.make_default_platform(x=(aw - 240) // 2, y=gy - 115, width=240, height=18, platform_type="pass_through"),
        ]
        return {"arena_width": aw, "platforms": plats, "hero_spawn": {"x": int(aw * 0.25), "y": gy}}

    # Default: tiered_stone
    plats = [
        cld.make_default_platform(x=245, y=gy - 95, width=230, height=18, platform_type="pass_through"),
        cld.make_default_platform(x=aw - 475, y=gy - 95, width=230, height=18, platform_type="pass_through"),
        cld.make_default_platform(x=(aw - 280) // 2, y=gy - 170, width=280, height=18, platform_type="pass_through"),
    ]
    return {"arena_width": aw, "platforms": plats, "hero_spawn": {"x": int(aw * 0.25), "y": gy}}


# ──────────────────────────────────────────────────────────────────────────────
#  ABILITY MULTI-SELECT PICKER (Enemy Inspector)
# ──────────────────────────────────────────────────────────────────────────────
class AbilityPickerDialog(tk.Toplevel):
    """Modal picker to assign custom fixed abilities from campaign_abilities.json."""

    def __init__(self, parent, current_abilities, default_abilities, on_apply):
        super().__init__(parent)
        self.title("Select Enemy Fixed Abilities")
        self.geometry("460x480")
        self.configure(bg=BG_DARK)
        self.transient(parent)
        self.on_apply = on_apply

        self.use_default_var = tk.BooleanVar(value=(current_abilities is None))
        active_set = set(default_abilities or ()) if current_abilities is None else {
            (a if isinstance(a, str) else str(a.get("id", ""))) for a in (current_abilities or [])
        }

        hdr = tk.Frame(self, bg=BG_PANEL, padx=12, pady=10)
        hdr.pack(fill=tk.X)
        tk.Checkbutton(
            hdr,
            text=f"Use Enemy Default Abilities ({', '.join(default_abilities) or 'None'})",
            variable=self.use_default_var,
            command=self._toggle_state,
            bg=BG_PANEL, fg=ACCENT_GOLD, selectcolor=BG_INPUT,
            activebackground=BG_PANEL, font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w")

        body = tk.Frame(self, bg=BG_DARK, padx=12, pady=8)
        body.pack(fill=tk.BOTH, expand=True)

        self.vars = {}
        self.checks = []
        for ab_id, ab in cld.ABILITY_CATALOG.items():
            var = tk.BooleanVar(value=(ab_id in active_set))
            self.vars[ab_id] = var
            row = tk.Frame(body, bg=BG_CARD, highlightthickness=1, highlightbackground=BORDER_CLR)
            row.pack(fill=tk.X, pady=2)
            cb = tk.Checkbutton(
                row, text=f"{ab.get('name', ab_id)}  [{ab.get('kind', '')}]",
                variable=var, bg=BG_CARD, fg=TEXT_MAIN, selectcolor=BG_INPUT,
                activebackground=BG_CARD, font=("Segoe UI", 8, "bold"),
            )
            cb.pack(side=tk.LEFT, padx=6, pady=4)
            self.checks.append(cb)
            tk.Label(
                row,
                text=f"CD:{ab.get('cooldown_ms', 0)}ms  DMG:{ab.get('damage', 0)}",
                bg=BG_CARD, fg=TEXT_MUTED, font=("Consolas", 8),
            ).pack(side=tk.RIGHT, padx=8)

        btns = tk.Frame(self, bg=BG_PANEL, padx=12, pady=10)
        btns.pack(fill=tk.X)
        tk.Button(
            btns, text="Apply", command=self._apply, bg="#1f6f43", fg="#ffffff",
            relief=tk.FLAT, padx=14, pady=5, font=("Segoe UI", 9, "bold"), cursor="hand2",
        ).pack(side=tk.RIGHT, padx=4)
        tk.Button(
            btns, text="Cancel", command=self.destroy, bg=BG_CARD, fg=TEXT_MAIN,
            relief=tk.FLAT, padx=12, pady=5, font=("Segoe UI", 9), cursor="hand2",
        ).pack(side=tk.RIGHT, padx=4)

        self._toggle_state()

    def _toggle_state(self):
        state = tk.DISABLED if self.use_default_var.get() else tk.NORMAL
        for cb in self.checks:
            cb.config(state=state)

    def _apply(self):
        if self.use_default_var.get():
            self.on_apply(None)
        else:
            chosen = [ab_id for ab_id, var in self.vars.items() if var.get()]
            self.on_apply(chosen)
        self.destroy()


# ──────────────────────────────────────────────────────────────────────────────
#  40-LEVEL CAMPAIGN BROWSER (Page 1: 1-20, Page 2: 21-40)
# ──────────────────────────────────────────────────────────────────────────────
class CampaignBrowserDialog(tk.Toplevel):
    """Visual 5x4 grid browser for all 40 Campaign stages across 2 pages."""

    def __init__(self, parent, on_open_level, on_save_to_slot, current_level_data: dict):
        super().__init__(parent)
        self.title("Campaign Level Browser — 40 Stages (2 Pages x 20)")
        self.geometry("940x620")
        self.minsize(820, 540)
        self.configure(bg=BG_DARK)
        self.transient(parent)

        self.on_open_level = on_open_level
        self.on_save_to_slot = on_save_to_slot
        self.current_level_data = current_level_data
        self.page = 0  # 0 = 1..20, 1 = 21..40
        self.selected_slot = max(1, min(40, int((current_level_data or {}).get("id", 1) or 1)))
        if self.selected_slot > 20:
            self.page = 1

        self._levels_map = {}
        self._cards = {}

        self._build_ui()
        self.refresh()

    def _build_ui(self):
        top = tk.Frame(self, bg=BG_PANEL, padx=12, pady=8, highlightthickness=1, highlightbackground=BORDER_CLR)
        top.pack(fill=tk.X)

        tk.Label(top, text="CAMPAIGN LEVEL BROWSER", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)

        self.btn_p1 = tk.Button(
            top, text="Page 1 (Levels 1-20)", command=lambda: self._set_page(0),
            relief=tk.FLAT, padx=10, pady=4, font=("Segoe UI", 8, "bold"), cursor="hand2",
        )
        self.btn_p1.pack(side=tk.LEFT, padx=(16, 4))
        self.btn_p2 = tk.Button(
            top, text="Page 2 (Levels 21-40)", command=lambda: self._set_page(1),
            relief=tk.FLAT, padx=10, pady=4, font=("Segoe UI", 8, "bold"), cursor="hand2",
        )
        self.btn_p2.pack(side=tk.LEFT, padx=4)

        self.summary_lbl = tk.Label(top, text="", bg=BG_PANEL, fg=ACCENT_CYAN, font=("Consolas", 9))
        self.summary_lbl.pack(side=tk.RIGHT)

        self.grid_frame = tk.Frame(self, bg=BG_DARK, padx=12, pady=10)
        self.grid_frame.pack(fill=tk.BOTH, expand=True)
        for c in range(5):
            self.grid_frame.columnconfigure(c, weight=1, uniform="slot_col")
        for r in range(4):
            self.grid_frame.rowconfigure(r, weight=1, uniform="slot_row")

        bot = tk.Frame(self, bg=BG_PANEL, padx=12, pady=9, highlightthickness=1, highlightbackground=BORDER_CLR)
        bot.pack(fill=tk.X)

        self.sel_info_var = tk.StringVar(value="")
        tk.Label(bot, textvariable=self.sel_info_var, bg=BG_PANEL, fg=TEXT_MAIN, font=("Consolas", 8), anchor="w").pack(side=tk.LEFT)

        for lbl, bg, cmd in [
            ("Close", BG_CARD, self.destroy),
            ("Delete JSON", "#5e2226", self._delete_slot),
            ("Create Blank Here", "#333d52", self._create_blank_here),
            ("Save Current Here", "#2b523b", self._save_current_here),
            ("Load Selected", "#284c72", self._open_selected),
        ]:
            tk.Button(
                bot, text=lbl, command=cmd, bg=bg, fg="#ffffff",
                relief=tk.FLAT, padx=10, pady=5, font=("Segoe UI", 8, "bold"), cursor="hand2",
            ).pack(side=tk.RIGHT, padx=3)

    def _set_page(self, p: int):
        self.page = 0 if p <= 0 else 1
        self.refresh()

    def refresh(self):
        custom = cld.discover_custom_levels()
        self._levels_map = {}
        for lid in (1, 2):
            self._levels_map[lid] = cld.get_builtin_level_dict(lid)
        for lid, lvl in custom.items():
            self._levels_map[int(lid)] = lvl

        custom_count = len([lid for lid in custom if 1 <= lid <= 40])
        self.summary_lbl.config(text=f"JSON Levels: {custom_count}/40  |  Dir: {cld.CAMPAIGN_LEVELS_DIR}/")

        self.btn_p1.config(bg="#2d4b73" if self.page == 0 else BG_CARD, fg=ACCENT_GOLD if self.page == 0 else TEXT_MUTED)
        self.btn_p2.config(bg="#2d4b73" if self.page == 1 else BG_CARD, fg=ACCENT_GOLD if self.page == 1 else TEXT_MUTED)

        for w in self.grid_frame.winfo_children():
            w.destroy()
        self._cards.clear()

        start_id = 1 if self.page == 0 else 21
        for idx in range(20):
            lid = start_id + idx
            r, c = idx // 5, idx % 5
            is_custom = lid in custom
            lvl = self._levels_map.get(lid)
            is_selected = (lid == self.selected_slot)

            card = tk.Frame(
                self.grid_frame,
                bg="#283448" if is_selected else (BG_CARD if lvl else "#181d27"),
                highlightthickness=2 if is_selected else 1,
                highlightbackground=ACCENT_GOLD if is_selected else ("#3d6c53" if is_custom else BORDER_CLR),
                padx=7, pady=6, cursor="hand2",
            )
            card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            self._cards[lid] = card

            top_r = tk.Frame(card, bg=card["bg"])
            top_r.pack(fill=tk.X)
            tk.Label(top_r, text=f"#{lid}", bg=card["bg"], fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(side=tk.LEFT)

            if is_custom:
                tag_txt, tag_col = "JSON", ACCENT_GREEN
            elif lvl is not None:
                tag_txt, tag_col = "BUILT-IN", ACCENT_CYAN
            else:
                tag_txt, tag_col = "EMPTY", TEXT_MUTED
            tk.Label(top_r, text=tag_txt, bg=card["bg"], fg=tag_col, font=("Consolas", 7, "bold")).pack(side=tk.RIGHT)

            if lvl and (lvl.get("is_boss") or lid % 20 == 0):
                tk.Label(top_r, text="BOSS", bg="#5e1f26", fg="#ffd090", font=("Consolas", 7, "bold"), padx=3).pack(side=tk.RIGHT, padx=3)
            if lvl and int(lvl.get("arena_width", cld.ARENA_WIDTH) or cld.ARENA_WIDTH) > cld.ARENA_WIDTH:
                tk.Label(top_r, text="WIDE", bg="#1f495e", fg="#9be8ff", font=("Consolas", 7, "bold"), padx=3).pack(side=tk.RIGHT, padx=2)

            if lvl:
                sname = str(lvl.get("short_name", f"LEVEL {lid}"))[:20]
                waves_n = len(lvl.get("waves") or [])
                en_n = sum(len(w.get("enemies") or []) for w in (lvl.get("waves") or []))
                cum = cld.compute_cumulative_upgrade_points(lid, self._levels_map)
                slots_n = int(lvl.get("max_item_slots", 4) or 4)
                meta = f"{waves_n}W / {en_n}E  |  {slots_n} Slots\nH:{cum['hero_points']} I:{cum['item_points']} pts"
            else:
                sname = "(Empty Slot)"
                meta = "Double-click to create"

            tk.Label(card, text=sname, bg=card["bg"], fg=TEXT_MAIN if lvl else TEXT_MUTED, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, pady=(4, 2))
            tk.Label(card, text=meta, bg=card["bg"], fg=TEXT_MUTED, font=("Consolas", 7), justify=tk.LEFT, anchor="w").pack(fill=tk.X)

            for w in [card] + list(card.winfo_children()) + list(top_r.winfo_children()):
                w.bind("<Button-1>", lambda _e, slot=lid: self._select_slot(slot))
                w.bind("<Double-Button-1>", lambda _e, slot=lid: (self._select_slot(slot), self._open_selected()))

        self._update_sel_info()

    def _select_slot(self, lid: int):
        self.selected_slot = lid
        self.refresh()

    def _update_sel_info(self):
        lid = self.selected_slot
        lvl = self._levels_map.get(lid)
        if lvl:
            aw = int(lvl.get("arena_width", cld.ARENA_WIDTH) or cld.ARENA_WIDTH)
            bg = lvl.get("bg_attr", "waterfall_bg")
            self.sel_info_var.set(f"Slot #{lid}: {lvl.get('title', '')} | BG: {bg} | Width: {aw}px")
        else:
            self.sel_info_var.set(f"Slot #{lid}: Empty — Click 'Load Selected' or 'Save Current Here' to populate.")

    def _open_selected(self):
        lid = self.selected_slot
        json_path = os.path.join(cld.get_campaign_levels_dir(), cld.default_level_filename(lid))
        if os.path.isfile(json_path):
            self.on_open_level(file_path=json_path, level_data=None)
        elif lid in (1, 2):
            self.on_open_level(file_path=None, level_data=cld.get_builtin_level_dict(lid))
        else:
            self.on_open_level(file_path=None, level_data=cld.make_blank_level(level_id=lid))
        self.destroy()

    def _save_current_here(self):
        lid = self.selected_slot
        self.on_save_to_slot(lid)
        self.refresh()

    def _create_blank_here(self):
        lid = self.selected_slot
        json_path = os.path.join(cld.get_campaign_levels_dir(), cld.default_level_filename(lid))
        if os.path.isfile(json_path) and not messagebox.askyesno("Overwrite Slot?", f"Overwrite existing level_{lid}.json with a blank starter level?", parent=self):
            return
        blank = cld.make_blank_level(level_id=lid)
        cld.save_level_to_json(blank, json_path)
        self.on_open_level(file_path=json_path, level_data=None)
        self.refresh()

    def _delete_slot(self):
        lid = self.selected_slot
        json_path = os.path.join(cld.get_campaign_levels_dir(), cld.default_level_filename(lid))
        if not os.path.isfile(json_path):
            messagebox.showinfo("No JSON File", f"Slot #{lid} has no custom JSON in campaign_levels/.", parent=self)
            return
        if messagebox.askyesno("Delete Level JSON?", f"Delete '{os.path.basename(json_path)}'?", parent=self):
            try:
                os.remove(json_path)
            except OSError as exc:
                messagebox.showerror("Delete Error", str(exc), parent=self)
            self.refresh()


# ──────────────────────────────────────────────────────────────────────────────
#  REGISTRY STUDIO DIALOG (Enemies / Abilities / Backgrounds / Upgrades)
# ──────────────────────────────────────────────────────────────────────────────
class RegistryStudioDialog(tk.Toplevel):
    """Live editor for campaign_enemies.json, campaign_abilities.json, campaign_backgrounds.json, campaign_upgrades_config.json."""

    def __init__(self, parent, on_registries_changed, initial_tab: int = 0):
        super().__init__(parent)
        self.title("Campaign Registry Studio — Enemies, Abilities, Backgrounds & Upgrades")
        self.geometry("1000x680")
        self.minsize(860, 560)
        self.configure(bg=BG_DARK)
        self.transient(parent)
        self.on_registries_changed = on_registries_changed

        cld.reload_registries()
        self.enemies = copy.deepcopy(dict(cld.ENEMY_CATALOG))
        self.abilities = copy.deepcopy(dict(cld.ABILITY_CATALOG))
        self.backgrounds = copy.deepcopy(dict(cld.BACKGROUND_CATALOG))
        self.upgrades = copy.deepcopy(dict(cld.UPGRADES_CONFIG))

        self._cur_enemy_id = None
        self._cur_ab_id = None
        self._cur_bg_id = None
        self._cur_stat_idx = None
        self._bg_preview_tk = None

        self._build_ui(initial_tab)

    def _build_ui(self, initial_tab: int):
        nb = ttk.Notebook(self)
        self.nb = nb
        nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=(8, 4))

        self.tab_enemies = tk.Frame(nb, bg=BG_PANEL)
        self.tab_abilities = tk.Frame(nb, bg=BG_PANEL)
        self.tab_bgs = tk.Frame(nb, bg=BG_PANEL)
        self.tab_upgrades = tk.Frame(nb, bg=BG_PANEL)

        nb.add(self.tab_enemies, text="Enemies Registry")
        nb.add(self.tab_abilities, text="Abilities Registry")
        nb.add(self.tab_bgs, text="Backgrounds Registry")
        nb.add(self.tab_upgrades, text="Upgrades Config")
        if 0 <= initial_tab < 4:
            nb.select(initial_tab)

        self.status_var = tk.StringVar(value="Edit values on any tab and click its Save button to write JSON & reload editor.")
        bot = tk.Frame(self, bg=BG_CARD, padx=10, pady=6)
        bot.pack(fill=tk.X)
        tk.Label(bot, textvariable=self.status_var, bg=BG_CARD, fg=ACCENT_CYAN, font=("Consolas", 8), anchor="w").pack(side=tk.LEFT)
        tk.Button(bot, text="Close", command=self.destroy, bg=BG_PANEL, fg=TEXT_MAIN, relief=tk.FLAT, padx=14, pady=3, font=("Segoe UI", 8, "bold")).pack(side=tk.RIGHT)

        self._build_enemies_tab(self.tab_enemies)
        self._build_abilities_tab(self.tab_abilities)
        self._build_bgs_tab(self.tab_bgs)
        self._build_upgrades_tab(self.tab_upgrades)

    def _make_split(self, parent, search_var=None):
        left = tk.Frame(parent, bg=BG_PANEL, width=250, padx=8, pady=8)
        left.pack(side=tk.LEFT, fill=tk.Y)
        left.pack_propagate(False)
        if search_var is not None:
            tk.Entry(left, textvariable=search_var, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT).pack(fill=tk.X, pady=(0, 6))
        lb = tk.Listbox(left, bg=BG_INPUT, fg=TEXT_MAIN, selectbackground="#2d4b73", relief=tk.FLAT, font=("Consolas", 9), exportselection=False)
        lb.pack(fill=tk.BOTH, expand=True)
        btn_row = tk.Frame(left, bg=BG_PANEL)
        btn_row.pack(fill=tk.X, pady=(6, 0))

        right_outer = tk.Frame(parent, bg=BG_PANEL, padx=8, pady=8)
        right_outer.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        cvs = tk.Canvas(right_outer, bg=BG_PANEL, highlightthickness=0)
        sb = ttk.Scrollbar(right_outer, orient=tk.VERTICAL, command=cvs.yview)
        right = tk.Frame(cvs, bg=BG_PANEL)
        wid = cvs.create_window((0, 0), window=right, anchor="nw")
        cvs.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        cvs.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        right.bind("<Configure>", lambda _e: (cvs.configure(scrollregion=cvs.bbox("all")), cvs.itemconfigure(wid, width=cvs.winfo_width())))
        cvs.bind("<Configure>", lambda e: cvs.itemconfigure(wid, width=e.width))
        return lb, btn_row, right

    # ── TAB 1: ENEMIES ──
    def _build_enemies_tab(self, parent):
        self._en_search_var = tk.StringVar()
        lb, btns, form = self._make_split(parent, self._en_search_var)
        self._en_lb = lb
        self._en_search_var.trace_add("write", lambda *_: self._refresh_enemy_list())
        lb.bind("<<ListboxSelect>>", lambda _e: self._load_enemy_into_form())

        tk.Button(btns, text="+ Clone", command=self._clone_enemy, bg="#284c72", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(btns, text="Delete", command=self._delete_enemy, bg="#6e2323", fg="#ffd0d0", relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(btns, text="Save JSON", command=self._save_enemies, bg="#1f6f43", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

        self._en_vars = {
            "id": tk.StringVar(), "name": tk.StringVar(), "role": tk.StringVar(),
            "max_health": tk.DoubleVar(), "health_regen": tk.DoubleVar(), "attack_damage": tk.DoubleVar(),
            "speed_mult": tk.DoubleVar(), "attack_range": tk.IntVar(), "preferred_min_range": tk.IntVar(),
            "attack_cooldown": tk.IntVar(), "animation_speed": tk.IntVar(),
            "sprite_scale": tk.DoubleVar(), "feet_offset": tk.IntVar(),
            "ai_profile": tk.StringVar(), "attack_style": tk.StringVar(), "projectile_speed": tk.DoubleVar(),
            "faces_left": tk.BooleanVar(), "is_boss_default": tk.BooleanVar(), "tint_hex": tk.StringVar(),
        }
        self._en_ab_vars = {ab_id: tk.BooleanVar() for ab_id in self.abilities}

        def frow(lbl, widget_fn):
            f = tk.Frame(form, bg=BG_PANEL)
            f.pack(fill=tk.X, pady=2)
            tk.Label(f, text=lbl, bg=BG_PANEL, fg=TEXT_MUTED, width=18, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            w = widget_fn(f)
            w.pack(side=tk.RIGHT, fill=tk.X, expand=True)

        frow("Enemy ID:", lambda r: tk.Entry(r, textvariable=self._en_vars["id"], state="readonly", bg=BG_INPUT, fg=ACCENT_GOLD, relief=tk.FLAT))
        frow("Display Name:", lambda r: tk.Entry(r, textvariable=self._en_vars["name"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Role Label:", lambda r: tk.Entry(r, textvariable=self._en_vars["role"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Max Health:", lambda r: tk.Spinbox(r, from_=1, to=99999, increment=5, textvariable=self._en_vars["max_health"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("HP Regen /s:", lambda r: tk.Spinbox(r, from_=0, to=200, increment=0.2, textvariable=self._en_vars["health_regen"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Attack Damage:", lambda r: tk.Spinbox(r, from_=0.5, to=5000, increment=0.5, textvariable=self._en_vars["attack_damage"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Speed Multiplier:", lambda r: tk.Spinbox(r, from_=0.1, to=3.0, increment=0.05, textvariable=self._en_vars["speed_mult"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Attack Range (px):", lambda r: tk.Spinbox(r, from_=20, to=900, increment=5, textvariable=self._en_vars["attack_range"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Preferred Min Range:", lambda r: tk.Spinbox(r, from_=0, to=600, increment=10, textvariable=self._en_vars["preferred_min_range"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Attack Cooldown (ms):", lambda r: tk.Spinbox(r, from_=250, to=10000, increment=50, textvariable=self._en_vars["attack_cooldown"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Anim Frame (ms):", lambda r: tk.Spinbox(r, from_=30, to=500, increment=5, textvariable=self._en_vars["animation_speed"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Sprite Scale:", lambda r: tk.Spinbox(r, from_=0.2, to=6.0, increment=0.05, textvariable=self._en_vars["sprite_scale"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Feet Offset (px):", lambda r: tk.Spinbox(r, from_=-60, to=120, increment=1, textvariable=self._en_vars["feet_offset"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("AI Profile:", lambda r: ttk.Combobox(r, textvariable=self._en_vars["ai_profile"], state="readonly", values=list(cld.AI_PROFILES)))
        frow("Attack Style:", lambda r: ttk.Combobox(r, textvariable=self._en_vars["attack_style"], state="readonly", values=["melee", "arrow", "projectile"]))
        frow("Projectile Speed:", lambda r: tk.Spinbox(r, from_=0, to=40, increment=0.5, textvariable=self._en_vars["projectile_speed"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))

        tint_row = tk.Frame(form, bg=BG_PANEL)
        tint_row.pack(fill=tk.X, pady=3)
        tk.Label(tint_row, text="Tint RGB (#rrggbb):", bg=BG_PANEL, fg=TEXT_MUTED, width=18, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        tk.Entry(tint_row, textvariable=self._en_vars["tint_hex"], width=12, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT).pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(tint_row, text="Pick", command=self._pick_enemy_tint, bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, padx=8, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=2)
        tk.Button(tint_row, text="Clear", command=lambda: self._en_vars["tint_hex"].set(""), bg=BG_CARD, fg=TEXT_MUTED, relief=tk.FLAT, padx=8, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=2)

        chk_row = tk.Frame(form, bg=BG_PANEL)
        chk_row.pack(fill=tk.X, pady=4)
        tk.Checkbutton(chk_row, text="Raw Sprite Faces Left", variable=self._en_vars["faces_left"], bg=BG_PANEL, fg=TEXT_MAIN, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT, padx=(0, 12))
        tk.Checkbutton(chk_row, text="Boss Default", variable=self._en_vars["is_boss_default"], bg=BG_PANEL, fg=ACCENT_ORANGE, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT)

        tk.Label(form, text="DEFAULT FIXED ABILITIES:", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(8, 3))
        ab_grid = tk.Frame(form, bg=BG_CARD, padx=6, pady=6)
        ab_grid.pack(fill=tk.X)
        for idx, (ab_id, var) in enumerate(self._en_ab_vars.items()):
            tk.Checkbutton(
                ab_grid, text=self.abilities[ab_id].get("name", ab_id), variable=var,
                bg=BG_CARD, fg=TEXT_MAIN, selectcolor=BG_INPUT, activebackground=BG_CARD, font=("Segoe UI", 8),
            ).grid(row=idx // 3, column=idx % 3, sticky="w", padx=4, pady=1)

        tk.Button(form, text="Apply Enemy Edits to Buffer", command=self._commit_enemy_form, bg="#284c72", fg="#fff", relief=tk.FLAT, pady=5, font=("Segoe UI", 8, "bold")).pack(fill=tk.X, pady=10)
        self._refresh_enemy_list()

    def _refresh_enemy_list(self):
        q = self._en_search_var.get().strip().lower()
        self._en_lb.delete(0, tk.END)
        for eid, info in self.enemies.items():
            label = f"{eid} ({info.get('name', '')})"
            if not q or q in label.lower():
                self._en_lb.insert(tk.END, eid)
        if self._en_lb.size() > 0:
            self._en_lb.selection_set(0)
            self._load_enemy_into_form()

    def _load_enemy_into_form(self):
        sel = self._en_lb.curselection()
        if not sel:
            return
        eid = self._en_lb.get(sel[0])
        self._cur_enemy_id = eid
        e = self.enemies.get(eid, {})
        for k in ("id", "name", "role", "max_health", "health_regen", "attack_damage", "speed_mult",
                  "attack_range", "preferred_min_range", "attack_cooldown", "animation_speed",
                  "sprite_scale", "feet_offset", "ai_profile", "attack_style", "projectile_speed"):
            self._en_vars[k].set(e.get(k, "" if k in ("id", "name", "role") else 0))
        self._en_vars["faces_left"].set(bool(e.get("faces_left", False)))
        self._en_vars["is_boss_default"].set(bool(e.get("is_boss_default", False)))
        trgb = e.get("tint_rgb")
        self._en_vars["tint_hex"].set(_rgb_to_hex(trgb) if isinstance(trgb, (list, tuple)) and len(trgb) >= 3 else "")
        d_abs = set(e.get("default_abilities") or ())
        for ab_id, var in self._en_ab_vars.items():
            var.set(ab_id in d_abs)

    def _pick_enemy_tint(self):
        picked = colorchooser.askcolor(title="Pick Sprite Palette Tint")
        if picked and picked[0]:
            self._en_vars["tint_hex"].set(_rgb_to_hex([int(c) for c in picked[0]]))

    def _commit_enemy_form(self):
        eid = self._cur_enemy_id
        if not eid or eid not in self.enemies:
            return
        e = self.enemies[eid]
        e["name"] = self._en_vars["name"].get().strip() or eid
        e["role"] = self._en_vars["role"].get().strip() or "Fighter"
        for k in ("max_health", "health_regen", "attack_damage", "speed_mult", "sprite_scale", "projectile_speed"):
            e[k] = float(self._en_vars[k].get())
        for k in ("attack_range", "preferred_min_range", "attack_cooldown", "animation_speed", "feet_offset"):
            e[k] = int(self._en_vars[k].get())
        e["ai_profile"] = self._en_vars["ai_profile"].get() or "chase_melee"
        e["attack_style"] = self._en_vars["attack_style"].get() or "melee"
        e["faces_left"] = bool(self._en_vars["faces_left"].get())
        e["is_boss_default"] = bool(self._en_vars["is_boss_default"].get())
        hx = self._en_vars["tint_hex"].get().strip().lstrip("#")
        if len(hx) == 6:
            try:
                e["tint_rgb"] = [int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)]
            except ValueError:
                e["tint_rgb"] = None
        else:
            e["tint_rgb"] = None
        e["default_abilities"] = [ab_id for ab_id, v in self._en_ab_vars.items() if v.get()]
        self.status_var.set(f"Buffered edits for '{eid}'. Click 'Save JSON' to persist.")

    def _clone_enemy(self):
        if not self._cur_enemy_id:
            return
        new_id = simpledialog.askstring("Clone Enemy", f"New unique Enemy ID based on '{self._cur_enemy_id}':", parent=self)
        if not new_id:
            return
        new_id = new_id.strip().replace(" ", "_")
        if not new_id or new_id in self.enemies:
            messagebox.showwarning("Invalid ID", "Enemy ID is empty or already exists.", parent=self)
            return
        cloned = copy.deepcopy(self.enemies[self._cur_enemy_id])
        cloned["id"] = new_id
        cloned["name"] = f"{cloned.get('name', new_id)} Copy"
        self.enemies[new_id] = cloned
        self._refresh_enemy_list()

    def _delete_enemy(self):
        eid = self._cur_enemy_id
        if not eid or eid in ("CrystalMauler", "GroundMonk", "ForestRangerEnemy"):
            messagebox.showinfo("Protected", "Baseline fallback enemy classes cannot be deleted.", parent=self)
            return
        if messagebox.askyesno("Delete Enemy", f"Remove '{eid}' from campaign_enemies.json?", parent=self):
            self.enemies.pop(eid, None)
            self._cur_enemy_id = None
            self._refresh_enemy_list()

    def _save_enemies(self):
        self._commit_enemy_form()
        path = cld.save_enemy_registry(self.enemies)
        self.status_var.set(f"Saved {len(self.enemies)} enemies -> {os.path.basename(path)}")
        self.on_registries_changed()

    # ── TAB 2: ABILITIES ──
    def _build_abilities_tab(self, parent):
        lb, btns, form = self._make_split(parent)
        self._ab_lb = lb
        lb.bind("<<ListboxSelect>>", lambda _e: self._load_ab_into_form())

        tk.Button(btns, text="+ New", command=self._new_ability, bg="#284c72", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(btns, text="Delete", command=self._delete_ability, bg="#6e2323", fg="#ffd0d0", relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(btns, text="Save JSON", command=self._save_abilities, bg="#1f6f43", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

        kinds = ["ground_slow", "ground_root", "ground_slam", "projectile", "dash_strike", "shield_guard", "ally_heal", "summon_minions"]
        self._ab_vars = {
            "id": tk.StringVar(), "name": tk.StringVar(), "kind": tk.StringVar(),
            "cooldown_ms": tk.IntVar(), "damage": tk.DoubleVar(), "radius": tk.IntVar(),
            "duration_ms": tk.IntVar(), "slow_rate": tk.DoubleVar(), "projectile_speed": tk.DoubleVar(),
            "heal_amount": tk.DoubleVar(), "shield_amount": tk.DoubleVar(),
            "summon_type": tk.StringVar(), "summon_count": tk.IntVar(), "color_hex": tk.StringVar(),
        }

        def frow(lbl, fn):
            f = tk.Frame(form, bg=BG_PANEL)
            f.pack(fill=tk.X, pady=2)
            tk.Label(f, text=lbl, bg=BG_PANEL, fg=TEXT_MUTED, width=18, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            fn(f).pack(side=tk.RIGHT, fill=tk.X, expand=True)

        frow("Ability ID:", lambda r: tk.Entry(r, textvariable=self._ab_vars["id"], state="readonly", bg=BG_INPUT, fg=ACCENT_GOLD, relief=tk.FLAT))
        frow("Name:", lambda r: tk.Entry(r, textvariable=self._ab_vars["name"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Kind:", lambda r: ttk.Combobox(r, textvariable=self._ab_vars["kind"], state="readonly", values=kinds))
        frow("Cooldown (ms):", lambda r: tk.Spinbox(r, from_=500, to=60000, increment=250, textvariable=self._ab_vars["cooldown_ms"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Damage:", lambda r: tk.Spinbox(r, from_=0, to=5000, increment=0.5, textvariable=self._ab_vars["damage"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Radius (px):", lambda r: tk.Spinbox(r, from_=10, to=600, increment=5, textvariable=self._ab_vars["radius"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Duration (ms):", lambda r: tk.Spinbox(r, from_=0, to=30000, increment=250, textvariable=self._ab_vars["duration_ms"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Slow Rate (0-1):", lambda r: tk.Spinbox(r, from_=0.1, to=1.0, increment=0.05, textvariable=self._ab_vars["slow_rate"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Projectile Speed:", lambda r: tk.Spinbox(r, from_=0, to=40, increment=0.5, textvariable=self._ab_vars["projectile_speed"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Heal Amount:", lambda r: tk.Spinbox(r, from_=0, to=5000, increment=1, textvariable=self._ab_vars["heal_amount"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Shield Amount:", lambda r: tk.Spinbox(r, from_=0, to=5000, increment=1, textvariable=self._ab_vars["shield_amount"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Summon Type:", lambda r: ttk.Combobox(r, textvariable=self._ab_vars["summon_type"], state="readonly", values=list(self.enemies.keys())))
        frow("Summon Count:", lambda r: tk.Spinbox(r, from_=1, to=10, increment=1, textvariable=self._ab_vars["summon_count"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))

        crow = tk.Frame(form, bg=BG_PANEL)
        crow.pack(fill=tk.X, pady=3)
        tk.Label(crow, text="VFX Color:", bg=BG_PANEL, fg=TEXT_MUTED, width=18, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        tk.Entry(crow, textvariable=self._ab_vars["color_hex"], width=12, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT).pack(side=tk.LEFT, padx=(0, 6))
        tk.Button(crow, text="Pick Color", command=self._pick_ab_color, bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, padx=8, font=("Segoe UI", 8)).pack(side=tk.LEFT)

        tk.Button(form, text="Apply Ability Edits to Buffer", command=self._commit_ab_form, bg="#284c72", fg="#fff", relief=tk.FLAT, pady=5, font=("Segoe UI", 8, "bold")).pack(fill=tk.X, pady=10)
        self._refresh_ab_list()

    def _refresh_ab_list(self):
        self._ab_lb.delete(0, tk.END)
        for ab_id in self.abilities:
            self._ab_lb.insert(tk.END, ab_id)
        if self._ab_lb.size() > 0:
            self._ab_lb.selection_set(0)
            self._load_ab_into_form()

    def _load_ab_into_form(self):
        sel = self._ab_lb.curselection()
        if not sel:
            return
        aid = self._ab_lb.get(sel[0])
        self._cur_ab_id = aid
        a = self.abilities.get(aid, {})
        for k in ("id", "name", "kind", "cooldown_ms", "damage", "radius", "duration_ms",
                  "slow_rate", "projectile_speed", "heal_amount", "shield_amount", "summon_type", "summon_count"):
            default = "" if k in ("id", "name", "kind", "summon_type") else (0.5 if k == "slow_rate" else (1 if k == "summon_count" else 0))
            self._ab_vars[k].set(a.get(k, default))
        col = a.get("color") or [120, 180, 255]
        self._ab_vars["color_hex"].set(_rgb_to_hex(col))

    def _pick_ab_color(self):
        picked = colorchooser.askcolor(title="Pick Ability VFX Color")
        if picked and picked[0]:
            self._ab_vars["color_hex"].set(_rgb_to_hex([int(c) for c in picked[0]]))

    def _commit_ab_form(self):
        aid = self._cur_ab_id
        if not aid or aid not in self.abilities:
            return
        a = self.abilities[aid]
        a["name"] = self._ab_vars["name"].get().strip() or aid
        a["kind"] = self._ab_vars["kind"].get() or "projectile"
        for k in ("cooldown_ms", "radius", "duration_ms", "summon_count"):
            a[k] = int(self._ab_vars[k].get())
        for k in ("damage", "slow_rate", "projectile_speed", "heal_amount", "shield_amount"):
            a[k] = float(self._ab_vars[k].get())
        if a["kind"] == "summon_minions":
            a["summon_type"] = self._ab_vars["summon_type"].get() or "GreenSlime"
        hx = self._ab_vars["color_hex"].get().strip().lstrip("#")
        if len(hx) == 6:
            try:
                a["color"] = [int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)]
            except ValueError:
                pass
        self.status_var.set(f"Buffered edits for '{aid}'.")

    def _new_ability(self):
        aid = simpledialog.askstring("New Ability", "Unique Ability ID (snake_case):", parent=self)
        if not aid:
            return
        aid = aid.strip().lower().replace(" ", "_")
        if not aid or aid in self.abilities:
            messagebox.showwarning("Invalid ID", "Ability ID is empty or already exists.", parent=self)
            return
        self.abilities[aid] = {
            "id": aid, "name": aid.replace("_", " ").title(), "kind": "projectile",
            "cooldown_ms": 4000, "damage": 7.0, "radius": 80, "duration_ms": 2500,
            "projectile_speed": 9.0, "color": [120, 200, 255],
        }
        self._refresh_ab_list()

    def _delete_ability(self):
        aid = self._cur_ab_id
        if aid and messagebox.askyesno("Delete Ability", f"Remove '{aid}'?", parent=self):
            self.abilities.pop(aid, None)
            self._cur_ab_id = None
            self._refresh_ab_list()

    def _save_abilities(self):
        self._commit_ab_form()
        path = cld.save_ability_registry(self.abilities)
        self.status_var.set(f"Saved {len(self.abilities)} abilities -> {os.path.basename(path)}")
        self.on_registries_changed()

    # ── TAB 3: BACKGROUNDS ──
    def _build_bgs_tab(self, parent):
        self._bg_search_var = tk.StringVar()
        lb, btns, form = self._make_split(parent, self._bg_search_var)
        self._bg_lb = lb
        self._bg_search_var.trace_add("write", lambda *_: self._refresh_bg_list())
        lb.bind("<<ListboxSelect>>", lambda _e: self._load_bg_into_form())

        tk.Button(btns, text="+ Browse Img", command=self._add_bg_file, bg="#284c72", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(btns, text="Delete", command=self._delete_bg, bg="#6e2323", fg="#ffd0d0", relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(btns, text="Save JSON", command=self._save_bgs, bg="#1f6f43", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

        self._bg_preview_lbl = tk.Label(form, bg=BG_INPUT, width=360, height=160, text="Background Preview", fg=TEXT_MUTED)
        self._bg_preview_lbl.pack(fill=tk.X, pady=(0, 8))

        self._bg_vars = {
            "id": tk.StringVar(), "label": tk.StringVar(), "mode": tk.StringVar(),
            "w": tk.IntVar(value=1280), "h": tk.IntVar(value=574), "speed_ms": tk.IntVar(value=70),
        }

        def frow(lbl, fn):
            f = tk.Frame(form, bg=BG_PANEL)
            f.pack(fill=tk.X, pady=2)
            tk.Label(f, text=lbl, bg=BG_PANEL, fg=TEXT_MUTED, width=16, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            fn(f).pack(side=tk.RIGHT, fill=tk.X, expand=True)

        frow("BG ID:", lambda r: tk.Entry(r, textvariable=self._bg_vars["id"], state="readonly", bg=BG_INPUT, fg=ACCENT_GOLD, relief=tk.FLAT))
        frow("Display Label:", lambda r: tk.Entry(r, textvariable=self._bg_vars["label"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Mode:", lambda r: ttk.Combobox(r, textvariable=self._bg_vars["mode"], state="readonly", values=["static", "gif", "frames", "animate_bg", "parallax"]))
        frow("Size Width:", lambda r: tk.Spinbox(r, from_=320, to=4096, increment=10, textvariable=self._bg_vars["w"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Size Height:", lambda r: tk.Spinbox(r, from_=200, to=1440, increment=10, textvariable=self._bg_vars["h"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Anim Speed (ms):", lambda r: tk.Spinbox(r, from_=25, to=500, increment=5, textvariable=self._bg_vars["speed_ms"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))

        tk.Button(form, text="Apply Background Edits to Buffer", command=self._commit_bg_form, bg="#284c72", fg="#fff", relief=tk.FLAT, pady=5, font=("Segoe UI", 8, "bold")).pack(fill=tk.X, pady=10)
        self._refresh_bg_list()

    def _refresh_bg_list(self):
        q = self._bg_search_var.get().strip().lower()
        self._bg_lb.delete(0, tk.END)
        for bid, binfo in self.backgrounds.items():
            if not q or q in bid.lower() or q in str(binfo.get("label", "")).lower():
                self._bg_lb.insert(tk.END, bid)
        if self._bg_lb.size() > 0:
            self._bg_lb.selection_set(0)
            self._load_bg_into_form()

    def _load_bg_into_form(self):
        sel = self._bg_lb.curselection()
        if not sel:
            return
        bid = self._bg_lb.get(sel[0])
        self._cur_bg_id = bid
        b = self.backgrounds.get(bid, {})
        self._bg_vars["id"].set(bid)
        self._bg_vars["label"].set(b.get("label", bid))
        self._bg_vars["mode"].set(b.get("mode", "static"))
        sz = b.get("size") or [1280, 574]
        self._bg_vars["w"].set(int(sz[0]))
        self._bg_vars["h"].set(int(sz[1]))
        self._bg_vars["speed_ms"].set(int(b.get("speed_ms", 70) or 70))

        if HAS_PIL and b.get("preview"):
            try:
                img = Image.open(resource_path(b["preview"])).convert("RGBA")
                img.thumbnail((420, 160), Image.Resampling.BILINEAR)
                self._bg_preview_tk = ImageTk.PhotoImage(img)
                self._bg_preview_lbl.config(image=self._bg_preview_tk, text="")
                return
            except Exception:
                pass
        self._bg_preview_tk = None
        self._bg_preview_lbl.config(image="", text=f"Preview unavailable ({b.get('preview', '')})")

    def _commit_bg_form(self):
        bid = self._cur_bg_id
        if not bid or bid not in self.backgrounds:
            return
        b = self.backgrounds[bid]
        b["label"] = self._bg_vars["label"].get().strip() or bid
        b["size"] = [int(self._bg_vars["w"].get()), int(self._bg_vars["h"].get())]
        if b.get("mode") in ("gif", "frames"):
            b["speed_ms"] = int(self._bg_vars["speed_ms"].get())
        self.status_var.set(f"Buffered edits for background '{bid}'.")

    def _add_bg_file(self):
        init_dir = resource_path("assets/backgrounds")
        fp = filedialog.askopenfilename(
            parent=self,
            title="Register Background Image or Animated GIF",
            initialdir=init_dir if os.path.isdir(init_dir) else os.getcwd(),
            filetypes=[("Image / GIF", "*.png;*.jpg;*.jpeg;*.gif"), ("All Files", "*.*")],
        )
        if not fp:
            return
        proj_root = os.path.dirname(os.path.abspath(__file__))
        try:
            rel = os.path.relpath(fp, proj_root).replace("\\", "/")
        except ValueError:
            rel = fp
        stem = os.path.splitext(os.path.basename(fp))[0].lower().replace(" ", "_").replace("-", "_")
        bid = stem if stem not in self.backgrounds else f"{stem}_{len(self.backgrounds) + 1}"
        mode = "gif" if fp.lower().endswith(".gif") else "static"
        self.backgrounds[bid] = {
            "id": bid,
            "label": stem.replace("_", " ").title(),
            "mode": mode,
            "file": rel,
            "preview": rel,
            "size": [1280, 574],
            "pos": [0, 0],
            **({"speed_ms": 80} if mode == "gif" else {}),
        }
        self._refresh_bg_list()

    def _delete_bg(self):
        bid = self._cur_bg_id
        if not bid or bid == "waterfall_bg":
            messagebox.showinfo("Protected", "Fallback background 'waterfall_bg' cannot be removed.", parent=self)
            return
        if messagebox.askyesno("Delete Background", f"Remove '{bid}'?", parent=self):
            self.backgrounds.pop(bid, None)
            self._cur_bg_id = None
            self._refresh_bg_list()

    def _save_bgs(self):
        self._commit_bg_form()
        path = cld.save_background_registry(self.backgrounds)
        self.status_var.set(f"Saved {len(self.backgrounds)} backgrounds -> {os.path.basename(path)}")
        self.on_registries_changed()

    # ── TAB 4: UPGRADES CONFIG ──
    def _build_upgrades_tab(self, parent):
        lb, btns, form = self._make_split(parent)
        self._up_lb = lb
        lb.bind("<<ListboxSelect>>", lambda _e: self._load_stat_into_form())
        tk.Button(btns, text="Save Upgrades JSON", command=self._save_upgrades, bg="#1f6f43", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(fill=tk.X)

        self._up_vars = {
            "id": tk.StringVar(), "label": tk.StringVar(), "short_desc": tk.StringVar(),
            "max_rank": tk.IntVar(), "effects_json": tk.StringVar(),
            "forge_scale": tk.DoubleVar(value=float(self.upgrades.get("item_forge", {}).get("bonus_scale_per_rank", 0.18))),
            "forge_max": tk.IntVar(value=int(self.upgrades.get("item_forge", {}).get("default_max_rank", 5))),
        }

        def frow(lbl, fn):
            f = tk.Frame(form, bg=BG_PANEL)
            f.pack(fill=tk.X, pady=3)
            tk.Label(f, text=lbl, bg=BG_PANEL, fg=TEXT_MUTED, width=18, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            fn(f).pack(side=tk.RIGHT, fill=tk.X, expand=True)

        tk.Label(form, text="SELECTED HERO UPGRADE STAT", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        frow("Stat ID:", lambda r: tk.Entry(r, textvariable=self._up_vars["id"], state="readonly", bg=BG_INPUT, fg=ACCENT_GOLD, relief=tk.FLAT))
        frow("Display Label:", lambda r: tk.Entry(r, textvariable=self._up_vars["label"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Short Description:", lambda r: tk.Entry(r, textvariable=self._up_vars["short_desc"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Max Ranks:", lambda r: tk.Spinbox(r, from_=1, to=30, increment=1, textvariable=self._up_vars["max_rank"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Effects JSON:", lambda r: tk.Entry(r, textvariable=self._up_vars["effects_json"], bg=BG_INPUT, fg=ACCENT_CYAN, relief=tk.FLAT, font=("Consolas", 8)))
        tk.Button(form, text="Apply Stat Edits to Buffer", command=self._commit_stat_form, bg="#284c72", fg="#fff", relief=tk.FLAT, pady=4, font=("Segoe UI", 8, "bold")).pack(fill=tk.X, pady=(6, 14))

        tk.Label(form, text="ITEM FORGE GLOBAL SCALING", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(4, 4))
        frow("Scale Per Rank (+%):", lambda r: tk.Spinbox(r, from_=0.05, to=1.0, increment=0.02, format="%.2f", textvariable=self._up_vars["forge_scale"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        frow("Default Max Rank:", lambda r: tk.Spinbox(r, from_=1, to=15, increment=1, textvariable=self._up_vars["forge_max"], bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))

        for st in self.upgrades.get("hero_stats") or []:
            lb.insert(tk.END, st.get("id", ""))
        if lb.size() > 0:
            lb.selection_set(0)
            self._load_stat_into_form()

    def _load_stat_into_form(self):
        sel = self._up_lb.curselection()
        if not sel:
            return
        idx = sel[0]
        self._cur_stat_idx = idx
        stats = self.upgrades.get("hero_stats") or []
        if not (0 <= idx < len(stats)):
            return
        st = stats[idx]
        self._up_vars["id"].set(st.get("id", ""))
        self._up_vars["label"].set(st.get("label", ""))
        self._up_vars["short_desc"].set(st.get("short_desc", ""))
        self._up_vars["max_rank"].set(int(st.get("max_rank", 15)))
        self._up_vars["effects_json"].set(json.dumps(st.get("effects") or {}))

    def _commit_stat_form(self):
        stats = self.upgrades.get("hero_stats") or []
        if self._cur_stat_idx is None or not (0 <= self._cur_stat_idx < len(stats)):
            return
        st = stats[self._cur_stat_idx]
        st["label"] = self._up_vars["label"].get().strip() or st["id"]
        st["short_desc"] = self._up_vars["short_desc"].get().strip()
        st["max_rank"] = int(self._up_vars["max_rank"].get())
        try:
            parsed = json.loads(self._up_vars["effects_json"].get())
            if isinstance(parsed, dict):
                st["effects"] = parsed
        except Exception as exc:
            messagebox.showwarning("Invalid JSON", f"Could not parse effects JSON: {exc}", parent=self)
        self.status_var.set(f"Buffered stat '{st['id']}'.")

    def _save_upgrades(self):
        self._commit_stat_form()
        forge = self.upgrades.setdefault("item_forge", {})
        forge["bonus_scale_per_rank"] = round(float(self._up_vars["forge_scale"].get()), 4)
        forge["default_max_rank"] = int(self._up_vars["forge_max"].get())
        path = cld.save_upgrades_config(self.upgrades)
        self.status_var.set(f"Saved upgrades config -> {os.path.basename(path)}")
        self.on_registries_changed()


# ──────────────────────────────────────────────────────────────────────────────
#  SHORTCUTS & QUICK GUIDE DIALOG
# ──────────────────────────────────────────────────────────────────────────────
class HelpShortcutsDialog(tk.Toplevel):
    """Compact dark/gold shortcut and workflow reference modal."""

    def __init__(self, parent):
        super().__init__(parent)
        self.title("Campaign Level Editor — Guide & Shortcuts")
        self.geometry("600x520")
        self.configure(bg=BG_DARK)
        self.transient(parent)

        txt = tk.Text(self, bg=BG_INPUT, fg=TEXT_MAIN, font=("Consolas", 9), wrap=tk.WORD, relief=tk.FLAT, padx=14, pady=12)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        txt.insert("1.0", """HERO FIGHTING — CAMPAIGN LEVEL EDITOR GUIDE

MOUSE & CANVAS GESTURES
  Left-Click / Drag     Select, move, or resize handles (8 points)
  Shift + Left-Click    Toggle multi-select platforms or box-select
  Middle-Drag / Shift+Wheel   Pan wide arenas (>1280px) horizontally
  Ctrl + MouseWheel     Zoom canvas in / out (0.50x .. 2.50x)
  Right-Click           Context menu (edit, snap, duplicate, delete)

TOOLS & VIEW SHORTCUTS
  V / Esc               Select & Drag Tool
  P                     Draw Platform Box Tool
  E                     Click-to-Place Enemy Tool
  W                     Click-to-Add Moving Platform Waypoint
  G / S                 Toggle Grid / Snap-to-Grid
  H / J                 Toggle Hitbox Zones / Jump Reach Guide
  Arrow Keys            Nudge selected 1px (Shift+Arrows = 10px)
  M / Ctrl+D / Del      Mirror Platform / Duplicate / Delete

PRO WORKFLOW FEATURES
  Campaign (40)         Visual 2-page (20+20) manager for all stages
  Registries            Live JSON studio for Enemies, Abilities,
                        Backgrounds, and Hero/Item Upgrade scaling
  Templates             One-click starter arena & wide-gauntlet layouts
  Outliner Tab          Scene hierarchy tree + auto camera focus
  Hero/Item Progression Per-level Arena Width, Max Slots (1-10),
                        Cumulative Hero/Item Pts & Boss overrides
""")
        txt.config(state=tk.DISABLED)
        tk.Button(self, text="Got It", command=self.destroy, bg="#284c72", fg="#fff", relief=tk.FLAT, padx=18, pady=5, font=("Segoe UI", 9, "bold")).pack(pady=(0, 10))
