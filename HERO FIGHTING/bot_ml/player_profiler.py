"""
Live Opponent Habit Reader & Human Gameplay Imitation Recorder for HERO FIGHTING.

Provides:
- OpponentBehaviorTracker: tracks 10 normalized rolling behavioral features (9 habits
  + confidence) across a match and optionally seeds from `ai_models/player_profile.json`.
- HumanGameplayRecorder: watches Player 1's inputs/states at decision boundaries and
  converts legal decisions into (obs, action, mask) pairs for gentle post-match
  Behavioral Cloning imitation when the human performs strongly.
"""

from __future__ import annotations

import json
import os
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from path_helper import resource_path

HABIT_DIM = 10

# Neutral prior: [approach, retreat, jump, basic, skill, pref_dist, low_hp_aggro, close_aggro, corner_jump, confidence]
DEFAULT_HABIT_PRIOR = np.array(
    [0.30, 0.20, 0.12, 0.25, 0.22, 0.35, 0.50, 0.30, 0.15, 0.0],
    dtype=np.float32,
)


def player_profile_path() -> str:
    return os.path.join(resource_path("ai_models"), "player_profile.json")


def _read_profile_file(path: str) -> Dict:
    if not os.path.isfile(path):
        return {"global": {"vec": DEFAULT_HABIT_PRIOR[:9].tolist(), "matches": 0}, "per_hero": {}}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("Invalid player profile format")
        data.setdefault("global", {"vec": DEFAULT_HABIT_PRIOR[:9].tolist(), "matches": 0})
        data.setdefault("per_hero", {})
        return data
    except Exception:
        return {"global": {"vec": DEFAULT_HABIT_PRIOR[:9].tolist(), "matches": 0}, "per_hero": {}}


def load_player_profile(
    player_hero: Optional[str] = None,
    profile_path: Optional[str] = None,
) -> Tuple[Optional[np.ndarray], int]:
    """
    Load saved 9-dim player habit vector blended across hero-specific and global stats.
    Returns `(habit_vec_9, match_count)` or `(None, 0)` if no matches recorded yet.
    """
    path = profile_path or player_profile_path()
    if not os.path.isfile(path):
        return None, 0

    data = _read_profile_file(path)
    g_entry = data.get("global", {})
    g_matches = int(g_entry.get("matches", 0) or 0)
    g_vec_raw = g_entry.get("vec")
    has_global = g_matches > 0 and isinstance(g_vec_raw, list) and len(g_vec_raw) == 9
    g_vec = np.clip(np.array(g_vec_raw, dtype=np.float32), 0.0, 1.0) if has_global else None

    per_hero = data.get("per_hero", {})
    if player_hero and player_hero in per_hero:
        h_entry = per_hero[player_hero]
        h_matches = int(h_entry.get("matches", 0) or 0)
        h_vec_raw = h_entry.get("vec")
        if h_matches >= 1 and isinstance(h_vec_raw, list) and len(h_vec_raw) == 9:
            h_vec = np.clip(np.array(h_vec_raw, dtype=np.float32), 0.0, 1.0)
            if g_vec is not None:
                return (0.65 * h_vec + 0.35 * g_vec).astype(np.float32), h_matches
            return h_vec, h_matches

    if g_vec is not None:
        return g_vec, g_matches
    return None, 0


def _ema_profile_entry(entry: Optional[Dict], new_vec9: np.ndarray, alpha: Optional[float] = None) -> Dict:
    matches = int(entry.get("matches", 0) or 0) if isinstance(entry, dict) else 0
    old_raw = entry.get("vec") if isinstance(entry, dict) else None
    if matches <= 0 or not isinstance(old_raw, list) or len(old_raw) != 9:
        blended = new_vec9.copy()
    else:
        # Adapt quickly on the first 3 matches, then smooth steadily as history grows
        use_alpha = float(alpha) if alpha is not None else (0.40 if matches < 3 else 0.28)
        old_vec = np.clip(np.array(old_raw, dtype=np.float32), 0.0, 1.0)
        blended = np.clip((1.0 - use_alpha) * old_vec + use_alpha * new_vec9, 0.0, 1.0)
    return {"vec": [round(float(x), 5) for x in blended], "matches": matches + 1}


