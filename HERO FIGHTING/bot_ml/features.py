"""
Combat state feature extraction (94-dim) and 15-action tactical space + legality masking
for HERO FIGHTING ML Bot AI.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame

import global_vars
from bot_ml.hero_profiles import (
    HERO_NAMES,
    HERO_TO_IDX,
    NUM_HEROES,
    get_hero_name,
    get_hero_skill_meta,
    hero_one_hot,
)
from bot_ml.player_profiler import DEFAULT_HABIT_PRIOR, HABIT_DIM

# ── 15 Expressive Discrete Combat Actions ────────────────────────────────────
ACTION_IDLE = 0
ACTION_ADVANCE = 1
ACTION_RETREAT = 2
ACTION_JUMP_ADVANCE = 3
ACTION_JUMP_RETREAT = 4
ACTION_JUMP_UP = 5
ACTION_BASIC_ATTACK = 6
ACTION_SKILL1 = 7
ACTION_SKILL1_AWAY = 8
ACTION_SKILL2 = 9
ACTION_SKILL2_AWAY = 10
ACTION_SKILL3 = 11
ACTION_SKILL4 = 12
ACTION_SPECIAL = 13
ACTION_GRAB_CUBE = 14

ACTION_DIM = 15
OBS_DIM = 84 + HABIT_DIM

ACTION_NAMES = (
    "IDLE",
    "ADVANCE",
    "RETREAT",
    "JUMP_ADV",
    "JUMP_RET",
    "JUMP_UP",
    "BASIC",
    "SKILL1",
    "SKILL1_AWAY",
    "SKILL2",
    "SKILL2_AWAY",
    "SKILL3",
    "SKILL4",
    "SPECIAL",
    "GRAB_CUBE",
)


def _effective_mana_cost(hero, atk, is_special_slot: bool) -> float:
    base_cost = float(getattr(atk, "mana_cost", 0.0) or 0.0)
    if hasattr(hero, "get_effective_mana_cost"):
        try:
            return float(hero.get_effective_mana_cost(base_cost, is_special_slot))
        except Exception:
            pass
    return base_cost


def get_basic_range(hero, hero_name: Optional[str] = None) -> float:
    hname = hero_name or get_hero_name(hero)
    meta = get_hero_skill_meta(hname)
    if getattr(hero, "special_active", False) and "sp_basic_range" in meta:
        return float(meta["sp_basic_range"])
    return float(meta["basic_range"])


def get_skill_ranges(hero, hero_name: Optional[str] = None) -> List[Tuple[float, float, str]]:
    hname = hero_name or get_hero_name(hero)
    meta = get_hero_skill_meta(hname)
    return list(meta["sp_skills"] if getattr(hero, "special_active", False) else meta["skills"])


def scan_incoming_threats(bot, arena_w: float, arena_h: float) -> Tuple[np.ndarray, Optional[Dict]]:
    """
    Inspect live `global_vars.attack_display` for hostile attacks targeting `bot`.
    Returns (8-dim radar vector, nearest_threat_info_dict_or_None).
    """
    radar = np.zeros((8,), dtype=np.float32)
    sprites = getattr(global_vars, "attack_display", None)
    if not sprites:
        return radar, None

    bx = float(getattr(bot, "x_pos", 0.0))
    by = float(getattr(bot, "y_pos", global_vars.DEFAULT_Y_POS))
    hb = getattr(bot, "hitbox_rect", None)
    b_cx = float(hb.centerx) if hb is not None and hb.width > 0 else bx
    b_cy = float(hb.centery) if hb is not None and hb.height > 0 else by - 45.0

    best_dist = 1e9
    best_info = None
    active_count = 0

    for atk in sprites:
        owner = getattr(atk, "who_attacks", None)
        if owner is None or owner is bot:
            continue
        # Check same team / targeting
        who_attacked = getattr(atk, "who_attacked", None)
        if isinstance(who_attacked, list):
            if bot not in who_attacked:
                continue
        elif who_attacked is not None and who_attacked is not bot:
            continue

        # Skip pure VFX / heals / non-damaging non-CC sprites
        if getattr(atk, "heal", False):
            continue
        dmg = float(getattr(atk, "dmg", 0.0) or 0.0) + float(getattr(atk, "final_dmg", 0.0) or 0.0)
        stop_m = getattr(atk, "stop_movement", (False,))
        has_cc = bool((isinstance(stop_m, (tuple, list)) and len(stop_m) > 0 and stop_m[0]) or (isinstance(getattr(atk, "stun", None), (tuple, list)) and atk.stun[0]))
        if dmg <= 0.0 and not has_cc:
            continue

        rect = getattr(atk, "hitbox_rect", None) or getattr(atk, "rect", None)
        if rect is None:
            continue

        tx = float(rect.centerx)
        ty = float(rect.centery)
        dx = tx - b_cx
        dy = ty - b_cy
        dist = abs(dx) + 0.5 * abs(dy)
        active_count += 1

        spd = float(getattr(atk, "speed", 0.0) or 0.0)
        moving = bool(getattr(atk, "moving", False)) and abs(spd) > 0.25
        # Moving toward bot if dx and speed have opposite signs
        toward = 1.0 if (moving and ((dx > 0.0 and spd < 0.0) or (dx < 0.0 and spd > 0.0))) else 0.0
        # Ground / AoE zone if stationary or overlapping horizontally
        is_zone = 1.0 if (not moving or getattr(atk, "continuous_dmg", False)) else 0.0

        # Estimate imminent collision within ~22 frames (~0.36s)
        half_w = 0.5 * (rect.width + (hb.width if hb is not None else 50))
        imminent = 0.0
        if abs(dx) <= half_w + 35.0 and abs(dy) <= 130.0:
            imminent = 1.0
        elif toward > 0.5 and abs(spd) > 0.5:
            frames_to_hit = (abs(dx) - half_w) / abs(spd)
            if 0.0 <= frames_to_hit <= 24.0 and abs(dy) <= 140.0:
                imminent = max(0.0, min(1.0, 1.0 - frames_to_hit / 26.0))

        # Prioritize imminent threats over distant ones
        score = dist - 280.0 * imminent - 120.0 * toward
        if score < best_dist:
            best_dist = score
            best_info = {
                "dx": dx,
                "dy": dy,
                "dist": abs(dx),
                "speed": spd,
                "toward": toward,
                "is_zone": is_zone,
                "has_cc": 1.0 if has_cc else 0.0,
                "imminent": imminent,
            }

    if best_info is not None:
        radar[0] = 1.0
        radar[1] = float(np.clip(best_info["dx"] / max(1.0, arena_w * 0.5), -1.0, 1.0))
        radar[2] = float(np.clip(best_info["dy"] / max(1.0, arena_h * 0.5), -1.0, 1.0))
        radar[3] = best_info["toward"]
        radar[4] = best_info["is_zone"]
        radar[5] = best_info["has_cc"]
        radar[6] = best_info["imminent"]
        radar[7] = min(1.0, active_count / 4.0)

    return radar, best_info


def scan_best_cube(bot, target, arena_w: float, arena_h: float) -> Tuple[np.ndarray, Optional[Dict]]:
    """
    Inspect `global_vars.ACTIVE_CUBES` for falling health/mana/special bonus cubes.
    Returns (4-dim cube vector, best_cube_dict_or_None).
    """
    vec = np.zeros((4,), dtype=np.float32)
    cubes = getattr(global_vars, "ACTIVE_CUBES", None)
    if not cubes:
        return vec, None

    bx = float(getattr(bot, "x_pos", 0.0))
    by = float(getattr(bot, "y_pos", global_vars.DEFAULT_Y_POS))
    tx = float(getattr(target, "x_pos", bx)) if target is not None else bx

    hp_need = 1.0 - min(1.0, max(0.0, float(bot.health) / max(1.0, float(bot.max_health))))
    mp_need = 1.0 - min(1.0, max(0.0, float(bot.mana) / max(1.0, float(bot.max_mana))))
    sp_need = 0.0 if getattr(bot, "special_active", False) else (1.0 - min(1.0, float(bot.special) / max(1.0, float(getattr(bot, "max_special", 200.0)))))

    best_score = 0.0
    best_cube = None
    for c in cubes:
        cy = float(c.get("fall", -999.0))
        cx = float(c.get("x", 0.0))
        # Only care once cube enters upper screen and hasn't disappeared below ground
        if cy < -40.0 or cy > global_vars.DEFAULT_Y_POS - 10.0:
            continue
        btype = c.get("bonus_type", "")
        val = 0.25 + (0.75 * hp_need if btype == "health" else (0.75 * mp_need if btype == "mana" else 0.70 * sp_need))
        dist_me = abs(cx - bx)
        dist_opp = abs(cx - tx)
        closeness = max(0.0, 1.0 - dist_me / (arena_w * 0.7))
        height_ready = max(0.0, min(1.0, (cy + 40.0) / max(1.0, by)))
        score = val * (0.45 + 0.55 * closeness) * (0.35 + 0.65 * height_ready)
        if score > best_score:
            best_score = score
            best_cube = {
                "x": cx,
                "y": cy,
                "dx": cx - bx,
                "dy": cy - by,
                "val": val,
                "closer": 1.0 if dist_me <= dist_opp + 40.0 else 0.0,
                "bonus_type": btype,
            }

    if best_cube is not None:
        vec[0] = float(np.clip(best_cube["dx"] / max(1.0, arena_w * 0.5), -1.0, 1.0))
        vec[1] = float(np.clip(best_cube["dy"] / max(1.0, arena_h * 0.5), -1.0, 1.0))
        vec[2] = float(np.clip(best_cube["val"], 0.0, 1.0))
        vec[3] = best_cube["closer"]
    return vec, best_cube


def build_action_mask(bot, target, hero_name: Optional[str] = None, best_cube: Optional[Dict] = None) -> np.ndarray:
    """
    Build exact 15-dim binary action legality mask (1.0 = legal, 0.0 = illegal).
    Prevents the policy from ever wasting actions on skills on CD, out of mana, or CC-locked.
    """
    mask = np.zeros((ACTION_DIM,), dtype=np.float32)
    if bot is None or bot.is_dead() or getattr(bot, "reviving", False):
        mask[ACTION_IDLE] = 1.0
        return mask

    hname = hero_name or get_hero_name(bot)
    meta = get_hero_skill_meta(hname)
    is_stunned = bool(getattr(bot, "stunned", False))
    is_frozen = bool(getattr(bot, "frozen", False))
    is_rooted = bool(getattr(bot, "rooted", False))
    is_silenced = bool(getattr(bot, "silenced", False))
    is_jumping = bool(getattr(bot, "jumping", False))
    is_busy = bool(bot.is_busy_attacking()) if hasattr(bot, "is_busy_attacking") else False
    abs_dx: Optional[float] = (
        abs(float(target.x_pos) - float(bot.x_pos)) if target is not None else None
    )

    # Always allow HOLD/IDLE
    mask[ACTION_IDLE] = 1.0

    # Movement actions (allowed unless frozen/stunned/rooted/busy-dashing)
    can_move = not (is_stunned or is_frozen or is_rooted or is_busy)
    if can_move:
        mask[ACTION_ADVANCE] = 1.0
        mask[ACTION_RETREAT] = 1.0
        if not is_jumping:
            mask[ACTION_JUMP_ADVANCE] = 1.0
            mask[ACTION_JUMP_RETREAT] = 1.0
            mask[ACTION_JUMP_UP] = 1.0
        if best_cube is not None and best_cube.get("y", -100) >= 60.0:
            mask[ACTION_GRAB_CUBE] = 1.0
    elif not (is_stunned or is_frozen or is_busy) and is_rooted:
        # Rooted can still turn/basic/cast!
        pass

    # If stunned, frozen, or busy in an attack animation, no new casts/basics can start
    if is_stunned or is_frozen or is_busy:
        return mask

    # Basic attack (allowed even while silenced, requires grounded and in range)
    basic_rng = get_basic_range(bot, hname)
    if not is_jumping and (abs_dx is None or abs_dx <= basic_rng + 45.0):
        can_basic = bool(bot.can_basic_attack()) if hasattr(bot, "can_basic_attack") else True
        if can_basic:
            mask[ACTION_BASIC_ATTACK] = 1.0

    # Skills & Special (blocked by silence)
    if is_silenced:
        return mask

    is_sp = bool(getattr(bot, "special_active", False))
    skill_list = bot.attacks_special if is_sp else bot.attacks
    s_ranges = get_skill_ranges(bot, hname)

    def _skill_usable(slot_idx: int, allow_air: bool = False) -> bool:
        if is_jumping and not allow_air:
            return False
        if slot_idx >= len(skill_list):
            return False
        atk = skill_list[slot_idx]
        if not atk.is_ready():
            return False
        eff_cost = _effective_mana_cost(bot, atk, is_sp)
        if float(bot.mana) < eff_cost - 1e-4:
            return False
        if abs_dx is not None and slot_idx < len(s_ranges):
            min_r, max_r, role = s_ranges[slot_idx]
            if role in ("damage", "cc", "backstep"):
                if abs_dx > max_r + 60.0:
                    return False
                # Enforce deadzone lower bound only for skills with a real inner deadzone (e.g. PA S4 Thousand Cuts)
                if min_r >= 120.0 and abs_dx < (min_r - 45.0):
                    return False
        return True

    allow_s1_air = bool(meta.get("allow_s1_air", False))
    if _skill_usable(0, allow_air=allow_s1_air):
        mask[ACTION_SKILL1] = 1.0
        if meta.get("allow_s1_away", False):
            mask[ACTION_SKILL1_AWAY] = 1.0

    if _skill_usable(1, allow_air=False):
        mask[ACTION_SKILL2] = 1.0
        if meta.get("allow_s2_away", False):
            mask[ACTION_SKILL2_AWAY] = 1.0

    if _skill_usable(2, allow_air=False):
        mask[ACTION_SKILL3] = 1.0

    if _skill_usable(3, allow_air=False):
        mask[ACTION_SKILL4] = 1.0

    # Special activation
    max_sp = float(getattr(bot, "max_special", global_vars.MAX_SPECIAL) or global_vars.MAX_SPECIAL)
    if (not is_sp) and (not is_jumping) and float(getattr(bot, "special", 0.0)) >= max_sp - 1e-4:
        mask[ACTION_SPECIAL] = 1.0

    return mask


def extract_observation(
    bot,
    target,
    hero_name: Optional[str] = None,
    habit_tracker=None,
) -> Tuple[np.ndarray, np.ndarray, Dict]:
    """
    Build the full 94-dim normalized observation vector, 15-dim action legality mask,
    and auxiliary context dict (threat_info, cube_info) for both ML inference and teacher.
    """
    obs = np.zeros((OBS_DIM,), dtype=np.float32)
    arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
    arena_h = float(getattr(global_vars, "height", 720) or 720.0)
    hname = hero_name or get_hero_name(bot)

    radar, threat_info = scan_incoming_threats(bot, arena_w, arena_h)
    cube_vec, cube_info = scan_best_cube(bot, target, arena_w, arena_h)
    mask = build_action_mask(bot, target, hero_name=hname, best_cube=cube_info)

    bx = float(getattr(bot, "x_pos", arena_w * 0.5))
    by = float(getattr(bot, "y_pos", global_vars.DEFAULT_Y_POS))
    tx = float(getattr(target, "x_pos", bx)) if target is not None else bx
    ty = float(getattr(target, "y_pos", by)) if target is not None else by

    dx = tx - bx
    abs_dx = abs(dx)
    dy = ty - by

    facing_right = bool(getattr(bot, "facing_right", True))
    facing_enemy = 1.0 if ((dx >= 0.0 and facing_right) or (dx < 0.0 and not facing_right)) else 0.0
    opp_facing_right = bool(getattr(target, "facing_right", True)) if target is not None else True
    opp_facing_me = 1.0 if ((dx < 0.0 and opp_facing_right) or (dx >= 0.0 and not opp_facing_right)) else 0.0

    dist_left = bx / arena_w
    dist_right = (arena_w - bx) / arena_w
    cornered = 1.0 if min(bx, arena_w - bx) < 130.0 else 0.0

    # ── Block 1: Spatial & Kinematics (12) [0..11] ──
    obs[0] = float(np.clip(dx / arena_w, -1.0, 1.0))
    obs[1] = float(np.clip(abs_dx / arena_w, 0.0, 1.0))
    obs[2] = float(np.clip(dy / arena_h, -1.0, 1.0))
    obs[3] = float(np.clip(bx / arena_w, 0.0, 1.0))
    obs[4] = float(np.clip(dist_left, 0.0, 1.0))
    obs[5] = float(np.clip(dist_right, 0.0, 1.0))
    obs[6] = cornered
    obs[7] = float(np.clip(float(getattr(bot, "y_velocity", 0.0)) / 18.0, -1.0, 1.0))
    obs[8] = 1.0 if getattr(bot, "jumping", False) else 0.0
    obs[9] = facing_enemy
    obs[10] = 1.0 if (target is not None and getattr(target, "jumping", False)) else 0.0
    obs[11] = opp_facing_me

    # ── Block 2: Self Resources & Combat Status (18) [12..29] ──
    now_ms = pygame.time.get_ticks() - getattr(global_vars, "PAUSED_TOTAL_DURATION", 0)
    max_hp = max(1.0, float(getattr(bot, "max_health", 100.0)))
    max_mp = max(1.0, float(getattr(bot, "max_mana", 100.0)))
    max_sp = max(1.0, float(getattr(bot, "max_special", 200.0)))
    hp_pct = float(np.clip(float(getattr(bot, "health", 0.0)) / max_hp, 0.0, 1.0))
    mp_pct = float(np.clip(float(getattr(bot, "mana", 0.0)) / max_mp, 0.0, 1.0))
    sp_pct = float(np.clip(float(getattr(bot, "special", 0.0)) / max_sp, 0.0, 1.0))
    is_sp = bool(getattr(bot, "special_active", False))

    hero_buff = 1.0 if (
        getattr(bot, "flying", False)
        or getattr(bot, "invisible", False)
        or getattr(bot, "hasted", False)
        or getattr(bot, "atk_hasted", False)
    ) else 0.0
    basic_ready = 1.0 if (hasattr(bot, "can_basic_attack") and bot.can_basic_attack()) else 0.0

    obs[12] = hp_pct
    obs[13] = mp_pct
    obs[14] = sp_pct
    obs[15] = 1.0 if is_sp else 0.0
    obs[16] = float(np.clip(float(getattr(bot, "temp_hp", 0.0)) / max_hp, 0.0, 1.0))
    obs[17] = float(np.clip(float(getattr(bot, "physical_barrier", 0.0)) / 40.0, 0.0, 1.0))
    obs[18] = float(np.clip(float(getattr(bot, "spell_barrier", 0.0)) / 40.0, 0.0, 1.0))
    obs[19] = 1.0 if (hasattr(bot, "is_busy_attacking") and bot.is_busy_attacking()) else 0.0
    obs[20] = 1.0 if getattr(bot, "stunned", False) else 0.0
    obs[21] = 1.0 if getattr(bot, "frozen", False) else 0.0
    obs[22] = 1.0 if getattr(bot, "rooted", False) else 0.0
    obs[23] = 1.0 if getattr(bot, "slowed", False) else 0.0
    obs[24] = 1.0 if getattr(bot, "silenced", False) else 0.0
    obs[25] = 1.0 if now_ms < getattr(bot, "grievous_wounds_until", 0) else 0.0
    obs[26] = 1.0 if now_ms < getattr(bot, "damage_immune_until", 0) else 0.0
    obs[27] = hero_buff
    obs[28] = basic_ready
    obs[29] = float(np.clip(float(getattr(bot, "speed", 2.2)) / 4.5, 0.0, 1.0))

    # ── Block 3: Self Cooldowns, Mana Affordability & Range Fit (12) [30..41] ──
    skill_list = bot.attacks_special if is_sp else bot.attacks
    skill_ranges = get_skill_ranges(bot, hname)
    for i in range(4):
        base_idx = 30 + i * 3
        if i < len(skill_list):
            atk = skill_list[i]
            cd_total = max(1.0, float(getattr(atk, "cooldown", 1000.0) or 1000.0))
            cd_rem = float(atk.get_skill_cooldown()) if hasattr(atk, "get_skill_cooldown") else 0.0
            eff_cost = _effective_mana_cost(bot, atk, is_sp)
            min_r, max_r, _role = skill_ranges[i]
            in_rng = 1.0 if (min_r <= abs_dx <= max_r) else max(0.0, 1.0 - abs(abs_dx - max_r) / 400.0)
            obs[base_idx] = float(np.clip(cd_rem / cd_total, 0.0, 1.0))
            obs[base_idx + 1] = 1.0 if float(bot.mana) >= eff_cost - 1e-4 else float(np.clip(float(bot.mana) / max(1.0, eff_cost), 0.0, 1.0))
            obs[base_idx + 2] = float(np.clip(in_rng, 0.0, 1.0))

    # ── Block 4: Opponent Resources & Combat Status (14) [42..55] ──
    if target is not None:
        o_max_hp = max(1.0, float(getattr(target, "max_health", 100.0)))
        o_max_mp = max(1.0, float(getattr(target, "max_mana", 100.0)))
        o_max_sp = max(1.0, float(getattr(target, "max_special", 200.0)))
        o_hp_pct = float(np.clip(float(getattr(target, "health", 0.0)) / o_max_hp, 0.0, 1.0))
        o_mp_pct = float(np.clip(float(getattr(target, "mana", 0.0)) / o_max_mp, 0.0, 1.0))
        o_sp_pct = float(np.clip(float(getattr(target, "special", 0.0)) / o_max_sp, 0.0, 1.0))
        o_shield = (
            float(getattr(target, "temp_hp", 0.0))
            + float(getattr(target, "physical_barrier", 0.0))
            + float(getattr(target, "spell_barrier", 0.0))
        ) / o_max_hp
        o_atk_any = 1.0 if (
            getattr(target, "attacking1", False)
            or getattr(target, "attacking2", False)
            or getattr(target, "attacking3", False)
            or getattr(target, "sp_attacking", False)
        ) else 0.0
        o_cc = 1.0 if (
            getattr(target, "stunned", False)
            or getattr(target, "frozen", False)
            or getattr(target, "rooted", False)
            or getattr(target, "silenced", False)
        ) else 0.0
        o_immune = 1.0 if (
            getattr(target, "reviving", False)
            or (hasattr(target, "is_invulnerable") and target.is_invulnerable())
            or now_ms < getattr(target, "damage_immune_until", 0)
        ) else 0.0

        obs[42] = o_hp_pct
        obs[43] = o_mp_pct
        obs[44] = o_sp_pct
        obs[45] = 1.0 if getattr(target, "special_active", False) else 0.0
        obs[46] = float(np.clip(o_shield, 0.0, 1.0))
        obs[47] = o_atk_any
        obs[48] = 1.0 if getattr(target, "sp_attacking", False) else 0.0
        obs[49] = 1.0 if getattr(target, "basic_attacking", False) else 0.0
        obs[50] = o_cc
        obs[51] = 1.0 if getattr(target, "invisible", False) else 0.0
        obs[52] = o_immune
        obs[53] = 1.0 if now_ms < getattr(target, "grievous_wounds_until", 0) else 0.0
        obs[54] = float(np.clip(hp_pct - o_hp_pct, -1.0, 1.0))
        obs[55] = float(np.clip(float(getattr(target, "speed", 2.2)) / 4.5, 0.0, 1.0))
    else:
        obs[42] = 1.0

    # ── Block 5: Incoming Threat / Projectile Radar (8) [56..63] ──
    obs[56:64] = radar

    # ── Block 6: Bonus Cube Awareness (4) [64..67] ──
    obs[64:68] = cube_vec

    # ── Block 7: Opponent Hero One-Hot (9) [68..76] ──
    opp_name = get_hero_name(target) if target is not None else "Fire_Wizard"
    obs[68 : 68 + NUM_HEROES] = hero_one_hot(opp_name)

    # ── Block 8: Item Power Context (7) [77..83] ──
    obs[77] = float(np.clip(float(getattr(bot, "lifesteal", 0.0)) + float(getattr(bot, "spell_lifesteal", 0.0)), 0.0, 1.0))
    obs[78] = float(np.clip(float(getattr(bot, "spell_power", 0.0)) + float(getattr(bot, "outgoing_damage_per", 0.0)), 0.0, 1.0))
    obs[79] = float(np.clip(float(getattr(bot, "damage_reduce", 0.0)) / 0.40, 0.0, 1.0))
    if target is not None:
        obs[80] = 1.0 if getattr(target, "has_venom_vial", False) else 0.0
        obs[81] = float(np.clip(
            float(getattr(target, "damage_reduce", 0.0)) / 0.40
            + (0.4 if getattr(target, "banner_temp_hp_cap", 0.0) > 0 or getattr(target, "arcane_orb_cap", 0.0) > 0 or getattr(target, "crimson_orb_cap", 0.0) > 0 else 0.0),
            0.0,
            1.0,
        ))
        o_items = getattr(target, "items", []) or []
        has_save = any(
            ("immortality" in getattr(it, "bonus_type", ())) or ("heal_when_low" in getattr(it, "bonus_type", ()))
            for it in o_items
        )
        obs[82] = 1.0 if has_save else 0.0
        obs[83] = float(np.clip(
            float(getattr(target, "outgoing_damage_per", 0.0))
            + float(getattr(target, "spell_power", 0.0)) * 0.6
            + float(getattr(target, "crit_chance", 0.0)),
            0.0,
            1.0,
        ))

    # ── Block 9: Live Opponent Habit Reader & Playstyle Context (10) [84..93] ──
    if habit_tracker is not None:
        obs[84 : 84 + HABIT_DIM] = habit_tracker.get_vector()
    else:
        obs[84 : 84 + HABIT_DIM] = DEFAULT_HABIT_PRIOR

    aux = {
        "threat": threat_info,
        "cube": cube_info,
        "abs_dx": abs_dx,
        "dx": dx,
        "hp_pct": hp_pct,
        "mp_pct": mp_pct,
        "opp_hp_pct": float(obs[42]),
        "opp_immune": bool(obs[52] > 0.5),
        "opp_cc": bool(obs[50] > 0.5),
        "opp_attacking": bool(obs[47] > 0.5),
        "opp_invisible": bool(obs[51] > 0.5),
    }
    return obs, mask, aux


def apply_action_to_bot(bot, target, action: int, cube_info: Optional[Dict] = None) -> None:
    """Translate discrete action id (0..14) into bot's exact input flags & facing."""
    bot.botkey_skill1 = False
    bot.botkey_skill2 = False
    bot.botkey_skill3 = False
    bot.botkey_skill4 = False
    bot.botkey_right = False
    bot.botkey_left = False
    bot.botkey_jump = False
    bot.botkey_attack = False
    bot.botkey_special = False
    bot.forcemove_left = False
    bot.forcemove_right = False

    if target is None:
        return

    enemy_on_right = float(bot.x_pos) < float(target.x_pos)
    enemy_on_left = float(bot.x_pos) > float(target.x_pos)
    busy = bool(bot.is_busy_attacking()) if hasattr(bot, "is_busy_attacking") else False

    def _face_enemy():
        if not busy:
            if enemy_on_right:
                bot.facing_right = True
            elif enemy_on_left:
                bot.facing_right = False

    def _face_away():
        if not busy:
            if enemy_on_right:
                bot.facing_right = False
            elif enemy_on_left:
                bot.facing_right = True

    if action == ACTION_IDLE:
        _face_enemy()
        bot.state = "ml_idle"

    elif action == ACTION_ADVANCE:
        bot.botkey_right = enemy_on_right
        bot.botkey_left = enemy_on_left
        bot.state = "ml_advance"

    elif action == ACTION_RETREAT:
        # Avoid hugging arena wall endlessly — if cornered, jump-escape inward instead
        arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
        if enemy_on_right and bot.x_pos < 85.0:
            bot.botkey_right = True
            bot.botkey_jump = True
        elif enemy_on_left and bot.x_pos > arena_w - 85.0:
            bot.botkey_left = True
            bot.botkey_jump = True
        else:
            bot.botkey_left = enemy_on_right
            bot.botkey_right = enemy_on_left
        bot.state = "ml_retreat"

    elif action == ACTION_JUMP_ADVANCE:
        bot.botkey_jump = True
        bot.botkey_right = enemy_on_right
        bot.botkey_left = enemy_on_left
        bot.state = "ml_jump_adv"

    elif action == ACTION_JUMP_RETREAT:
        arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
        bot.botkey_jump = True
        if enemy_on_right and bot.x_pos < 95.0:
            bot.botkey_right = True
        elif enemy_on_left and bot.x_pos > arena_w - 95.0:
            bot.botkey_left = True
        else:
            bot.botkey_left = enemy_on_right
            bot.botkey_right = enemy_on_left
        bot.state = "ml_jump_ret"

    elif action == ACTION_JUMP_UP:
        _face_enemy()
        bot.botkey_jump = True
        bot.state = "ml_jump_dodge"

    elif action == ACTION_BASIC_ATTACK:
        _face_enemy()
        bot.botkey_attack = True
        bot.state = "ml_basic"

    elif action == ACTION_SKILL1:
        _face_enemy()
        bot.botkey_skill1 = True
        bot.state = "ml_skill1"

    elif action == ACTION_SKILL1_AWAY:
        _face_away()
        bot.botkey_skill1 = True
        bot.state = "ml_skill1_away"

    elif action == ACTION_SKILL2:
        _face_enemy()
        bot.botkey_skill2 = True
        bot.state = "ml_skill2"

    elif action == ACTION_SKILL2_AWAY:
        _face_away()
        bot.botkey_skill2 = True
        bot.state = "ml_skill2_away"

    elif action == ACTION_SKILL3:
        _face_enemy()
        bot.botkey_skill3 = True
        bot.state = "ml_skill3"

    elif action == ACTION_SKILL4:
        _face_enemy()
        bot.botkey_skill4 = True
        bot.state = "ml_skill4"

    elif action == ACTION_SPECIAL:
        _face_enemy()
        bot.botkey_special = True
        bot.state = "ml_special"

    elif action == ACTION_GRAB_CUBE:
        if cube_info is not None:
            cx = float(cube_info.get("x", bot.x_pos))
            if cx > bot.x_pos + 12.0:
                bot.botkey_right = True
            elif cx < bot.x_pos - 12.0:
                bot.botkey_left = True
            if float(cube_info.get("y", 999.0)) < bot.y_pos - 85.0 and abs(cx - bot.x_pos) < 80.0:
                bot.botkey_jump = True
        else:
            _face_enemy()
        bot.state = "ml_cube"
