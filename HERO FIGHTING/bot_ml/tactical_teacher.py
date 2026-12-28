"""
Hero-aware Tactical Teacher policy for all 9 heroes.

Serves two roles in the ML pipeline:
1. Behavioral Cloning (BC) warm-start demonstrations so PPO starts with smart
   spacing, combos, healing, buffs, and projectile dodging instead of random flailing.
2. Strong sparring opponent inside the curriculum training pool alongside the
   legacy rule bot and self-play ML checkpoints.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import numpy as np

import global_vars
from bot_ml.features import (
    ACTION_ADVANCE,
    ACTION_BASIC_ATTACK,
    ACTION_GRAB_CUBE,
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


TEACHER_STYLES: Tuple[str, ...] = ("balanced", "rushdown", "zoner", "jumper", "skill_spammer")


def choose_tactical_action(
    bot,
    target,
    mask: np.ndarray,
    aux: Dict,
    rng: Optional[np.random.Generator] = None,
    style: str = "balanced",
) -> int:
    """
    Select a strong, hero-specialized tactical action respecting `mask`.
    Uses real projectile dodging, hero-specific combos, healing thresholds,
    mobility buffs, and spacing discipline. `style` enables playstyle variety.
    """
    if target is None:
        return ACTION_IDLE

    hname = get_hero_name(bot)
    meta = get_hero_skill_meta(hname)
    is_sp = bool(getattr(bot, "special_active", False))
    dist = float(aux.get("abs_dx", abs(target.x_pos - bot.x_pos)))
    hp_pct = float(aux.get("hp_pct", 1.0))
    mp_pct = float(aux.get("mp_pct", 1.0))
    opp_hp = float(aux.get("opp_hp_pct", 1.0))
    opp_immune = bool(aux.get("opp_immune", False))
    opp_cc = bool(aux.get("opp_cc", False))
    opp_invisible = bool(aux.get("opp_invisible", False))
    threat = aux.get("threat")
    cube = aux.get("cube")
    basic_rng = get_basic_range(bot, hname)
    s_ranges = get_skill_ranges(bot, hname)
    arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
    cornered = min(float(bot.x_pos), arena_w - float(bot.x_pos)) < 120.0

    pref_min = float(meta["preferred_min"])
    if style == "rushdown":
        pref_min *= 0.45
    elif style == "zoner":
        pref_min += 130.0

    def valid(a: int) -> bool:
        return 0 <= a < len(mask) and mask[a] > 0.5

    def in_range(slot: int, pad: float = 0.0) -> bool:
        mn, mx, _ = s_ranges[slot]
        return (mn - pad) <= dist <= (mx + pad)

    # ── 1. Urgent Projectile / Ground-Zone Evasion ───────────────────────────
    if threat is not None and threat["imminent"] >= 0.55:
        # Dodge with stealth/dash/roll if available, else jump!
        if hname == "Yurei" and valid(ACTION_SKILL4) and not getattr(bot, "invisible", False):
            return ACTION_SKILL4
        if hname == "Forest_Ranger" and valid(ACTION_SKILL1_AWAY) and dist < 350.0:
            return ACTION_SKILL1_AWAY
        if hname == "Wind_Hashashin" and valid(ACTION_SKILL1_AWAY) and hp_pct < 0.55:
            return ACTION_SKILL1_AWAY
        if threat["is_zone"] > 0.5:
            if valid(ACTION_JUMP_RETREAT) and not cornered:
                return ACTION_JUMP_RETREAT
            if valid(ACTION_JUMP_ADVANCE):
                return ACTION_JUMP_ADVANCE
        else:
            # Incoming projectile — leap over it!
            if meta["is_ranged"] and dist < pref_min and valid(ACTION_JUMP_RETREAT) and not cornered:
                return ACTION_JUMP_RETREAT
            if not meta["is_ranged"] and dist > basic_rng and valid(ACTION_JUMP_ADVANCE):
                return ACTION_JUMP_ADVANCE
            if valid(ACTION_JUMP_UP):
                return ACTION_JUMP_UP

    # ── 2. Corner Escape when Pressured ──────────────────────────────────────
    if cornered and dist < 210.0 and hp_pct < 0.65:
        if hname == "Wind_Hashashin" and valid(ACTION_SKILL1):
            return ACTION_SKILL1
        if valid(ACTION_JUMP_ADVANCE):
            return ACTION_JUMP_ADVANCE

    # ── 3. Special Mode Activation (Smart Timing) ────────────────────────────
    if valid(ACTION_SPECIAL) and not opp_immune:
        # Pop special when we have mana to capitalize or need emergency tempo
        if mp_pct >= 0.42 or hp_pct <= 0.45 or dist <= max(360.0, basic_rng):
            return ACTION_SPECIAL

    # ── 4. High-Value Bonus Cube Grab ────────────────────────────────────────
    if cube is not None and valid(ACTION_GRAB_CUBE):
        if cube["closer"] > 0.5 and cube["val"] >= 0.55 and abs(cube["dx"]) < 240.0 and dist > 150.0:
            return ACTION_GRAB_CUBE

    # ── 5. Hero-Specific Mandatory Buffs / Heals / Stealth ───────────────────
    if hname == "Chthulu":
        # Always maintain Eldritch Flight (+100% speed) when chasing or fighting
        if valid(ACTION_SKILL1) and not getattr(bot, "flying", False):
            return ACTION_SKILL1
    elif hname == "Forest_Ranger":
        # Maintain Haste buff aggressively (+150/+180 AS, +40%/+50% MS), rolling away if safe
        if not getattr(bot, "atk_hasted", False) and not getattr(bot, "hasted", False):
            if valid(ACTION_SKILL1_AWAY) and not cornered and dist < 500.0:
                return ACTION_SKILL1_AWAY
            if valid(ACTION_SKILL1) and (cornered or dist >= 500.0):
                return ACTION_SKILL1
        # Emergency peel only when enemy is right on top of us and basic isn't ready
        if dist < 170.0:
            if valid(ACTION_SKILL2):
                return ACTION_SKILL2
            if valid(ACTION_SKILL3) and in_range(2):
                return ACTION_SKILL3
    elif hname == "Wanderer_Magician":
        if valid(ACTION_SKILL2) and hp_pct < 0.72:
            return ACTION_SKILL2
    elif hname == "Water_Princess":
        if valid(ACTION_SKILL3) and hp_pct < 0.78:
            return ACTION_SKILL3
        if (not is_sp) and valid(ACTION_SKILL1) and hp_pct < 0.78 and dist <= 220.0:
            return ACTION_SKILL1
    elif hname == "Yurei":
        if valid(ACTION_SKILL4) and not getattr(bot, "invisible", False):
            if hp_pct < 0.55 or (dist < 280.0 and aux.get("opp_attacking", False)):
                return ACTION_SKILL4

    # If opponent is reviving / damage-immune, don't waste big cooldowns — reposition!
    if opp_immune:
        if meta["is_ranged"] and dist < pref_min and valid(ACTION_RETREAT):
            return ACTION_RETREAT
        if not meta["is_ranged"] and dist > basic_rng + 40.0 and valid(ACTION_ADVANCE):
            return ACTION_ADVANCE
        return ACTION_IDLE

    # ── Optional Skill-Spammer Style Override ────────────────────────────────
    if style == "skill_spammer":
        for slot, act in ((3, ACTION_SKILL4), (2, ACTION_SKILL3), (1, ACTION_SKILL2), (0, ACTION_SKILL1)):
            if slot < len(s_ranges):
                role = s_ranges[slot][2]
                if role not in ("heal", "buff") and valid(act) and in_range(slot, pad=40.0):
                    return act

    # ── 6. Hero-Specific Offensive Skill Combos ──────────────────────────────
    if hname == "Fire_Wizard":
        if valid(ACTION_SKILL4) and in_range(3) and (opp_cc or opp_hp < 0.65 or is_sp or dist <= 240.0):
            return ACTION_SKILL4
        if valid(ACTION_SKILL3) and in_range(2):
            return ACTION_SKILL3
        if valid(ACTION_SKILL2) and in_range(1):
            return ACTION_SKILL2
        if valid(ACTION_SKILL1) and in_range(0):
            return ACTION_SKILL1

    elif hname == "Wanderer_Magician":
        if valid(ACTION_SKILL3) and in_range(2):
            return ACTION_SKILL3
        if valid(ACTION_SKILL4) and in_range(3) and (opp_cc or dist >= 160.0):
            return ACTION_SKILL4
        if valid(ACTION_SKILL1) and in_range(0):
            return ACTION_SKILL1

    elif hname == "Fire_Knight":
        # Signature combo: S2 Stun -> S4/S3 massive burst!
        if valid(ACTION_SKILL2) and in_range(1):
            return ACTION_SKILL2
        if valid(ACTION_SKILL4) and in_range(3) and (opp_cc or opp_hp < 0.55 or dist <= 260.0):
            return ACTION_SKILL4
        if valid(ACTION_SKILL3) and in_range(2):
            return ACTION_SKILL3
        if valid(ACTION_SKILL1) and in_range(0):
            return ACTION_SKILL1

    elif hname == "Wind_Hashashin":
        if valid(ACTION_SKILL4) and in_range(3) and (opp_hp < 0.72 or is_sp or dist <= 400.0):
            return ACTION_SKILL4
        if is_sp:
            # Special swaps S2=Enslice, S3=Tornado
            if valid(ACTION_SKILL2) and in_range(1):
                return ACTION_SKILL2
            if valid(ACTION_SKILL3) and in_range(2):
                return ACTION_SKILL3
        else:
            if valid(ACTION_SKILL3) and in_range(2):
                return ACTION_SKILL3
            if valid(ACTION_SKILL2) and in_range(1):
                return ACTION_SKILL2
        if valid(ACTION_SKILL1) and dist > 230.0 and dist < 640.0:
            return ACTION_SKILL1

    elif hname == "Water_Princess":
        if valid(ACTION_SKILL4) and in_range(3):
            return ACTION_SKILL4
        if valid(ACTION_SKILL2) and in_range(1):
            return ACTION_SKILL2
        if valid(ACTION_SKILL1) and in_range(0):
            return ACTION_SKILL1

    elif hname == "Forest_Ranger":
        # Root first (S2) then snipe S4; reserve base S3 Arrow Volley for close peel (use S3 freely in Special)
        if valid(ACTION_SKILL2) and in_range(1):
            return ACTION_SKILL2
        if valid(ACTION_SKILL4) and in_range(3) and (opp_cc or dist >= 220.0 or opp_hp < 0.45):
            return ACTION_SKILL4
        if valid(ACTION_SKILL3) and in_range(2) and (is_sp or dist <= 280.0):
            return ACTION_SKILL3

    elif hname == "Yurei":
        # While invisible, use basic attacks (doesn't break stealth!) unless enemy is low for kill
        if getattr(bot, "invisible", False):
            if dist <= basic_rng + 12.0 and valid(ACTION_BASIC_ATTACK):
                return ACTION_BASIC_ATTACK
            if valid(ACTION_ADVANCE):
                return ACTION_ADVANCE
        if valid(ACTION_SKILL3) and in_range(2):
            return ACTION_SKILL3
        if valid(ACTION_SKILL2) and in_range(1):
            return ACTION_SKILL2
        if valid(ACTION_SKILL1) and in_range(0):
            return ACTION_SKILL1

    elif hname == "Chthulu":
        # Slow (S2) -> Silence (S3) -> Cataclysmic Burst (S4, watch HP cost!)
        if valid(ACTION_SKILL2) and in_range(1):
            return ACTION_SKILL2
        if valid(ACTION_SKILL3) and in_range(2):
            return ACTION_SKILL3
        if valid(ACTION_SKILL4) and in_range(3) and hp_pct > 0.18:
            return ACTION_SKILL4

    elif hname == "Phantom_Assassin":
        # Close-range backward counter-slash S2_AWAY -> S3 Freeze -> S4 Thousand Cuts!
        if valid(ACTION_SKILL4) and in_range(3) and (opp_cc or opp_hp < 0.70 or dist <= 260.0):
            return ACTION_SKILL4
        if valid(ACTION_SKILL3) and in_range(2):
            return ACTION_SKILL3
        if valid(ACTION_SKILL2_AWAY) and dist <= 135.0:
            return ACTION_SKILL2_AWAY
        if valid(ACTION_SKILL1) and in_range(0):
            return ACTION_SKILL1

    # ── 7. Spacing, Orb-Walk Kiting & Basic Attack Micro ─────────────────────
    if style == "jumper" and not getattr(bot, "jumping", False) and rng is not None and rng.random() < 0.28:
        if dist > pref_min + 60.0 and valid(ACTION_JUMP_ADVANCE):
            return ACTION_JUMP_ADVANCE
        if dist < pref_min and not cornered and valid(ACTION_JUMP_RETREAT):
            return ACTION_JUMP_RETREAT

    if style == "skill_spammer":
        off_ready = any(
            slot < len(s_ranges) and s_ranges[slot][2] not in ("heal", "buff") and valid(act)
            for slot, act in ((3, ACTION_SKILL4), (2, ACTION_SKILL3), (1, ACTION_SKILL2), (0, ACTION_SKILL1))
        )
        if not off_ready and dist < max(pref_min, 200.0) and not cornered and valid(ACTION_RETREAT):
            return ACTION_RETREAT

    if style == "zoner" and not meta["is_ranged"] and dist < pref_min and not cornered and valid(ACTION_RETREAT):
        return ACTION_RETREAT

    if meta["is_ranged"]:
        # True orb-walking: NEVER stop firing when basic attack is ready; kite between shots!
        if dist <= basic_rng and valid(ACTION_BASIC_ATTACK) and (style != "zoner" or dist >= pref_min * 0.55):
            return ACTION_BASIC_ATTACK
        if dist < pref_min and not cornered:
            if valid(ACTION_RETREAT):
                return ACTION_RETREAT
        if cornered and dist < 170.0 and valid(ACTION_JUMP_ADVANCE):
            return ACTION_JUMP_ADVANCE
        if dist > basic_rng * 0.92 and valid(ACTION_ADVANCE):
            return ACTION_ADVANCE
        if dist < pref_min * 1.15 and not cornered and valid(ACTION_RETREAT):
            return ACTION_RETREAT
        return ACTION_IDLE
    else:
        # Melee / mid-range fighter: strike in basic range, close distance otherwise
        if dist <= basic_rng and valid(ACTION_BASIC_ATTACK):
            return ACTION_BASIC_ATTACK
        # If enemy is invisible and far, jump/advance cautiously; otherwise close gap
        if dist > basic_rng * 0.85:
            if valid(ACTION_ADVANCE):
                return ACTION_ADVANCE
        elif opp_invisible and valid(ACTION_RETREAT) and not cornered:
            return ACTION_RETREAT
        if valid(ACTION_BASIC_ATTACK) and dist <= basic_rng + 18.0:
            return ACTION_BASIC_ATTACK
        if valid(ACTION_ADVANCE):
            return ACTION_ADVANCE

    # Fallback to first valid action
    valid_idxs = np.flatnonzero(mask > 0.5)
    return int(valid_idxs[0]) if len(valid_idxs) > 0 else ACTION_IDLE