def update_player_profile(
    player_hero: str,
    habit_vec: np.ndarray,
    samples: int,
    save: bool = True,
    profile_path: Optional[str] = None,
) -> Optional[Dict]:
    """
    Update persistent player habit profile with adaptive EMA when enough samples exist.
    Writes atomically via a temp file replace when `save=True`.
    """
    if int(samples) < 12 or habit_vec is None or len(habit_vec) < 9:
        return None

    path = profile_path or player_profile_path()
    data = _read_profile_file(path)
    vec9 = np.clip(np.asarray(habit_vec[:9], dtype=np.float32), 0.0, 1.0)

    data["global"] = _ema_profile_entry(data.get("global"), vec9)
    per_hero = data.setdefault("per_hero", {})
    if player_hero:
        per_hero[player_hero] = _ema_profile_entry(per_hero.get(player_hero), vec9)

    if save:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        tmp_path = f"{path}.tmp.{os.getpid()}"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp_path, path)

    return data


class OpponentBehaviorTracker:
    """
    Tracks 9 rolling exponential-moving-average opponent habits + 1 confidence score:
      [0] approach_rate, [1] retreat_rate, [2] jump_rate, [3] basic_rate,
      [4] skill_rate, [5] preferred_dist, [6] low_hp_aggro, [7] close_aggro,
      [8] corner_jump, [9] confidence
    """

    def __init__(
        self,
        use_saved_profile: bool = False,
        player_hero: Optional[str] = None,
        profile_path: Optional[str] = None,
    ):
        self.profile_path = profile_path
        self.vec = DEFAULT_HABIT_PRIOR.copy()
        self.samples = 0
        self._prev_abs_dx: Optional[float] = None
        self._prior_conf = 0.0
        self.reset(use_saved_profile=use_saved_profile, player_hero=player_hero)

    def reset(self, use_saved_profile: bool = False, player_hero: Optional[str] = None) -> None:
        self.vec = DEFAULT_HABIT_PRIOR.copy()
        self.samples = 0
        self._prev_abs_dx = None
        self._prior_conf = 0.0
        if use_saved_profile:
            saved, matches = load_player_profile(player_hero=player_hero, profile_path=self.profile_path)
            if saved is not None:
                m_cnt = max(1, int(matches))
                # Ramp trust in saved profile from 55% (1 match) up to 85% (4+ matches)
                saved_weight = float(min(0.85, 0.45 + 0.10 * m_cnt))
                self.vec[:9] = np.clip(
                    saved_weight * saved[:9] + (1.0 - saved_weight) * self.vec[:9], 0.0, 1.0
                ).astype(np.float32)
                self._prior_conf = float(min(0.75, 0.20 * m_cnt))
                self.vec[9] = self._prior_conf

    def observe(self, bot, target, arena_w: float = 1280.0) -> np.ndarray:
        """Update rolling habit EMAs for `target` relative to `bot` and return a copy of vec."""
        if target is None or bot is None:
            return self.vec.copy()

        bx = float(getattr(bot, "x_pos", 0.0))
        tx = float(getattr(target, "x_pos", bx))
        abs_dx = abs(tx - bx)
        delta_abs_dx = (abs_dx - self._prev_abs_dx) if self._prev_abs_dx is not None else 0.0
        self._prev_abs_dx = abs_dx

        opp_cc = bool(
            getattr(target, "stunned", False)
            or getattr(target, "frozen", False)
            or getattr(target, "rooted", False)
        )
        is_approach = 1.0 if (not opp_cc and delta_abs_dx < -3.0) else 0.0
        is_retreat = 1.0 if (not opp_cc and delta_abs_dx > 3.0) else 0.0
        is_jump = 1.0 if getattr(target, "jumping", False) else 0.0
        is_basic = 1.0 if getattr(target, "basic_attacking", False) else 0.0
        is_skill = 1.0 if (
            getattr(target, "attacking1", False)
            or getattr(target, "attacking2", False)
            or getattr(target, "attacking3", False)
            or getattr(target, "sp_attacking", False)
        ) else 0.0

        # Core action EMAs
        a = 0.10
        self.vec[0] = (1.0 - a) * self.vec[0] + a * is_approach
        self.vec[1] = (1.0 - a) * self.vec[1] + a * is_retreat
        self.vec[2] = (1.0 - a) * self.vec[2] + a * is_jump
        self.vec[3] = (1.0 - a) * self.vec[3] + a * is_basic
        self.vec[4] = (1.0 - a) * self.vec[4] + a * is_skill

        if is_basic > 0.5 or is_skill > 0.5 or is_approach > 0.5:
            norm_dist = float(np.clip(abs_dx / max(1.0, float(arena_w)), 0.0, 1.0))
            self.vec[5] = (1.0 - 0.12) * self.vec[5] + 0.12 * norm_dist

        opp_max_hp = max(1.0, float(getattr(target, "max_health", 100.0)))
        opp_hp_pct = float(getattr(target, "health", 0.0)) / opp_max_hp
        if opp_hp_pct < 0.45 and not opp_cc:
            target_low = 1.0 if (is_approach > 0.5 or is_basic > 0.5 or is_skill > 0.5) else (0.0 if is_retreat > 0.5 else float(self.vec[6]))
            self.vec[6] = (1.0 - 0.14) * self.vec[6] + 0.14 * target_low

        if abs_dx < 320.0 and not opp_cc:
            close_val = 1.0 if (is_basic > 0.5 or is_skill > 0.5) else 0.0
            self.vec[7] = (1.0 - 0.12) * self.vec[7] + 0.12 * close_val

        w_safe = max(1.0, float(arena_w))
        opp_cornered = min(tx, w_safe - tx) < 140.0
        if opp_cornered and not opp_cc:
            self.vec[8] = (1.0 - 0.18) * self.vec[8] + 0.18 * is_jump

        self.samples += 1
        self.vec[9] = max(self._prior_conf, min(1.0, self.samples / 35.0))
        self.vec = np.clip(self.vec, 0.0, 1.0).astype(np.float32)
        return self.vec.copy()

    def get_vector(self) -> np.ndarray:
        return self.vec.copy()


