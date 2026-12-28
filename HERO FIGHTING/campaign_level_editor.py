"""
campaign_level_editor.py — Interactive Visual Level Editor & Playtest Runner
for HERO FIGHTING Campaign Mode.

Launch Editor GUI:
    python campaign_level_editor.py
    python campaign_level_editor.py path/to/level.json

Launch Headless-Free Windowed Playtest (used internally by the Playtest button):
    python campaign_level_editor.py --playtest path/to/level.json --hero Fire_Wizard --difficulty NORMAL
"""

import argparse
import copy
import math
import os
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

import campaign_level_data as cld
from campaign_editor_dialogs import (
    ARENA_TEMPLATES,
    AbilityPickerDialog,
    CampaignBrowserDialog,
    HelpShortcutsDialog,
    RegistryStudioDialog,
    attach_tooltip,
    build_arena_template,
)
from path_helper import resource_path

try:
    from PIL import Image, ImageDraw, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


# ──────────────────────────────────────────────────────────────────────────────
#  DARK STUDIO THEME PALETTE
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


def _hex_to_rgb(hex_str: str, default=(100, 100, 100)) -> list:
    s = str(hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return [int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)]
        except ValueError:
            pass
    return list(default)


def _shade_hex(rgb, delta: int) -> str:
    return _rgb_to_hex([max(0, min(255, int(c) + delta)) for c in rgb[:3]])


# ──────────────────────────────────────────────────────────────────────────────
#  PLAYTEST SUBPROCESS RUNNER (Imports pygame / game modules ONLY here)
# ──────────────────────────────────────────────────────────────────────────────
def _run_playtest(args) -> int:
    """Run a single campaign level in a real pygame window using Campaign Mode."""
    if not args.fullscreen:
        os.environ["HERO_FIGHTING_WINDOWED"] = "1"

    level_data = cld.load_level_from_json(args.playtest)

    import pygame
    import global_vars
    import heroes as main
    import wave_manager
    import campaign

    pygame.init()
    pygame.font.init()
    pygame.display.set_caption(f"HERO FIGHTING - Playtest: {level_data['title']}")

    global_vars.DEV_MODE = bool(args.dev)
    diff = str(args.difficulty or "NORMAL").upper()
    if diff not in ("EASY", "NORMAL", "HARD"):
        diff = "NORMAL"
    global_vars.campaign_difficulty = diff

    level_id = wave_manager.register_temp_level(level_data)

    hero_icon_map = {
        "Fire_Wizard":       (main.Fire_Wizard,       main.fire_wizard_icon),
        "Wanderer_Magician": (main.Wanderer_Magician, main.wanderer_magician_icon),
        "Fire_Knight":       (main.Fire_Knight,       main.fire_knight_icon),
        "Wind_Hashashin":    (main.Wind_Hashashin,    main.wind_hashashin_icon),
        "Water_Princess":    (main.Water_Princess,    main.water_princess_icon),
        "Forest_Ranger":     (main.Forest_Ranger,     main.forest_ranger_icon),
        "Yurei":             (main.Yurei,             main.yurei_icon),
        "Chthulu":           (main.Chthulu,           main.chthulu_icon),
        "Phantom_Assassin":  (main.Phantom_Assassin,  main.phantom_assassin_icon),
    }

    hero_cls, icon_path = hero_icon_map.get(args.hero, hero_icon_map["Fire_Wizard"])
    equipped_items = []
    selector_ref = main.PlayerSelector(icon_path, (75, 75), hero_cls)
    hero_upgrades = {}
    item_upgrades = {}

    try:
        if args.pick_hero:
            res = campaign.campaign_hero_select(level_id, difficulty=diff)
            if res == "back_to_levels":
                return 0
            hero_cls, equipped_items, selector_ref, diff, hero_upgrades, item_upgrades = campaign._unpack_hero_select_result(res)

        while True:
            outcome = campaign.campaign_game(
                level_id,
                hero_cls,
                equipped_items,
                selector_ref=selector_ref,
                difficulty=diff,
                hero_upgrades=hero_upgrades,
                item_upgrades=item_upgrades,
            )
            if outcome == "retry":
                continue
            if outcome == "change_hero":
                try:
                    import gameloop as _gl
                    _gl.stop_ingame_audio(restore_menu_music=False)
                except Exception:
                    pass
                res = campaign.campaign_hero_select(
                    level_id,
                    difficulty=diff,
                    initial_hero_upgrades=hero_upgrades,
                    initial_item_upgrades=item_upgrades,
                )
                if res == "back_to_levels":
                    break
                hero_cls, equipped_items, selector_ref, diff, hero_upgrades, item_upgrades = campaign._unpack_hero_select_result(res)
                continue
            break
    finally:
        wave_manager.unregister_temp_level(level_id)
        if args.cleanup_temp:
            try:
                if os.path.isfile(args.playtest):
                    os.remove(args.playtest)
            except OSError:
                pass
        try:
            pygame.mixer.stop()
            pygame.mixer.music.stop()
        except Exception:
            pass
        pygame.quit()
    return 0


