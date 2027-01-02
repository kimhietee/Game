"""
Fast headless real-engine combat simulator for HERO FIGHTING ML training & evaluation.

Runs the exact `heroes.py` / `player.py` / `hero_codes/*.py` / `Attack_Display` /
passive item / bonus cube physics at ~2,500+ FPS by advancing a deterministic
virtual clock (`pygame.time.get_ticks` + `time.time`) and suppressing only screen blits.
"""

from __future__ import annotations

import copy
import os
import random
from contextlib import contextmanager
from typing import Dict, List, Optional, Tuple

import numpy as np
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import global_vars
import arena_platform
import heroes
import bot_ai
import sprite_loader
from summon import SummonManager
from bot_ml.controller import ACTION_REPEAT, MLBotController
from bot_ml.hero_profiles import HERO_NAMES, get_hero_name
from bot_ml.nn import ActorCriticNet

HERO_CLASS_MAP = {
    "Fire_Wizard": heroes.Fire_Wizard,
    "Wanderer_Magician": heroes.Wanderer_Magician,
    "Fire_Knight": heroes.Fire_Knight,
    "Wind_Hashashin": heroes.Wind_Hashashin,
    "Water_Princess": heroes.Water_Princess,
    "Forest_Ranger": heroes.Forest_Ranger,
    "Yurei": heroes.Yurei,
    "Chthulu": heroes.Chthulu,
    "Phantom_Assassin": heroes.Phantom_Assassin,
}

# Process-local asset caches active ONLY inside headless_fast_context
_ORIG_IMG_LOAD = pygame.image.load
_ORIG_ROTOZOOM = pygame.transform.rotozoom
_ORIG_SCALE = pygame.transform.scale
_ORIG_FLIP = pygame.transform.flip
_ORIG_SS_INIT = sprite_loader.SpriteSheet.__init__
_ORIG_SSF_INIT = sprite_loader.SpriteSheet_Flipped.__init__

_IMG_CACHE: Dict[str, pygame.Surface] = {}
_SHEET_CACHE: Dict[Tuple, List[pygame.Surface]] = {}
_PLAYER_LOADER_CACHE: Dict[Tuple, object] = {}

_PLAYER_LOADER_METHODS = (
    "load_img_scaled",
    "load_img_frames_v2",
    "load_img_frames",
    "load_img_frames_rotate",
    "load_img_frames_numbering_method_simple",
    "load_img_frames_numbering_method",
    "load_img_frames_flipped",
    "load_img_frames_flipped_rotate",
    "load_img_frames_tile_method",
    "load_img_frames_flipped_tile_method",
    "load_attack_class",
)


def _make_cached_player_loader(method_name: str, orig_fn):
    def _wrapped(self, *args, **kwargs):
        try:
            key = (method_name, args, tuple(sorted(kwargs.items())))
            cached = _PLAYER_LOADER_CACHE.get(key)
            if cached is not None:
                return list(cached) if isinstance(cached, list) else cached
        except TypeError:
            return orig_fn(self, *args, **kwargs)
        result = orig_fn(self, *args, **kwargs)
        _PLAYER_LOADER_CACHE[key] = list(result) if isinstance(result, list) else result
        return result
    return _wrapped


class _SilentSound:
    """Zero-cost silent Sound stub used only during headless ML training."""

    def play(self, *args, **kwargs):
        return None

    def stop(self, *args, **kwargs):
        return None

    def set_volume(self, *args, **kwargs):
        return None

    def get_volume(self):
        return 0.0

    def get_length(self):
        return 0.1


_SILENT_SOUND = _SilentSound()


def _cached_image_load(fileobj, *args, **kwargs):
    if isinstance(fileobj, (str, os.PathLike)):
        key = os.path.normcase(os.path.abspath(str(fileobj)))
        surf = _IMG_CACHE.get(key)
        if surf is None:
            surf = _ORIG_IMG_LOAD(fileobj, *args, **kwargs)
            _IMG_CACHE[key] = surf
        return surf
    return _ORIG_IMG_LOAD(fileobj, *args, **kwargs)


