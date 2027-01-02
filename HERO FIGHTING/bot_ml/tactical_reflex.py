"""
Tactical Habit-Counter Bias & Optional Utility Reflexes (Universal Dash + Active Items)
for HERO FIGHTING ML Bot AI.

Keeps OBS_DIM=94 and ACTION_DIM=15 100% compatible with existing `.npz` checkpoints while:
1. Translating live `OpponentBehaviorTracker` habits + incoming threat radar into clean,
   bounded logit adjustments so the bot visibly adapts to a human's playstyle within 1-3 games.
2. Giving the ML bot smart access to Universal Dash (`ENABLE_UNIVERSAL_DASH`) and
   equipped Active Items (`ENABLE_ACTIVE_ITEMS`) whenever those game toggles are enabled.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import numpy as np

import global_vars
from bot_ml.features import (
    ACTION_ADVANCE,
    ACTION_BASIC_ATTACK,
    ACTION_DIM,
    ACTION_IDLE,
    ACTION_JUMP_ADVANCE,
    ACTION_JUMP_RETREAT,
    ACTION_JUMP_UP,
    ACTION_RETREAT,
    ACTION_SKILL1,
    ACTION_SKILL1_AWAY,
    ACTION_SKILL2,
    ACTION_SKILL2_AWAY,
    ACTION_SKILL3,
    ACTION_SKILL4,
    ACTION_SPECIAL,
    get_basic_range,
    get_skill_ranges,
)
from bot_ml.hero_profiles import get_hero_name, get_hero_skill_meta

_SKILL_ACTIONS = (ACTION_SKILL1, ACTION_SKILL2, ACTION_SKILL3, ACTION_SKILL4)
_OFFENSIVE_ROLES = frozenset(("damage", "cc"))
_DEFENSIVE_ROLES = frozenset(("heal", "stealth", "backstep"))


def compute_habit_counter_bias(
    bot,
    target,
    mask: np.ndarray,
    aux: Dict,
    habit_vec: Optional[np.ndarray],
    hero_name: Optional[str] = None,
) -> np.ndarray:
    """
    Compute bounded per-action logit adjustments `[-1.35, +1.35]` based on:
      - Observed opponent habits (`habit_vec`: 10-dim from OpponentBehaviorTracker)
      - Live combat context (`aux`: distance, HP%, threat radar, CC, invulnerability)
      - Hero skill roles (`HERO_SKILL_META`)

    Only biases legal actions (`mask > 0.5`). Returns zeros when target is None.
    """
    bias = np.zeros((ACTION_DIM,), dtype=np.float32)
    if target is None or bot is None:
        return bias

    hname = hero_name or get_hero_name(bot)
    meta = get_hero_skill_meta(hname)
    s_ranges = get_skill_ranges(bot, hname)
    basic_rng = get_basic_range(bot, hname)
    is_ranged = bool(meta.get("is_ranged", False))

    dist = float(aux.get("abs_dx", abs(float(target.x_pos) - float(bot.x_pos))))
    hp_pct = float(aux.get("hp_pct", 1.0))
    opp_hp_pct = float(aux.get("opp_hp_pct", 1.0))
    opp_immune = bool(aux.get("opp_immune", False))
    opp_cc = bool(aux.get("opp_cc", False))
    opp_attacking = bool(aux.get("opp_attacking", False))
    opp_jumping = bool(getattr(target, "jumping", False))
    threat = aux.get("threat")
    threat_imm = float(threat["imminent"]) if threat is not None else 0.0
    threat_is_zone = float(threat["is_zone"]) if threat is not None else 0.0

    arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
    cornered = min(float(bot.x_pos), arena_w - float(bot.x_pos)) < 120.0

    def _valid(a: int) -> bool:
        return 0 <= a < len(mask) and float(mask[a]) > 0.5

    def _skill_info(slot: int) -> Tuple[float, float, str]:
        if 0 <= slot < len(s_ranges):
            return s_ranges[slot]
        return (0.0, 200.0, "damage")

    # ── 1. Universal Combat Discipline (active even at 0 habit confidence) ───
    # Don't dump offensive cooldowns into an invulnerable / reviving target
    if opp_immune:
        for slot, act in enumerate(_SKILL_ACTIONS):
            _, _, role = _skill_info(slot)
            if role in _OFFENSIVE_ROLES and _valid(act):
                bias[act] -= 1.25
        if _valid(ACTION_BASIC_ATTACK):
            bias[ACTION_BASIC_ATTACK] -= 0.70
        if _valid(ACTION_SPECIAL):
            bias[ACTION_SPECIAL] -= 0.90
        if is_ranged and dist < float(meta["preferred_min"]) and _valid(ACTION_RETREAT):
            bias[ACTION_RETREAT] += 0.55

    # Punish hard-CC'd enemy cleanly with highest-value offensive skills
    if opp_cc and not opp_immune:
        if _valid(ACTION_SKILL4):
            bias[ACTION_SKILL4] += 0.70
        if _valid(ACTION_SKILL3):
            bias[ACTION_SKILL3] += 0.45
        if _valid(ACTION_BASIC_ATTACK) and dist <= basic_rng + 20.0:
            bias[ACTION_BASIC_ATTACK] += 0.35
        bias[ACTION_IDLE] -= 0.60

    # Urgent incoming projectile / ground zone evasion
    if threat_imm >= 0.55:
        for slot, act in enumerate(_SKILL_ACTIONS):
            _, _, role = _skill_info(slot)
            if role in ("stealth", "backstep") and _valid(act):
                bias[act] += 0.85
        if _valid(ACTION_SKILL1_AWAY):
            bias[ACTION_SKILL1_AWAY] += 0.80
        if _valid(ACTION_SKILL2_AWAY):
            bias[ACTION_SKILL2_AWAY] += 0.75
        if threat_is_zone > 0.5:
            if _valid(ACTION_JUMP_RETREAT) and not cornered:
                bias[ACTION_JUMP_RETREAT] += 0.75
            if _valid(ACTION_JUMP_ADVANCE):
                bias[ACTION_JUMP_ADVANCE] += 0.65
        else:
            if _valid(ACTION_JUMP_UP):
                bias[ACTION_JUMP_UP] += 0.70
            if not is_ranged and dist > basic_rng and _valid(ACTION_JUMP_ADVANCE):
                bias[ACTION_JUMP_ADVANCE] += 0.70
            elif is_ranged and not cornered and _valid(ACTION_JUMP_RETREAT):
                bias[ACTION_JUMP_RETREAT] += 0.70
        bias[ACTION_IDLE] -= 0.75

    # ── 2. Opponent Habit-Driven Counter Adaptation ──────────────────────────
    if habit_vec is not None and len(habit_vec) >= 10:
        approach_r = float(habit_vec[0])
        retreat_r = float(habit_vec[1])
        jump_r = float(habit_vec[2])
        basic_r = float(habit_vec[3])
        skill_r = float(habit_vec[4])
        # pref_dist = float(habit_vec[5])
        low_hp_aggro = float(habit_vec[6])
        close_aggro = float(habit_vec[7])
        corner_jump = float(habit_vec[8])
        conf = float(np.clip(habit_vec[9], 0.0, 1.0))

        if conf >= 0.15 and not opp_immune:
            # A. Anti-Rush / Close-Aggro Counter
            rush_score = max(0.0, (close_aggro - 0.36) * 2.0) + max(0.0, (approach_r - 0.32) * 1.6)
            if rush_score > 0.10 and dist < 260.0:
                s = min(1.0, rush_score) * conf
                for slot, act in enumerate(_SKILL_ACTIONS):
                    _, _, role = _skill_info(slot)
                    if role == "cc" and _valid(act):
                        bias[act] += 0.75 * s
                    elif role in ("backstep", "stealth") and _valid(act):
                        bias[act] += 0.65 * s
                if _valid(ACTION_SKILL1_AWAY) and (is_ranged or hp_pct < 0.55):
                    bias[ACTION_SKILL1_AWAY] += 0.60 * s
                if _valid(ACTION_SKILL2_AWAY):
                    bias[ACTION_SKILL2_AWAY] += 0.60 * s
                if is_ranged and not cornered and _valid(ACTION_RETREAT):
                    bias[ACTION_RETREAT] += 0.55 * s
                bias[ACTION_IDLE] -= 0.50 * s

            # B. Anti-Jumper Counter
            opp_cornered = min(float(target.x_pos), arena_w - float(target.x_pos)) < 150.0
            jump_score = max(0.0, (jump_r - 0.20) * 2.4)
            if opp_cornered:
                jump_score += max(0.0, (corner_jump - 0.30) * 1.6)
            if jump_score > 0.10:
                s = min(1.0, jump_score) * conf
                if opp_jumping:
                    # Target is airborne: favor wide/ranged/air-capable skills or jump intercept;
                    # discourage whiffing short melee ground normals unless very close.
                    if meta.get("allow_s1_air", False) and _valid(ACTION_SKILL1):
                        bias[ACTION_SKILL1] += 0.55 * s
                    for slot, act in enumerate(_SKILL_ACTIONS):
                        _, mx, role = _skill_info(slot)
                        if role in _OFFENSIVE_ROLES and mx >= 260.0 and _valid(act):
                            bias[act] += 0.45 * s
                        elif role in _OFFENSIVE_ROLES and mx < 170.0 and dist > 90.0 and _valid(act):
                            bias[act] -= 0.55 * s
                    if not is_ranged and dist < 240.0 and _valid(ACTION_JUMP_ADVANCE):
                        bias[ACTION_JUMP_ADVANCE] += 0.45 * s
                else:
                    # Target just landed or is grounded: punish landing with CC / burst
                    for slot, act in enumerate(_SKILL_ACTIONS):
                        _, _, role = _skill_info(slot)
                        if role == "cc" and _valid(act):
                            bias[act] += 0.40 * s

            # C. Anti-Kiter / Anti-Retreat Counter
            kite_score = max(0.0, (retreat_r - 0.28) * 2.2)
            if kite_score > 0.10 and dist > max(140.0, float(meta["preferred_min"])):
                s = min(1.0, kite_score) * conf
                for slot, act in enumerate(_SKILL_ACTIONS):
                    _, mx, role = _skill_info(slot)
                    if role in ("dash", "buff") and _valid(act):
                        bias[act] += 0.70 * s
                    elif role in _OFFENSIVE_ROLES and mx >= dist - 20.0 and _valid(act):
                        bias[act] += 0.45 * s
                if _valid(ACTION_ADVANCE):
                    bias[ACTION_ADVANCE] += 0.50 * s
                if _valid(ACTION_JUMP_ADVANCE) and not is_ranged:
                    bias[ACTION_JUMP_ADVANCE] += 0.35 * s
                if _valid(ACTION_RETREAT):
                    bias[ACTION_RETREAT] -= 0.55 * s
                bias[ACTION_IDLE] -= 0.45 * s

            # D. Anti-Spam / High-Pressure Counter
            pressure = basic_r + skill_r
            if pressure > 0.52 and opp_attacking and dist < 340.0:
                s = min(1.0, (pressure - 0.50) * 2.5) * conf
                for slot, act in enumerate(_SKILL_ACTIONS):
                    _, _, role = _skill_info(slot)
                    if role in _DEFENSIVE_ROLES and _valid(act):
                        bias[act] += 0.50 * s
                if _valid(ACTION_JUMP_RETREAT) and not cornered and hp_pct < 0.65:
                    bias[ACTION_JUMP_RETREAT] += 0.40 * s

            # E. Low-HP Desperation Read (opponent plays hyper-aggressive when low)
            if opp_hp_pct < 0.45 and low_hp_aggro > 0.55:
                s = min(1.0, (low_hp_aggro - 0.50) * 2.2) * conf
                if _valid(ACTION_SKILL4):
                    bias[ACTION_SKILL4] += 0.55 * s
                if _valid(ACTION_SPECIAL):
                    bias[ACTION_SPECIAL] += 0.50 * s
                for slot, act in enumerate(_SKILL_ACTIONS):
                    _, _, role = _skill_info(slot)
                    if role in ("cc", "heal") and _valid(act):
                        bias[act] += 0.45 * s

    # Zero out bias on illegal actions and clamp safely
    legal = (mask > 0.5).astype(np.float32)
    bias = np.clip(bias, -1.35, 1.35) * legal
    return bias.astype(np.float32)


def _is_active_item_ready(item) -> bool:
    if getattr(item, "category", "normal") != "active":
        return False
    act_fn = getattr(item, "activate", None)
    if not callable(act_fn):
        return False
    if hasattr(item, "is_ready") and callable(item.is_ready):
        try:
            return bool(item.is_ready())
        except Exception:
            pass
    cd = float(getattr(item, "cooldown", 0.0) or 0.0)
    if cd <= 0.0:
        return True
    try:
        import pygame
        now_sec = (pygame.time.get_ticks() - getattr(global_vars, "PAUSED_TOTAL_DURATION", 0)) / 1000.0
        last_used = float(getattr(item, "last_used", -cd) or -cd)
        return (now_sec - last_used) >= cd
    except Exception:
        return True


def _classify_active_item(item) -> str:
    """Classify an active item into 'cleanse', 'defensive', or 'offensive'."""
    btypes = [str(b).lower() for b in (getattr(item, "bonus_type", ()) or ())]
    name = str(getattr(item, "name", "")).lower()
    joined = " ".join(btypes) + " " + name
    if any(k in joined for k in ("cleanse", "shackle", "purify", "unstoppable", "anti_cc")):
        return "cleanse"
    if any(k in joined for k in ("heal", "shield", "barrier", "temp_hp", "invuln", "elixir", "guard", "armor", "resist", "reduce")):
        return "defensive"
    return "offensive"


def maybe_trigger_utility_reflexes(
    bot,
    target,
    aux: Dict,
    habit_vec: Optional[np.ndarray] = None,
    hero_name: Optional[str] = None,
) -> Dict[str, bool]:
    """
    Trigger optional Universal Dash and Active Item slots for ML bots when enabled via
    `global_vars.ENABLE_UNIVERSAL_DASH` / `global_vars.ENABLE_ACTIVE_ITEMS`.
    Uses the hero's official `try_universal_dash()` and `try_active_item(slot)` methods
    so all cooldown, CC, and arena-boundary rules are strictly enforced.
    """
    triggered = {"dash": False, "active_0": False, "active_1": False}
    if bot is None or target is None:
        return triggered
    if bot.is_dead() or getattr(bot, "reviving", False):
        return triggered

    hname = hero_name or get_hero_name(bot)
    meta = get_hero_skill_meta(hname)
    is_ranged = bool(meta.get("is_ranged", False))
    basic_rng = get_basic_range(bot, hname)

    dist = float(aux.get("abs_dx", abs(float(target.x_pos) - float(bot.x_pos))))
    hp_pct = float(aux.get("hp_pct", 1.0))
    opp_hp_pct = float(aux.get("opp_hp_pct", 1.0))
    opp_immune = bool(aux.get("opp_immune", False))
    opp_cc = bool(aux.get("opp_cc", False))
    threat = aux.get("threat")
    threat_imm = float(threat["imminent"]) if threat is not None else 0.0

    arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
    cornered = min(float(bot.x_pos), arena_w - float(bot.x_pos)) < 110.0
    enemy_on_right = float(bot.x_pos) < float(target.x_pos)
    busy = bool(bot.is_busy_attacking()) if hasattr(bot, "is_busy_attacking") else False

    # ── 1. Universal Dash Reflex ─────────────────────────────────────────────
    if getattr(global_vars, "ENABLE_UNIVERSAL_DASH", False) and hasattr(bot, "try_universal_dash") and not busy:
        dash_dir: Optional[bool] = None  # True = face enemy, False = face away
        retreat_habit = float(habit_vec[1]) if (habit_vec is not None and len(habit_vec) >= 10) else 0.2

        if threat_imm >= 0.60:
            # Dodge imminent projectile/zone: dash away unless cornered or melee rushing through
            dash_dir = True if cornered else False
        elif is_ranged and dist < 145.0 and not cornered:
            # Ranged kiting peel
            dash_dir = False
        elif (not is_ranged) and (not opp_immune):
            # Melee gap-close into punish range
            if (basic_rng + 30.0) < dist <= (basic_rng + 135.0) and (opp_cc or opp_hp_pct < 0.40 or retreat_habit > 0.35):
                dash_dir = True

        if dash_dir is not None:
            prev_facing = bool(getattr(bot, "facing_right", True))
            bot.facing_right = enemy_on_right if dash_dir else (not enemy_on_right)
            if bot.try_universal_dash():
                triggered["dash"] = True
            else:
                bot.facing_right = prev_facing

    # ── 2. Active Item Reflexes (Slots 0 & 1) ────────────────────────────────
    if getattr(global_vars, "ENABLE_ACTIVE_ITEMS", False) and hasattr(bot, "try_active_item"):
        active_items = [
            it for it in (getattr(bot, "items", []) or [])
            if getattr(it, "category", "normal") == "active"
        ]
        bot_cc = bool(
            getattr(bot, "rooted", False)
            or getattr(bot, "silenced", False)
            or getattr(bot, "frozen", False)
        )
        engage_dist = max(basic_rng + 120.0, float(meta.get("preferred_max", 240.0)))

        for slot_idx, it in enumerate(active_items[:2]):
            if not _is_active_item_ready(it):
                continue
            kind = _classify_active_item(it)
            should_use = False
            if kind == "cleanse":
                should_use = bot_cc
            elif kind == "defensive":
                should_use = (hp_pct < 0.58) or (threat_imm >= 0.65 and hp_pct < 0.80)
            else:  # offensive / buff
                should_use = (not opp_immune) and (dist <= engage_dist) and (opp_cc or opp_hp_pct < 0.70 or hp_pct < 0.65)

            if should_use and bot.try_active_item(slot_idx):
                triggered[f"active_{slot_idx}"] = True

    return triggered