class HumanGameplayRecorder:
    """
    Watches a human opponent's live actions from the human hero's perspective and
    records clean `(obs, action, mask)` transitions for gentle post-match imitation.
    """

    def __init__(self, max_samples: int = 600):
        self.max_samples = max(1, int(max_samples))
        self.obs: List[np.ndarray] = []
        self.actions: List[int] = []
        self.masks: List[np.ndarray] = []
        self._prev_obs: Optional[np.ndarray] = None
        self._prev_mask: Optional[np.ndarray] = None
        self._prev_state: Optional[Dict] = None
        self._idle_counter = 0
        self._p1_habit_tracker = OpponentBehaviorTracker(use_saved_profile=False)

    def reset(self) -> None:
        self.obs.clear()
        self.actions.clear()
        self.masks.clear()
        self._prev_obs = None
        self._prev_mask = None
        self._prev_state = None
        self._idle_counter = 0
        self._p1_habit_tracker.reset(use_saved_profile=False)

    @staticmethod
    def _snapshot_state(hero, opp) -> Dict:
        hx = float(getattr(hero, "x_pos", 0.0))
        ox = float(getattr(opp, "x_pos", hx))
        return {
            "x_pos": hx,
            "abs_dx": abs(ox - hx),
            "opp_x": ox,
            "facing_right": bool(getattr(hero, "facing_right", True)),
            "jumping": bool(getattr(hero, "jumping", False)),
            "attacking1": bool(getattr(hero, "attacking1", False)),
            "attacking2": bool(getattr(hero, "attacking2", False)),
            "attacking3": bool(getattr(hero, "attacking3", False)),
            "sp_attacking": bool(getattr(hero, "sp_attacking", False)),
            "basic_attacking": bool(getattr(hero, "basic_attacking", False)),
            "special_active": bool(getattr(hero, "special_active", False)),
        }

    def _infer_action(self, prev: Dict, curr: Dict, prev_mask: np.ndarray) -> int:
        # 1. Special & Skills (rising-edge detection)
        if curr["special_active"] and not prev["special_active"]:
            return 13
        if curr["sp_attacking"] and not prev["sp_attacking"]:
            return 12
        if curr["attacking3"] and not prev["attacking3"]:
            return 11

        facing_away = (
            (curr["x_pos"] < curr["opp_x"] and not curr["facing_right"])
            or (curr["x_pos"] > curr["opp_x"] and curr["facing_right"])
        )
        if curr["attacking2"] and not prev["attacking2"]:
            if facing_away and prev_mask[10] > 0.5:
                return 10
            return 9
        if curr["attacking1"] and not prev["attacking1"]:
            if facing_away and prev_mask[8] > 0.5:
                return 8
            return 7

        # 2. Basic Attack
        if (curr["basic_attacking"] and not prev["basic_attacking"]) or (
            curr["basic_attacking"] and prev_mask[6] > 0.5
        ):
            return 6

        # 3. Jumps & Horizontal Movement
        delta_abs_dx = curr["abs_dx"] - prev["abs_dx"]
        if curr["jumping"] and not prev["jumping"]:
            if delta_abs_dx < -3.0:
                return 3
            if delta_abs_dx > 3.0:
                return 4
            return 5

        if delta_abs_dx < -4.0:
            return 1
        if delta_abs_dx > 4.0:
            return 2
        return 0

    def observe_step(
        self,
        human_hero,
        bot_hero,
        extract_obs_fn: Callable,
        arena_w: float = 1280.0,
    ) -> Optional[int]:
        """Observe one decision tick of the human hero; returns inferred action or None."""
        if (
            human_hero is None
            or bot_hero is None
            or human_hero.is_dead()
            or getattr(human_hero, "reviving", False)
        ):
            self._prev_obs = None
            return None

        curr = self._snapshot_state(human_hero, bot_hero)
        inferred: Optional[int] = None

        if self._prev_obs is not None and self._prev_mask is not None and self._prev_state is not None:
            action = self._infer_action(self._prev_state, curr, self._prev_mask)
            inferred = action
            if (
                len(self.actions) < self.max_samples
                and float(np.sum(self._prev_mask > 0.5)) > 1.0
                and self._prev_mask[action] > 0.5
            ):
                keep = True
                if action == 0:
                    keep = (self._idle_counter % 6 == 0)
                    self._idle_counter += 1
                if keep:
                    self.obs.append(self._prev_obs)
                    self.actions.append(int(action))
                    self.masks.append(self._prev_mask)

        self._p1_habit_tracker.observe(human_hero, bot_hero, arena_w=arena_w)
        curr_obs, curr_mask, _ = extract_obs_fn(
            human_hero, bot_hero, habit_tracker=self._p1_habit_tracker
        )
        self._prev_obs = curr_obs
        self._prev_mask = curr_mask
        self._prev_state = curr
        return inferred

    def get_dataset(self, min_samples: int = 16) -> Optional[Dict[str, np.ndarray]]:
        if len(self.actions) < min_samples:
            return None
        return {
            "obs": np.stack(self.obs, axis=0).astype(np.float32),
            "actions": np.array(self.actions, dtype=np.int64),
            "masks": np.stack(self.masks, axis=0).astype(np.float32),
        }