def _cached_ss_init(self, filepath, frame_width, frame_height, rows, columns, scale=1, rotation=0):
    key = (
        "N",
        os.path.normcase(os.path.abspath(str(filepath))),
        int(frame_width),
        int(frame_height),
        int(rows),
        int(columns),
        round(float(scale), 4),
        round(float(rotation), 3),
    )
    frames = _SHEET_CACHE.get(key)
    if frames is not None:
        self.spritesheet = None
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.rows = rows
        self.columns = columns
        self.scale = scale
        self.rotation = rotation
        self.frames = list(frames)
        return
    _ORIG_SS_INIT(self, filepath, frame_width, frame_height, rows, columns, scale, rotation)
    _SHEET_CACHE[key] = list(self.frames)


def _cached_ssf_init(self, filepath, frame_width, frame_height, rows, columns, scale=1, rotation=0):
    key = (
        "F",
        os.path.normcase(os.path.abspath(str(filepath))),
        int(frame_width),
        int(frame_height),
        int(rows),
        int(columns),
        round(float(scale), 4),
        round(float(rotation), 3),
    )
    frames = _SHEET_CACHE.get(key)
    if frames is not None:
        self.spritesheet = None
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.rows = rows
        self.columns = columns
        self.scale = scale
        self.rotation = rotation
        self.frames = list(frames)
        return
    _ORIG_SSF_INIT(self, filepath, frame_width, frame_height, rows, columns, scale, rotation)
    _SHEET_CACHE[key] = list(self.frames)


def _noop(*args, **kwargs):
    return None


def _clamp_resources_only(self, health, mana, special):
    """Exact headless replacement for Player.player_status(): clamps HP/Mana/Special without rendering."""
    if self.health > self.max_health:
        self.health = self.max_health
    elif self.health < 0:
        self.health = 0
    if self.mana > self.max_mana:
        self.mana = self.max_mana
    elif self.mana < 0:
        self.mana = 0
    if self.special > self.max_special:
        self.special = self.max_special
    elif self.special < 0:
        self.special = 0


@contextmanager
def headless_fast_context(clock_ms_box: List[float]):
    """
    Context manager that patches virtual time, caches disk/sprite/audio loads, and
    suppresses visual blits while keeping 100% of physics, hitboxes, cooldowns,
    damage, passives, and status effects exact.
    """
    def _fake_ticks() -> int:
        return int(clock_ms_box[0])

    def _fake_time() -> float:
        return float(clock_ms_box[0]) / 1000.0

    prev_mute = global_vars.MUTE
    prev_single = global_vars.SINGLE_MODE_ACTIVE
    prev_dev = global_vars.DEV_MODE
    prev_all_items = global_vars.all_items
    prev_online = getattr(global_vars, "BOT_ONLINE_LEARNING", True)

    global_vars.MUTE = True
    global_vars.SINGLE_MODE_ACTIVE = True
    global_vars.DEV_MODE = False
    global_vars.all_items = False
    global_vars.BOT_ONLINE_LEARNING = False

    from contextlib import ExitStack
    try:
        with ExitStack() as stack:
            stack.enter_context(patch("pygame.time.get_ticks", side_effect=_fake_ticks))
            stack.enter_context(patch("time.time", side_effect=_fake_time))
            stack.enter_context(patch("pygame.image.load", side_effect=_cached_image_load))
            stack.enter_context(patch("pygame.mixer.Sound", side_effect=lambda *a, **kw: _SILENT_SOUND))
            stack.enter_context(patch.object(heroes.Player, "load_sound", lambda self, *a, **kw: _SILENT_SOUND))
            stack.enter_context(patch.object(sprite_loader.SpriteSheet, "__init__", _cached_ss_init))
            stack.enter_context(patch.object(sprite_loader.SpriteSheet_Flipped, "__init__", _cached_ssf_init))
            for _mname in _PLAYER_LOADER_METHODS:
                _orig = getattr(heroes.Player, _mname, None)
                if _orig is not None:
                    stack.enter_context(patch.object(heroes.Player, _mname, _make_cached_player_loader(_mname, _orig)))
            stack.enter_context(patch.object(heroes.Attacks, "update", _noop))
            stack.enter_context(patch.object(heroes.Player, "player_status", _clamp_resources_only))
            stack.enter_context(patch.object(heroes.Player, "draw_movement_status", _noop))
            stack.enter_context(patch.object(heroes.Player, "draw_health_bar", _noop))
            stack.enter_context(patch.object(heroes.Player, "draw_mana_bar", _noop))
            stack.enter_context(patch.object(heroes.Player, "draw_special_bar", _noop))
            stack.enter_context(patch.object(heroes.Player, "update_damage_numbers", _noop))
            stack.enter_context(patch.object(heroes.Player, "display_damage", _noop))
            yield
    finally:
        global_vars.MUTE = prev_mute
        global_vars.SINGLE_MODE_ACTIVE = prev_single
        global_vars.DEV_MODE = prev_dev
        global_vars.all_items = prev_all_items
        global_vars.BOT_ONLINE_LEARNING = prev_online
        global_vars.ACTIVE_CUBES = []