# ──────────────────────────────────────────────────────────────────────────────
#  MAIN LEVEL EDITOR APPLICATION
# ──────────────────────────────────────────────────────────────────────────────
class CampaignLevelEditor:
    """Interactive visual level builder for HERO FIGHTING Campaign Mode."""

    MAX_UNDO = 60

    def __init__(self, root: tk.Tk, initial_file: str = None):
        self.root = root
        self.root.title("HERO FIGHTING — Campaign Level Editor")
        self.root.geometry("1520x900")
        self.root.minsize(1160, 720)
        self.root.configure(bg=BG_DARK)

        # Document state
        self.level_data = cld.make_blank_level(level_id=3)
        self.current_file = None
        self.dirty = False
        self.undo_stack = []
        self.redo_stack = []
        self._pre_drag_snapshot = None

        # Selection state
        self.selected_kind = None       # None | 'platform' | 'enemy' | 'waypoint' | 'hero'
        self.selected_platforms = set()
        self.selected_enemy = None      # (wave_idx, enemy_idx)
        self.selected_waypoint = None   # (plat_idx, wp_idx)
        self.active_wave_idx = 0

        # Tool & View flags
        self.tool_var = tk.StringVar(value="select")
        self.draw_preset_var = tk.StringVar(value="pass_through")
        self.place_enemy_type_var = tk.StringVar(value="CrystalMauler")
        self.place_elite_var = tk.BooleanVar(value=False)
        self.snap_surface_var = tk.BooleanVar(value=True)

        self.show_grid_var = tk.BooleanVar(value=True)
        self.snap_grid_var = tk.BooleanVar(value=True)
        self.grid_size_var = tk.IntVar(value=16)
        self.show_hitbox_var = tk.BooleanVar(value=True)
        self.show_jump_guide_var = tk.BooleanVar(value=True)
        self.show_hud_zone_var = tk.BooleanVar(value=True)
        self.show_other_waves_var = tk.BooleanVar(value=False)
        self.show_camera_frame_var = tk.BooleanVar(value=True)
        self.enemy_search_var = tk.StringVar(value="")

        # Playtest bar state
        self.playtest_hero_var = tk.StringVar(value="Fire_Wizard")
        self.playtest_diff_var = tk.StringVar(value="NORMAL")
        self.playtest_dev_var = tk.BooleanVar(value=True)

        # Timeline playback state
        self.playing = False
        self.playback_time_ms = 0.0
        self.playback_speed_var = tk.StringVar(value="1.0x")
        self._play_after_id = None
        self._last_tick_ms = None

        # Drag / Zoom / Pan state
        self._drag_mode = None
        self._drag_info = {}
        self._timeline_drag = None
        self._syncing_inspector = False
        self._zoom_factor = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._pan_drag_start = None
        self.zoom_lbl_var = tk.StringVar(value="Fit")
        self._open_dialogs = {}

        # Canvas viewport geometry (recomputed on configure)
        self._view_scale = 1.0
        self._view_ox = 0.0
        self._view_oy = 0.0
        self._view_dw = float(cld.ARENA_WIDTH)
        self._view_dh = float(cld.ARENA_HEIGHT)

        # Image caches
        self._pil_bg_cache = {}
        self._pil_enemy_cache = {}
        self._pil_plat_tex_cache = {}
        self._palette_tk_refs = {}
        self._frame_tk_refs = []

        self._configure_ttk_styles()
        self._build_menu_bar()
        self._build_layout()
        self._bind_shortcuts()

        if initial_file and os.path.isfile(initial_file):
            self._load_file(initial_file, ask_unsaved=False)
        else:
            self._refresh_all()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ──────────────────────────────────────────────────────────────────────────
    #  STYLES & MENU
    # ──────────────────────────────────────────────────────────────────────────
    def _configure_ttk_styles(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", background=BG_PANEL, foreground=TEXT_MAIN, fieldbackground=BG_INPUT)
        style.configure("TFrame", background=BG_PANEL)
        style.configure("Card.TFrame", background=BG_CARD)
        style.configure("TLabel", background=BG_PANEL, foreground=TEXT_MAIN, font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=BG_PANEL, foreground=TEXT_MUTED, font=("Segoe UI", 8))
        style.configure("Header.TLabel", background=BG_PANEL, foreground=ACCENT_GOLD, font=("Segoe UI", 9, "bold"))
        style.configure("TNotebook", background=BG_DARK, borderwidth=0)
        style.configure("TNotebook.Tab", background=BG_CARD, foreground=TEXT_MUTED, padding=(10, 5), font=("Segoe UI", 9, "bold"))
        style.map("TNotebook.Tab", background=[("selected", BG_PANEL)], foreground=[("selected", ACCENT_GOLD)])
        style.configure("Treeview", background=BG_INPUT, foreground=TEXT_MAIN, fieldbackground=BG_INPUT, rowheight=24, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", background=BG_CARD, foreground=ACCENT_GOLD, font=("Segoe UI", 8, "bold"))
        style.map("Treeview", background=[("selected", "#2d4b73")], foreground=[("selected", "#ffffff")])
        style.configure("TCombobox", fieldbackground=BG_INPUT, background=BG_CARD, foreground=TEXT_MAIN)

    def _build_menu_bar(self):
        mb = tk.Menu(self.root, bg=BG_CARD, fg=TEXT_MAIN, activebackground="#2f3b52", activeforeground="#ffffff")

        file_menu = tk.Menu(mb, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        file_menu.add_command(label="New Blank Level...", command=self._cmd_new_blank, accelerator="Ctrl+N")
        tpl_menu = tk.Menu(file_menu, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        tpl_menu.add_command(label="Level 1: Waterfall Plains", command=lambda: self._cmd_load_builtin(1))
        tpl_menu.add_command(label="Level 2: Dark Forest", command=lambda: self._cmd_load_builtin(2))
        file_menu.add_cascade(label="Load Built-In Template", menu=tpl_menu)
        file_menu.add_separator()
        file_menu.add_command(label="Open JSON...", command=self._cmd_open_json, accelerator="Ctrl+O")
        file_menu.add_command(label="Open from campaign_levels/...", command=self._cmd_open_campaign_dir)
        file_menu.add_command(label="Campaign Browser (40 Stages)...", command=self._cmd_open_campaign_browser)
        file_menu.add_separator()
        file_menu.add_command(label="Registry Studio (Enemies / Abilities / BG / Upgrades)...", command=lambda: self._cmd_open_registry_studio(0))
        file_menu.add_separator()
        file_menu.add_command(label="Save", command=self._cmd_save, accelerator="Ctrl+S")
        file_menu.add_command(label="Save As...", command=self._cmd_save_as, accelerator="Ctrl+Shift+S")
        file_menu.add_command(label="Save to Campaign Folder (Auto-Load)", command=self._cmd_save_to_campaign)
        file_menu.add_separator()
        file_menu.add_command(label="Export Python Code...", command=self._cmd_export_python, accelerator="Ctrl+E")
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        mb.add_cascade(label="File", menu=file_menu)

        edit_menu = tk.Menu(mb, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        edit_menu.add_command(label="Undo", command=self._cmd_undo, accelerator="Ctrl+Z")
        edit_menu.add_command(label="Redo", command=self._cmd_redo, accelerator="Ctrl+Y")
        edit_menu.add_separator()
        edit_menu.add_command(label="Duplicate Selected", command=self._cmd_duplicate_selected, accelerator="Ctrl+D")
        edit_menu.add_command(label="Delete Selected", command=self._cmd_delete_selected, accelerator="Del")
        edit_menu.add_command(label="Mirror Selected Platform Copy L<->R", command=self._cmd_mirror_selected_platform, accelerator="M")
        edit_menu.add_command(label="Center Selected Platform Horizontally", command=self._cmd_center_selected_platform)
        edit_menu.add_separator()
        edit_menu.add_command(label="Clear Active Wave Enemies", command=self._cmd_clear_wave)
        edit_menu.add_command(label="Clear All Platforms", command=self._cmd_clear_platforms)
        mb.add_cascade(label="Edit", menu=edit_menu)

        view_menu = tk.Menu(mb, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        view_menu.add_checkbutton(label="Show Grid (G)", variable=self.show_grid_var, command=self._redraw_canvas)
        view_menu.add_checkbutton(label="Snap to Grid (S)", variable=self.snap_grid_var)
        grid_sub = tk.Menu(view_menu, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        for gsz in (8, 10, 16, 20, 32):
            grid_sub.add_radiobutton(label=f"{gsz} px", variable=self.grid_size_var, value=gsz, command=self._redraw_canvas)
        view_menu.add_cascade(label="Grid Size", menu=grid_sub)
        view_menu.add_separator()
        view_menu.add_checkbutton(label="Show Hitboxes & Landing Zones (H)", variable=self.show_hitbox_var, command=self._redraw_canvas)
        view_menu.add_checkbutton(label="Show Jump Reach Guide (J)", variable=self.show_jump_guide_var, command=self._redraw_canvas)
        view_menu.add_checkbutton(label="Show Top HUD Safe Zone", variable=self.show_hud_zone_var, command=self._redraw_canvas)
        view_menu.add_checkbutton(label="Show 1280px Camera Frame (Wide Arenas)", variable=self.show_camera_frame_var, command=self._redraw_canvas)
        view_menu.add_checkbutton(label="Show Other Waves Ghost", variable=self.show_other_waves_var, command=self._redraw_canvas)
        view_menu.add_separator()
        view_menu.add_command(label="Zoom In", command=lambda: self._cmd_zoom(0.25), accelerator="Ctrl+Wheel")
        view_menu.add_command(label="Zoom Out", command=lambda: self._cmd_zoom(-0.25))
        view_menu.add_command(label="Zoom Reset (Fit)", command=self._cmd_zoom_reset)
        mb.add_cascade(label="View", menu=view_menu)

        tools_menu = tk.Menu(mb, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        tools_menu.add_command(label="Campaign Browser (40 Stages)...", command=self._cmd_open_campaign_browser)
        tools_menu.add_command(label="Registry Studio...", command=lambda: self._cmd_open_registry_studio(0))
        tpl_sub = tk.Menu(tools_menu, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        for tid, tlabel, _tdesc in ARENA_TEMPLATES:
            tpl_sub.add_command(label=tlabel, command=lambda k=tid: self._cmd_apply_template(k))
        tools_menu.add_cascade(label="Apply Arena Template", menu=tpl_sub)
        tools_menu.add_separator()
        tools_menu.add_command(label="Guide & Shortcuts...", command=self._cmd_open_help, accelerator="F1")
        mb.add_cascade(label="Studio", menu=tools_menu)

        self.root.config(menu=mb)

    # ──────────────────────────────────────────────────────────────────────────
    #  MAIN LAYOUT
    # ──────────────────────────────────────────────────────────────────────────
    def _build_layout(self):
        # 1. Top Toolbar
        toolbar = tk.Frame(self.root, bg=BG_CARD, height=44, bd=0, highlightthickness=1, highlightbackground=BORDER_CLR)
        toolbar.pack(side=tk.TOP, fill=tk.X)

        def tbtn(parent, text, cmd, bg="#2c3649", fg=TEXT_MAIN, padx=8, tip_title="", tip_body="", shortcut=None):
            b = tk.Button(
                parent, text=text, command=cmd, bg=bg, fg=fg,
                activebackground="#3a4760", activeforeground="#ffffff",
                relief=tk.FLAT, padx=padx, pady=4, font=("Segoe UI", 8, "bold"), cursor="hand2"
            )
            b.pack(side=tk.LEFT, padx=2, pady=5)
            if tip_title:
                attach_tooltip(b, tip_title, tip_body, shortcut=shortcut)
            return b

        tbtn(toolbar, "New", self._cmd_new_blank, tip_title="New Blank Level", tip_body="Create a fresh starter stage with an unused ID.", shortcut="Ctrl+N")
        tbtn(toolbar, "Open", self._cmd_open_json, tip_title="Open Level JSON", tip_body="Load any saved campaign level JSON file.", shortcut="Ctrl+O")
        tbtn(toolbar, "Save", self._cmd_save, tip_title="Save JSON", tip_body="Save edits to the currently open JSON file.", shortcut="Ctrl+S")
        tbtn(toolbar, "Save Campaign", self._cmd_save_to_campaign, bg="#2b523b", fg="#b8ffd0",
             tip_title="Save to campaign_levels/", tip_body="Save directly as campaign_levels/level_<N>.json so the game auto-loads it immediately.")
        tbtn(toolbar, "Export .py", self._cmd_export_python, bg="#393256", fg="#dfd2ff",
             tip_title="Export Python Snippet", tip_body="Generate paste-ready Python dictionaries for wave_manager.py.", shortcut="Ctrl+E")

        tk.Frame(toolbar, bg=BORDER_CLR, width=2).pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=6)
        tbtn(toolbar, "Campaign (40)", self._cmd_open_campaign_browser, bg="#284c72", fg="#e6f2ff",
             tip_title="40-Stage Campaign Browser", tip_body="Browse Page 1 (1-20) and Page 2 (21-40), load any stage, or save into a specific slot.")
        tbtn(toolbar, "Registries", lambda: self._cmd_open_registry_studio(0), bg="#46355e", fg="#f3e8ff",
             tip_title="Campaign Registry Studio", tip_body="Edit enemies, modular abilities, backgrounds, and Hero/Item Upgrade scaling live.")

        tpl_mb = tk.Menubutton(
            toolbar, text="Templates ▾", bg="#2c3649", fg=ACCENT_CYAN,
            activebackground="#3a4760", activeforeground="#ffffff",
            relief=tk.FLAT, padx=8, pady=4, font=("Segoe UI", 8, "bold"), cursor="hand2"
        )
        tpl_menu = tk.Menu(tpl_mb, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)
        for tid, tlabel, tdesc in ARENA_TEMPLATES:
            tpl_menu.add_command(label=f"{tlabel}  —  {tdesc}", command=lambda k=tid: self._cmd_apply_template(k))
        tpl_mb.configure(menu=tpl_menu)
        tpl_mb.pack(side=tk.LEFT, padx=2, pady=5)
        attach_tooltip(tpl_mb, "Arena Layout Templates", "Apply a starter platform & spawn layout (including 2560px Wide Gauntlet). Keeps your enemy waves.")

        tk.Frame(toolbar, bg=BORDER_CLR, width=2).pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=6)
        tbtn(toolbar, "Undo", self._cmd_undo, padx=6, tip_title="Undo Last Action", tip_body="Revert the last edit to platforms, waves, or settings.", shortcut="Ctrl+Z")
        tbtn(toolbar, "Redo", self._cmd_redo, padx=6, tip_title="Redo Action", tip_body="Re-apply a previously undone edit.", shortcut="Ctrl+Y")

        tk.Frame(toolbar, bg=BORDER_CLR, width=2).pack(side=tk.LEFT, fill=tk.Y, padx=5, pady=6)
        for c_lbl, c_var, c_cmd, tip_b, sc in [
            ("Grid", self.show_grid_var, self._redraw_canvas, "Show alignment grid lines.", "G"),
            ("Snap", self.snap_grid_var, None, "Snap dragged platforms & spawns to grid size (hold Shift to bypass).", "S"),
            ("Hitbox", self.show_hitbox_var, self._redraw_canvas, "Display platform collision boxes, edge forgiveness, and enemy hitboxes.", "H"),
            ("Jump", self.show_jump_guide_var, self._redraw_canvas, "Show maximum hero jump height line (~140px) above ground/selected platform.", "J"),
            ("Cam", self.show_camera_frame_var, self._redraw_canvas, "Show 1280x720 in-game camera window on wide arenas (>1280px).", None),
        ]:
            cb = tk.Checkbutton(toolbar, text=c_lbl, variable=c_var, command=c_cmd,
                                bg=BG_CARD, fg=TEXT_MAIN, selectcolor=BG_INPUT, activebackground=BG_CARD)
            cb.pack(side=tk.LEFT, padx=1)
            attach_tooltip(cb, f"Toggle {c_lbl}", tip_b, shortcut=sc)

        tk.Frame(toolbar, bg=BORDER_CLR, width=2).pack(side=tk.LEFT, fill=tk.Y, padx=4, pady=6)
        tbtn(toolbar, "-", lambda: self._cmd_zoom(-0.25), padx=5, tip_title="Zoom Out", tip_body="Zoom out on arena canvas.", shortcut="Ctrl+Wheel")
        fit_btn = tbtn(toolbar, "Fit", self._cmd_zoom_reset, padx=5, tip_title="Fit Canvas", tip_body="Reset zoom to 1.0x fit & re-center pan.")
        fit_btn.configure(textvariable=self.zoom_lbl_var, width=5)
        tbtn(toolbar, "+", lambda: self._cmd_zoom(0.25), padx=5, tip_title="Zoom In", tip_body="Zoom in for fine alignment; pan with Middle-Mouse drag or scrollbar.", shortcut="Ctrl+Wheel")
        tbtn(toolbar, "?", self._cmd_open_help, padx=6, fg=ACCENT_GOLD, tip_title="Editor Guide & Shortcuts", tip_body="View all mouse gestures, keyboard shortcuts, and workflow tools.", shortcut="F1")

        # Right side of toolbar: Playtest controls
        play_grp = tk.Frame(toolbar, bg=BG_CARD)
        play_grp.pack(side=tk.RIGHT, padx=6)

        tk.Label(play_grp, text="Hero:", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=(4, 2))
        hero_cb = ttk.Combobox(play_grp, textvariable=self.playtest_hero_var, width=15, state="readonly",
                               values=[cls_name for cls_name, _ in cld.HERO_CATALOG])
        hero_cb.pack(side=tk.LEFT, padx=2)
        attach_tooltip(hero_cb, "Playtest Hero", "Choose which hero spawns when clicking PLAYTEST.")

        tk.Label(play_grp, text="Diff:", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=(4, 2))
        diff_cb = ttk.Combobox(play_grp, textvariable=self.playtest_diff_var, width=7, state="readonly",
                               values=["EASY", "NORMAL", "HARD"])
        diff_cb.pack(side=tk.LEFT, padx=2)
        attach_tooltip(diff_cb, "Playtest Difficulty", "Test Easy (-30%), Normal (Base), or Hard (+50%) enemy wave scaling.")

        dev_cb = tk.Checkbutton(play_grp, text="Dev", variable=self.playtest_dev_var,
                                bg=BG_CARD, fg=ACCENT_GOLD, selectcolor=BG_INPUT, activebackground=BG_CARD)
        dev_cb.pack(side=tk.LEFT, padx=3)
        attach_tooltip(dev_cb, "Developer Hotkeys in Playtest", "Enable F1-F11 & BACKSPACE (clear wave) shortcuts during playtest.")

        pt_btn = tk.Button(
            play_grp, text="▶ PLAYTEST", command=self._cmd_playtest,
            bg="#1b7f46", fg="#ffffff", activebackground="#239b56", activeforeground="#ffffff",
            relief=tk.FLAT, padx=11, pady=4, font=("Segoe UI", 9, "bold"), cursor="hand2"
        )
        pt_btn.pack(side=tk.LEFT, padx=(4, 0), pady=4)
        attach_tooltip(pt_btn, "Playtest Current Level", "Launch the level right now in a real windowed game session without saving over campaign_levels/.")

        # 2. Main 3-Column Body + Bottom Timeline
        body = tk.Frame(self.root, bg=BG_DARK)
        body.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        # Left Palette
        self.left_panel = self._build_scrollable_panel(body, width=264)
        self.left_panel.outer.pack(side=tk.LEFT, fill=tk.Y)
        self._build_left_palette(self.left_panel.inner)

        # Right Inspector
        self.right_panel = tk.Frame(body, bg=BG_PANEL, width=348, highlightthickness=1, highlightbackground=BORDER_CLR)
        self.right_panel.pack(side=tk.RIGHT, fill=tk.Y)
        self.right_panel.pack_propagate(False)
        self._build_right_notebook(self.right_panel)

        # Center Column: Arena Canvas + Horizontal Scroll + Status Bar + Bottom Wave Timeline
        center = tk.Frame(body, bg=BG_DARK)
        center.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        canvas_wrap = tk.Frame(center, bg="#0b0e14")
        canvas_wrap.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.h_scroll = ttk.Scrollbar(canvas_wrap, orient=tk.HORIZONTAL, command=self._on_canvas_hscroll)
        self.h_scroll.pack(side=tk.BOTTOM, fill=tk.X)

        self.canvas = tk.Canvas(canvas_wrap, bg="#0b0e14", highlightthickness=0, cursor="arrow")
        self.canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.canvas.bind("<Configure>", lambda _e: self._redraw_canvas())
        self.canvas.bind("<ButtonPress-1>", self._on_canvas_lmb_down)
        self.canvas.bind("<B1-Motion>", self._on_canvas_lmb_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_lmb_up)
        self.canvas.bind("<Motion>", self._on_canvas_motion)
        self.canvas.bind("<ButtonPress-3>", self._on_canvas_rmb)
        self.canvas.bind("<ButtonPress-2>", self._on_pan_down)
        self.canvas.bind("<B2-Motion>", self._on_pan_drag)
        self.canvas.bind("<ButtonRelease-2>", self._on_pan_up)
        self.canvas.bind("<MouseWheel>", self._on_canvas_wheel)

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        status_bar = tk.Label(
            center, textvariable=self.status_var, anchor="w", bg=BG_CARD, fg=TEXT_MUTED,
            padx=10, pady=3, font=("Consolas", 9), relief=tk.FLAT
        )
        status_bar.pack(side=tk.TOP, fill=tk.X)

        # Bottom Wave & Timeline Dock
        self._build_bottom_timeline(center)

    def _build_scrollable_panel(self, parent, width=260):
        outer = tk.Frame(parent, bg=BG_PANEL, width=width, highlightthickness=1, highlightbackground=BORDER_CLR)
        outer.pack_propagate(False)
        cvs = tk.Canvas(outer, bg=BG_PANEL, highlightthickness=0, width=width - 14)
        sb = ttk.Scrollbar(outer, orient=tk.VERTICAL, command=cvs.yview)
        inner = tk.Frame(cvs, bg=BG_PANEL)
        inner_id = cvs.create_window((0, 0), window=inner, anchor="nw")
        cvs.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        cvs.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        def _on_inner_cfg(_e):
            cvs.configure(scrollregion=cvs.bbox("all"))
            cvs.itemconfigure(inner_id, width=cvs.winfo_width())

        inner.bind("<Configure>", _on_inner_cfg)
        cvs.bind("<Configure>", lambda e: cvs.itemconfigure(inner_id, width=e.width))

        def _on_wheel(event):
            cvs.yview_scroll(int(-1 * (event.delta / 120)), "units")

        cvs.bind("<MouseWheel>", _on_wheel)
        inner.bind("<MouseWheel>", _on_wheel)

        outer.outer = outer
        outer.inner = inner
        outer.canvas = cvs
        return outer

    # ──────────────────────────────────────────────────────────────────────────
    #  LEFT PALETTE
    # ──────────────────────────────────────────────────────────────────────────
    def _build_left_palette(self, parent):
        def section(title):
            lbl = tk.Label(parent, text=title, bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold"), anchor="w")
            lbl.pack(fill=tk.X, padx=10, pady=(10, 4))
            sep = tk.Frame(parent, bg=BORDER_CLR, height=1)
            sep.pack(fill=tk.X, padx=10, pady=(0, 6))

        # Tools
        section("TOOLS")
        tools_frame = tk.Frame(parent, bg=BG_PANEL)
        tools_frame.pack(fill=tk.X, padx=10)
        tool_defs = [
            ("select", "Select / Drag (V)", "Click to select, drag to move, or drag box around multiple platforms."),
            ("draw_platform", "Draw Platform (P)", "Click & drag directly on the canvas to create a new platform box."),
            ("place_enemy", "Place Enemy (E)", "Click anywhere on the canvas to spawn the active enemy in the current wave."),
            ("add_waypoint", "Add Moving WP (W)", "Select a platform first, then click canvas to append a moving waypoint."),
        ]
        for val, lbl, tip in tool_defs:
            rb = tk.Radiobutton(
                tools_frame, text=lbl, value=val, variable=self.tool_var,
                indicatoron=False, bg=BG_CARD, fg=TEXT_MAIN, selectcolor="#2d4b73",
                activebackground="#32415c", activeforeground="#ffffff",
                font=("Segoe UI", 8, "bold"), pady=5, relief=tk.FLAT, cursor="hand2"
            )
            rb.pack(fill=tk.X, pady=2)
            attach_tooltip(rb, lbl, tip)

        # Platforms
        section("ADD PLATFORM (Click to Spawn)")
        p_grid = tk.Frame(parent, bg=BG_PANEL)
        p_grid.pack(fill=tk.X, padx=10)
        presets = [
            ("pass_through", "Pass-Through", "One-way ledge: jump up through it, press Down/drop through."),
            ("solid", "Solid Block", "Blocks hero from below and sides like solid stone."),
            ("moving", "Moving", "Glides smoothly along configurable waypoints; carries fighters."),
            ("breakable", "Breakable", "Shatters after configurable hits/delay and respawns on timer."),
            ("bouncy", "Bouncy Pad", "Launches fighters upward on landing with configurable bounce force."),
            ("slippery", "Slippery Ice", "Reduced friction causing momentum slide when stopping."),
        ]
        for idx, (ptype, label, ptip) in enumerate(presets):
            clr = _rgb_to_hex(cld.PLATFORM_TYPE_COLORS.get(ptype, [100, 100, 100]))
            btn = tk.Button(
                p_grid, text=f"+ {label}",
                command=lambda pt=ptype: self._cmd_quick_add_platform(pt),
                bg=BG_CARD, fg=TEXT_MAIN, activebackground="#33415c", activeforeground="#ffffff",
                relief=tk.FLAT, pady=4, font=("Segoe UI", 8, "bold"),
                highlightthickness=2, highlightbackground=clr, cursor="hand2"
            )
            btn.grid(row=idx // 2, column=idx % 2, sticky="ew", padx=2, pady=2)
            attach_tooltip(btn, f"Add {label}", ptip)
        p_grid.columnconfigure(0, weight=1)
        p_grid.columnconfigure(1, weight=1)

        draw_row = tk.Frame(parent, bg=BG_PANEL)
        draw_row.pack(fill=tk.X, padx=10, pady=(4, 0))
        tk.Label(draw_row, text="Draw Preset:", bg=BG_PANEL, fg=TEXT_MUTED, font=("Segoe UI", 8)).pack(side=tk.LEFT)
        dp_cb = ttk.Combobox(draw_row, textvariable=self.draw_preset_var, state="readonly", width=13,
                             values=list(cld.PLATFORM_TYPES))
        dp_cb.pack(side=tk.RIGHT)
        attach_tooltip(dp_cb, "Draw Platform Preset", "Platform type created when using Draw Platform (P).")

        # Enemies
        section("ENEMY PALETTE (Filter / Add / Paint)")
        es_row = tk.Frame(parent, bg=BG_PANEL)
        es_row.pack(fill=tk.X, padx=10, pady=(0, 4))
        tk.Label(es_row, text="Filter:", bg=BG_PANEL, fg=TEXT_MUTED, font=("Segoe UI", 8)).pack(side=tk.LEFT)
        es_ent = tk.Entry(es_row, textvariable=self.enemy_search_var, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT)
        es_ent.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(4, 0))
        self.enemy_search_var.trace_add("write", lambda *_: self._rebuild_enemy_palette())
        attach_tooltip(es_ent, "Filter Enemies", "Search enemies by name, ID, role, or AI profile.")

        self.enemy_palette_container = tk.Frame(parent, bg=BG_PANEL)
        self.enemy_palette_container.pack(fill=tk.X, padx=10)
        self._rebuild_enemy_palette()

        opt_row = tk.Frame(parent, bg=BG_PANEL)
        opt_row.pack(fill=tk.X, padx=10, pady=(4, 0))
        pe_cb = tk.Checkbutton(opt_row, text="Place Elite", variable=self.place_elite_var,
                               bg=BG_PANEL, fg=ACCENT_ORANGE, selectcolor=BG_INPUT, activebackground=BG_PANEL)
        pe_cb.pack(side=tk.LEFT)
        attach_tooltip(pe_cb, "Place Elite Enemy", "Mark newly spawned enemies as Elite (red aura, super-armor, +25% regen).")
        ss_cb = tk.Checkbutton(opt_row, text="Snap Surface", variable=self.snap_surface_var,
                               bg=BG_PANEL, fg=ACCENT_CYAN, selectcolor=BG_INPUT, activebackground=BG_PANEL)
        ss_cb.pack(side=tk.RIGHT)
        attach_tooltip(ss_cb, "Snap Spawn to Surface", "Automatically rest enemy/hero spawn cleanly onto any platform below the cursor.")

        # Layout Helpers
        section("LAYOUT HELPERS")
        lh = tk.Frame(parent, bg=BG_PANEL)
        lh.pack(fill=tk.X, padx=10)
        helpers = [
            ("Center H", self._cmd_center_selected_platform, "Center selected platform(s) inside the arena width."),
            ("Mirror L<->R", self._cmd_mirror_selected_platform, "Create a mirrored copy of selected platform(s) on the opposite side."),
            ("Align Top", lambda: self._cmd_align_selected_platforms("top"), "Align top edges of multiple selected platforms."),
            ("Align Bottom", lambda: self._cmd_align_selected_platforms("bottom"), "Align bottom edges of multiple selected platforms."),
            ("Align Left", lambda: self._cmd_align_selected_platforms("left"), "Align left edges of multiple selected platforms."),
            ("Align Right", lambda: self._cmd_align_selected_platforms("right"), "Align right edges of multiple selected platforms."),
            ("Distribute H", self._cmd_distribute_platforms_h, "Evenly space 3+ selected platforms horizontally."),
            ("Hero Spawn", lambda: self._select_hero_spawn(), "Select Hero Spawn marker to inspect or reposition X/Y."),
        ]
        for idx, (lbl, cmd, htip) in enumerate(helpers):
            hb = tk.Button(
                lh, text=lbl, command=cmd, bg=BG_CARD, fg=TEXT_MAIN,
                relief=tk.FLAT, pady=3, font=("Segoe UI", 8), cursor="hand2"
            )
            hb.grid(row=idx // 2, column=idx % 2, sticky="ew", padx=2, pady=2)
            attach_tooltip(hb, lbl, htip)
        lh.columnconfigure(0, weight=1)
        lh.columnconfigure(1, weight=1)

        # Difficulty & Validation Card
        section("CAMPAIGN PREVIEW & CHECK")
        self.diff_summary_var = tk.StringVar(value="")
        tk.Label(
            parent, textvariable=self.diff_summary_var, bg=BG_CARD, fg=TEXT_MAIN,
            justify=tk.LEFT, anchor="w", padx=8, pady=6, font=("Consolas", 8),
            highlightthickness=1, highlightbackground=BORDER_CLR
        ).pack(fill=tk.X, padx=10, pady=(0, 6))

        self.val_btn = tk.Button(
            parent, text="Validation: OK", command=self._cmd_show_validation_modal,
            bg="#1f4d35", fg="#c3ffd8", relief=tk.FLAT, padx=8, pady=5,
            font=("Segoe UI", 8, "bold"), cursor="hand2"
        )
        self.val_btn.pack(fill=tk.X, padx=10, pady=(0, 12))
        attach_tooltip(self.val_btn, "Validation & Jump Reachability", "Inspect errors, bounds warnings, and BFS platform jump-reachability checks.")

    def _rebuild_enemy_palette(self):
        container = getattr(self, "enemy_palette_container", None)
        if container is None:
            return
        for child in container.winfo_children():
            child.destroy()

        q = self.enemy_search_var.get().strip().lower()
        for etype, info in cld.ENEMY_CATALOG.items():
            hay = f"{etype} {info.get('name', '')} {info.get('role', '')} {info.get('ai_profile', '')}".lower()
            if q and q not in hay:
                continue
            row = tk.Frame(container, bg=BG_CARD, highlightthickness=1, highlightbackground=BORDER_CLR)
            row.pack(fill=tk.X, pady=3)

            thumb = self._get_palette_enemy_thumb(etype, info)
            if thumb is not None:
                img_lbl = tk.Label(row, image=thumb, bg=BG_CARD)
                img_lbl.pack(side=tk.LEFT, padx=5, pady=4)
            else:
                swatch = tk.Frame(row, bg=info.get("color", "#60a5fa"), width=28, height=28)
                swatch.pack(side=tk.LEFT, padx=5, pady=4)

            meta = tk.Frame(row, bg=BG_CARD)
            meta.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=3)
            tk.Label(meta, text=info["name"], bg=BG_CARD, fg=TEXT_MAIN, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X)
            tk.Label(
                meta,
                text=f"HP:{int(info['max_health'])} DMG:{info['attack_damage']} [{info.get('ai_profile', 'melee')}]",
                bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 7), anchor="w"
            ).pack(fill=tk.X)

            btns = tk.Frame(row, bg=BG_CARD)
            btns.pack(side=tk.RIGHT, padx=4)
            b_add = tk.Button(
                btns, text="+Add", command=lambda et=etype: self._cmd_quick_add_enemy(et),
                bg="#284c72", fg="#ffffff", relief=tk.FLAT, padx=6, pady=2, font=("Segoe UI", 7, "bold"), cursor="hand2"
            )
            b_add.pack(pady=1)
            attach_tooltip(b_add, f"Add {info['name']}", f"Append {info['name']} ({info.get('role', '')}) into active wave.")
            b_pnt = tk.Button(
                btns, text="Paint", command=lambda et=etype: self._select_enemy_paint_tool(et),
                bg="#333c4d", fg=TEXT_MAIN, relief=tk.FLAT, padx=6, pady=2, font=("Segoe UI", 7), cursor="hand2"
            )
            b_pnt.pack(pady=1)
            attach_tooltip(b_pnt, f"Paint {info['name']}", "Switch to Place Enemy tool and click on canvas to drop this enemy anywhere.")

    # ──────────────────────────────────────────────────────────────────────────
    #  BOTTOM WAVE TABS & TIMELINE
    # ──────────────────────────────────────────────────────────────────────────
    def _build_bottom_timeline(self, parent):
        dock = tk.Frame(parent, bg=BG_PANEL, height=220, highlightthickness=1, highlightbackground=BORDER_CLR)
        dock.pack(side=tk.BOTTOM, fill=tk.X)
        dock.pack_propagate(False)

        # Top bar: Wave tabs + wave ops + playback controls
        top_bar = tk.Frame(dock, bg=BG_CARD, height=34)
        top_bar.pack(side=tk.TOP, fill=tk.X)

        self.wave_tabs_frame = tk.Frame(top_bar, bg=BG_CARD)
        self.wave_tabs_frame.pack(side=tk.LEFT, padx=4, pady=3)

        wave_ops = tk.Frame(top_bar, bg=BG_CARD)
        wave_ops.pack(side=tk.LEFT, padx=4)
        wave_tips = {
            "+Wave": ("Add Wave", "Append a new wave to this level"),
            "Dup": ("Duplicate Wave", "Duplicate the currently active wave"),
            "Del": ("Delete Wave", "Delete the active wave (requires >= 1 wave)"),
            "◀": ("Move Wave Earlier", "Move active wave earlier in the wave order"),
            "▶": ("Move Wave Later", "Move active wave later in the wave order"),
        }
        for lbl, cmd in [
            ("+Wave", self._cmd_add_wave),
            ("Dup", self._cmd_dup_wave),
            ("Del", self._cmd_del_wave),
            ("◀", lambda: self._cmd_move_wave(-1)),
            ("▶", lambda: self._cmd_move_wave(1)),
        ]:
            b_wo = tk.Button(
                wave_ops, text=lbl, command=cmd, bg="#2c3649", fg=TEXT_MAIN,
                relief=tk.FLAT, padx=6, pady=2, font=("Segoe UI", 8, "bold"), cursor="hand2"
            )
            b_wo.pack(side=tk.LEFT, padx=1)
            attach_tooltip(b_wo, *wave_tips[lbl])

        tk.Label(top_bar, text="Reward:", bg=BG_CARD, fg=TEXT_MUTED, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=(8, 2))
        self.wave_reward_var = tk.StringVar(value="auto")
        self.wave_reward_cb = ttk.Combobox(
            top_bar, textvariable=self.wave_reward_var, state="readonly", width=18,
            values=[f"{rid} - {lbl}" for rid, lbl in cld.REWARD_OPTIONS]
        )
        self.wave_reward_cb.pack(side=tk.LEFT, padx=2)
        self.wave_reward_cb.bind("<<ComboboxSelected>>", self._on_wave_reward_changed)
        attach_tooltip(self.wave_reward_cb, "Wave Clear Reward", "Post-wave bonus item/heal/reward granted on wave clear")

        # Playback controls (right side)
        pb = tk.Frame(top_bar, bg=BG_CARD)
        pb.pack(side=tk.RIGHT, padx=6)
        self.play_btn = tk.Button(
            pb, text="▶ Preview", command=self._toggle_playback,
            bg="#26547c", fg="#ffffff", relief=tk.FLAT, padx=8, pady=2, font=("Segoe UI", 8, "bold"), cursor="hand2"
        )
        self.play_btn.pack(side=tk.LEFT, padx=2)
        tk.Button(
            pb, text="⟲", command=self._reset_playback,
            bg="#2c3649", fg=TEXT_MAIN, relief=tk.FLAT, padx=6, pady=2, font=("Segoe UI", 8, "bold"), cursor="hand2"
        ).pack(side=tk.LEFT, padx=2)
        self.clock_lbl = tk.Label(pb, text="0.0s", bg=BG_CARD, fg=ACCENT_CYAN, font=("Consolas", 9, "bold"), width=6)
        self.clock_lbl.pack(side=tk.LEFT, padx=2)
        ttk.Combobox(pb, textvariable=self.playback_speed_var, state="readonly", width=5,
                     values=["0.5x", "1.0x", "2.0x"]).pack(side=tk.LEFT, padx=2)

        # Batch tools strip
        batch = tk.Frame(dock, bg=BG_PANEL, height=28)
        batch.pack(side=tk.TOP, fill=tk.X, padx=6, pady=2)
        tk.Label(batch, text="SPAWN TIMELINE (drag pills horizontally to adjust delay)",
                 bg=BG_PANEL, fg=TEXT_MUTED, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT)

        b_right = tk.Frame(batch, bg=BG_PANEL)
        b_right.pack(side=tk.RIGHT)
        tk.Label(b_right, text="Stagger ms:", bg=BG_PANEL, fg=TEXT_MUTED, font=("Segoe UI", 8)).pack(side=tk.LEFT)
        self.stagger_ms_var = tk.IntVar(value=1500)
        tk.Spinbox(b_right, from_=0, to=10000, increment=100, textvariable=self.stagger_ms_var,
                   width=6, bg=BG_INPUT, fg=TEXT_MAIN, buttonbackground=BG_CARD, relief=tk.FLAT).pack(side=tk.LEFT, padx=(2, 4))
        batch_tips = {
            "Auto-Stagger": ("Auto-Stagger Delays", "Space out spawn delays evenly across the active wave"),
            "Sort Time": ("Sort By Spawn Delay", "Sort enemies in the active wave by ascending spawn delay"),
            "Mirror Flanks L<->R": ("Mirror Flanks L<->R", "Alternate wave enemy X positions between left (12%) and right (86%) flanks"),
            "+Flank Pair": ("Add Synchronized Flank Pair", "Spawn a synchronized left & right flank pair of the selected palette enemy"),
        }
        for lbl, cmd in [
            ("Auto-Stagger", self._cmd_auto_stagger_wave),
            ("Sort Time", self._cmd_sort_wave_by_time),
            ("Mirror Flanks L<->R", self._cmd_mirror_wave_flanks),
            ("+Flank Pair", self._cmd_add_flank_pair),
        ]:
            b_br = tk.Button(
                b_right, text=lbl, command=cmd, bg=BG_CARD, fg=TEXT_MAIN,
                relief=tk.FLAT, padx=7, pady=2, font=("Segoe UI", 8), cursor="hand2"
            )
            b_br.pack(side=tk.LEFT, padx=2)
            attach_tooltip(b_br, *batch_tips[lbl])

        # Timeline canvas
        self.timeline_canvas = tk.Canvas(dock, bg=BG_INPUT, highlightthickness=1, highlightbackground=BORDER_CLR)
        self.timeline_canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))
        self.timeline_canvas.bind("<Configure>", lambda _e: self._redraw_timeline())
        self.timeline_canvas.bind("<ButtonPress-1>", self._on_timeline_down)
        self.timeline_canvas.bind("<B1-Motion>", self._on_timeline_drag)
        self.timeline_canvas.bind("<ButtonRelease-1>", self._on_timeline_up)

    # ──────────────────────────────────────────────────────────────────────────
    #  RIGHT NOTEBOOK (Inspector / Wave List / Level Settings)
    # ──────────────────────────────────────────────────────────────────────────
    def _build_right_notebook(self, parent):
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Tab 1: Inspector (scrollable)
        insp_tab = self._build_scrollable_panel(self.notebook, width=342)
        self.inspector_inner = insp_tab.inner
        self.notebook.add(insp_tab.outer, text="Inspector")

        # Tab 2: Wave Enemy Table + Threat Graph
        wave_tab = tk.Frame(self.notebook, bg=BG_PANEL)
        self.notebook.add(wave_tab, text="Wave List")
        self._build_wave_list_tab(wave_tab)

        # Tab 3: Level Settings & Progression
        lvl_tab = self._build_scrollable_panel(self.notebook, width=342)
        self.notebook.add(lvl_tab.outer, text="Level Settings")
        self._build_level_settings_tab(lvl_tab.inner)

        # Tab 4: Scene Objects Outliner
        out_tab = tk.Frame(self.notebook, bg=BG_PANEL)
        self.notebook.add(out_tab, text="Outliner")
        self._build_outliner_tab(out_tab)

    def _build_wave_list_tab(self, parent):
        cols = ("idx", "type", "delay", "x", "y", "mult", "elite")
        self.wave_tree = ttk.Treeview(parent, columns=cols, show="headings", selectmode="browse")
        headers = [
            ("idx", "#", 28),
            ("type", "Enemy", 104),
            ("delay", "Delay", 50),
            ("x", "X", 42),
            ("y", "Y", 42),
            ("mult", "HP/D/S", 74),
            ("elite", "Elite", 40),
        ]
        for c, title, w in headers:
            self.wave_tree.heading(c, text=title)
            self.wave_tree.column(c, width=w, anchor="center" if c != "type" else "w")

        sb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.wave_tree.yview)
        self.wave_tree.configure(yscrollcommand=sb.set)
        self.wave_tree.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=6, pady=6)
        sb.place(relx=1.0, rely=0.0, relheight=0.72, anchor="ne")
        self.wave_tree.bind("<<TreeviewSelect>>", self._on_wave_tree_select)

        tk.Label(parent, text="WAVE THREAT & POWER GRAPH", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, padx=8, pady=(2, 1))
        self.threat_canvas = tk.Canvas(parent, height=68, bg=BG_INPUT, highlightthickness=1, highlightbackground=BORDER_CLR)
        self.threat_canvas.pack(fill=tk.X, padx=6, pady=(0, 6))
        self.threat_canvas.bind("<Configure>", lambda _e: self._redraw_threat_graph())
        attach_tooltip(self.threat_canvas, "Wave Threat Graph", "Shows relative effective HP & enemy volume per wave (gold outline = active wave).")

        btn_bar = tk.Frame(parent, bg=BG_PANEL)
        btn_bar.pack(side=tk.BOTTOM, fill=tk.X, padx=6, pady=6)
        for lbl, cmd in [
            ("+ Add", lambda: self._cmd_quick_add_enemy(self.place_enemy_type_var.get())),
            ("Duplicate", self._cmd_duplicate_selected),
            ("Delete", self._cmd_delete_selected),
        ]:
            tk.Button(
                btn_bar, text=lbl, command=cmd, bg=BG_CARD, fg=TEXT_MAIN,
                relief=tk.FLAT, padx=8, pady=4, font=("Segoe UI", 8, "bold"), cursor="hand2"
            ).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

    def _build_outliner_tab(self, parent):
        tk.Label(parent, text="SCENE OUTLINER (Click item to select & focus)", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold"), anchor="w").pack(fill=tk.X, padx=8, pady=(8, 4))
        self.outliner_tree = ttk.Treeview(parent, show="tree", selectmode="browse")
        osb = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=self.outliner_tree.yview)
        self.outliner_tree.configure(yscrollcommand=osb.set)
        self.outliner_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0), pady=(0, 8))
        osb.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 6), pady=(0, 8))
        self.outliner_tree.bind("<<TreeviewSelect>>", self._on_outliner_select)

    def _build_level_settings_tab(self, parent):
        def add_row(label, widget_fn):
            row = tk.Frame(parent, bg=BG_PANEL)
            row.pack(fill=tk.X, padx=10, pady=3)
            tk.Label(row, text=label, bg=BG_PANEL, fg=TEXT_MUTED, width=13, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            w = widget_fn(row)
            w.pack(side=tk.RIGHT, fill=tk.X, expand=True)
            return w

        tk.Label(parent, text="LEVEL METADATA", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 4))

        self.lvl_id_var = tk.IntVar(value=3)
        self.lvl_title_var = tk.StringVar()
        self.lvl_short_var = tk.StringVar()
        self.lvl_env_var = tk.StringVar()
        self.lvl_bg_var = tk.StringVar()
        self.lvl_diff_var = tk.StringVar()
        self.lvl_stars_var = tk.IntVar(value=2)
        self.lvl_boss_var = tk.BooleanVar(value=False)
        self.lvl_h1_var = tk.StringVar()
        self.lvl_h2_var = tk.StringVar()
        self.lvl_h3_var = tk.StringVar()
        self.hero_x_var = tk.IntVar(value=320)
        self.hero_y_var = tk.IntVar(value=cld.GROUND_Y)
        self.arena_w_var = tk.IntVar(value=cld.ARENA_WIDTH)
        self.parallax_spd_var = tk.DoubleVar(value=0.40)
        self.max_slots_var = tk.IntVar(value=4)
        self.max_ability_var = tk.IntVar(value=2)
        self.hero_pts_gain_var = tk.IntVar(value=0)
        self.item_pts_gain_var = tk.IntVar(value=0)
        self.max_forge_rank_var = tk.IntVar(value=5)
        self.lem_hp_var = tk.DoubleVar(value=1.0)
        self.lem_dmg_var = tk.DoubleVar(value=1.0)
        self.lem_spd_var = tk.DoubleVar(value=1.0)
        self.cum_pts_lbl_var = tk.StringVar(value="Cumulative Pts: Hero 0 | Item 0")

        add_row("Level ID:", lambda r: tk.Spinbox(r, from_=1, to=999, textvariable=self.lvl_id_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        add_row("Full Title:", lambda r: tk.Entry(r, textvariable=self.lvl_title_var, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT))
        add_row("Short Name:", lambda r: tk.Entry(r, textvariable=self.lvl_short_var, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT))

        def _make_bg_row(r):
            wrap = tk.Frame(r, bg=BG_PANEL)
            self.lvl_bg_cb = ttk.Combobox(wrap, textvariable=self.lvl_bg_var, state="readonly", values=list(cld.BACKGROUND_CATALOG.keys()))
            self.lvl_bg_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_bg_selected())
            self.lvl_bg_cb.pack(side=tk.LEFT, fill=tk.X, expand=True)
            b_browse = tk.Button(wrap, text="Studio", command=lambda: self._cmd_open_registry_studio(2), bg=BG_CARD, fg=ACCENT_CYAN, relief=tk.FLAT, padx=6, font=("Segoe UI", 7, "bold"))
            b_browse.pack(side=tk.RIGHT, padx=(4, 0))
            attach_tooltip(b_browse, "Open Background Registry", "Preview or add new PNG/GIF backgrounds in Registry Studio.")
            return wrap

        add_row("Background:", _make_bg_row)
        add_row("Environment:", lambda r: tk.Entry(r, textvariable=self.lvl_env_var, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT))
        add_row("Base Diff:", lambda r: ttk.Combobox(r, textvariable=self.lvl_diff_var, state="readonly", values=["EASY", "NORMAL", "HARD"]))
        add_row("Stars (1-3):", lambda r: tk.Spinbox(r, from_=1, to=3, textvariable=self.lvl_stars_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))

        boss_row = tk.Frame(parent, bg=BG_PANEL)
        boss_row.pack(fill=tk.X, padx=10, pady=3)
        tk.Checkbutton(boss_row, text="Boss Level (Crimson Badge)", variable=self.lvl_boss_var,
                       bg=BG_PANEL, fg=ACCENT_RED, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT)
        tk.Button(boss_row, text="Accent Color", command=self._cmd_pick_level_accent,
                  bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, padx=8, pady=2, font=("Segoe UI", 8)).pack(side=tk.RIGHT)

        tk.Label(parent, text="ARENA WIDTH & PARALLAX CAMERA", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 4))
        aw_spin = add_row("Arena Width:", lambda r: tk.Spinbox(r, from_=1280, to=4096, increment=160, textvariable=self.arena_w_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        attach_tooltip(aw_spin, "Arena Width (px)", "Set > 1280 (e.g., 1920 or 2560) to enable smooth scrolling parallax camera.")
        aw_btns = tk.Frame(parent, bg=BG_PANEL)
        aw_btns.pack(fill=tk.X, padx=10, pady=2)
        for pw_val, plbl in [(1280, "1280 (Std)"), (1920, "1920 (1.5x)"), (2560, "2560 (2x)")]:
            tk.Button(aw_btns, text=plbl, command=lambda nv=pw_val: (self.arena_w_var.set(nv), self._apply_level_settings_from_ui()),
                      bg=BG_CARD, fg=ACCENT_CYAN, relief=tk.FLAT, font=("Segoe UI", 7, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        ps_spin = add_row("Parallax Spd:", lambda r: tk.Spinbox(r, from_=0.0, to=1.0, increment=0.05, format="%.2f", textvariable=self.parallax_spd_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        attach_tooltip(ps_spin, "Parallax Scroll Factor", "0.0 = fixed sky, 0.40 = classic parallax depth, 1.0 = locked to world.")

        tk.Label(parent, text="PROGRESSION, SLOTS & ENEMY MULTS", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 4))
        ms_s = add_row("Max Slots (1-10):", lambda r: tk.Spinbox(r, from_=1, to=10, textvariable=self.max_slots_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        attach_tooltip(ms_s, "Max Equipped Item Slots", "Number of item slots allowed in this level (zero-overlap UI supports up to 10).")
        add_row("Max Ability (0-10):", lambda r: tk.Spinbox(r, from_=0, to=10, textvariable=self.max_ability_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        hp_s = add_row("Hero Pts Gain:", lambda r: tk.Spinbox(r, from_=0, to=50, textvariable=self.hero_pts_gain_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        attach_tooltip(hp_s, "Hero Upgrade Points Gained", "Cumulative points earned by this stage (total Hero Pts sums levels 1..ID).")
        ip_s = add_row("Item Pts Gain:", lambda r: tk.Spinbox(r, from_=0, to=50, textvariable=self.item_pts_gain_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        attach_tooltip(ip_s, "Item Forge Points Gained", "Cumulative Item Forge points available at this stage.")
        add_row("Max Forge Rank:", lambda r: tk.Spinbox(r, from_=1, to=15, textvariable=self.max_forge_rank_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        tk.Label(parent, textvariable=self.cum_pts_lbl_var, bg=BG_CARD, fg=ACCENT_CYAN, font=("Consolas", 8), pady=4, padx=8).pack(fill=tk.X, padx=10, pady=3)
        add_row("Enemy HP Mult:", lambda r: tk.Spinbox(r, from_=0.1, to=20.0, increment=0.1, format="%.2f", textvariable=self.lem_hp_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        add_row("Enemy DMG Mult:", lambda r: tk.Spinbox(r, from_=0.1, to=20.0, increment=0.1, format="%.2f", textvariable=self.lem_dmg_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        add_row("Enemy Spd Mult:", lambda r: tk.Spinbox(r, from_=0.1, to=5.0, increment=0.05, format="%.2f", textvariable=self.lem_spd_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))

        tk.Label(parent, text="TOOLTIP HIGHLIGHTS", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 4))
        for i, hv in enumerate((self.lvl_h1_var, self.lvl_h2_var, self.lvl_h3_var), 1):
            add_row(f"Line {i}:", lambda r, v=hv: tk.Entry(r, textvariable=v, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT))

        h_btns = tk.Frame(parent, bg=BG_PANEL)
        h_btns.pack(fill=tk.X, padx=10, pady=4)
        tk.Button(h_btns, text="Auto-Fill Highlights", command=self._cmd_autofill_highlights,
                  bg=BG_CARD, fg=ACCENT_CYAN, relief=tk.FLAT, padx=8, pady=4, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 3))
        tk.Button(h_btns, text="Apply All Settings", command=self._apply_level_settings_from_ui,
                  bg="#284c72", fg="#ffffff", relief=tk.FLAT, padx=8, pady=4, font=("Segoe UI", 8, "bold")).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(3, 0))

        tk.Label(parent, text="HERO SPAWN POSITION", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10, 4))
        self.lvl_hero_x_sb = add_row("Hero Spawn X:", lambda r: tk.Spinbox(r, from_=25, to=4071, textvariable=self.hero_x_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        add_row("Hero Spawn Y:", lambda r: tk.Spinbox(r, from_=60, to=cld.GROUND_Y, textvariable=self.hero_y_var, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT))
        hs_btn = tk.Frame(parent, bg=BG_PANEL)
        hs_btn.pack(fill=tk.X, padx=10, pady=3)
        tk.Button(hs_btn, text="Apply Spawn", command=self._apply_level_settings_from_ui,
                  bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, pady=3, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        tk.Button(hs_btn, text="Reset Default", command=self._cmd_reset_hero_spawn,
                  bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, pady=3, font=("Segoe UI", 8)).pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(2, 0))

        # Saved custom JSON files list
        tk.Label(parent, text="SAVED IN campaign_levels/", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(12, 4))
        self.saved_listbox = tk.Listbox(parent, height=6, bg=BG_INPUT, fg=TEXT_MAIN, selectbackground="#2d4b73", relief=tk.FLAT, font=("Consolas", 8))
        self.saved_listbox.pack(fill=tk.X, padx=10)
        sb_bar = tk.Frame(parent, bg=BG_PANEL)
        sb_bar.pack(fill=tk.X, padx=10, pady=(4, 12))
        tk.Button(sb_bar, text="Load", command=self._cmd_load_selected_saved, bg="#284c72", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(sb_bar, text="Refresh", command=self._refresh_saved_listbox, bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(sb_bar, text="Delete", command=self._cmd_delete_selected_saved, bg="#5c2424", fg="#ffd0d0", relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

    # ──────────────────────────────────────────────────────────────────────────
    #  CONTEXTUAL INSPECTOR REBUILD
    # ──────────────────────────────────────────────────────────────────────────
    def _rebuild_inspector(self):
        for child in self.inspector_inner.winfo_children():
            child.destroy()

        parent = self.inspector_inner

        if self.selected_kind == "platform" and self.selected_platforms:
            idx = sorted(self.selected_platforms)[0]
            if 0 <= idx < len(self.level_data["platforms"]):
                self._build_platform_inspector(parent, idx)
                return

        if self.selected_kind == "waypoint" and self.selected_waypoint is not None:
            p_idx, wp_idx = self.selected_waypoint
            if 0 <= p_idx < len(self.level_data["platforms"]):
                self._build_platform_inspector(parent, p_idx, focus_wp=wp_idx)
                return

        if self.selected_kind == "enemy" and self.selected_enemy is not None:
            w_idx, e_idx = self.selected_enemy
            waves = self.level_data["waves"]
            if 0 <= w_idx < len(waves) and 0 <= e_idx < len(waves[w_idx]["enemies"]):
                self._build_enemy_inspector(parent, w_idx, e_idx)
                return

        if self.selected_kind == "hero":
            self._build_hero_spawn_inspector(parent)
            return

        # Empty selection guide
        tk.Label(parent, text="NO ITEM SELECTED", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=12, pady=(14, 6))
        guide = (
            "Quick Controls:\n"
            "• Click any platform, enemy, waypoint, or Hero Spawn to edit.\n"
            "• Drag platforms/enemies directly on the arena canvas.\n"
            "• Drag platform edge/corner handles to resize.\n"
            "• Shift+Click or drag marquee to multi-select platforms.\n"
            "• Tool 'Draw Platform (P)': drag anywhere to create a ledge.\n"
            "• Tool 'Place Enemy (E)': click canvas to drop an enemy.\n"
            "• Tool 'Add Waypoint (W)': click to extend moving path.\n"
            "• Arrow keys nudge selected item (Shift = 10px).\n"
            "• Drag spawn pills on the bottom Timeline to adjust timing.\n"
            "• Right-click canvas/objects for quick context actions.\n"
            "• Click 'Save to Campaign' to auto-load into Campaign Mode!"
        )
        tk.Label(parent, text=guide, bg=BG_PANEL, fg=TEXT_MUTED, justify=tk.LEFT, wraplength=295, font=("Segoe UI", 8)).pack(anchor="w", padx=12, pady=4)

    def _build_platform_inspector(self, parent, plat_idx: int, focus_wp: int = None):
        p = self.level_data["platforms"][plat_idx]
        multi = len(self.selected_platforms) > 1
        title = f"PLATFORM #{plat_idx + 1}" + (f" (+{len(self.selected_platforms) - 1} more)" if multi else "")
        tk.Label(parent, text=title, bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 4))

        def commit(_e=None):
            if self._syncing_inspector:
                return
            self._push_undo()
            old_x, old_y = p["x"], p["y"]
            p["x"] = int(v_x.get())
            p["y"] = int(v_y.get())
            p["width"] = max(20, int(v_w.get()))
            p["height"] = max(8, int(v_h.get()))
            p["platform_type"] = v_type.get()
            p["z_order"] = int(v_z.get())
            p["active"] = bool(v_active.get())
            p["visible"] = bool(v_visible.get())
            p["opacity"] = max(0, min(255, int(v_opacity.get())))
            p["image_mode"] = v_imode.get()
            p["friction"] = max(0.1, float(v_fric.get()))
            p["bounce_force"] = max(0.0, float(v_bounce.get()))
            p["breakable_hp"] = max(0, int(v_bhp.get()))
            p["break_delay"] = max(0, int(v_bdel.get()))
            p["respawn_time"] = max(0, int(v_resp.get()))
            p["move_speed"] = max(0.1, float(v_mspeed.get()))
            p["move_loop"] = bool(v_mloop.get())
            p["hitbox_offset_x"] = int(v_hox.get())
            p["hitbox_offset_y"] = int(v_hoy.get())
            hw_txt = v_hw.get().strip()
            p["hitbox_width"] = max(10, int(hw_txt)) if hw_txt else None
            p["hitbox_height"] = max(2, int(v_hh.get()))
            p["landing_tolerance"] = max(1.0, float(v_ltol.get()))
            p["edge_forgiveness"] = max(0.0, float(v_eforg.get()))
            p["debug_show_hitbox"] = bool(v_hdbg.get())

            if p["move_path"] and (p["x"], p["y"]) != (old_x, old_y):
                if p["move_path"][0] == [old_x, old_y]:
                    p["move_path"][0] = [p["x"], p["y"]]
            if p["platform_type"] == "moving" and len(p["move_path"]) < 2:
                x2 = min(self._arena_w() - p["width"] - 20, p["x"] + 200)
                if x2 == p["x"]:
                    x2 = max(20, p["x"] - 200)
                p["move_path"] = [[p["x"], p["y"]], [x2, p["y"]]]

            self.level_data["platforms"][plat_idx] = cld.normalize_platform_dict(p)
            self._mark_dirty()
            self._refresh_all(rebuild_inspector=False)

        def row_pair(lbl1, w1_fn, lbl2, w2_fn):
            f = tk.Frame(parent, bg=BG_PANEL)
            f.pack(fill=tk.X, padx=10, pady=2)
            tk.Label(f, text=lbl1, bg=BG_PANEL, fg=TEXT_MUTED, width=6, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            w1 = w1_fn(f)
            w1.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
            tk.Label(f, text=lbl2, bg=BG_PANEL, fg=TEXT_MUTED, width=6, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            w2 = w2_fn(f)
            w2.pack(side=tk.LEFT, fill=tk.X, expand=True)

        v_x = tk.IntVar(value=p["x"])
        v_y = tk.IntVar(value=p["y"])
        v_w = tk.IntVar(value=p["width"])
        v_h = tk.IntVar(value=p["height"])
        v_type = tk.StringVar(value=p["platform_type"])
        v_z = tk.IntVar(value=p["z_order"])
        v_active = tk.BooleanVar(value=p["active"])
        v_visible = tk.BooleanVar(value=p["visible"])
        v_opacity = tk.IntVar(value=p["opacity"])
        v_imode = tk.StringVar(value=p["image_mode"])
        v_fric = tk.DoubleVar(value=p["friction"])
        v_bounce = tk.DoubleVar(value=p["bounce_force"])
        v_bhp = tk.IntVar(value=p["breakable_hp"])
        v_bdel = tk.IntVar(value=p["break_delay"])
        v_resp = tk.IntVar(value=p["respawn_time"])
        v_mspeed = tk.DoubleVar(value=p["move_speed"])
        v_mloop = tk.BooleanVar(value=p["move_loop"])
        v_hox = tk.IntVar(value=p["hitbox_offset_x"])
        v_hoy = tk.IntVar(value=p["hitbox_offset_y"])
        v_hw = tk.StringVar(value="" if p["hitbox_width"] is None else str(p["hitbox_width"]))
        v_hh = tk.IntVar(value=p["hitbox_height"])
        v_ltol = tk.DoubleVar(value=p["landing_tolerance"])
        v_eforg = tk.DoubleVar(value=p["edge_forgiveness"])
        v_hdbg = tk.BooleanVar(value=p["debug_show_hitbox"])

        def sb(f, var, lo, hi, inc=1, fmt=None):
            kw = {"format": fmt} if fmt else {}
            w = tk.Spinbox(f, from_=lo, to=hi, increment=inc, textvariable=var, command=commit,
                           width=7, bg=BG_INPUT, fg=TEXT_MAIN, buttonbackground=BG_CARD, relief=tk.FLAT, **kw)
            w.bind("<Return>", commit)
            w.bind("<FocusOut>", commit)
            return w

        aw = self._arena_w()
        row_pair("X:", lambda f: sb(f, v_x, -200, aw + 200, 4),
                 "Y:", lambda f: sb(f, v_y, 0, cld.ARENA_HEIGHT, 4))
        row_pair("W:", lambda f: sb(f, v_w, 20, aw, 10),
                 "H:", lambda f: sb(f, v_h, 8, 300, 2))

        type_f = tk.Frame(parent, bg=BG_PANEL)
        type_f.pack(fill=tk.X, padx=10, pady=3)
        tk.Label(type_f, text="Type:", bg=BG_PANEL, fg=TEXT_MUTED, width=6, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        tcb = ttk.Combobox(type_f, textvariable=v_type, state="readonly", width=13, values=list(cld.PLATFORM_TYPES))
        tcb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        tcb.bind("<<ComboboxSelected>>", commit)
        tk.Label(type_f, text="Z:", bg=BG_PANEL, fg=TEXT_MUTED, font=("Segoe UI", 8)).pack(side=tk.LEFT)
        sb(type_f, v_z, -10, 10, 1).pack(side=tk.LEFT)

        chk_f = tk.Frame(parent, bg=BG_PANEL)
        chk_f.pack(fill=tk.X, padx=10, pady=2)
        tk.Checkbutton(chk_f, text="Active", variable=v_active, command=commit, bg=BG_PANEL, fg=TEXT_MAIN, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT)
        tk.Checkbutton(chk_f, text="Visible", variable=v_visible, command=commit, bg=BG_PANEL, fg=TEXT_MAIN, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT, padx=8)

        # Appearance
        tk.Label(parent, text="APPEARANCE & TEXTURE", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        col_f = tk.Frame(parent, bg=BG_PANEL)
        col_f.pack(fill=tk.X, padx=10, pady=2)
        hex_c = _rgb_to_hex(p["color"])
        tk.Button(col_f, text=f"Color {hex_c}", bg=hex_c, fg="#ffffff",
                  command=lambda: self._cmd_pick_platform_color(plat_idx), relief=tk.FLAT, padx=8, pady=3, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT)
        for sw_rgb in ((72, 108, 96), (78, 56, 98), (96, 104, 122), (146, 94, 58), (62, 152, 118), (98, 168, 214)):
            tk.Button(col_f, text=" ", width=2, bg=_rgb_to_hex(sw_rgb), relief=tk.FLAT,
                      command=lambda c=sw_rgb: self._set_platform_color(plat_idx, list(c))).pack(side=tk.LEFT, padx=1)

        op_f = tk.Frame(parent, bg=BG_PANEL)
        op_f.pack(fill=tk.X, padx=10, pady=2)
        tk.Label(op_f, text="Opacity:", bg=BG_PANEL, fg=TEXT_MUTED, width=8, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        sc = tk.Scale(op_f, from_=0, to=255, orient=tk.HORIZONTAL, variable=v_opacity, showvalue=True,
                      bg=BG_PANEL, fg=TEXT_MAIN, highlightthickness=0, troughcolor=BG_INPUT,
                      command=lambda _v: None)
        sc.pack(side=tk.RIGHT, fill=tk.X, expand=True)
        sc.bind("<ButtonRelease-1>", commit)

        img_f = tk.Frame(parent, bg=BG_PANEL)
        img_f.pack(fill=tk.X, padx=10, pady=2)
        img_lbl = os.path.basename(p["image_path"]) if p.get("image_path") else "(Solid Bevel)"
        tk.Label(img_f, text=img_lbl, bg=BG_INPUT, fg=TEXT_MUTED, anchor="w", padx=4, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True)
        tk.Button(img_f, text="Browse", command=lambda: self._cmd_browse_platform_image(plat_idx),
                  bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, padx=6, font=("Segoe UI", 8)).pack(side=tk.LEFT, padx=2)
        tk.Button(img_f, text="Clear", command=lambda: self._cmd_clear_platform_image(plat_idx),
                  bg=BG_CARD, fg=TEXT_MUTED, relief=tk.FLAT, padx=5, font=("Segoe UI", 8)).pack(side=tk.LEFT)

        im_f = tk.Frame(parent, bg=BG_PANEL)
        im_f.pack(fill=tk.X, padx=10, pady=2)
        tk.Label(im_f, text="Img Mode:", bg=BG_PANEL, fg=TEXT_MUTED, width=9, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        icb = ttk.Combobox(im_f, textvariable=v_imode, state="readonly", values=list(cld.IMAGE_MODES))
        icb.pack(side=tk.RIGHT, fill=tk.X, expand=True)
        icb.bind("<<ComboboxSelected>>", commit)

        # Behavior
        tk.Label(parent, text="BEHAVIOR (Friction / Bounce / Breakable)", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        row_pair("Friction:", lambda f: sb(f, v_fric, 0.2, 3.0, 0.05, "%.2f"),
                 "Bounce:", lambda f: sb(f, v_bounce, 0.0, 40.0, 1.0, "%.1f"))
        row_pair("BreakHP:", lambda f: sb(f, v_bhp, 0, 50, 1),
                 "DelayMs:", lambda f: sb(f, v_bdel, 0, 10000, 50))
        row_pair("Respawn:", lambda f: sb(f, v_resp, 0, 30000, 250),
                 "MoveSpd:", lambda f: sb(f, v_mspeed, 0.1, 15.0, 0.1, "%.2f"))

        # Moving Waypoints
        tk.Label(parent, text="MOVING WAYPOINTS", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        wp_hdr = tk.Frame(parent, bg=BG_PANEL)
        wp_hdr.pack(fill=tk.X, padx=10, pady=2)
        tk.Checkbutton(wp_hdr, text="Loop Path (off = Ping-Pong)", variable=v_mloop, command=commit,
                       bg=BG_PANEL, fg=TEXT_MAIN, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT)

        wp_list = tk.Listbox(parent, height=4, bg=BG_INPUT, fg=TEXT_MAIN, selectbackground="#2d4b73", relief=tk.FLAT, font=("Consolas", 8))
        wp_list.pack(fill=tk.X, padx=10)
        for wi, pt in enumerate(p.get("move_path") or []):
            wp_list.insert(tk.END, f"WP{wi}: ({pt[0]}, {pt[1]})")
        if focus_wp is not None and 0 <= focus_wp < wp_list.size():
            wp_list.selection_set(focus_wp)

        wp_btns = tk.Frame(parent, bg=BG_PANEL)
        wp_btns.pack(fill=tk.X, padx=10, pady=3)
        tk.Button(wp_btns, text="+WP (+180px)", command=lambda: self._cmd_add_waypoint(plat_idx),
                  bg=BG_CARD, fg=ACCENT_PURPLE, relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(wp_btns, text="Del WP", command=lambda: self._cmd_remove_waypoint(plat_idx, wp_list),
                  bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)
        tk.Button(wp_btns, text="Clear Path", command=lambda: self._cmd_clear_waypoints(plat_idx),
                  bg=BG_CARD, fg=TEXT_MUTED, relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

        # Hitbox
        tk.Label(parent, text="HITBOX TUNING", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        def mk_hb_w_entry(f):
            ew = tk.Entry(f, textvariable=v_hw, width=7, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT)
            ew.bind("<Return>", commit)
            ew.bind("<FocusOut>", commit)
            return ew

        row_pair("Off X:", lambda f: sb(f, v_hox, -200, 200, 2),
                 "Off Y:", lambda f: sb(f, v_hoy, -100, 100, 2))
        row_pair("HB W:", mk_hb_w_entry,
                 "HB H:", lambda f: sb(f, v_hh, 2, 100, 1))
        row_pair("LandTol:", lambda f: sb(f, v_ltol, 1.0, 40.0, 0.5, "%.1f"),
                 "EdgeFrg:", lambda f: sb(f, v_eforg, 0.0, 50.0, 1.0, "%.1f"))
        tk.Checkbutton(parent, text="Debug Show Hitbox In-Game", variable=v_hdbg, command=commit,
                       bg=BG_PANEL, fg=TEXT_MUTED, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(anchor="w", padx=10, pady=2)

        # Actions
        act_f = tk.Frame(parent, bg=BG_PANEL)
        act_f.pack(fill=tk.X, padx=10, pady=(10, 12))
        tk.Button(act_f, text="Duplicate", command=self._cmd_duplicate_selected, bg="#284c72", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        tk.Button(act_f, text="Mirror", command=self._cmd_mirror_selected_platform, bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        tk.Button(act_f, text="Delete", command=self._cmd_delete_selected, bg="#6e2323", fg="#ffd0d0", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

    def _build_enemy_inspector(self, parent, wave_idx: int, enemy_idx: int):
        e = self.level_data["waves"][wave_idx]["enemies"][enemy_idx]
        aw = self._arena_w()
        tk.Label(parent, text=f"WAVE {wave_idx + 1} — ENEMY #{enemy_idx + 1}", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(10, 4))

        base_info = cld.ENEMY_CATALOG.get(e["type"], cld.ENEMY_CATALOG["CrystalMauler"])
        v_type = tk.StringVar(value=e["type"])
        v_cname = tk.StringVar(value=e.get("custom_name") or "")
        v_x = tk.IntVar(value=int(e["x"]))
        v_ground = tk.BooleanVar(value=(e.get("y") is None))
        v_y = tk.IntVar(value=cld.GROUND_Y if e.get("y") is None else int(e["y"]))
        v_delay = tk.IntVar(value=int(e["delay"]))
        v_hp = tk.DoubleVar(value=float(e["hp"]))
        v_dmg = tk.DoubleVar(value=float(e["dmg"]))
        v_spd = tk.DoubleVar(value=float(e["speed"]))
        v_scale = tk.DoubleVar(value=float(e.get("scale", 1.0) or 1.0))
        v_elite = tk.BooleanVar(value=bool(e["elite"]))
        v_boss = tk.BooleanVar(value=bool(e.get("is_boss", False)))
        v_ai = tk.StringVar(value=e.get("ai_profile") or "(Default)")

        def commit(_ev=None):
            if self._syncing_inspector:
                return
            self._push_undo()
            e["type"] = v_type.get()
            e["custom_name"] = v_cname.get().strip() or None
            e["x"] = max(15, min(aw - 15, int(v_x.get())))
            e["y"] = None if v_ground.get() else max(40, min(cld.GROUND_Y, int(v_y.get())))
            e["delay"] = max(0, int(v_delay.get()))
            e["hp"] = round(max(0.1, float(v_hp.get())), 3)
            e["dmg"] = round(max(0.1, float(v_dmg.get())), 3)
            e["speed"] = round(max(0.1, float(v_spd.get())), 3)
            e["scale"] = round(max(0.4, min(3.0, float(v_scale.get()))), 2)
            e["elite"] = bool(v_elite.get())
            e["is_boss"] = bool(v_boss.get())
            ai_sel = v_ai.get().strip()
            e["ai_profile"] = None if (not ai_sel or ai_sel == "(Default)") else ai_sel
            self.level_data["waves"][wave_idx]["enemies"][enemy_idx] = cld.normalize_enemy_dict(e)
            self._mark_dirty()
            self._refresh_all(rebuild_inspector=False)
            self._update_enemy_preview_label(stats_lbl, self.level_data["waves"][wave_idx]["enemies"][enemy_idx])

        def row(lbl, w_fn):
            f = tk.Frame(parent, bg=BG_PANEL)
            f.pack(fill=tk.X, padx=10, pady=3)
            tk.Label(f, text=lbl, bg=BG_PANEL, fg=TEXT_MUTED, width=11, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            w = w_fn(f)
            w.pack(side=tk.RIGHT, fill=tk.X, expand=True)
            return f

        def mk_cb(f):
            cb = ttk.Combobox(f, textvariable=v_type, state="readonly", values=list(cld.ENEMY_CATALOG.keys()))
            cb.bind("<<ComboboxSelected>>", commit)
            return cb

        def mk_sb(f, var, lo, hi, inc=1, fmt=None):
            kw = {"format": fmt} if fmt else {}
            w = tk.Spinbox(f, from_=lo, to=hi, increment=inc, textvariable=var, command=commit,
                           bg=BG_INPUT, fg=TEXT_MAIN, buttonbackground=BG_CARD, relief=tk.FLAT, **kw)
            w.bind("<Return>", commit)
            w.bind("<FocusOut>", commit)
            return w

        row("Enemy Type:", mk_cb)
        cname_ent = tk.Entry(parent, textvariable=v_cname, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", relief=tk.FLAT)
        cname_ent.bind("<Return>", commit)
        cname_ent.bind("<FocusOut>", commit)
        cn_f = tk.Frame(parent, bg=BG_PANEL)
        cn_f.pack(fill=tk.X, padx=10, pady=2)
        tk.Label(cn_f, text="Custom Name:", bg=BG_PANEL, fg=TEXT_MUTED, width=11, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
        cname_ent.pack(in_=cn_f, side=tk.RIGHT, fill=tk.X, expand=True)
        attach_tooltip(cname_ent, "Custom Display Name", "Optional boss/miniboss nameplate shown in-game instead of default enemy name.")

        row("Spawn X:", lambda f: mk_sb(f, v_x, 15, aw - 15, 10))

        qx = tk.Frame(parent, bg=BG_PANEL)
        qx.pack(fill=tk.X, padx=10, pady=2)
        for lbl, rx in [("Left (10%)", int(aw * 0.10)), ("Center", int(aw * 0.50)), ("Right (88%)", int(aw * 0.88))]:
            tk.Button(qx, text=lbl, command=lambda nx=rx: (v_x.set(nx), commit()),
                      bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, font=("Segoe UI", 7)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

        yf = tk.Frame(parent, bg=BG_PANEL)
        yf.pack(fill=tk.X, padx=10, pady=3)
        tk.Checkbutton(yf, text="Spawn on Ground", variable=v_ground, command=commit,
                       bg=BG_PANEL, fg=TEXT_MAIN, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT)
        tk.Button(yf, text="Snap Plat Below", command=lambda: self._snap_enemy_to_platform(wave_idx, enemy_idx),
                  bg=BG_CARD, fg=ACCENT_CYAN, relief=tk.FLAT, padx=6, font=("Segoe UI", 7, "bold")).pack(side=tk.RIGHT)
        row("Custom Y:", lambda f: mk_sb(f, v_y, 40, cld.GROUND_Y, 5))

        row("Delay (ms):", lambda f: mk_sb(f, v_delay, 0, 120000, 100))
        qd = tk.Frame(parent, bg=BG_PANEL)
        qd.pack(fill=tk.X, padx=10, pady=2)
        for lbl, dt in [("-500ms", -500), ("+500ms", 500), ("+1500ms", 1500)]:
            tk.Button(qd, text=lbl, command=lambda d=dt: (v_delay.set(max(0, v_delay.get() + d)), commit()),
                      bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, font=("Segoe UI", 7)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=1)

        tk.Label(parent, text="STATS, SCALE, AI & ABILITIES", bg=BG_PANEL, fg=ACCENT_GOLD, font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        row("HP Mult:", lambda f: mk_sb(f, v_hp, 0.1, 50.0, 0.1, "%.2f"))
        row("DMG Mult:", lambda f: mk_sb(f, v_dmg, 0.1, 20.0, 0.1, "%.2f"))
        row("Speed Mult:", lambda f: mk_sb(f, v_spd, 0.1, 5.0, 0.05, "%.2f"))
        row("Sprite Scale:", lambda f: mk_sb(f, v_scale, 0.4, 3.0, 0.05, "%.2f"))

        def mk_ai_cb(f):
            cb = ttk.Combobox(f, textvariable=v_ai, state="readonly", values=["(Default)"] + list(cld.AI_PROFILES))
            cb.bind("<<ComboboxSelected>>", commit)
            return cb

        row("AI Profile:", mk_ai_cb)

        ab_f = tk.Frame(parent, bg=BG_PANEL)
        ab_f.pack(fill=tk.X, padx=10, pady=3)
        ab_summary = "(Default: " + (", ".join(base_info.get("default_abilities") or []) or "None") + ")" if e.get("abilities") is None else ", ".join(
            (a if isinstance(a, str) else str(a.get("id", "?"))) for a in (e.get("abilities") or [])
        ) or "None"
        ab_lbl = tk.Label(ab_f, text=f"Abilities: {ab_summary}", bg=BG_INPUT, fg=ACCENT_CYAN, anchor="w", padx=6, font=("Segoe UI", 7))
        ab_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        def open_ab_picker():
            def on_pick(sel_list):
                self._push_undo()
                e["abilities"] = sel_list
                self.level_data["waves"][wave_idx]["enemies"][enemy_idx] = cld.normalize_enemy_dict(e)
                self._mark_dirty()
                self._refresh_all(rebuild_inspector=True)

            AbilityPickerDialog(self.root, e.get("abilities"), base_info.get("default_abilities"), on_pick)

        ab_btn = tk.Button(ab_f, text="Pick...", command=open_ab_picker, bg=BG_CARD, fg=ACCENT_GOLD, relief=tk.FLAT, padx=8, font=("Segoe UI", 7, "bold"), cursor="hand2")
        ab_btn.pack(side=tk.RIGHT, padx=(4, 0))
        attach_tooltip(ab_btn, "Override Fixed Abilities", "Assign modular abilities (ground slow, fireball, summon minions, heal, shield) for this spawn.")

        flags_f = tk.Frame(parent, bg=BG_PANEL)
        flags_f.pack(fill=tk.X, padx=10, pady=3)
        tk.Checkbutton(flags_f, text="Elite Glow", variable=v_elite, command=commit,
                       bg=BG_PANEL, fg=ACCENT_ORANGE, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.LEFT)
        tk.Checkbutton(flags_f, text="Boss (Top HP Bar)", variable=v_boss, command=commit,
                       bg=BG_PANEL, fg=ACCENT_RED, selectcolor=BG_INPUT, activebackground=BG_PANEL).pack(side=tk.RIGHT)

        stats_lbl = tk.Label(parent, text="", bg=BG_CARD, fg=ACCENT_CYAN, justify=tk.LEFT, anchor="w",
                             padx=8, pady=6, font=("Consolas", 8), highlightthickness=1, highlightbackground=BORDER_CLR)
        stats_lbl.pack(fill=tk.X, padx=10, pady=6)
        self._update_enemy_preview_label(stats_lbl, e)

        act = tk.Frame(parent, bg=BG_PANEL)
        act.pack(fill=tk.X, padx=10, pady=8)
        tk.Button(act, text="Dup (+1.5s)", command=self._cmd_duplicate_selected, bg="#284c72", fg="#fff", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        tk.Button(act, text="Flip Side", command=lambda: (v_x.set(max(15, aw - v_x.get())), commit()), bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, font=("Segoe UI", 8)).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        tk.Button(act, text="Delete", command=self._cmd_delete_selected, bg="#6e2323", fg="#ffd0d0", relief=tk.FLAT, font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)

    def _update_enemy_preview_label(self, lbl: tk.Label, e: dict):
        info = cld.ENEMY_CATALOG.get(e["type"], cld.ENEMY_CATALOG["CrystalMauler"])
        lem = self.level_data.get("level_enemy_mults") or {}
        hp = info["max_health"] * e["hp"] * float(lem.get("hp", 1.0))
        dmg = info["attack_damage"] * e["dmg"] * float(lem.get("dmg", 1.0))
        spd = 2.2 * info["speed_mult"] * e["speed"] * float(lem.get("speed", 1.0))
        disp = e.get("custom_name") or info["name"]
        tags = []
        if e.get("is_boss"):
            tags.append("BOSS")
        if e.get("elite"):
            tags.append("ELITE")
        tag_str = f"[{'/'.join(tags)}] " if tags else ""
        y_str = "Ground (574)" if e.get("y") is None else f"Y={e['y']}"
        lbl.config(text=f"{tag_str}{disp} (x{e.get('scale', 1.0):.2f}):\nHP: {hp:.1f}  DMG: {dmg:.1f}  Spd: {spd:.2f}\nPos: X={e['x']} ({y_str}) @ {e['delay']/1000:.2f}s")

    def _build_hero_spawn_inspector(self, parent):
        tk.Label(parent, text="HERO SPAWN POINT", bg=BG_PANEL, fg=ACCENT_CYAN, font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=10, pady=(12, 6))
        hs = self.level_data["hero_spawn"]
        aw = self._arena_w()
        vx = tk.IntVar(value=hs["x"])
        vy = tk.IntVar(value=hs["y"])

        def commit(_e=None):
            self._push_undo()
            hs["x"] = max(25, min(aw - 25, int(vx.get())))
            hs["y"] = max(60, min(cld.GROUND_Y, int(vy.get())))
            self._mark_dirty()
            self._refresh_all(rebuild_inspector=False)

        for lbl, var, lo, hi in [("Spawn X:", vx, 25, aw - 25), ("Spawn Y:", vy, 60, cld.GROUND_Y)]:
            f = tk.Frame(parent, bg=BG_PANEL)
            f.pack(fill=tk.X, padx=10, pady=3)
            tk.Label(f, text=lbl, bg=BG_PANEL, fg=TEXT_MUTED, width=10, anchor="w", font=("Segoe UI", 8)).pack(side=tk.LEFT)
            sb = tk.Spinbox(f, from_=lo, to=hi, increment=5, textvariable=var, command=commit, bg=BG_INPUT, fg=TEXT_MAIN, relief=tk.FLAT)
            sb.pack(side=tk.RIGHT, fill=tk.X, expand=True)
            sb.bind("<Return>", commit)
            sb.bind("<FocusOut>", commit)

        tk.Button(parent, text="Reset to Default (320, 574)", command=self._cmd_reset_hero_spawn,
                  bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, pady=5, font=("Segoe UI", 8, "bold")).pack(fill=tk.X, padx=10, pady=10)

    # ──────────────────────────────────────────────────────────────────────────
    #  ARENA CANVAS COORDINATES, ZOOM, PAN & DRAWING
    # ──────────────────────────────────────────────────────────────────────────
    def _arena_w(self) -> int:
        return max(cld.ARENA_WIDTH, int(self.level_data.get("arena_width", cld.ARENA_WIDTH) or cld.ARENA_WIDTH))

    def _compute_viewport(self):
        aw = float(self._arena_w())
        ah = float(cld.ARENA_HEIGHT)
        cw = max(120, self.canvas.winfo_width())
        ch = max(120, self.canvas.winfo_height())
        pad = 12
        if aw <= cld.ARENA_WIDTH:
            base_scale = min((cw - 2 * pad) / aw, (ch - 2 * pad) / ah)
        else:
            base_scale = max((ch - 2 * pad) / ah, (cw - 2 * pad) / aw)
        scale = max(0.22, base_scale * self._zoom_factor)
        dw = aw * scale
        dh = ah * scale

        view_w = max(1.0, cw - 2 * pad)
        view_h = max(1.0, ch - 2 * pad)
        if dw <= view_w:
            self._pan_x = 0.0
            ox = (cw - dw) / 2.0
        else:
            max_px = max(0.0, dw - view_w)
            self._pan_x = max(0.0, min(max_px, self._pan_x))
            ox = pad - self._pan_x

        if dh <= view_h:
            self._pan_y = 0.0
            oy = (ch - dh) / 2.0
        else:
            max_py = max(0.0, dh - view_h)
            self._pan_y = max(0.0, min(max_py, self._pan_y))
            oy = pad - self._pan_y

        self._view_scale = scale
        self._view_ox = ox
        self._view_oy = oy
        self._view_dw = dw
        self._view_dh = dh

        if hasattr(self, "h_scroll"):
            if dw <= view_w:
                self.h_scroll.set(0.0, 1.0)
            else:
                self.h_scroll.set(self._pan_x / dw, min(1.0, (self._pan_x + view_w) / dw))

        self.zoom_lbl_var.set("Fit" if abs(self._zoom_factor - 1.0) < 0.01 else f"{self._zoom_factor:.2f}x")
        return scale, ox, oy, dw, dh

    def _on_canvas_hscroll(self, cmd, *args):
        cw = max(120, self.canvas.winfo_width())
        view_w = max(1.0, cw - 24)
        dw = max(1.0, getattr(self, "_view_dw", self._arena_w()))
        max_px = max(0.0, dw - view_w)
        if cmd == "moveto" and args:
            self._pan_x = max(0.0, min(max_px, float(args[0]) * dw))
        elif cmd == "scroll" and len(args) >= 2:
            step = float(args[0]) * (view_w * 0.6 if args[1] == "pages" else 64.0)
            self._pan_x = max(0.0, min(max_px, self._pan_x + step))
        self._redraw_canvas()

    def _focus_arena_x(self, ax: float):
        cw = max(120, self.canvas.winfo_width())
        view_w = max(1.0, cw - 24)
        dw = max(1.0, self._arena_w() * self._view_scale)
        if dw > view_w:
            target = ax * self._view_scale - view_w * 0.5
            self._pan_x = max(0.0, min(dw - view_w, target))
        self._redraw_canvas()

    def _cmd_zoom(self, delta: float):
        self._zoom_factor = max(0.50, min(2.50, round(self._zoom_factor + delta, 2)))
        self._redraw_canvas()

    def _cmd_zoom_reset(self):
        self._zoom_factor = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._redraw_canvas()

    def _on_canvas_wheel(self, event):
        delta = 1 if event.delta > 0 else -1
        if event.state & 0x0004:  # Ctrl -> zoom
            self._cmd_zoom(0.15 * delta)
        elif event.state & 0x0001:  # Shift -> horizontal pan
            self._on_canvas_hscroll("scroll", -delta * 2, "units")
        elif self._arena_w() > cld.ARENA_WIDTH:
            self._on_canvas_hscroll("scroll", -delta, "units")

    def _on_pan_down(self, event):
        self._pan_drag_start = (event.x, event.y, self._pan_x, self._pan_y)
        self.canvas.config(cursor="fleur")

    def _on_pan_drag(self, event):
        if not self._pan_drag_start:
            return
        sx, sy, opx, opy = self._pan_drag_start
        self._pan_x = max(0.0, opx - (event.x - sx))
        self._pan_y = max(0.0, opy - (event.y - sy))
        self._redraw_canvas()

    def _on_pan_up(self, _event):
        self._pan_drag_start = None
        self.canvas.config(cursor="arrow")

    def _a2c(self, ax: float, ay: float) -> tuple:
        return self._view_ox + ax * self._view_scale, self._view_oy + ay * self._view_scale

    def _c2a(self, cx: float, cy: float) -> tuple:
        return (cx - self._view_ox) / self._view_scale, (cy - self._view_oy) / self._view_scale

    def _snap_val(self, val: float, force_off: bool = False) -> int:
        if force_off or not self.snap_grid_var.get():
            return int(round(val))
        g = max(2, int(self.grid_size_var.get()))
        return int(round(val / g) * g)

    def _get_bg_photo(self, bg_attr: str, dw: int, dh: int):
        if not HAS_PIL:
            return None
        aw = self._arena_w()
        info = cld.BACKGROUND_CATALOG.get(bg_attr, cld.BACKGROUND_CATALOG.get("waterfall_bg"))
        if not info:
            return None
        base_key = (info["id"], aw)
        if base_key not in self._pil_bg_cache:
            if len(self._pil_bg_cache) > 8:
                self._pil_bg_cache.clear()
            try:
                src_path = resource_path(info["preview"])
                raw = Image.open(src_path).convert("RGBA")
                bw, bh = info.get("size") or [cld.ARENA_WIDTH, int(cld.GROUND_Y)]
                bx, by = info.get("pos") or [0, 0]
                canvas_img = Image.new("RGBA", (aw, cld.ARENA_HEIGHT), (12, 14, 20, 255))
                if aw <= cld.ARENA_WIDTH:
                    scaled = raw.resize((int(bw), int(bh)), Image.Resampling.NEAREST)
                    canvas_img.paste(scaled, (int(bx), int(by)))
                elif raw.width / max(1.0, raw.height) > (cld.ARENA_WIDTH / cld.ARENA_HEIGHT) * 1.15:
                    scaled = raw.resize((aw, int(bh)), Image.Resampling.NEAREST)
                    canvas_img.paste(scaled, (0, int(by)))
                else:
                    tile = raw.resize((max(1, int(bw)), max(1, int(bh))), Image.Resampling.NEAREST)
                    tx = 0
                    while tx < aw:
                        canvas_img.paste(tile, (tx, int(by)))
                        tx += tile.width
                self._pil_bg_cache[base_key] = canvas_img
            except Exception:
                self._pil_bg_cache[base_key] = None
        base_img = self._pil_bg_cache.get(base_key)
        if base_img is None:
            return None
        resample = Image.Resampling.NEAREST if dw > 2000 else Image.Resampling.BILINEAR
        resized = base_img.resize((max(1, int(dw)), max(1, int(dh))), resample)
        return ImageTk.PhotoImage(resized)

    def _load_enemy_idle_pil(self, etype: str, info: dict):
        if etype in self._pil_enemy_cache:
            return self._pil_enemy_cache[etype]
        try:
            img = Image.open(resource_path(info["idle_frame"])).convert("RGBA")
            pc = info.get("preview_crop")
            if isinstance(pc, (list, tuple)) and len(pc) == 4:
                cx, cy, cw, ch = int(pc[0]), int(pc[1]), int(pc[2]), int(pc[3])
                img = img.crop((cx, cy, cx + cw, cy + ch))
            if info.get("faces_left", False):
                img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            self._pil_enemy_cache[etype] = img
        except Exception:
            self._pil_enemy_cache[etype] = None
        return self._pil_enemy_cache[etype]

    def _get_palette_enemy_thumb(self, etype: str, info: dict):
        if not HAS_PIL:
            return None
        key = ("thumb", etype)
        if key in self._palette_tk_refs:
            return self._palette_tk_refs[key]
        try:
            raw = self._load_enemy_idle_pil(etype, info)
            if raw is None:
                return None
            img = raw.copy()
            bbox = img.getbbox()
            if bbox:
                img = img.crop(bbox)
            img.thumbnail((34, 34), Image.Resampling.NEAREST)
            tk_img = ImageTk.PhotoImage(img)
            self._palette_tk_refs[key] = tk_img
            return tk_img
        except Exception:
            return None

    def _get_enemy_canvas_photo(self, etype: str, scale: float, elite: bool):
        if not HAS_PIL:
            return None
        info = cld.ENEMY_CATALOG.get(etype)
        if not info:
            return None
        raw = self._load_enemy_idle_pil(etype, info)
        if raw is None:
            return None
        total_scale = info["sprite_scale"] * scale
        tw = max(4, int(round(raw.width * total_scale)))
        th = max(4, int(round(raw.height * total_scale)))
        img = raw.resize((tw, th), Image.Resampling.NEAREST)
        if elite:
            r, g, b, a = img.split()
            r = r.point(lambda p: min(255, p + 70))
            img = Image.merge("RGBA", (r, g, b, a))
        return ImageTk.PhotoImage(img)

    def _get_platform_texture_photo(self, p: dict, pw: int, ph: int):
        img_path = p.get("image_path")
        if not HAS_PIL or not img_path:
            return None
        key = (img_path, p.get("image_mode", "stretch"), p["width"], p["height"], p.get("opacity", 255), tuple(p["color"][:3]))
        if key not in self._pil_plat_tex_cache:
            try:
                src = Image.open(resource_path(img_path)).convert("RGBA")
                w, h = p["width"], p["height"]
                surf = Image.new("RGBA", (w, h), (*p["color"][:3], 255))
                mode = p.get("image_mode", "stretch")
                if mode == "stretch":
                    surf = src.resize((w, h), Image.Resampling.NEAREST)
                elif mode == "normal":
                    surf.paste(src, ((w - src.width) // 2, (h - src.height) // 2), src)
                elif mode == "crop":
                    surf.paste(src.crop((0, 0, min(w, src.width), min(h, src.height))), (0, 0))
                elif mode == "tile":
                    for tx in range(0, w, src.width):
                        for ty in range(0, h, src.height):
                            surf.paste(src, (tx, ty), src)
                elif mode == "fit":
                    sc = min(w / max(1, src.width), h / max(1, src.height))
                    nw, nh = max(1, int(src.width * sc)), max(1, int(src.height * sc))
                    fit_img = src.resize((nw, nh), Image.Resampling.NEAREST)
                    surf.paste(fit_img, ((w - nw) // 2, (h - nh) // 2), fit_img)
                op = p.get("opacity", 255)
                if op < 255:
                    r, g, b, a = surf.split()
                    a = a.point(lambda px: int(px * op / 255.0))
                    surf = Image.merge("RGBA", (r, g, b, a))
                self._pil_plat_tex_cache[key] = surf
            except Exception:
                self._pil_plat_tex_cache[key] = None
        base = self._pil_plat_tex_cache.get(key)
        if base is None:
            return None
        return ImageTk.PhotoImage(base.resize((max(1, int(pw)), max(1, int(ph))), Image.Resampling.NEAREST))

    def _simulate_platform_pos_at_ms(self, p: dict, t_ms: float) -> tuple:
        """Simulate Platform._update_movement() cleanly for timeline playback preview."""
        px, py = float(p["x"]), float(p["y"])
        path = list(p.get("move_path") or [])
        if not path:
            return px, py
        if (int(round(px)), int(round(py))) != tuple(path[0]):
            path.insert(0, [int(round(px)), int(round(py))])
        if len(path) < 2:
            return px, py

        spd = max(0.1, float(p.get("move_speed", 1.0))) * 60.0  # px per second at 60 FPS
        dist_total = spd * (t_ms / 1000.0)
        segs = []
        for i in range(len(path) - 1):
            ax, ay = path[i]
            bx, by = path[i + 1]
            d = math.hypot(bx - ax, by - ay)
            if d > 0:
                segs.append((ax, ay, bx, by, d))
        if p.get("move_loop", True):
            ax, ay = path[-1]
            bx, by = path[0]
            d = math.hypot(bx - ax, by - ay)
            if d > 0:
                segs.append((ax, ay, bx, by, d))
        else:
            segs = segs + [(bx, by, ax, ay, d) for ax, ay, bx, by, d in reversed(segs)]

        if not segs:
            return px, py
        cycle_len = sum(s[4] for s in segs)
        rem = dist_total % cycle_len
        for ax, ay, bx, by, d in segs:
            if rem <= d:
                frac = rem / d
                return ax + (bx - ax) * frac, ay + (by - ay) * frac
            rem -= d
        return px, py

    def _redraw_canvas(self):
        c = self.canvas
        c.delete("all")
        self._frame_tk_refs.clear()

        aw = self._arena_w()
        scale, ox, oy, dw, dh = self._compute_viewport()
        x0, y0 = ox, oy
        x1, y1 = ox + dw, oy + dh

        # 1. Background image
        bg_photo = self._get_bg_photo(self.level_data.get("bg_attr", "waterfall_bg"), dw, dh)
        if bg_photo is not None:
            self._frame_tk_refs.append(bg_photo)
            c.create_image(x0, y0, anchor="nw", image=bg_photo)
        else:
            c.create_rectangle(x0, y0, x1, y1, fill="#1a2230", outline="")

        # 2. Ground strip (y = 574..720)
        gx0, gy0 = self._a2c(0, cld.GROUND_Y)
        c.create_rectangle(gx0, gy0, x1, y1, fill="#161616", outline="")
        c.create_line(gx0, gy0, x1, gy0, fill="#4b685e", width=2)
        c.create_text(gx0 + 8, gy0 + 8, anchor="nw", text=f"GROUND (y = {cld.GROUND_Y}, width = {aw}px)", fill="#6e8f83", font=("Consolas", 8))

        # 3. Top HUD Safe Zone
        if self.show_hud_zone_var.get():
            hx1, hy1 = self._a2c(aw, cld.HUD_TOP_HEIGHT)
            c.create_rectangle(x0, y0, hx1, hy1, fill="", outline="#587094", dash=(4, 4))
            c.create_text(x0 + 8, y0 + 6, anchor="nw", text="IN-GAME TOP HUD AREA (y < 118)", fill="#7b96bf", font=("Consolas", 8))

        # 4. Grid, Center symmetry line & Wide 1280px markers
        if self.show_grid_var.get():
            g = max(8, int(self.grid_size_var.get()))
            step = g * (2 if g < 16 else 1)
            for gx in range(step, aw, step):
                cx, _ = self._a2c(gx, 0)
                c.create_line(cx, y0, cx, y1, fill="#283448", width=1)
            for gy in range(step, cld.ARENA_HEIGHT, step):
                _, cy = self._a2c(0, gy)
                c.create_line(x0, cy, x1, cy, fill="#283448", width=1)
            mid_cx, _ = self._a2c(aw / 2.0, 0)
            c.create_line(mid_cx, y0, mid_cx, y1, fill="#3f5978", dash=(6, 4), width=1)

        if aw > cld.ARENA_WIDTH:
            for sx in range(cld.ARENA_WIDTH, aw, cld.ARENA_WIDTH):
                scx, _ = self._a2c(sx, 0)
                c.create_line(scx, y0, scx, y1, fill="#64748b", dash=(8, 4), width=1)
                c.create_text(scx + 4, y1 - 14, anchor="nw", text=f"{sx}px", fill="#94a3b8", font=("Consolas", 7))

        # 5. Jump reach guide
        if self.show_jump_guide_var.get():
            _, j_cy = self._a2c(0, cld.GROUND_Y - cld.HERO_MAX_JUMP_HEIGHT)
            c.create_line(x0, j_cy, x1, j_cy, fill="#38bdf8", dash=(5, 4), width=1)
            c.create_text(x1 - 8, j_cy - 3, anchor="se",
                          text=f"Max Jump from Ground (~{int(cld.HERO_MAX_JUMP_HEIGHT)}px)",
                          fill="#38bdf8", font=("Consolas", 8))
            if self.selected_kind == "platform" and self.selected_platforms:
                idx = sorted(self.selected_platforms)[0]
                if 0 <= idx < len(self.level_data["platforms"]):
                    sp = self.level_data["platforms"][idx]
                    reach = cld.HERO_MAX_JUMP_HEIGHT
                    if sp["platform_type"] == "bouncy" and sp["bounce_force"] > 0:
                        reach = max(reach, (sp["bounce_force"] ** 2) / (2.0 * cld.HERO_GRAVITY))
                    sx0, sy_lim = self._a2c(max(0, sp["x"] - 160), max(0, sp["y"] - reach))
                    sx1, _ = self._a2c(min(aw, sp["x"] + sp["width"] + 160), 0)
                    c.create_line(sx0, sy_lim, sx1, sy_lim, fill="#34d399", dash=(4, 3), width=1)

        # 5b. 1280x720 In-Game Camera Preview Frame on Wide Arenas
        if aw > cld.ARENA_WIDTH and self.show_camera_frame_var.get():
            hs_x = float(self.level_data["hero_spawn"]["x"])
            cam_x = max(0.0, min(float(aw - cld.ARENA_WIDTH), hs_x - cld.ARENA_WIDTH * 0.5))
            cx0, cy0 = self._a2c(cam_x, 0)
            cx1, cy1 = self._a2c(cam_x + cld.ARENA_WIDTH, cld.ARENA_HEIGHT)
            c.create_rectangle(cx0, cy0, cx1, cy1, outline="#22d3ee", dash=(6, 4), width=2)
            c.create_text(cx0 + 8, cy0 + 22, anchor="nw", text="1280x720 INITIAL CAMERA VIEW", fill="#22d3ee", font=("Consolas", 8, "bold"))

        # 6. Platforms (sorted by z_order)
        indexed_plats = sorted(enumerate(self.level_data["platforms"]), key=lambda item: item[1].get("z_order", 0))
        for pi, p in indexed_plats:
            self._draw_platform_on_canvas(pi, p)

        # 7. Hero Spawn Marker
        self._draw_hero_spawn_on_canvas()

        # 8. Enemies (dimmed ghosts of other waves if enabled, then active wave)
        waves = self.level_data["waves"]
        if self.show_other_waves_var.get():
            for wi, w in enumerate(waves):
                if wi == self.active_wave_idx:
                    continue
                for ei, e in enumerate(w["enemies"]):
                    self._draw_enemy_on_canvas(wi, ei, e, ghost=True)

        if 0 <= self.active_wave_idx < len(waves):
            for ei, e in enumerate(waves[self.active_wave_idx]["enemies"]):
                self._draw_enemy_on_canvas(self.active_wave_idx, ei, e, ghost=False)

        # Arena outer border
        c.create_rectangle(x0, y0, x1, y1, outline=ACCENT_GOLD, width=2)

    def _draw_platform_on_canvas(self, pi: int, p: dict):
        c = self.canvas
        ax, ay = self._simulate_platform_pos_at_ms(p, self.playback_time_ms) if self.playing else (p["x"], p["y"])
        pw, ph = p["width"], p["height"]
        x0, y0 = self._a2c(ax, ay)
        x1, y1 = self._a2c(ax + pw, ay + ph)

        is_sel = (self.selected_kind in ("platform", "waypoint") and pi in self.selected_platforms)
        tex = self._get_platform_texture_photo(p, x1 - x0, y1 - y0)
        if tex is not None:
            self._frame_tk_refs.append(tex)
            c.create_image(x0, y0, anchor="nw", image=tex)
        else:
            fill_c = _rgb_to_hex(p["color"])
            hi_c = _shade_hex(p["color"], 45)
            sh_c = _shade_hex(p["color"], -40)
            c.create_rectangle(x0, y0, x1, y1, fill=fill_c, outline=sh_c, width=1)
            lip_h = max(2.0, min(5.0, (y1 - y0) / 3.0))
            c.create_rectangle(x0, y0, x1, y0 + lip_h, fill=hi_c, outline="")

        if not p.get("active", True) or not p.get("visible", True):
            c.create_rectangle(x0, y0, x1, y1, outline="#94a3b8", dash=(3, 3), width=1)

        # Hitbox & edge forgiveness visualization
        if self.show_hitbox_var.get():
            hbw = p["hitbox_width"] if p.get("hitbox_width") is not None else pw
            hbx = ax + (pw - hbw) / 2.0 + p.get("hitbox_offset_x", 0)
            hby = ay + p.get("hitbox_offset_y", 0)
            hbh = p.get("hitbox_height", 10)
            hx0, hy0 = self._a2c(hbx, hby)
            hx1, hy1 = self._a2c(hbx + hbw, hby + hbh)
            c.create_rectangle(hx0, hy0, hx1, hy1, outline="#ef4444", width=1)
            ef = float(p.get("edge_forgiveness", 5.0))
            lx0, ly0 = self._a2c(hbx - ef, hby - 2)
            lx1, ly1 = self._a2c(hbx + hbw + ef, hby + 2)
            c.create_rectangle(lx0, ly0, lx1, ly1, outline="#22c55e", width=1)

        # Moving path waypoints
        path = p.get("move_path") or []
        if path:
            pts_c = []
            for wi, pt in enumerate(path):
                wcx, wcy = self._a2c(pt[0] + pw / 2.0, pt[1] + ph / 2.0)
                pts_c.extend([wcx, wcy])
            if len(pts_c) >= 4:
                c.create_line(*pts_c, fill=ACCENT_PURPLE, dash=(5, 3), width=2)
                if p.get("move_loop", True):
                    c.create_line(pts_c[-2], pts_c[-1], pts_c[0], pts_c[1], fill=ACCENT_PURPLE, dash=(2, 4), width=1)
            for wi, pt in enumerate(path):
                wcx, wcy = self._a2c(pt[0] + pw / 2.0, pt[1] + ph / 2.0)
                wp_sel = (self.selected_kind == "waypoint" and self.selected_waypoint == (pi, wi))
                r = 7 if wp_sel else 5
                c.create_oval(wcx - r, wcy - r, wcx + r, wcy + r,
                              fill=ACCENT_GOLD if wp_sel else ACCENT_PURPLE, outline="#ffffff", width=1)
                c.create_text(wcx, wcy - 10, text=f"WP{wi}", fill="#e9d5ff", font=("Consolas", 7, "bold"))

        # Badge label
        tag = p["platform_type"].replace("_", "-")
        if path and p["platform_type"] != "moving":
            tag += "+move"
        c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=f"#{pi + 1} {tag}", fill="#f8fafc", font=("Consolas", 7, "bold"))

        # Selection outline & 8 resize handles
        if is_sel:
            c.create_rectangle(x0 - 1, y0 - 1, x1 + 1, y1 + 1, outline=ACCENT_GOLD, width=2)
            if len(self.selected_platforms) == 1:
                for _hname, hx, hy in self._platform_handle_coords(x0, y0, x1, y1):
                    c.create_rectangle(hx - 4, hy - 4, hx + 4, hy + 4, fill=ACCENT_GOLD, outline="#0f172a", width=1)

    @staticmethod
    def _platform_handle_coords(x0, y0, x1, y1):
        xm = (x0 + x1) / 2.0
        ym = (y0 + y1) / 2.0
        return [
            ("nw", x0, y0), ("n", xm, y0), ("ne", x1, y0), ("e", x1, ym),
            ("se", x1, y1), ("s", xm, y1), ("sw", x0, y1), ("w", x0, ym),
        ]

    def _draw_hero_spawn_on_canvas(self):
        c = self.canvas
        hs = self.level_data["hero_spawn"]
        hx, hy = hs["x"], hs["y"]
        cx, cy = self._a2c(hx, hy)
        bx0, by0 = self._a2c(hx - 25, hy - 90)
        bx1, by1 = self._a2c(hx + 25, hy)
        is_sel = (self.selected_kind == "hero")
        outline = ACCENT_GOLD if is_sel else ACCENT_CYAN
        c.create_rectangle(bx0, by0, bx1, by1, outline=outline, dash=(4, 3), width=2 if is_sel else 1)
        r = 7
        c.create_polygon(cx, cy - r, cx + r, cy, cx, cy + r, cx - r, cy, fill=ACCENT_CYAN, outline="#0b1120", width=2)
        c.create_text(cx, by0 - 8, text="HERO SPAWN", fill=outline, font=("Consolas", 8, "bold"))

    def _draw_enemy_on_canvas(self, wi: int, ei: int, e: dict, ghost: bool = False):
        c = self.canvas
        etype = e["type"]
        info = cld.ENEMY_CATALOG.get(etype, cld.ENEMY_CATALOG["CrystalMauler"])
        ex = float(e["x"])
        ey = float(e["y"]) if e.get("y") is not None else float(cld.GROUND_Y)

        if self.playing and not ghost:
            if self.playback_time_ms < e["delay"]:
                # Draw subtle pre-spawn marker when playback hasn't reached delay yet
                cx, cy = self._a2c(ex, ey)
                c.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, outline=info["color"], dash=(2, 2), width=1)
                c.create_text(cx, cy - 14, text=f"{e['delay']/1000:.1f}s", fill=TEXT_MUTED, font=("Consolas", 7))
                return

        e_scale = float(e.get("scale", 1.0) or 1.0)
        hw, hh = info["hitbox_w"] * e_scale, info["hitbox_h"] * e_scale
        x0, y0 = self._a2c(ex - hw / 2.0, ey - hh)
        x1, y1 = self._a2c(ex + hw / 2.0, ey)
        cx, cy = self._a2c(ex, ey)

        is_sel = (not ghost and self.selected_kind == "enemy" and self.selected_enemy == (wi, ei))

        if not ghost:
            photo = self._get_enemy_canvas_photo(etype, self._view_scale * e_scale, e.get("elite", False))
            if photo is not None:
                self._frame_tk_refs.append(photo)
                _, foot_cy = self._a2c(ex, ey + info["feet_offset"] * e_scale)
                c.create_image(cx, foot_cy, anchor="s", image=photo)
            else:
                c.create_rectangle(x0, y0, x1, y1, fill=info["color"], outline="#0f172a")

        if self.show_hitbox_var.get() or ghost:
            c.create_rectangle(
                x0, y0, x1, y1,
                outline="#64748b" if ghost else (ACCENT_GOLD if is_sel else info["color"]),
                dash=(3, 3) if ghost else (),
                width=2 if is_sel else 1,
            )

        if not ghost:
            if self.playing and abs(self.playback_time_ms - e["delay"]) <= 350:
                c.create_oval(cx - 18, cy - 18, cx + 18, cy + 18, outline=ACCENT_GOLD, width=2)
            pfx = ("BOSS " if e.get("is_boss") else "") + ("★" if e.get("elite") else "")
            pill = f"{pfx}#{ei + 1} {e['delay']/1000:.1f}s"
            lbl_clr = ACCENT_RED if e.get("is_boss") else (ACCENT_ORANGE if e.get("elite") else "#f1f5f9")
            pw = max(28, len(pill) * 3 + 10)
            c.create_rectangle(cx - pw, y0 - 18, cx + pw, y0 - 3, fill="#0f172a", outline=ACCENT_GOLD if is_sel else info["color"])
            c.create_text(cx, y0 - 10, text=pill, fill=lbl_clr, font=("Consolas", 7, "bold"))
            if is_sel:
                c.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=ACCENT_GOLD, outline="#000")

    # ──────────────────────────────────────────────────────────────────────────
    #  CANVAS INTERACTION (Drag, Resize, Draw, Paint, Context Menu)
    # ──────────────────────────────────────────────────────────────────────────
    def _hit_test(self, cx: float, cy: float) -> tuple:
        """Return tuple describing topmost hit at canvas (cx, cy)."""
        # 1. Resize handles on single selected platform
        if self.selected_kind == "platform" and len(self.selected_platforms) == 1:
            pi = next(iter(self.selected_platforms))
            if 0 <= pi < len(self.level_data["platforms"]):
                p = self.level_data["platforms"][pi]
                x0, y0 = self._a2c(p["x"], p["y"])
                x1, y1 = self._a2c(p["x"] + p["width"], p["y"] + p["height"])
                for hname, hx, hy in self._platform_handle_coords(x0, y0, x1, y1):
                    if abs(cx - hx) <= 7 and abs(cy - hy) <= 7:
                        return ("handle", pi, hname)

        # 2. Waypoints (topmost)
        for pi, p in enumerate(self.level_data["platforms"]):
            pw, ph = p["width"], p["height"]
            for wi, pt in enumerate(p.get("move_path") or []):
                wcx, wcy = self._a2c(pt[0] + pw / 2.0, pt[1] + ph / 2.0)
                if math.hypot(cx - wcx, cy - wcy) <= 9:
                    return ("waypoint", pi, wi)

        # 3. Enemies in active wave (reverse order)
        waves = self.level_data["waves"]
        if 0 <= self.active_wave_idx < len(waves):
            enemies = waves[self.active_wave_idx]["enemies"]
            for ei in range(len(enemies) - 1, -1, -1):
                e = enemies[ei]
                info = cld.ENEMY_CATALOG.get(e["type"], cld.ENEMY_CATALOG["CrystalMauler"])
                ey = float(e["y"]) if e.get("y") is not None else float(cld.GROUND_Y)
                x0, y0 = self._a2c(e["x"] - info["hitbox_w"] / 2.0, ey - info["hitbox_h"])
                x1, y1 = self._a2c(e["x"] + info["hitbox_w"] / 2.0, ey)
                if x0 - 4 <= cx <= x1 + 4 and y0 - 18 <= cy <= y1 + 4:
                    return ("enemy", self.active_wave_idx, ei)

        # 4. Hero spawn marker
        hs = self.level_data["hero_spawn"]
        hx0, hy0 = self._a2c(hs["x"] - 25, hs["y"] - 90)
        hx1, hy1 = self._a2c(hs["x"] + 25, hs["y"])
        if hx0 <= cx <= hx1 and hy0 <= cy <= hy1:
            return ("hero",)

        # 5. Platforms (reverse z-order)
        ordered = sorted(enumerate(self.level_data["platforms"]), key=lambda item: item[1].get("z_order", 0), reverse=True)
        for pi, p in ordered:
            x0, y0 = self._a2c(p["x"], p["y"])
            x1, y1 = self._a2c(p["x"] + p["width"], p["y"] + p["height"])
            if x0 - 3 <= cx <= x1 + 3 and y0 - 3 <= cy <= y1 + 3:
                return ("platform", pi)

        return ("none",)

    def _on_canvas_motion(self, event):
        aw = self._arena_w()
        ax, ay = self._c2a(event.x, event.y)
        ax_i, ay_i = int(round(ax)), int(round(ay))
        pct_w = max(0.0, min(100.0, ax / aw * 100.0))
        dy_ground = cld.GROUND_Y - ay_i
        sel_str = self._selection_summary_str()
        self.status_var.set(
            f"Pos: ({ax_i}, {ay_i})  |  {pct_w:.1f}%W ({aw}px)  |  gy{dy_ground:+d}  |  Tool: {self.tool_var.get()}  |  {sel_str}  |  Undo:{len(self.undo_stack)} Redo:{len(self.redo_stack)}"
        )

        # Cursor feedback in select mode
        if self.tool_var.get() == "select" and self._drag_mode is None:
            hit = self._hit_test(event.x, event.y)
            if hit[0] == "handle":
                cur_map = {
                    "nw": "size_nw_se", "se": "size_nw_se",
                    "ne": "size_ne_sw", "sw": "size_ne_sw",
                    "n": "sb_v_double_arrow", "s": "sb_v_double_arrow",
                    "e": "sb_h_double_arrow", "w": "sb_h_double_arrow",
                }
                self.canvas.config(cursor=cur_map.get(hit[2], "fleur"))
            elif hit[0] in ("platform", "enemy", "waypoint", "hero"):
                self.canvas.config(cursor="fleur")
            else:
                self.canvas.config(cursor="arrow")
        elif self.tool_var.get() != "select":
            self.canvas.config(cursor="crosshair")

    def _on_canvas_lmb_down(self, event):
        self.canvas.focus_set()
        ax, ay = self._c2a(event.x, event.y)
        tool = self.tool_var.get()
        self._pre_drag_snapshot = copy.deepcopy(self.level_data)

        if tool == "draw_platform":
            sx = self._snap_val(ax)
            sy = self._snap_val(ay)
            self._drag_mode = "draw_plat"
            self._drag_info = {"start_ax": sx, "start_ay": sy, "cur_ax": sx, "cur_ay": sy, "rect_id": None}
            return

        if tool == "place_enemy":
            ex = max(15, min(self._arena_w() - 15, self._snap_val(ax)))
            ey = self._resolve_drop_y(ex, ay)
            self._add_enemy_to_active_wave(
                etype=self.place_enemy_type_var.get(),
                x=ex, y=ey,
                elite=self.place_elite_var.get(),
                push_undo=True,
            )
            return

        if tool == "add_waypoint":
            pi = next(iter(self.selected_platforms), None) if self.selected_platforms else None
            if pi is None and self.selected_waypoint is not None:
                pi = self.selected_waypoint[0]
            if pi is None or not (0 <= pi < len(self.level_data["platforms"])):
                messagebox.showinfo("Select Platform", "Select a platform first, then click with Add Waypoint (W).")
                return
            p = self.level_data["platforms"][pi]
            self._push_undo()
            if not p["move_path"]:
                p["move_path"] = [[p["x"], p["y"]]]
            wx = self._snap_val(ax - p["width"] / 2.0)
            wy = self._snap_val(ay - p["height"] / 2.0)
            p["move_path"].append([wx, wy])
            self.selected_kind = "waypoint"
            self.selected_platforms = {pi}
            self.selected_waypoint = (pi, len(p["move_path"]) - 1)
            self._mark_dirty()
            self._refresh_all()
            return

        # Select / Drag mode
        hit = self._hit_test(event.x, event.y)
        shift = bool(event.state & 0x0001)

        if hit[0] == "handle":
            _, pi, hname = hit
            p = self.level_data["platforms"][pi]
            self._drag_mode = "resize_plat"
            self._drag_info = {
                "pi": pi, "handle": hname,
                "orig": (p["x"], p["y"], p["width"], p["height"]),
                "orig_wp0": list(p["move_path"][0]) if p.get("move_path") else None,
            }
            return

        if hit[0] == "waypoint":
            _, pi, wi = hit
            self.selected_kind = "waypoint"
            self.selected_platforms = {pi}
            self.selected_waypoint = (pi, wi)
            self.selected_enemy = None
            p = self.level_data["platforms"][pi]
            self._drag_mode = "move_wp"
            self._drag_info = {"pi": pi, "wi": wi, "start_ax": ax, "start_ay": ay, "orig_pt": list(p["move_path"][wi])}
            self._refresh_all()
            return

        if hit[0] == "enemy":
            _, wi, ei = hit
            self.selected_kind = "enemy"
            self.selected_enemy = (wi, ei)
            self.selected_platforms.clear()
            self.selected_waypoint = None
            e = self.level_data["waves"][wi]["enemies"][ei]
            self._drag_mode = "move_enemy"
            self._drag_info = {"wi": wi, "ei": ei, "start_ax": ax, "start_ay": ay, "orig_x": e["x"], "orig_y": e.get("y")}
            self._refresh_all()
            return

        if hit[0] == "hero":
            self.selected_kind = "hero"
            self.selected_platforms.clear()
            self.selected_enemy = None
            self.selected_waypoint = None
            hs = self.level_data["hero_spawn"]
            self._drag_mode = "move_hero"
            self._drag_info = {"start_ax": ax, "start_ay": ay, "orig_x": hs["x"], "orig_y": hs["y"]}
            self._refresh_all()
            return

        if hit[0] == "platform":
            _, pi = hit
            if shift:
                if pi in self.selected_platforms:
                    self.selected_platforms.remove(pi)
                else:
                    self.selected_platforms.add(pi)
            elif pi not in self.selected_platforms:
                self.selected_platforms = {pi}
            self.selected_kind = "platform" if self.selected_platforms else None
            self.selected_enemy = None
            self.selected_waypoint = None
            orig_map = {
                idx: (
                    self.level_data["platforms"][idx]["x"],
                    self.level_data["platforms"][idx]["y"],
                    copy.deepcopy(self.level_data["platforms"][idx].get("move_path") or []),
                )
                for idx in self.selected_platforms
            }
            self._drag_mode = "move_plat"
            self._drag_info = {"start_ax": ax, "start_ay": ay, "anchor_idx": pi, "orig_map": orig_map}
            self._refresh_all()
            return

        # Empty canvas -> box select
        if not shift:
            self.selected_kind = None
            self.selected_platforms.clear()
            self.selected_enemy = None
            self.selected_waypoint = None
            self._refresh_all()
        self._drag_mode = "box_select"
        self._drag_info = {"start_cx": event.x, "start_cy": event.y, "rect_id": None}

    def _on_canvas_lmb_drag(self, event):
        if self._drag_mode is None:
            return
        ax, ay = self._c2a(event.x, event.y)
        shift = bool(event.state & 0x0001)

        if self._drag_mode == "draw_plat":
            sx, sy = self._drag_info["start_ax"], self._drag_info["start_ay"]
            cx_end = self._snap_val(ax, force_off=shift)
            cy_end = self._snap_val(ay, force_off=shift)
            self._drag_info["cur_ax"] = cx_end
            self._drag_info["cur_ay"] = cy_end
            self._redraw_canvas()
            x0, y0 = self._a2c(min(sx, cx_end), min(sy, cy_end))
            x1, y1 = self._a2c(max(sx, cx_end), max(sy, cy_end))
            self.canvas.create_rectangle(x0, y0, x1, y1, outline=ACCENT_GOLD, dash=(4, 3), width=2)
            w = max(20, abs(cx_end - sx))
            h = max(8, abs(cy_end - sy))
            self.canvas.create_text((x0 + x1) / 2, y0 - 10, text=f"{w} x {h}", fill=ACCENT_GOLD, font=("Consolas", 8, "bold"))
            return

        if self._drag_mode == "move_plat":
            dx_raw = ax - self._drag_info["start_ax"]
            dy_raw = ay - self._drag_info["start_ay"]
            a_idx = self._drag_info["anchor_idx"]
            ox, oy, _ = self._drag_info["orig_map"][a_idx]
            new_ax = self._snap_val(ox + dx_raw, force_off=shift)
            new_ay = self._snap_val(oy + dy_raw, force_off=shift)
            dx = new_ax - ox
            dy = new_ay - oy
            for idx, (orig_x, orig_y, orig_path) in self._drag_info["orig_map"].items():
                p = self.level_data["platforms"][idx]
                p["x"] = orig_x + dx
                p["y"] = orig_y + dy
                if orig_path:
                    p["move_path"] = [[pt[0] + dx, pt[1] + dy] for pt in orig_path]
            self._redraw_canvas()
            return

        if self._drag_mode == "resize_plat":
            pi = self._drag_info["pi"]
            hname = self._drag_info["handle"]
            ox, oy, ow, oh = self._drag_info["orig"]
            p = self.level_data["platforms"][pi]
            left, top, right, bottom = ox, oy, ox + ow, oy + oh
            sx = self._snap_val(ax, force_off=shift)
            sy = self._snap_val(ay, force_off=shift)
            if "w" in hname:
                left = min(right - 20, sx)
            if "e" in hname:
                right = max(left + 20, sx)
            if "n" in hname:
                top = min(bottom - 8, sy)
            if "s" in hname:
                bottom = max(top + 8, sy)
            p["x"] = int(left)
            p["y"] = int(top)
            p["width"] = int(right - left)
            p["height"] = int(bottom - top)
            if p.get("move_path") and self._drag_info.get("orig_wp0") == [ox, oy]:
                p["move_path"][0] = [p["x"], p["y"]]
            self._redraw_canvas()
            return

        if self._drag_mode == "move_wp":
            pi, wi = self._drag_info["pi"], self._drag_info["wi"]
            p = self.level_data["platforms"][pi]
            ox, oy = self._drag_info["orig_pt"]
            dx = ax - self._drag_info["start_ax"]
            dy = ay - self._drag_info["start_ay"]
            nx = self._snap_val(ox + dx, force_off=shift)
            ny = self._snap_val(oy + dy, force_off=shift)
            p["move_path"][wi] = [nx, ny]
            if wi == 0:
                p["x"] = nx
                p["y"] = ny
            self._redraw_canvas()
            return

        if self._drag_mode == "move_enemy":
            wi, ei = self._drag_info["wi"], self._drag_info["ei"]
            e = self.level_data["waves"][wi]["enemies"][ei]
            dx = ax - self._drag_info["start_ax"]
            nx = self._snap_val(self._drag_info["orig_x"] + dx, force_off=shift)
            e["x"] = max(15, min(self._arena_w() - 15, nx))
            e["y"] = self._resolve_drop_y(e["x"], ay)
            self._redraw_canvas()
            return

        if self._drag_mode == "move_hero":
            hs = self.level_data["hero_spawn"]
            dx = ax - self._drag_info["start_ax"]
            nx = self._snap_val(self._drag_info["orig_x"] + dx, force_off=shift)
            hs["x"] = max(25, min(self._arena_w() - 25, nx))
            drop_y = self._resolve_drop_y(hs["x"], ay)
            hs["y"] = cld.GROUND_Y if drop_y is None else drop_y
            self._redraw_canvas()
            return

        if self._drag_mode == "box_select":
            rid = self._drag_info.get("rect_id")
            if rid:
                self.canvas.delete(rid)
            self._drag_info["rect_id"] = self.canvas.create_rectangle(
                self._drag_info["start_cx"], self._drag_info["start_cy"], event.x, event.y,
                outline=ACCENT_CYAN, dash=(3, 3), width=1
            )

    def _on_canvas_lmb_up(self, event):
        mode = self._drag_mode
        info = self._drag_info
        self._drag_mode = None
        self._drag_info = {}

        if mode == "draw_plat":
            x0 = min(info["start_ax"], info["cur_ax"])
            y0 = min(info["start_ay"], info["cur_ay"])
            w = abs(info["cur_ax"] - info["start_ax"])
            h = abs(info["cur_ay"] - info["start_ay"])
            self._push_undo()
            plat = cld.make_platform_preset(self.draw_preset_var.get(), x=x0, y=y0)
            if w >= 20 and h >= 8:
                plat["width"] = int(w)
                plat["height"] = int(h)
                if plat["move_path"]:
                    plat["move_path"][0] = [int(x0), int(y0)]
            self.level_data["platforms"].append(plat)
            self.selected_kind = "platform"
            self.selected_platforms = {len(self.level_data["platforms"]) - 1}
            self.selected_enemy = None
            self.selected_waypoint = None
            self._mark_dirty()
            self._refresh_all()
            return

        if mode == "box_select":
            rid = info.get("rect_id")
            if rid:
                self.canvas.delete(rid)
            ax0, ay0 = self._c2a(info["start_cx"], info["start_cy"])
            ax1, ay1 = self._c2a(event.x, event.y)
            if abs(ax1 - ax0) > 6 or abs(ay1 - ay0) > 6:
                rx0, rx1 = min(ax0, ax1), max(ax0, ax1)
                ry0, ry1 = min(ay0, ay1), max(ay0, ay1)
                hits = set()
                for pi, p in enumerate(self.level_data["platforms"]):
                    if p["x"] + p["width"] >= rx0 and p["x"] <= rx1 and p["y"] + p["height"] >= ry0 and p["y"] <= ry1:
                        hits.add(pi)
                if hits:
                    self.selected_kind = "platform"
                    self.selected_platforms = hits
                    self._refresh_all()
            return

        if self._pre_drag_snapshot is not None and self.level_data != self._pre_drag_snapshot:
            self.undo_stack.append(self._pre_drag_snapshot)
            if len(self.undo_stack) > self.MAX_UNDO:
                self.undo_stack.pop(0)
            self.redo_stack.clear()
            self._mark_dirty()
            self._refresh_all()
        self._pre_drag_snapshot = None

    def _on_canvas_rmb(self, event):
        hit = self._hit_test(event.x, event.y)
        ax, ay = self._c2a(event.x, event.y)
        menu = tk.Menu(self.root, tearoff=0, bg=BG_CARD, fg=TEXT_MAIN)

        if hit[0] == "platform":
            pi = hit[1]
            self.selected_kind = "platform"
            self.selected_platforms = {pi}
            self.selected_enemy = None
            self.selected_waypoint = None
            self._refresh_all()
            menu.add_command(label="Duplicate Platform", command=self._cmd_duplicate_selected)
            menu.add_command(label="Mirror Copy L <-> R", command=self._cmd_mirror_selected_platform)
            menu.add_command(label="Center Horizontally", command=self._cmd_center_selected_platform)
            menu.add_command(label="Add Moving Waypoint (+180px)", command=lambda: self._cmd_add_waypoint(pi))
            menu.add_separator()
            menu.add_command(label="Delete Platform", command=self._cmd_delete_selected)
        elif hit[0] == "enemy":
            wi, ei = hit[1], hit[2]
            self.selected_kind = "enemy"
            self.selected_enemy = (wi, ei)
            self._refresh_all()
            menu.add_command(label="Duplicate Enemy (+1.5s)", command=self._cmd_duplicate_selected)
            menu.add_command(label="Toggle Elite", command=lambda: self._toggle_enemy_elite(wi, ei))
            menu.add_command(label="Snap to Ground", command=lambda: self._snap_enemy_ground(wi, ei))
            menu.add_command(label="Snap to Platform Below", command=lambda: self._snap_enemy_to_platform(wi, ei))
            menu.add_separator()
            menu.add_command(label="Delete Enemy", command=self._cmd_delete_selected)
        elif hit[0] == "waypoint":
            pi, wi = hit[1], hit[2]
            menu.add_command(label=f"Delete Waypoint WP{wi}", command=lambda: self._delete_waypoint_idx(pi, wi))
        else:
            sx = self._snap_val(ax)
            sy = self._snap_val(ay)
            for ptype, lbl in (("pass_through", "Pass-Through"), ("solid", "Solid"), ("moving", "Moving"), ("breakable", "Breakable"), ("bouncy", "Bouncy"), ("slippery", "Slippery")):
                menu.add_command(label=f"Add {lbl} Here", command=lambda pt=ptype: self._cmd_quick_add_platform(pt, sx, sy))
            menu.add_separator()
            for etype, info in cld.ENEMY_CATALOG.items():
                menu.add_command(
                    label=f"Spawn {info['name']} Here",
                    command=lambda et=etype: self._add_enemy_to_active_wave(et, sx, self._resolve_drop_y(sx, ay), self.place_elite_var.get(), push_undo=True),
                )

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _resolve_drop_y(self, ex: float, ay: float):
        if not self.snap_surface_var.get():
            return max(60, min(cld.GROUND_Y, int(round(ay))))
        if ay >= cld.GROUND_Y - 30:
            return None
        best_y = None
        best_dist = 42.0
        for p in self.level_data["platforms"]:
            if p["x"] - 15 <= ex <= p["x"] + p["width"] + 15:
                d = abs(ay - p["y"])
                if d <= best_dist:
                    best_dist = d
                    best_y = int(p["y"])
        if best_y is not None:
            return best_y
        return None if ay >= cld.GROUND_Y - 70 else max(60, min(cld.GROUND_Y, int(round(ay))))

    # ──────────────────────────────────────────────────────────────────────────
    #  TIMELINE CANVAS & PLAYBACK
    # ──────────────────────────────────────────────────────────────────────────
    def _timeline_max_ms(self) -> int:
        waves = self.level_data["waves"]
        max_d = 8000
        if 0 <= self.active_wave_idx < len(waves):
            for e in waves[self.active_wave_idx]["enemies"]:
                max_d = max(max_d, int(e.get("delay", 0)))
        return max(10000, max_d + 3000)

    def _redraw_timeline(self):
        tc = self.timeline_canvas
        tc.delete("all")
        w = max(200, tc.winfo_width())
        h = max(80, tc.winfo_height())

        pad_l = 52
        pad_r = 18
        ruler_y = 22
        max_ms = self._timeline_max_ms()
        usable_w = max(60, w - pad_l - pad_r)

        def t2x(ms):
            return pad_l + (ms / max_ms) * usable_w

        # Ruler
        tc.create_line(pad_l, ruler_y, w - pad_r, ruler_y, fill=BORDER_CLR, width=1)
        max_s = int(math.ceil(max_ms / 1000.0))
        step_s = 1 if max_s <= 20 else (2 if max_s <= 40 else 5)
        for sec in range(0, max_s + 1, step_s):
            tx = t2x(sec * 1000)
            tc.create_line(tx, ruler_y - 5, tx, h - 4, fill="#1f2735", width=1)
            tc.create_line(tx, ruler_y - 5, tx, ruler_y + 2, fill=TEXT_MUTED, width=1)
            tc.create_text(tx, ruler_y - 8, anchor="s", text=f"{sec}s", fill=TEXT_MUTED, font=("Consolas", 7))

        # Track backgrounds
        tracks = 4
        track_top = ruler_y + 6
        track_h = max(18, (h - track_top - 6) // tracks)
        for tr in range(tracks):
            ty = track_top + tr * track_h
            tc.create_text(8, ty + track_h / 2, anchor="w", text=f"Lane {tr + 1}", fill="#475569", font=("Consolas", 7))
            tc.create_line(pad_l, ty + track_h, w - pad_r, ty + track_h, fill="#18202c", width=1)

        # Pack enemy pills greedily across 4 lanes
        self._timeline_pills = []
        waves = self.level_data["waves"]
        if 0 <= self.active_wave_idx < len(waves):
            enemies = waves[self.active_wave_idx]["enemies"]
            lane_right = [-999.0] * tracks
            order = sorted(range(len(enemies)), key=lambda i: (enemies[i]["delay"], i))
            pill_w = 64
            for ei in order:
                e = enemies[ei]
                px = t2x(e["delay"])
                chosen_lane = 0
                for tr in range(tracks):
                    if px >= lane_right[tr] + 4:
                        chosen_lane = tr
                        break
                else:
                    chosen_lane = ei % tracks
                lane_right[chosen_lane] = max(lane_right[chosen_lane], px + pill_w)

                py0 = track_top + chosen_lane * track_h + 2
                py1 = py0 + track_h - 4
                info = cld.ENEMY_CATALOG.get(e["type"], cld.ENEMY_CATALOG["CrystalMauler"])
                is_sel = (self.selected_kind == "enemy" and self.selected_enemy == (self.active_wave_idx, ei))
                fill = "#3b2316" if e.get("elite") else BG_CARD
                out_c = ACCENT_GOLD if is_sel else (ACCENT_ORANGE if e.get("elite") else info["color"])

                tc.create_rectangle(px, py0, px + pill_w, py1, fill=fill, outline=out_c, width=2 if is_sel else 1)
                short_t = {"CrystalMauler": "CM", "GroundMonk": "GM", "ForestRangerEnemy": "FR"}.get(e["type"], "EN")
                lbl = f"#{ei + 1} {short_t}{'*' if e.get('elite') else ''}"
                tc.create_text(px + pill_w / 2, (py0 + py1) / 2, text=lbl, fill=TEXT_MAIN, font=("Consolas", 7, "bold"))
                self._timeline_pills.append((px, py0, px + pill_w, py1, ei))

        # Playhead needle
        ph_x = t2x(min(max_ms, self.playback_time_ms))
        tc.create_line(ph_x, 4, ph_x, h - 2, fill=ACCENT_CYAN, width=2)
        tc.create_polygon(ph_x - 5, 4, ph_x + 5, 4, ph_x, 12, fill=ACCENT_CYAN, outline="")

    def _on_timeline_down(self, event):
        tc = self.timeline_canvas
        w = max(200, tc.winfo_width())
        pad_l, pad_r = 52, 18
        usable_w = max(60, w - pad_l - pad_r)
        max_ms = self._timeline_max_ms()
        self._pre_drag_snapshot = copy.deepcopy(self.level_data)

        for x0, y0, x1, y1, ei in reversed(getattr(self, "_timeline_pills", [])):
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                self.selected_kind = "enemy"
                self.selected_enemy = (self.active_wave_idx, ei)
                self.selected_platforms.clear()
                self.selected_waypoint = None
                self._timeline_drag = {"mode": "pill", "ei": ei, "offset_x": event.x - x0, "pad_l": pad_l, "usable_w": usable_w, "max_ms": max_ms}
                self._refresh_all()
                return

        # Scrub playhead
        frac = max(0.0, min(1.0, (event.x - pad_l) / usable_w))
        self.playback_time_ms = frac * max_ms
        self.clock_lbl.config(text=f"{self.playback_time_ms / 1000.0:.1f}s")
        self._timeline_drag = {"mode": "scrub", "pad_l": pad_l, "usable_w": usable_w, "max_ms": max_ms}
        self._redraw_timeline()
        self._redraw_canvas()

    def _on_timeline_drag(self, event):
        if not self._timeline_drag:
            return
        d = self._timeline_drag
        if d["mode"] == "pill":
            px = event.x - d["offset_x"]
            frac = max(0.0, min(1.0, (px - d["pad_l"]) / d["usable_w"]))
            raw_ms = frac * d["max_ms"]
            step = 10 if (event.state & 0x0001) else 100
            snapped = max(0, int(round(raw_ms / step) * step))
            e = self.level_data["waves"][self.active_wave_idx]["enemies"][d["ei"]]
            e["delay"] = snapped
            self._redraw_timeline()
            self._redraw_canvas()
        elif d["mode"] == "scrub":
            frac = max(0.0, min(1.0, (event.x - d["pad_l"]) / d["usable_w"]))
            self.playback_time_ms = frac * d["max_ms"]
            self.clock_lbl.config(text=f"{self.playback_time_ms / 1000.0:.1f}s")
            self._redraw_timeline()
            self._redraw_canvas()

    def _on_timeline_up(self, _event):
        drag = self._timeline_drag
        self._timeline_drag = None
        if drag and drag["mode"] == "pill" and self._pre_drag_snapshot is not None:
            if self.level_data != self._pre_drag_snapshot:
                self.undo_stack.append(self._pre_drag_snapshot)
                self.redo_stack.clear()
                self._mark_dirty()
                self._refresh_all()
        self._pre_drag_snapshot = None

    def _toggle_playback(self):
        self.playing = not self.playing
        if self.playing:
            self.play_btn.config(text="⏸ Pause", bg="#8c5a18")
            self._last_tick_ms = None
            self._schedule_playback_tick()
        else:
            self.play_btn.config(text="▶ Preview", bg="#26547c")
            if self._play_after_id is not None:
                self.root.after_cancel(self._play_after_id)
                self._play_after_id = None
            self._redraw_canvas()

    def _reset_playback(self):
        self.playing = False
        if self._play_after_id is not None:
            self.root.after_cancel(self._play_after_id)
            self._play_after_id = None
        self.play_btn.config(text="▶ Preview", bg="#26547c")
        self.playback_time_ms = 0.0
        self.clock_lbl.config(text="0.0s")
        self._redraw_timeline()
        self._redraw_canvas()

    def _schedule_playback_tick(self):
        if not self.playing:
            return
        spd_str = self.playback_speed_var.get().rstrip("x")
        try:
            spd = float(spd_str)
        except ValueError:
            spd = 1.0
        self.playback_time_ms += 33.0 * spd
        if self.playback_time_ms > self._timeline_max_ms():
            self.playback_time_ms = 0.0
        self.clock_lbl.config(text=f"{self.playback_time_ms / 1000.0:.1f}s")
        self._redraw_timeline()
        self._redraw_canvas()
        self._play_after_id = self.root.after(33, self._schedule_playback_tick)

    # ──────────────────────────────────────────────────────────────────────────
    #  STATE REFRESH & UNDO/REDO
    # ──────────────────────────────────────────────────────────────────────────
    def _push_undo(self):
        self.undo_stack.append(copy.deepcopy(self.level_data))
        if len(self.undo_stack) > self.MAX_UNDO:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def _mark_dirty(self):
        self.dirty = True
        self._update_window_title()

    def _update_window_title(self):
        fname = os.path.basename(self.current_file) if self.current_file else f"Unsaved (Level {self.level_data['id']})"
        star = "*" if self.dirty else ""
        self.root.title(f"HERO FIGHTING — Campaign Level Editor [{fname}{star}]")

    def _selection_summary_str(self) -> str:
        if self.selected_kind == "platform" and self.selected_platforms:
            if len(self.selected_platforms) == 1:
                pi = next(iter(self.selected_platforms))
                p = self.level_data["platforms"][pi]
                return f"Plat #{pi + 1} ({p['x']},{p['y']} {p['width']}x{p['height']})"
            return f"{len(self.selected_platforms)} Platforms selected"
        if self.selected_kind == "enemy" and self.selected_enemy:
            wi, ei = self.selected_enemy
            e = self.level_data["waves"][wi]["enemies"][ei]
            return f"W{wi + 1} Enemy #{ei + 1} ({e['type']} @{e['delay']}ms)"
        if self.selected_kind == "waypoint" and self.selected_waypoint:
            return f"Plat #{self.selected_waypoint[0] + 1} WP{self.selected_waypoint[1]}"
        if self.selected_kind == "hero":
            hs = self.level_data["hero_spawn"]
            return f"Hero Spawn ({hs['x']}, {hs['y']})"
        return "No selection"

    def _refresh_all(self, rebuild_inspector: bool = True):
        if not self.level_data["waves"]:
            self.level_data["waves"] = [{"name": "Wave 1", "reward": "auto", "enemies": []}]
        self.active_wave_idx = max(0, min(len(self.level_data["waves"]) - 1, self.active_wave_idx))

        self._sync_level_settings_to_ui()
        self._refresh_wave_tabs()
        self._refresh_wave_tree()
        self._refresh_outliner()
        self._redraw_threat_graph()
        self._refresh_difficulty_and_validation()
        self._refresh_saved_listbox()
        self._update_window_title()
        if rebuild_inspector:
            self._syncing_inspector = True
            try:
                self._rebuild_inspector()
            finally:
                self._syncing_inspector = False
        self._redraw_canvas()
        self._redraw_timeline()

    def _refresh_outliner(self):
        if not hasattr(self, "outliner_tree"):
            return
        self._syncing_outliner = True
        try:
            tree = self.outliner_tree
            tree.delete(*tree.get_children())
            hs = self.level_data["hero_spawn"]
            tree.insert("", tk.END, iid="hero", text=f"Hero Spawn ({int(hs['x'])}, {int(hs['y'])})")

            plats = self.level_data.get("platforms", [])
            p_root = tree.insert("", tk.END, iid="grp_plats", text=f"Platforms ({len(plats)})", open=True)
            for pi, p in enumerate(plats):
                ptype = str(p.get("type", "pass_through") or "pass_through").replace("_", " ").title()
                mv = f" [{len(p.get('move_path') or [])}wp]" if p.get("move_path") else ""
                tree.insert(
                    p_root, tk.END, iid=f"plat:{pi}",
                    text=f"#{pi + 1} {ptype} ({int(p['x'])},{int(p['y'])} {int(p['width'])}x{int(p['height'])}){mv}",
                )

            waves = self.level_data.get("waves", [])
            w_root = tree.insert("", tk.END, iid="grp_waves", text=f"Waves ({len(waves)})", open=True)
            for wi, w in enumerate(waves):
                enemies = w.get("enemies", [])
                w_node = tree.insert(
                    w_root, tk.END, iid=f"wave:{wi}",
                    text=f"Wave {wi + 1}: {w.get('name', '')} ({len(enemies)})",
                    open=(wi == self.active_wave_idx),
                )
                for ei, e in enumerate(enemies):
                    info = cld.ENEMY_CATALOG.get(e["type"], {})
                    disp = e.get("custom_name") or info.get("name", e["type"])
                    badge = "[BOSS] " if (e.get("is_boss") or info.get("is_boss_default")) else ("[★] " if e.get("elite") else "")
                    tree.insert(
                        w_node, tk.END, iid=f"enemy:{wi}:{ei}",
                        text=f"{badge}{disp} @ x={int(e['x'])}, t={int(e['delay'])/1000:.1f}s",
                    )

            target_iid = None
            if self.selected_kind == "hero":
                target_iid = "hero"
            elif self.selected_kind in ("platform", "waypoint") and self.selected_platforms:
                target_iid = f"plat:{sorted(self.selected_platforms)[0]}"
            elif self.selected_kind == "enemy" and self.selected_enemy is not None:
                target_iid = f"enemy:{self.selected_enemy[0]}:{self.selected_enemy[1]}"
            if target_iid and tree.exists(target_iid):
                tree.selection_set(target_iid)
                tree.see(target_iid)
        finally:
            self._syncing_outliner = False

    def _on_outliner_select(self, _event=None):
        if getattr(self, "_syncing_outliner", False):
            return
        sel = self.outliner_tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid == "hero":
            self.selected_kind = "hero"
            self.selected_platforms.clear()
            self.selected_enemy = None
            self.selected_waypoint = None
            self._focus_arena_x(self.level_data["hero_spawn"]["x"])
        elif iid.startswith("plat:"):
            try:
                pi = int(iid.split(":")[1])
            except (ValueError, IndexError):
                return
            plats = self.level_data.get("platforms", [])
            if not (0 <= pi < len(plats)):
                return
            self.selected_kind = "platform"
            self.selected_platforms = {pi}
            self.selected_enemy = None
            self.selected_waypoint = None
            p = plats[pi]
            self._focus_arena_x(p["x"] + p["width"] * 0.5)
        elif iid.startswith("wave:"):
            try:
                wi = int(iid.split(":")[1])
            except (ValueError, IndexError):
                return
            waves = self.level_data.get("waves", [])
            if 0 <= wi < len(waves):
                self.active_wave_idx = wi
                self._refresh_wave_tabs()
                self._refresh_wave_tree()
                self._redraw_threat_graph()
                self._redraw_canvas()
                self._redraw_timeline()
            return
        elif iid.startswith("enemy:"):
            parts = iid.split(":")
            try:
                wi, ei = int(parts[1]), int(parts[2])
            except (ValueError, IndexError):
                return
            waves = self.level_data.get("waves", [])
            if not (0 <= wi < len(waves)) or not (0 <= ei < len(waves[wi].get("enemies", []))):
                return
            self.active_wave_idx = wi
            self.selected_kind = "enemy"
            self.selected_enemy = (wi, ei)
            self.selected_platforms.clear()
            self.selected_waypoint = None
            self._refresh_wave_tabs()
            self._refresh_wave_tree()
            self._focus_arena_x(waves[wi]["enemies"][ei]["x"])
        else:
            return
        self._redraw_threat_graph()
        self._rebuild_inspector()
        self._redraw_canvas()
        self._redraw_timeline()

    def _redraw_threat_graph(self):
        c = getattr(self, "threat_canvas", None)
        if c is None:
            return
        c.delete("all")
        w = max(120, int(c.winfo_width() or 260))
        h = max(48, int(c.winfo_height() or 68))
        waves = self.level_data.get("waves", [])
        if not waves:
            c.create_text(w * 0.5, h * 0.5, text="No waves", fill=TEXT_MUTED, font=("Segoe UI", 8))
            return

        lem_hp = float((self.level_data.get("level_enemy_mults") or {}).get("hp", 1.0))
        scores, counts = [], []
        for wave in waves:
            enemies = wave.get("enemies", [])
            counts.append(len(enemies))
            s = 0.0
            for e in enemies:
                info = cld.ENEMY_CATALOG.get(e["type"], {})
                base_hp = float(info.get("max_health", 30.0) or 30.0)
                e_hp = float(e.get("hp", 1.0) or 1.0)
                elite_mul = 1.75 if e.get("elite") else 1.0
                boss_mul = 2.25 if (e.get("is_boss") or info.get("is_boss_default")) else 1.0
                s += base_hp * e_hp * lem_hp * elite_mul * boss_mul
            scores.append(s)

        max_s = max(1.0, max(scores))
        pad_x, top_pad, bot_pad = 10, 14, 16
        avail_w = max(40, w - 2 * pad_x)
        bar_span = avail_w / max(1, len(waves))
        bar_w = max(10, min(42, bar_span - 6))
        base_y = h - bot_pad
        c.create_line(pad_x, base_y, w - pad_x, base_y, fill=BORDER_CLR)

        for wi, s in enumerate(scores):
            cx = pad_x + (wi + 0.5) * bar_span
            bh = max(3.0, ((base_y - top_pad) * (s / max_s))) if s > 0 else 2.0
            x0, x1 = cx - bar_w * 0.5, cx + bar_w * 0.5
            y0 = base_y - bh
            is_active = (wi == self.active_wave_idx)
            ratio = s / max_s
            fill = "#e85d63" if ratio >= 0.78 else ("#f59f42" if ratio >= 0.45 else "#4aa8e0")
            c.create_rectangle(
                x0, y0, x1, base_y,
                fill=fill,
                outline=ACCENT_GOLD if is_active else "#202736",
                width=2 if is_active else 1,
            )
            c.create_text(cx, max(7, y0 - 6), text=str(counts[wi]), fill=TEXT_MAIN, font=("Consolas", 7))
            c.create_text(
                cx, base_y + 8, text=f"W{wi + 1}",
                fill=ACCENT_GOLD if is_active else TEXT_MUTED,
                font=("Consolas", 7, "bold" if is_active else "normal"),
            )

    def _refresh_wave_tabs(self):
        for child in self.wave_tabs_frame.winfo_children():
            child.destroy()
        for wi, w in enumerate(self.level_data["waves"]):
            active = (wi == self.active_wave_idx)
            cnt = len(w.get("enemies") or [])
            tk.Button(
                self.wave_tabs_frame, text=f"W{wi + 1} ({cnt})",
                command=lambda idx=wi: self._select_wave_tab(idx),
                bg="#2d4b73" if active else "#232b3a",
                fg=ACCENT_GOLD if active else TEXT_MUTED,
                relief=tk.FLAT, padx=8, pady=2, font=("Segoe UI", 8, "bold"), cursor="hand2"
            ).pack(side=tk.LEFT, padx=1)

        cur_r = self.level_data["waves"][self.active_wave_idx].get("reward", "auto")
        for rid, lbl in cld.REWARD_OPTIONS:
            if rid == cur_r:
                self.wave_reward_var.set(f"{rid} - {lbl}")
                break

    def _refresh_wave_tree(self):
        for item in self.wave_tree.get_children():
            self.wave_tree.delete(item)
        waves = self.level_data["waves"]
        if not (0 <= self.active_wave_idx < len(waves)):
            return
        for ei, e in enumerate(waves[self.active_wave_idx]["enemies"]):
            name = cld.ENEMY_CATALOG.get(e["type"], {}).get("name", e["type"])
            y_txt = "GND" if e.get("y") is None else str(e["y"])
            mult = f"{e['hp']:.1f}/{e['dmg']:.1f}/{e['speed']:.1f}"
            iid = f"e_{ei}"
            self.wave_tree.insert("", tk.END, iid=iid, values=(ei + 1, name, f"{e['delay']/1000:.1f}s", e["x"], y_txt, mult, "YES" if e["elite"] else ""))
            if self.selected_kind == "enemy" and self.selected_enemy == (self.active_wave_idx, ei):
                self.wave_tree.selection_set(iid)

    def _refresh_difficulty_and_validation(self):
        base = sum(len(w.get("enemies") or []) for w in self.level_data["waves"])
        tiers = cld.compute_difficulty_counts(base)
        lines = [f"Base (Normal): {base} enemies"]
        for t in tiers:
            lines.append(f"  {t['stars']}★ {t['label']:<6} ({t['modifier']:>4}): {t['enemies']} enemies")
        self.diff_summary_var.set("\n".join(lines))

        issues = cld.validate_level_data(self.level_data)
        errs = sum(1 for i in issues if i["severity"] == "error")
        warns = sum(1 for i in issues if i["severity"] == "warning")
        if errs > 0:
            self.val_btn.config(text=f"Validation: {errs} Error(s), {warns} Warn(s)", bg="#6e2323", fg="#ffd0d0")
        elif warns > 0:
            self.val_btn.config(text=f"Validation: 0 Errors, {warns} Warning(s)", bg="#6b4e16", fg="#ffe5a3")
        else:
            self.val_btn.config(text="Validation: OK (Ready to Play)", bg="#1f4d35", fg="#c3ffd8")

    def _refresh_saved_listbox(self):
        self.saved_listbox.delete(0, tk.END)
        cdir = cld.get_campaign_levels_dir()
        if not os.path.isdir(cdir):
            return
        for fname in sorted(os.listdir(cdir)):
            if fname.lower().endswith(".json"):
                self.saved_listbox.insert(tk.END, fname)

    def _sync_level_settings_to_ui(self):
        d = self.level_data
        self.lvl_id_var.set(int(d["id"]))
        self.lvl_title_var.set(d["title"])
        self.lvl_short_var.set(d["short_name"])
        self.lvl_env_var.set(d["environment"])
        self.lvl_bg_var.set(d["bg_attr"])
        self.lvl_diff_var.set(d["difficulty"])
        self.lvl_stars_var.set(int(d["difficulty_stars"]))
        self.lvl_boss_var.set(bool(d["is_boss"]))
        hi = list(d.get("highlights") or []) + ["", "", ""]
        self.lvl_h1_var.set(hi[0])
        self.lvl_h2_var.set(hi[1])
        self.lvl_h3_var.set(hi[2])

        aw = self._arena_w()
        self.arena_w_var.set(aw)
        self.parallax_spd_var.set(round(float(d.get("parallax_speed", 0.40)), 2))
        self.max_slots_var.set(int(d.get("max_item_slots", 4)))
        self.max_ability_var.set(int(d.get("max_ability_items", 2)))
        self.hero_pts_gain_var.set(int(d.get("hero_upgrade_points_gain", 0) or 0))
        self.item_pts_gain_var.set(int(d.get("item_upgrade_points_gain", 0) or 0))
        self.max_forge_rank_var.set(int(d.get("max_item_upgrade_rank", 5)))
        lem = d.get("level_enemy_mults") or {}
        self.lem_hp_var.set(round(float(lem.get("hp", 1.0)), 2))
        self.lem_dmg_var.set(round(float(lem.get("dmg", lem.get("damage", 1.0))), 2))
        self.lem_spd_var.set(round(float(lem.get("speed", 1.0)), 2))

        if hasattr(self, "lvl_hero_x_sb"):
            try:
                self.lvl_hero_x_sb.configure(to=max(50, aw - 25))
            except tk.TclError:
                pass

        levels_map = {}
        for bid in (1, 2):
            levels_map[bid] = cld.get_builtin_level_dict(bid)
        try:
            levels_map.update(cld.discover_custom_levels())
        except Exception:
            pass
        lid = int(d["id"])
        levels_map[lid] = d
        cum = cld.compute_cumulative_upgrade_points(lid, levels_map)
        self.cum_pts_lbl_var.set(
            f"Cumulative L1..{lid}: Hero {cum['hero_points']} (+{cum['hero_gain']}) | "
            f"Item {cum['item_points']} (+{cum['item_gain']})"
        )

        self.hero_x_var.set(int(d["hero_spawn"]["x"]))
        self.hero_y_var.set(int(d["hero_spawn"]["y"]))

    # ──────────────────────────────────────────────────────────────────────────
    #  COMMANDS & MUTATIONS
    # ──────────────────────────────────────────────────────────────────────────
    def _cmd_undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(copy.deepcopy(self.level_data))
        self.level_data = self.undo_stack.pop()
        self.selected_kind = None
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.selected_waypoint = None
        self._mark_dirty()
        self._refresh_all()

    def _cmd_redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(copy.deepcopy(self.level_data))
        self.level_data = self.redo_stack.pop()
        self.selected_kind = None
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.selected_waypoint = None
        self._mark_dirty()
        self._refresh_all()

    def _confirm_discard_unsaved(self) -> bool:
        if not self.dirty:
            return True
        ans = messagebox.askyesnocancel("Unsaved Changes", "Save changes before continuing?")
        if ans is None:
            return False
        if ans:
            return self._cmd_save()
        return True

    def _cmd_new_blank(self):
        if not self._confirm_discard_unsaved():
            return
        existing = cld.discover_custom_levels()
        next_id = max([2] + list(existing.keys())) + 1
        self.level_data = cld.make_blank_level(level_id=next_id)
        self.current_file = None
        self.dirty = False
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.selected_kind = None
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.active_wave_idx = 0
        self._refresh_all()

    def _cmd_load_builtin(self, level_id: int):
        if not self._confirm_discard_unsaved():
            return
        self.level_data = cld.get_builtin_level_dict(level_id)
        self.current_file = None
        self.dirty = False
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.selected_kind = None
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.active_wave_idx = 0
        self._refresh_all()

    def _load_file(self, path: str, ask_unsaved: bool = True):
        if ask_unsaved and not self._confirm_discard_unsaved():
            return
        try:
            loaded = cld.load_level_from_json(path, normalize_anchor=True)
        except Exception as exc:
            messagebox.showerror("Load Error", f"Failed to load '{path}':\n{exc}")
            return
        self.level_data = loaded
        self.current_file = os.path.abspath(path)
        self.dirty = False
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.selected_kind = None
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.active_wave_idx = 0
        self._refresh_all()

    def _cmd_open_json(self):
        path = filedialog.askopenfilename(
            title="Open Campaign Level JSON",
            initialdir=cld.get_campaign_levels_dir() if os.path.isdir(cld.get_campaign_levels_dir()) else os.getcwd(),
            filetypes=[("JSON Level Files", "*.json"), ("All Files", "*.*")],
        )
        if path:
            self._load_file(path)

    def _cmd_open_campaign_dir(self):
        cdir = cld.get_campaign_levels_dir()
        os.makedirs(cdir, exist_ok=True)
        path = filedialog.askopenfilename(
            title="Open from campaign_levels/",
            initialdir=cdir,
            filetypes=[("JSON Level Files", "*.json")],
        )
        if path:
            self._load_file(path)

    def _sync_before_save(self):
        self._apply_level_settings_from_ui(silent=True)

    def _cmd_save(self) -> bool:
        self._sync_before_save()
        if not self.current_file:
            return self._cmd_save_as()
        try:
            cld.save_level_to_json(self.level_data, self.current_file)
            self.dirty = False
            self._update_window_title()
            self._refresh_saved_listbox()
            return True
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))
            return False

    def _cmd_save_as(self) -> bool:
        self._sync_before_save()
        init_dir = cld.get_campaign_levels_dir()
        if not os.path.isdir(init_dir):
            init_dir = os.getcwd()
        path = filedialog.asksaveasfilename(
            title="Save Campaign Level JSON",
            initialdir=init_dir,
            initialfile=cld.default_level_filename(self.level_data["id"]),
            defaultextension=".json",
            filetypes=[("JSON Level Files", "*.json")],
        )
        if not path:
            return False
        try:
            self.current_file = cld.save_level_to_json(self.level_data, path)
            self.dirty = False
            self._update_window_title()
            self._refresh_saved_listbox()
            return True
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))
            return False

    def _cmd_save_to_campaign(self):
        self._sync_before_save()
        lid = max(1, int(self.level_data["id"]))
        cdir = cld.get_campaign_levels_dir()
        os.makedirs(cdir, exist_ok=True)
        target = os.path.join(cdir, cld.default_level_filename(lid))
        try:
            self.current_file = cld.save_level_to_json(self.level_data, target)
            self.dirty = False
            self._refresh_all(rebuild_inspector=False)
            messagebox.showinfo(
                "Saved to Campaign",
                f"Saved Level {lid} to:\n{target}\n\nIt will now auto-load in Campaign Mode Level Select!",
            )
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))

    # ──────────────────────────────────────────────────────────────────────────
    #  PRO STUDIO DIALOGS & TEMPLATES
    # ──────────────────────────────────────────────────────────────────────────
    def _raise_or_open_dialog(self, key: str, factory):
        existing = self._open_dialogs.get(key)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.deiconify()
                    existing.lift()
                    existing.focus_force()
                    return existing
            except tk.TclError:
                pass
        dlg = factory()
        self._open_dialogs[key] = dlg
        return dlg

    def _cmd_open_campaign_browser(self):
        dlg = self._raise_or_open_dialog(
            "browser",
            lambda: CampaignBrowserDialog(
                self.root,
                on_open_level=self._open_from_browser,
                on_save_to_slot=self._save_into_browser_slot,
                current_level_data=self.level_data,
            ),
        )
        dlg.current_level_data = self.level_data
        dlg.refresh()

    def _open_from_browser(self, file_path: str = None, level_data: dict = None):
        if file_path:
            self._load_file(file_path, ask_unsaved=True)
            return
        if level_data is None or not self._confirm_discard_unsaved():
            return
        self.level_data = cld.normalize_level_data(level_data, normalize_anchor=True)
        self.current_file = None
        self.dirty = False
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.selected_kind = None
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.selected_waypoint = None
        self.active_wave_idx = 0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._refresh_all()

    def _save_into_browser_slot(self, lid: int):
        self._sync_before_save()
        lid = max(1, min(40, int(lid)))
        self.level_data["id"] = lid
        cdir = cld.get_campaign_levels_dir()
        os.makedirs(cdir, exist_ok=True)
        target = os.path.join(cdir, cld.default_level_filename(lid))
        try:
            self.current_file = cld.save_level_to_json(self.level_data, target)
            self.dirty = False
            self._refresh_all(rebuild_inspector=False)
        except Exception as exc:
            messagebox.showerror("Save Error", str(exc))

    def _cmd_open_registry_studio(self, initial_tab: int = 0):
        dlg = self._raise_or_open_dialog(
            "studio",
            lambda: RegistryStudioDialog(
                self.root,
                on_registries_changed=self._on_registries_changed,
                initial_tab=initial_tab,
            ),
        )
        if hasattr(dlg, "nb") and 0 <= initial_tab < 4:
            try:
                dlg.nb.select(initial_tab)
            except tk.TclError:
                pass

    def _on_registries_changed(self):
        cld.reload_registries()
        self._pil_bg_cache.clear()
        self._pil_enemy_cache.clear()
        self._pil_plat_tex_cache.clear()
        self._palette_tk_refs.clear()
        if hasattr(self, "lvl_bg_cb"):
            self.lvl_bg_cb.configure(values=list(cld.BACKGROUND_CATALOG.keys()))
        self._rebuild_enemy_palette()
        self._refresh_all(rebuild_inspector=True)

    def _cmd_apply_template(self, template_id: str):
        cur_aw = self._arena_w()
        target_aw = 2560 if template_id == "wide_gauntlet" else cur_aw
        tpl = build_arena_template(template_id, arena_width=target_aw, ground_y=cld.GROUND_Y)
        self._push_undo()
        self.level_data["platforms"] = tpl["platforms"]
        self.level_data["hero_spawn"] = dict(tpl["hero_spawn"])
        self.level_data["arena_width"] = int(tpl["arena_width"])
        self.selected_kind = None
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.selected_waypoint = None
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._mark_dirty()
        self._refresh_all(rebuild_inspector=True)

    def _cmd_open_help(self):
        self._raise_or_open_dialog("help", lambda: HelpShortcutsDialog(self.root))

    def _cmd_export_python(self):
        self._sync_before_save()
        code = cld.export_level_as_python(self.level_data)
        win = tk.Toplevel(self.root)
        win.title(f"Python Export — Level {self.level_data['id']}")
        win.geometry("820x600")
        win.configure(bg=BG_PANEL)

        txt = tk.Text(win, bg=BG_INPUT, fg=TEXT_MAIN, insertbackground="#fff", font=("Consolas", 9), wrap=tk.NONE)
        txt.insert("1.0", code)
        txt.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        bar = tk.Frame(win, bg=BG_PANEL)
        bar.pack(fill=tk.X, padx=10, pady=(0, 10))

        def copy_clip():
            self.root.clipboard_clear()
            self.root.clipboard_append(txt.get("1.0", tk.END))
            messagebox.showinfo("Copied", "Python code copied to clipboard.", parent=win)

        def save_py():
            p = filedialog.asksaveasfilename(
                parent=win,
                initialfile=f"level_{self.level_data['id']}_snippet.py",
                defaultextension=".py",
                filetypes=[("Python", "*.py")],
            )
            if p:
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(txt.get("1.0", tk.END))

        tk.Button(bar, text="Copy to Clipboard", command=copy_clip, bg="#284c72", fg="#fff", relief=tk.FLAT, padx=12, pady=5).pack(side=tk.LEFT, padx=4)
        tk.Button(bar, text="Save .py File...", command=save_py, bg=BG_CARD, fg=TEXT_MAIN, relief=tk.FLAT, padx=12, pady=5).pack(side=tk.LEFT, padx=4)
        tk.Button(bar, text="Close", command=win.destroy, bg=BG_CARD, fg=TEXT_MUTED, relief=tk.FLAT, padx=12, pady=5).pack(side=tk.RIGHT)

    def _cmd_playtest(self):
        self._sync_before_save()
        issues = cld.validate_level_data(self.level_data)
        errs = [i["message"] for i in issues if i["severity"] == "error"]
        if errs:
            messagebox.showerror("Cannot Playtest", "Fix these errors before playtesting:\n\n• " + "\n• ".join(errs))
            return

        fd, tmp_path = tempfile.mkstemp(prefix="hf_playtest_", suffix=".json")
        os.close(fd)
        cld.save_level_to_json(self.level_data, tmp_path)

        cmd = [
            sys.executable,
            os.path.abspath(__file__),
            "--playtest", tmp_path,
            "--hero", self.playtest_hero_var.get(),
            "--difficulty", self.playtest_diff_var.get(),
            "--cleanup-temp",
        ]
        if self.playtest_dev_var.get():
            cmd.append("--dev")

        try:
            subprocess.Popen(cmd, cwd=os.path.dirname(os.path.abspath(__file__)))
        except Exception as exc:
            messagebox.showerror("Playtest Launch Failed", str(exc))

    def _cmd_quick_add_platform(self, ptype: str, x: int = None, y: int = None):
        self._push_undo()
        px = 530 if x is None else int(x)
        py = cld.GROUND_Y - 105 if y is None else int(y)
        plat = cld.make_platform_preset(ptype, x=px, y=py)
        self.level_data["platforms"].append(plat)
        self.selected_kind = "platform"
        self.selected_platforms = {len(self.level_data["platforms"]) - 1}
        self.selected_enemy = None
        self.selected_waypoint = None
        self._mark_dirty()
        self._refresh_all()

    def _select_enemy_paint_tool(self, etype: str):
        self.place_enemy_type_var.set(etype)
        self.tool_var.set("place_enemy")

    def _cmd_quick_add_enemy(self, etype: str):
        self.place_enemy_type_var.set(etype)
        wave = self.level_data["waves"][self.active_wave_idx]
        last_delay = max((e["delay"] for e in wave["enemies"]), default=-1500)
        ex = int(self._arena_w() * (0.14 if len(wave["enemies"]) % 2 == 1 else 0.84))
        self._add_enemy_to_active_wave(
            etype=etype, x=ex, y=None,
            elite=self.place_elite_var.get(),
            delay=max(0, last_delay + 1500),
            push_undo=True,
        )

    def _add_enemy_to_active_wave(self, etype: str, x: int, y, elite: bool, delay: int = None, push_undo: bool = True):
        if push_undo:
            self._push_undo()
        wave = self.level_data["waves"][self.active_wave_idx]
        if delay is None:
            last_delay = max((e["delay"] for e in wave["enemies"]), default=-1500)
            delay = max(0, last_delay + 1500)
        e = cld.make_default_enemy(type=etype, x=x, y=y, elite=elite, delay=delay)
        wave["enemies"].append(e)
        self.selected_kind = "enemy"
        self.selected_enemy = (self.active_wave_idx, len(wave["enemies"]) - 1)
        self.selected_platforms.clear()
        self.selected_waypoint = None
        self._mark_dirty()
        self._refresh_all()

    def _cmd_duplicate_selected(self):
        if self.selected_kind == "platform" and self.selected_platforms:
            self._push_undo()
            new_sel = set()
            for pi in sorted(self.selected_platforms):
                dup = copy.deepcopy(self.level_data["platforms"][pi])
                dup["x"] += 32
                dup["y"] = max(20, dup["y"] - 24)
                if dup.get("move_path"):
                    dup["move_path"] = [[pt[0] + 32, max(20, pt[1] - 24)] for pt in dup["move_path"]]
                self.level_data["platforms"].append(dup)
                new_sel.add(len(self.level_data["platforms"]) - 1)
            self.selected_platforms = new_sel
            self._mark_dirty()
            self._refresh_all()
        elif self.selected_kind == "enemy" and self.selected_enemy:
            wi, ei = self.selected_enemy
            self._push_undo()
            dup = copy.deepcopy(self.level_data["waves"][wi]["enemies"][ei])
            dup["delay"] += 1500
            dup["x"] = max(15, min(self._arena_w() - 15, dup["x"] + 30))
            self.level_data["waves"][wi]["enemies"].append(dup)
            self.selected_enemy = (wi, len(self.level_data["waves"][wi]["enemies"]) - 1)
            self._mark_dirty()
            self._refresh_all()

    def _cmd_delete_selected(self):
        if self.selected_kind == "platform" and self.selected_platforms:
            self._push_undo()
            for pi in sorted(self.selected_platforms, reverse=True):
                if 0 <= pi < len(self.level_data["platforms"]):
                    self.level_data["platforms"].pop(pi)
            self.selected_kind = None
            self.selected_platforms.clear()
            self._mark_dirty()
            self._refresh_all()
        elif self.selected_kind == "enemy" and self.selected_enemy:
            wi, ei = self.selected_enemy
            enemies = self.level_data["waves"][wi]["enemies"]
            if 0 <= ei < len(enemies):
                self._push_undo()
                enemies.pop(ei)
                self.selected_kind = None
                self.selected_enemy = None
                self._mark_dirty()
                self._refresh_all()
        elif self.selected_kind == "waypoint" and self.selected_waypoint:
            self._delete_waypoint_idx(*self.selected_waypoint)

    def _cmd_mirror_selected_platform(self):
        if not self.selected_platforms:
            return
        self._push_undo()
        new_sel = set()
        for pi in sorted(self.selected_platforms):
            src = self.level_data["platforms"][pi]
            dup = copy.deepcopy(src)
            aw = self._arena_w()
            dup["x"] = max(0, min(aw - src["width"], int(aw - (src["x"] + src["width"]))))
            if dup.get("move_path"):
                dup["move_path"] = [[max(0, min(aw - src["width"], int(aw - (pt[0] + src["width"])))), pt[1]] for pt in dup["move_path"]]
            self.level_data["platforms"].append(dup)
            new_sel.add(len(self.level_data["platforms"]) - 1)
        self.selected_kind = "platform"
        self.selected_platforms = new_sel
        self._mark_dirty()
        self._refresh_all()

    def _cmd_center_selected_platform(self):
        if not self.selected_platforms:
            return
        self._push_undo()
        for pi in self.selected_platforms:
            p = self.level_data["platforms"][pi]
            old_x = p["x"]
            p["x"] = int((self._arena_w() - p["width"]) // 2)
            dx = p["x"] - old_x
            if p.get("move_path"):
                p["move_path"] = [[pt[0] + dx, pt[1]] for pt in p["move_path"]]
        self._mark_dirty()
        self._refresh_all()

    def _cmd_align_selected_platforms(self, edge: str):
        if len(self.selected_platforms) < 2:
            return
        self._push_undo()
        plats = [self.level_data["platforms"][i] for i in self.selected_platforms]
        if edge == "top":
            target = min(p["y"] for p in plats)
            for p in plats:
                p["y"] = target
        elif edge == "bottom":
            target = max(p["y"] + p["height"] for p in plats)
            for p in plats:
                p["y"] = target - p["height"]
        elif edge == "left":
            target = min(p["x"] for p in plats)
            for p in plats:
                p["x"] = target
        elif edge == "right":
            target = max(p["x"] + p["width"] for p in plats)
            for p in plats:
                p["x"] = target - p["width"]
        self._mark_dirty()
        self._refresh_all()

    def _cmd_distribute_platforms_h(self):
        if len(self.selected_platforms) < 3:
            return
        self._push_undo()
        ordered = sorted(self.selected_platforms, key=lambda idx: self.level_data["platforms"][idx]["x"])
        first_x = self.level_data["platforms"][ordered[0]]["x"]
        last_x = self.level_data["platforms"][ordered[-1]]["x"]
        step = (last_x - first_x) / (len(ordered) - 1)
        for i, pi in enumerate(ordered):
            self.level_data["platforms"][pi]["x"] = int(round(first_x + i * step))
        self._mark_dirty()
        self._refresh_all()

    def _select_hero_spawn(self):
        self.selected_kind = "hero"
        self.selected_platforms.clear()
        self.selected_enemy = None
        self.selected_waypoint = None
        self._refresh_all()

    def _cmd_reset_hero_spawn(self):
        self._push_undo()
        self.level_data["hero_spawn"] = dict(cld.DEFAULT_HERO_SPAWN)
        self._mark_dirty()
        self._refresh_all()

    def _cmd_clear_wave(self):
        if not messagebox.askyesno("Clear Wave", f"Remove all enemies from Wave {self.active_wave_idx + 1}?"):
            return
        self._push_undo()
        self.level_data["waves"][self.active_wave_idx]["enemies"].clear()
        self.selected_kind = None
        self.selected_enemy = None
        self._mark_dirty()
        self._refresh_all()

    def _cmd_clear_platforms(self):
        if not messagebox.askyesno("Clear Platforms", "Remove all platforms from this level?"):
            return
        self._push_undo()
        self.level_data["platforms"].clear()
        self.selected_kind = None
        self.selected_platforms.clear()
        self._mark_dirty()
        self._refresh_all()

    # Wave tab & batch commands
    def _select_wave_tab(self, idx: int):
        self.active_wave_idx = idx
        if self.selected_kind == "enemy":
            self.selected_kind = None
            self.selected_enemy = None
        self._refresh_all()

    def _cmd_add_wave(self):
        self._push_undo()
        n = len(self.level_data["waves"]) + 1
        self.level_data["waves"].append({
            "name": f"Wave {n}",
            "reward": "auto",
            "enemies": [cld.make_default_enemy(type="CrystalMauler", x=int(self._arena_w() * 0.8), delay=0)],
        })
        self.active_wave_idx = len(self.level_data["waves"]) - 1
        self._mark_dirty()
        self._refresh_all()

    def _cmd_dup_wave(self):
        self._push_undo()
        dup = copy.deepcopy(self.level_data["waves"][self.active_wave_idx])
        dup["name"] = f"Wave {len(self.level_data['waves']) + 1}"
        self.level_data["waves"].insert(self.active_wave_idx + 1, dup)
        self.active_wave_idx += 1
        self._mark_dirty()
        self._refresh_all()

    def _cmd_del_wave(self):
        if len(self.level_data["waves"]) <= 1:
            messagebox.showwarning("Cannot Delete", "A level must have at least 1 wave.")
            return
        self._push_undo()
        self.level_data["waves"].pop(self.active_wave_idx)
        self.active_wave_idx = max(0, self.active_wave_idx - 1)
        self.selected_kind = None
        self.selected_enemy = None
        self._mark_dirty()
        self._refresh_all()

    def _cmd_move_wave(self, delta: int):
        waves = self.level_data["waves"]
        new_i = self.active_wave_idx + delta
        if not (0 <= new_i < len(waves)):
            return
        self._push_undo()
        waves[self.active_wave_idx], waves[new_i] = waves[new_i], waves[self.active_wave_idx]
        self.active_wave_idx = new_i
        self._mark_dirty()
        self._refresh_all()

    def _on_wave_reward_changed(self, _e=None):
        raw = self.wave_reward_var.get()
        rid = raw.split(" - ")[0].strip() if " - " in raw else "auto"
        self._push_undo()
        self.level_data["waves"][self.active_wave_idx]["reward"] = rid
        self._mark_dirty()

    def _cmd_auto_stagger_wave(self):
        step = max(0, int(self.stagger_ms_var.get()))
        self._push_undo()
        for i, e in enumerate(self.level_data["waves"][self.active_wave_idx]["enemies"]):
            e["delay"] = i * step
        self._mark_dirty()
        self._refresh_all()

    def _cmd_sort_wave_by_time(self):
        self._push_undo()
        self.level_data["waves"][self.active_wave_idx]["enemies"].sort(key=lambda e: int(e.get("delay", 0)))
        self._mark_dirty()
        self._refresh_all()

    def _cmd_mirror_wave_flanks(self):
        self._push_undo()
        enemies = self.level_data["waves"][self.active_wave_idx]["enemies"]
        for i, e in enumerate(enemies):
            e["x"] = int(self._arena_w() * (0.12 if i % 2 == 1 else 0.86))
        self._mark_dirty()
        self._refresh_all()

    def _cmd_add_flank_pair(self):
        self._push_undo()
        enemies = self.level_data["waves"][self.active_wave_idx]["enemies"]
        base_d = max((e["delay"] for e in enemies), default=-1500) + 1500
        et = self.place_enemy_type_var.get()
        el = self.place_elite_var.get()
        aw = self._arena_w()
        enemies.append(cld.make_default_enemy(type=et, x=int(aw * 0.12), delay=base_d, elite=el))
        enemies.append(cld.make_default_enemy(type=et, x=int(aw * 0.88), delay=base_d + 400, elite=el))
        self._mark_dirty()
        self._refresh_all()

    # Platform / Enemy inspector helper actions
    def _cmd_pick_platform_color(self, plat_idx: int):
        p = self.level_data["platforms"][plat_idx]
        picked = colorchooser.askcolor(color=_rgb_to_hex(p["color"]), title="Choose Platform Color")
        if picked and picked[0]:
            self._set_platform_color(plat_idx, [int(c) for c in picked[0]])

    def _set_platform_color(self, plat_idx: int, rgb: list):
        self._push_undo()
        self.level_data["platforms"][plat_idx]["color"] = rgb
        self._mark_dirty()
        self._refresh_all()

    def _cmd_browse_platform_image(self, plat_idx: int):
        init_dir = resource_path("assets")
        path = filedialog.askopenfilename(
            title="Select Platform Image",
            initialdir=init_dir if os.path.isdir(init_dir) else os.getcwd(),
            filetypes=[("Image Files", "*.png;*.jpg;*.jpeg;*.gif"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            proj_root = os.path.dirname(os.path.abspath(__file__))
            rel = os.path.relpath(path, proj_root).replace("\\", "/")
            if rel.startswith(".."):
                rel = path
        except ValueError:
            rel = path
        self._push_undo()
        self.level_data["platforms"][plat_idx]["image_path"] = rel
        self._mark_dirty()
        self._refresh_all()

    def _cmd_clear_platform_image(self, plat_idx: int):
        self._push_undo()
        self.level_data["platforms"][plat_idx]["image_path"] = None
        self._mark_dirty()
        self._refresh_all()

    def _cmd_add_waypoint(self, plat_idx: int):
        p = self.level_data["platforms"][plat_idx]
        self._push_undo()
        if not p["move_path"]:
            p["move_path"] = [[p["x"], p["y"]]]
        last = p["move_path"][-1]
        nx = min(self._arena_w() - p["width"] - 20, last[0] + 180)
        if nx == last[0]:
            nx = max(20, last[0] - 180)
        p["move_path"].append([nx, last[1]])
        self.selected_kind = "waypoint"
        self.selected_waypoint = (plat_idx, len(p["move_path"]) - 1)
        self._mark_dirty()
        self._refresh_all()

    def _cmd_remove_waypoint(self, plat_idx: int, lb: tk.Listbox):
        sel = lb.curselection()
        wi = sel[0] if sel else len(self.level_data["platforms"][plat_idx]["move_path"]) - 1
        self._delete_waypoint_idx(plat_idx, wi)

    def _delete_waypoint_idx(self, plat_idx: int, wi: int):
        path = self.level_data["platforms"][plat_idx].get("move_path") or []
        if 0 <= wi < len(path):
            self._push_undo()
            path.pop(wi)
            if len(path) == 1:
                path.clear()
            self.selected_kind = "platform"
            self.selected_waypoint = None
            self._mark_dirty()
            self._refresh_all()

    def _cmd_clear_waypoints(self, plat_idx: int):
        self._push_undo()
        self.level_data["platforms"][plat_idx]["move_path"] = []
        self.selected_kind = "platform"
        self.selected_waypoint = None
        self._mark_dirty()
        self._refresh_all()

    def _toggle_enemy_elite(self, wi: int, ei: int):
        self._push_undo()
        e = self.level_data["waves"][wi]["enemies"][ei]
        e["elite"] = not e.get("elite", False)
        self._mark_dirty()
        self._refresh_all()

    def _snap_enemy_ground(self, wi: int, ei: int):
        self._push_undo()
        self.level_data["waves"][wi]["enemies"][ei]["y"] = None
        self._mark_dirty()
        self._refresh_all()

    def _snap_enemy_to_platform(self, wi: int, ei: int):
        e = self.level_data["waves"][wi]["enemies"][ei]
        ex = e["x"]
        cur_y = cld.GROUND_Y if e.get("y") is None else e["y"]
        cands = [
            p for p in self.level_data["platforms"]
            if p["x"] - 10 <= ex <= p["x"] + p["width"] + 10 and p["y"] < cur_y
        ]
        if not cands:
            cands = [
                p for p in self.level_data["platforms"]
                if p["x"] - 10 <= ex <= p["x"] + p["width"] + 10
            ]
        if not cands:
            messagebox.showinfo("No Platform", "No platform overlaps this enemy's X coordinate.")
            return
        best = min(cands, key=lambda p: abs(p["y"] - cur_y))
        self._push_undo()
        e["y"] = int(best["y"])
        self._mark_dirty()
        self._refresh_all()

    def _on_wave_tree_select(self, _e=None):
        sel = self.wave_tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("e_"):
            ei = int(iid[2:])
            self.selected_kind = "enemy"
            self.selected_enemy = (self.active_wave_idx, ei)
            self.selected_platforms.clear()
            self.selected_waypoint = None
            self._syncing_inspector = True
            try:
                self._rebuild_inspector()
            finally:
                self._syncing_inspector = False
            self._redraw_canvas()
            self._redraw_timeline()

    # Level Settings Tab actions
    def _on_bg_selected(self):
        bg = self.lvl_bg_var.get()
        if bg in cld.BACKGROUND_CATALOG:
            self.lvl_env_var.set(cld.BACKGROUND_CATALOG[bg]["label"])
        self._apply_level_settings_from_ui()

    def _cmd_pick_level_accent(self):
        picked = colorchooser.askcolor(color=_rgb_to_hex(self.level_data["accent"]), title="Level Accent Color")
        if picked and picked[0]:
            self._push_undo()
            self.level_data["accent"] = [int(c) for c in picked[0]]
            self._mark_dirty()

    def _cmd_autofill_highlights(self):
        self._push_undo()
        self.level_data["highlights"] = cld.generate_auto_highlights(self.level_data)
        self._mark_dirty()
        self._sync_level_settings_to_ui()

    def _apply_level_settings_from_ui(self, silent: bool = False):
        if not silent:
            self._push_undo()
        d = self.level_data
        try:
            d["id"] = max(1, int(self.lvl_id_var.get()))
        except (ValueError, tk.TclError):
            pass
        d["title"] = self.lvl_title_var.get().strip() or f"LEVEL {d['id']}: CUSTOM ARENA"
        d["short_name"] = self.lvl_short_var.get().strip() or f"CUSTOM ARENA {d['id']}"
        d["bg_attr"] = self.lvl_bg_var.get()
        d["environment"] = self.lvl_env_var.get().strip() or "Custom Arena"
        d["difficulty"] = self.lvl_diff_var.get()
        try:
            d["difficulty_stars"] = max(1, min(3, int(self.lvl_stars_var.get())))
        except (ValueError, tk.TclError):
            pass
        d["is_boss"] = bool(self.lvl_boss_var.get())
        d["highlights"] = [v.get().strip() for v in (self.lvl_h1_var, self.lvl_h2_var, self.lvl_h3_var) if v.get().strip()]

        try:
            d["arena_width"] = max(cld.ARENA_WIDTH, min(4096, int(self.arena_w_var.get())))
        except (ValueError, tk.TclError):
            pass
        try:
            d["parallax_speed"] = max(0.0, min(1.0, round(float(self.parallax_spd_var.get()), 2)))
        except (ValueError, tk.TclError):
            pass
        try:
            d["max_item_slots"] = max(1, min(10, int(self.max_slots_var.get())))
        except (ValueError, tk.TclError):
            pass
        try:
            d["max_ability_items"] = max(0, min(10, int(self.max_ability_var.get())))
        except (ValueError, tk.TclError):
            pass
        try:
            d["hero_upgrade_points_gain"] = max(0, min(50, int(self.hero_pts_gain_var.get())))
        except (ValueError, tk.TclError):
            pass
        try:
            d["item_upgrade_points_gain"] = max(0, min(50, int(self.item_pts_gain_var.get())))
        except (ValueError, tk.TclError):
            pass
        try:
            d["max_item_upgrade_rank"] = max(1, min(15, int(self.max_forge_rank_var.get())))
        except (ValueError, tk.TclError):
            pass
        lem = dict(d.get("level_enemy_mults") or {})
        lem.pop("damage", None)
        for key, var, lo, hi in (
            ("hp", self.lem_hp_var, 0.1, 20.0),
            ("dmg", self.lem_dmg_var, 0.1, 20.0),
            ("speed", self.lem_spd_var, 0.1, 5.0),
        ):
            try:
                lem[key] = max(lo, min(hi, round(float(var.get()), 2)))
            except (ValueError, tk.TclError):
                pass
        d["level_enemy_mults"] = lem

        try:
            d["hero_spawn"]["x"] = max(25, min(self._arena_w() - 25, int(self.hero_x_var.get())))
            d["hero_spawn"]["y"] = max(60, min(cld.GROUND_Y, int(self.hero_y_var.get())))
        except (ValueError, tk.TclError):
            pass
        if not silent:
            self._mark_dirty()
            self._refresh_all(rebuild_inspector=False)

    def _cmd_load_selected_saved(self):
        sel = self.saved_listbox.curselection()
        if not sel:
            return
        fname = self.saved_listbox.get(sel[0])
        self._load_file(os.path.join(cld.get_campaign_levels_dir(), fname))

    def _cmd_delete_selected_saved(self):
        sel = self.saved_listbox.curselection()
        if not sel:
            return
        fname = self.saved_listbox.get(sel[0])
        path = os.path.join(cld.get_campaign_levels_dir(), fname)
        if messagebox.askyesno("Delete Level JSON", f"Delete '{fname}' from campaign_levels/?"):
            try:
                os.remove(path)
                if self.current_file and os.path.abspath(path) == os.path.abspath(self.current_file):
                    self.current_file = None
                    self._mark_dirty()
                self._refresh_saved_listbox()
            except OSError as exc:
                messagebox.showerror("Delete Error", str(exc))

    def _cmd_show_validation_modal(self):
        issues = cld.validate_level_data(self.level_data)
        if not issues:
            messagebox.showinfo("Validation Passed", "0 errors, 0 warnings!\nEverything looks solid and reachable.")
            return
        lines = [f"[{i['severity'].upper()}] {i['message']}" for i in issues]
        messagebox.showwarning("Level Validation Report", "\n\n".join(lines))

    # ──────────────────────────────────────────────────────────────────────────
    #  HOTKEYS & LIFECYCLE
    # ──────────────────────────────────────────────────────────────────────────
    def _is_text_input_focused(self) -> bool:
        w = self.root.focus_get()
        if w is None:
            return False
        return w.winfo_class() in ("Entry", "TEntry", "Spinbox", "TSpinbox", "TCombobox", "Text")

    def _bind_shortcuts(self):
        self.root.bind_all("<Control-n>", lambda _e: self._cmd_new_blank())
        self.root.bind_all("<Control-o>", lambda _e: self._cmd_open_json())
        self.root.bind_all("<Control-s>", lambda _e: self._cmd_save())
        self.root.bind_all("<Control-Shift-S>", lambda _e: self._cmd_save_as())
        self.root.bind_all("<Control-e>", lambda _e: self._cmd_export_python())
        self.root.bind_all("<Control-z>", lambda _e: None if self._is_text_input_focused() else self._cmd_undo())
        self.root.bind_all("<Control-y>", lambda _e: None if self._is_text_input_focused() else self._cmd_redo())
        self.root.bind_all("<Control-d>", lambda _e: None if self._is_text_input_focused() else self._cmd_duplicate_selected())

        def key_guard(fn):
            def _wrapper(_event=None):
                if self._is_text_input_focused():
                    return
                fn()
            return _wrapper

        self.root.bind_all("v", key_guard(lambda: self.tool_var.set("select")))
        self.root.bind_all("p", key_guard(lambda: self.tool_var.set("draw_platform")))
        self.root.bind_all("e", key_guard(lambda: self.tool_var.set("place_enemy")))
        self.root.bind_all("w", key_guard(lambda: self.tool_var.set("add_waypoint")))
        self.root.bind_all("<Escape>", key_guard(lambda: self.tool_var.set("select")))
        self.root.bind_all("g", key_guard(lambda: (self.show_grid_var.set(not self.show_grid_var.get()), self._redraw_canvas())))
        self.root.bind_all("s", key_guard(lambda: self.snap_grid_var.set(not self.snap_grid_var.get())))
        self.root.bind_all("h", key_guard(lambda: (self.show_hitbox_var.set(not self.show_hitbox_var.get()), self._redraw_canvas())))
        self.root.bind_all("j", key_guard(lambda: (self.show_jump_guide_var.set(not self.show_jump_guide_var.get()), self._redraw_canvas())))
        self.root.bind_all("m", key_guard(self._cmd_mirror_selected_platform))
        self.root.bind_all("<Delete>", key_guard(self._cmd_delete_selected))
        self.root.bind_all("<space>", key_guard(self._toggle_playback))
        self.root.bind_all("<F1>", lambda _e: self._cmd_open_help())

        for ksym, dx, dy in (("<Left>", -1, 0), ("<Right>", 1, 0), ("<Up>", 0, -1), ("<Down>", 0, 1)):
            self.root.bind_all(ksym, lambda ev, mx=dx, my=dy: self._nudge_selected(ev, mx, my, 1))
            self.root.bind_all(f"<Shift-{ksym[1:-1]}>", lambda ev, mx=dx, my=dy: self._nudge_selected(ev, mx, my, 10))

    def _nudge_selected(self, _event, dx: int, dy: int, step: int):
        if self._is_text_input_focused():
            return
        nx, ny = dx * step, dy * step
        if self.selected_kind == "platform" and self.selected_platforms:
            self._push_undo()
            for pi in self.selected_platforms:
                p = self.level_data["platforms"][pi]
                p["x"] += nx
                p["y"] += ny
                if p.get("move_path"):
                    p["move_path"] = [[pt[0] + nx, pt[1] + ny] for pt in p["move_path"]]
            self._mark_dirty()
            self._refresh_all()
        elif self.selected_kind == "enemy" and self.selected_enemy:
            wi, ei = self.selected_enemy
            e = self.level_data["waves"][wi]["enemies"][ei]
            self._push_undo()
            e["x"] = max(15, min(self._arena_w() - 15, e["x"] + nx))
            if ny != 0:
                cur_y = cld.GROUND_Y if e.get("y") is None else e["y"]
                new_y = cur_y + ny
                e["y"] = None if new_y >= cld.GROUND_Y else max(40, new_y)
            self._mark_dirty()
            self._refresh_all()
        elif self.selected_kind == "hero":
            self._push_undo()
            hs = self.level_data["hero_spawn"]
            hs["x"] = max(25, min(self._arena_w() - 25, hs["x"] + nx))
            hs["y"] = max(60, min(cld.GROUND_Y, hs["y"] + ny))
            self._mark_dirty()
            self._refresh_all()

    def _on_close(self):
        if not self._confirm_discard_unsaved():
            return
        self.playing = False
        if self._play_after_id is not None:
            self.root.after_cancel(self._play_after_id)
        self.root.destroy()


def main(argv=None):
    parser = argparse.ArgumentParser(description="HERO FIGHTING Campaign Level Editor & Playtester")
    parser.add_argument("file", nargs="?", help="Optional JSON level file to open in the editor")
    parser.add_argument("--playtest", metavar="JSON_PATH", help="Run a campaign level JSON directly in a playable window")
    parser.add_argument("--hero", default="Fire_Wizard", help="Hero class name for --playtest")
    parser.add_argument("--difficulty", default="NORMAL", choices=["EASY", "NORMAL", "HARD"], help="Difficulty for --playtest")
    parser.add_argument("--dev", action="store_true", help="Enable Developer Mode hotkeys during --playtest")
    parser.add_argument("--fullscreen", action="store_true", help="Run --playtest in fullscreen instead of windowed")
    parser.add_argument("--pick-hero", action="store_true", help="Open Campaign Hero Select before starting --playtest")
    parser.add_argument("--cleanup-temp", action="store_true", help="Delete the JSON file after --playtest exits")
    args = parser.parse_args(argv)

    if args.playtest:
        return _run_playtest(args)

    root = tk.Tk()
    CampaignLevelEditor(root, initial_file=args.file)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