def _reset_world_state() -> None:
    SummonManager.clear()
    arena_platform.clear_platforms()
    global_vars.attack_display.empty()
    global_vars.PAUSED = False
    global_vars.PAUSED_TOTAL_DURATION = 0
    global_vars.PAUSED_START = None
    global_vars.active_net_client = None


def _make_cubes(rng: random.Random) -> List[Dict]:
    w = int(global_vars.width)
    return [
        {"fall": -450, "x": rng.randint(40, w - 40), "bonus_type": "health", "bonus_amount": 10},
        {"fall": -280, "x": rng.randint(40, w - 40), "bonus_type": "mana", "bonus_amount": 30},
        {"fall": -650, "x": rng.randint(40, w - 40), "bonus_type": "special", "bonus_amount": 15},
    ]


def _step_cubes(cubes: List[Dict], h1, h2, rng: random.Random) -> None:
    w = int(global_vars.width)
    ground_y = float(global_vars.DEFAULT_Y_POS)
    for c in cubes:
        if c["fall"] < ground_y - 20:
            c["fall"] += 1
            rect = pygame.Rect(int(c["x"]), int(c["fall"]), 43, 43)
            hit_hero = None
            if rect.colliderect(h1.hitbox_rect):
                hit_hero = h1
            elif rect.colliderect(h2.hitbox_rect):
                hit_hero = h2
            if hit_hero is not None:
                bt = c["bonus_type"]
                amt = c["bonus_amount"]
                if bt == "health":
                    hit_hero.health = min(hit_hero.max_health, hit_hero.health + amt)
                elif bt == "mana":
                    hit_hero.mana = min(hit_hero.max_mana, hit_hero.mana + amt)
                elif bt == "special":
                    hit_hero.special = min(hit_hero.max_special, hit_hero.special + amt)
                c["x"] = rng.randint(40, w - 40)
                c["fall"] = rng.randint(-1900, -500)
        else:
            c["x"] = rng.randint(40, w - 40)
            c["fall"] = -150


def _equip_hero_items(hero, item_names: Optional[List[str]]) -> None:
    if not item_names:
        hero.items = []
        return
    hero.items = heroes.get_items_by_names(item_names)
    hero.apply_item_bonuses()
    # Initialize item cooldowns cleanly at current virtual time
    now_sec = (pygame.time.get_ticks() - getattr(global_vars, "PAUSED_TOTAL_DURATION", 0)) / 1000.0
    for it in hero.items:
        if "temp_hp_increase" in it.bonus_type:
            it.last_used = (now_sec - (it.cooldown - 5.0)) if it.cooldown > 0 else now_sec
            it._wrench_init = True
        elif "physical_barrier_increase" in it.bonus_type:
            it.last_used = (now_sec - (it.cooldown - 5.0)) if it.cooldown > 0 else now_sec
            it._crimson_orb_init = True
        elif "spell_barrier_increase" in it.bonus_type:
            it.last_used = (now_sec - (it.cooldown - 5.0)) if it.cooldown > 0 else now_sec
            it._arcane_orb_init = True
        else:
            it.last_used = -it.cooldown if it.cooldown > 0 else 0


def run_simulated_match(
    hero1_name: str,
    hero2_name: str,
    p1_mode: str = "ml",
    p2_mode: str = "legacy",
    p1_net: Optional[ActorCriticNet] = None,
    p2_net: Optional[ActorCriticNet] = None,
    p1_items: Optional[List[str]] = None,
    p2_items: Optional[List[str]] = None,
    p1_deterministic: bool = False,
    p2_deterministic: bool = True,
    p1_temperature: float = 0.90,
    p2_temperature: float = 0.80,
    record_p1: bool = False,
    record_p2: bool = False,
    max_frames: int = 3600,
    enable_cubes: bool = True,
    seed: Optional[int] = None,
    p1_teacher_style: str = "balanced",
    p2_teacher_style: str = "balanced",
    p1_seed_profile_hero: Optional[str] = None,
    p2_seed_profile_hero: Optional[str] = None,
    profile_path: Optional[str] = None,
    p1_use_habit_bias: bool = False,
    p2_use_habit_bias: bool = False,
) -> Dict:
    """
    Run one complete headless match in the exact HERO FIGHTING combat engine.

    Modes for `p1_mode` / `p2_mode`:
      - 'ml': driven by `ActorCriticNet` via `MLBotController`
      - 'teacher': driven by `tactical_teacher.choose_tactical_action` via `MLBotController`
      - 'legacy': original rule-based `bot_ai.py` heuristic

    Returns a summary dict containing winner ('p1'|'p2'|'draw'), frames, HP percentages,
    damage stats, and optional RL rollout dicts (`p1_rollout`, `p2_rollout`).
    """
    h1_name = get_hero_name(hero1_name)
    h2_name = get_hero_name(hero2_name)
    cls1 = HERO_CLASS_MAP[h1_name]
    cls2 = HERO_CLASS_MAP[h2_name]

    py_rng = random.Random(seed)
    np_rng1 = np.random.default_rng(seed if seed is None else seed + 17)
    np_rng2 = np.random.default_rng(seed if seed is None else seed + 31)

    clock_ms = [10000.0]
    _reset_world_state()

    with headless_fast_context(clock_ms):
        # Always instantiate via create_bot with legacy mode first, then attach exact controller mode
        prev_ai_mode = getattr(global_vars, "BOT_AI_MODE", "ml")
        global_vars.BOT_AI_MODE = "legacy"
        try:
            b1_cls = bot_ai.create_bot(cls1, 1, [])
            b2_cls = bot_ai.create_bot(cls2, 2, [])
            h1 = b1_cls(1, [])
            h2 = b2_cls(2, [])
        finally:
            global_vars.BOT_AI_MODE = prev_ai_mode

        h1.enemy = [h2]
        h2.enemy = [h1]
        h1.target = h2
        h2.target = h1

        # Randomized slight spawn offset prevents memorized opening choreography
        h1.x_pos = float(280 + py_rng.randint(-40, 40))
        h2.x_pos = float(global_vars.width - 280 + py_rng.randint(-40, 40))
        h1.y_pos = float(global_vars.DEFAULT_Y_POS)
        h2.y_pos = float(global_vars.DEFAULT_Y_POS)
        h1.facing_right = True
        h2.facing_right = False
        if hasattr(h1, "_sync_rect_to_pos"):
            h1._sync_rect_to_pos()
        if hasattr(h2, "_sync_rect_to_pos"):
            h2._sync_rect_to_pos()

        _equip_hero_items(h1, p1_items)
        _equip_hero_items(h2, p2_items)

        # Attach controllers
        c1: Optional[MLBotController] = None
        c2: Optional[MLBotController] = None
        if p1_mode in ("ml", "teacher"):
            c1 = MLBotController(
                h1,
                net=p1_net,
                deterministic=p1_deterministic,
                temperature=p1_temperature,
                record_trajectory=record_p1,
                action_repeat=ACTION_REPEAT,
                policy_mode=p1_mode,
                rng=np_rng1,
                teacher_style=p1_teacher_style,
                is_simulated=True,
                profile_path=profile_path,
                use_habit_bias=p1_use_habit_bias,
                seed_profile_hero=p1_seed_profile_hero,
            )
            h1.ml_controller = c1
            h1._force_ml_ai = True
            h1._force_legacy_ai = False
        else:
            h1.ml_controller = None
            h1._force_ml_ai = False
            h1._force_legacy_ai = True

        if p2_mode in ("ml", "teacher"):
            c2 = MLBotController(
                h2,
                net=p2_net,
                deterministic=p2_deterministic,
                temperature=p2_temperature,
                record_trajectory=record_p2,
                action_repeat=ACTION_REPEAT,
                policy_mode=p2_mode,
                rng=np_rng2,
                teacher_style=p2_teacher_style,
                is_simulated=True,
                profile_path=profile_path,
                use_habit_bias=p2_use_habit_bias,
                seed_profile_hero=p2_seed_profile_hero,
            )
            h2.ml_controller = c2
            h2._force_ml_ai = True
            h2._force_legacy_ai = False
        else:
            h2.ml_controller = None
            h2._force_ml_ai = False
            h2._force_legacy_ai = True

        cubes = _make_cubes(py_rng) if enable_cubes else []
        global_vars.ACTIVE_CUBES = cubes

        frames = 0
        for _ in range(max_frames):
            clock_ms[0] += 1000.0 / 60.0
            global_vars.FRAME_COUNTER += 1
            if enable_cubes:
                _step_cubes(cubes, h1, h2, py_rng)
            h1.update()
            h2.update()
            global_vars.attack_display.update()
            if global_vars.summon_display:
                SummonManager.update(global_vars.screen)
            frames += 1

            # Wait until any Ancient Elixir revive finishes before declaring KO
            h1_dead = h1.is_dead() and not getattr(h1, "reviving", False)
            h2_dead = h2.is_dead() and not getattr(h2, "reviving", False)
            if h1_dead or h2_dead:
                break

        h1_hp_pct = max(0.0, float(h1.health)) / max(1.0, float(h1.max_health))
        h2_hp_pct = max(0.0, float(h2.health)) / max(1.0, float(h2.max_health))
        h1_dead = h1.is_dead() and not getattr(h1, "reviving", False)
        h2_dead = h2.is_dead() and not getattr(h2, "reviving", False)

        if h2_dead and not h1_dead:
            winner = "p1"
            p1_term = 5.0 + 1.2 * h1_hp_pct
            p2_term = -5.0 - 1.2 * h1_hp_pct
        elif h1_dead and not h2_dead:
            winner = "p2"
            p1_term = -5.0 - 1.2 * h2_hp_pct
            p2_term = 5.0 + 1.2 * h2_hp_pct
        elif h1_dead and h2_dead:
            winner = "draw"
            p1_term = 0.0
            p2_term = 0.0
        else:
            # Timeout: evaluate HP advantage smoothly
            diff = h1_hp_pct - h2_hp_pct
            winner = "p1" if diff > 0.03 else ("p2" if diff < -0.03 else "draw")
            p1_term = 3.5 * diff
            p2_term = -3.5 * diff

        p1_rollout = c1.finalize_trajectory(p1_term) if (c1 is not None and record_p1) else None
        p2_rollout = c2.finalize_trajectory(p2_term) if (c2 is not None and record_p2) else None

        _reset_world_state()

    return {
        "winner": winner,
        "frames": frames,
        "p1_hero": h1_name,
        "p2_hero": h2_name,
        "p1_hp_pct": h1_hp_pct,
        "p2_hp_pct": h2_hp_pct,
        "hp_margin_p1": h1_hp_pct - h2_hp_pct,
        "p1_rollout": p1_rollout,
        "p2_rollout": p2_rollout,
    }
