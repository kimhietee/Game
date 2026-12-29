"""
campaign_progress.py — Persistent Campaign progression, level unlocks, stars, and loadout memory.

Stores per-user progress in `campaign_progress.json` (using `"__guest__"` when not logged in)
and respects `global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS` (default True during development).
"""

import json
import os
import sys

from path_helper import resource_path


DEFAULT_PROGRESS_FILE = "campaign_progress.json"


def _resolve_progress_path(progress_path: str = None) -> str:
    if progress_path:
        return os.path.abspath(progress_path)
    return resource_path(DEFAULT_PROGRESS_FILE)


def _get_global_vars():
    """Access global_vars without eagerly triggering Pygame initialization in pure-Python tools."""
    return sys.modules.get("global_vars")


def _get_profile_key() -> str:
    gv = _get_global_vars()
    if gv is not None and getattr(gv, "logged_in", False) and getattr(gv, "username", None):
        return str(gv.username)
    return "__guest__"


def _default_profile_entry() -> dict:
    return {
        "unlocked_levels": [1],
        "stars": {},
        "last_hero_name": None,
        "last_equipped_items": [],
        "last_hero_upgrades": {},
        "last_item_upgrades": {},
    }


def _normalize_profile_entry(raw: dict) -> dict:
    out = _default_profile_entry()
    if not isinstance(raw, dict):
        return out

    unlocked = {1}
    for val in raw.get("unlocked_levels") or [1]:
        try:
            lid = int(val)
            if lid >= 1:
                unlocked.add(lid)
        except (TypeError, ValueError):
            pass
    out["unlocked_levels"] = sorted(unlocked)

    stars = {}
    if isinstance(raw.get("stars"), dict):
        for k, v in raw["stars"].items():
            try:
                lid = int(k)
                st = max(0, min(3, int(v)))
                if lid >= 1 and st > 0:
                    stars[str(lid)] = st
            except (TypeError, ValueError):
                pass
    out["stars"] = stars

    raw_hero = raw.get("last_hero_name")
    if isinstance(raw_hero, str) and raw_hero.strip():
        out["last_hero_name"] = raw_hero.strip()

    seen_items = set()
    eq_items = []
    if isinstance(raw.get("last_equipped_items"), list):
        for entry in raw["last_equipped_items"]:
            if isinstance(entry, str):
                name = entry.strip()
                if name and name not in seen_items:
                    seen_items.add(name)
                    eq_items.append(name)
    out["last_equipped_items"] = eq_items

    for alloc_key in ("last_hero_upgrades", "last_item_upgrades"):
        cleaned = {}
        if isinstance(raw.get(alloc_key), dict):
            for k, v in raw[alloc_key].items():
                try:
                    amt = int(v)
                    if amt > 0:
                        cleaned[str(k)] = amt
                except (TypeError, ValueError):
                    pass
        out[alloc_key] = cleaned

    return out


def load_progress(progress_path: str = None) -> dict:
    """Load the full campaign_progress.json structure safely."""
    path = _resolve_progress_path(progress_path)
    raw = {}
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                raw = loaded
        except Exception:
            raw = {}

    profiles_raw = raw.get("profiles") if isinstance(raw.get("profiles"), dict) else {}
    profiles = {}
    for key, val in profiles_raw.items():
        profiles[str(key)] = _normalize_profile_entry(val)

    pkey = _get_profile_key()
    if pkey not in profiles:
        profiles[pkey] = _default_profile_entry()
    return {"profiles": profiles}


def save_progress(data: dict, progress_path: str = None) -> str:
    """Persist campaign_progress.json cleanly."""
    path = _resolve_progress_path(progress_path)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    return path


def _ensure_profile(data: dict) -> dict:
    profiles = data.setdefault("profiles", {})
    pkey = _get_profile_key()
    if pkey not in profiles:
        profiles[pkey] = _default_profile_entry()
    return profiles[pkey]


def get_earned_stars(level_id: int, progress_path: str = None) -> int:
    """Return best earned stars (0..3) for `level_id` from persisted progress & live session."""
    lid = int(level_id)
    data = load_progress(progress_path)
    prof = _ensure_profile(data)
    saved = int(prof.get("stars", {}).get(str(lid), 0) or 0)

    gv = _get_global_vars()
    session_stars = 0
    if gv is not None and isinstance(getattr(gv, "campaign_level_stars", None), dict):
        session_stars = int(gv.campaign_level_stars.get(lid, 0) or 0)
    return max(0, min(3, max(saved, session_stars)))


def get_all_earned_stars(progress_path: str = None) -> dict:
    """Return best earned stars {level_id: stars} (1..3) for the active profile."""
    data = load_progress(progress_path)
    prof = _ensure_profile(data)
    stars_map = {}
    for k, v in (prof.get("stars") or {}).items():
        try:
            lid = int(k)
            st = max(0, min(3, int(v or 0)))
            if lid >= 1 and st > 0:
                stars_map[lid] = st
        except (TypeError, ValueError):
            pass

    gv = _get_global_vars()
    if gv is not None and isinstance(getattr(gv, "campaign_level_stars", None), dict):
        for k, v in gv.campaign_level_stars.items():
            try:
                lid = int(k)
                st = max(0, min(3, int(v or 0)))
                if lid >= 1 and st > 0:
                    stars_map[lid] = max(stars_map.get(lid, 0), st)
            except (TypeError, ValueError):
                pass
    return stars_map


def _compute_caps_from_level_set(level_ids_set: set, levels_by_int: dict) -> dict:
    valid_ids = sorted(lid for lid in level_ids_set if lid in levels_by_int)
    if not valid_ids and levels_by_int:
        valid_ids = [min(levels_by_int)]
    if not valid_ids:
        return {
            "max_item_slots": 4,
            "max_ability_items": 2,
            "max_item_upgrade_rank": 2,
        }
    max_slots = 1
    max_ab = 0
    max_forge = 1
    for lid in valid_ids:
        cfg = levels_by_int[lid]
        max_slots = max(max_slots, max(1, min(10, int(cfg.get("max_item_slots", 4) or 4))))
        raw_ab = cfg.get("max_ability_items", 2)
        max_ab = max(max_ab, max(0, min(10, int(2 if raw_ab is None else raw_ab))))
        max_forge = max(max_forge, max(1, int(cfg.get("max_item_upgrade_rank", 2) or 2)))
    return {
        "max_item_slots": max_slots,
        "max_ability_items": max_ab,
        "max_item_upgrade_rank": max_forge,
    }


def get_earned_progression_budget(levels_map: dict, progress_path: str = None) -> dict:
    """
    Compute cumulative star-based upgrade points (1/2/3 pts per cleared level)
    and unlocked loadout caps strictly from levels actually cleared (stars >= 1).
    """
    levels_by_int = {
        int(k): v for k, v in (levels_map or {}).items()
        if isinstance(v, dict)
    }
    sorted_ids = sorted(levels_by_int)
    stars_map = get_all_earned_stars(progress_path=progress_path)
    cleared_stars = {
        lid: st for lid, st in stars_map.items()
        if (not sorted_ids or lid in levels_by_int) and st >= 1
    }
    total_points = sum(cleared_stars.values())

    earned_unlocked = {sorted_ids[0]} if sorted_ids else set()
    for cid in cleared_stars:
        earned_unlocked.add(cid)
        for nid in sorted_ids:
            if nid > cid:
                earned_unlocked.add(nid)
                break

    caps = _compute_caps_from_level_set(earned_unlocked, levels_by_int)
    return {
        "total_points": total_points,
        "max_item_slots": caps["max_item_slots"],
        "max_ability_items": caps["max_ability_items"],
        "max_item_upgrade_rank": caps["max_item_upgrade_rank"],
        "earned_levels": sorted(earned_unlocked),
        "cleared_levels": sorted(cleared_stars.keys()),
        "stars_map": dict(cleared_stars),
    }


def get_effective_progression_budget(
    level_id: int,
    levels_map: dict,
    progress_path: str = None,
    respect_unlock_all: bool = True,
) -> dict:
    """
    Return effective loadout caps & upgrade points when entering `level_id`.
    Replaying any previously cleared/unlocked level keeps all higher earned caps
    and star points; `CAMPAIGN_UNLOCK_ALL_LEVELS` only supplies a stage baseline
    floor when dev-testing locked future levels.
    """
    levels_by_int = {
        int(k): v for k, v in (levels_map or {}).items()
        if isinstance(v, dict)
    }
    sorted_ids = sorted(levels_by_int)
    lid = int(level_id)
    earned = get_earned_progression_budget(levels_by_int, progress_path=progress_path)

    cfg = levels_by_int.get(lid) or (levels_by_int[sorted_ids[0]] if sorted_ids else {})
    lvl_idx = sorted_ids.index(lid) if lid in sorted_ids else 0
    lvl_pts = lvl_idx * 2
    lvl_slots = max(1, min(10, int(cfg.get("max_item_slots", 4) or 4)))
    raw_lvl_ab = cfg.get("max_ability_items", 2)
    lvl_ab = max(0, min(10, int(2 if raw_lvl_ab is None else raw_lvl_ab)))
    lvl_forge = max(1, int(cfg.get("max_item_upgrade_rank", 2) or 2))

    gv = _get_global_vars()
    if gv is None:
        try:
            import global_vars as _gv
            gv = _gv
        except Exception:
            gv = None
    unlock_all_on = bool(getattr(gv, "CAMPAIGN_UNLOCK_ALL_LEVELS", True)) if gv is not None else False

    if lid in set(earned["earned_levels"]) or not (respect_unlock_all and unlock_all_on):
        eff_pts = earned["total_points"]
        eff_slots = earned["max_item_slots"]
        eff_ab = earned["max_ability_items"]
        eff_forge = earned["max_item_upgrade_rank"]
    else:
        eff_pts = max(earned["total_points"], lvl_pts)
        eff_slots = max(earned["max_item_slots"], lvl_slots)
        eff_ab = max(earned["max_ability_items"], lvl_ab)
        eff_forge = max(earned["max_item_upgrade_rank"], lvl_forge)

    cur_stars = int(earned["stars_map"].get(lid, 0))
    remaining_star_points = max(0, 3 - cur_stars)

    if cur_stars == 0 and lid in levels_by_int:
        sim_unlocked = set(earned["earned_levels"]) | {lid}
        for nid in sorted_ids:
            if nid > lid:
                sim_unlocked.add(nid)
                break
        sim_caps = _compute_caps_from_level_set(sim_unlocked, levels_by_int)
        first_clear_cap_unlocks = {
            "slots": max(0, sim_caps["max_item_slots"] - earned["max_item_slots"]),
            "ability_items": (
                sim_caps["max_ability_items"]
                if sim_caps["max_ability_items"] > earned["max_ability_items"]
                else 0
            ),
            "forge_rank": (
                sim_caps["max_item_upgrade_rank"]
                if sim_caps["max_item_upgrade_rank"] > earned["max_item_upgrade_rank"]
                else 0
            ),
        }
    else:
        first_clear_cap_unlocks = {"slots": 0, "ability_items": 0, "forge_rank": 0}

    return {
        "total_points": eff_pts,
        "max_item_slots": eff_slots,
        "max_ability_items": eff_ab,
        "max_item_upgrade_rank": eff_forge,
        "earned_points": earned["total_points"],
        "earned_slots": earned["max_item_slots"],
        "earned_ability_items": earned["max_ability_items"],
        "earned_forge_rank": earned["max_item_upgrade_rank"],
        "level_points": lvl_pts,
        "level_slots": lvl_slots,
        "level_ability_items": lvl_ab,
        "level_forge_rank": lvl_forge,
        "stars": cur_stars,
        "remaining_star_points": remaining_star_points,
        "cleared": cur_stars >= 1,
        "first_clear_cap_unlocks": first_clear_cap_unlocks,
    }


def is_level_unlocked(level_id: int, all_level_ids=None, progress_path: str = None) -> bool:
    """
    Return True if `level_id` is playable.
    When `global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS` is True, every level is unlocked.
    Otherwise Level 1 (or the lowest level ID) starts unlocked and clearing Level N unlocks next.
    """
    lid = int(level_id)
    gv = _get_global_vars()
    if gv is None:
        try:
            import global_vars as _gv
            gv = _gv
        except Exception:
            gv = None
    if gv is not None and bool(getattr(gv, "CAMPAIGN_UNLOCK_ALL_LEVELS", True)):
        return True

    first_id = 1
    if all_level_ids:
        try:
            first_id = min(int(x) for x in all_level_ids)
        except (TypeError, ValueError):
            first_id = 1
    if lid <= first_id:
        return True

    data = load_progress(progress_path)
    prof = _ensure_profile(data)
    return lid in set(prof.get("unlocked_levels") or [1])


def record_level_clear(level_id: int, difficulty: str, next_level_id=None, progress_path: str = None) -> dict:
    """Record level clear stars (Easy=1, Normal=2, Hard=3) and unlock the next campaign level."""
    lid = int(level_id)
    diff_stars = {"EASY": 1, "NORMAL": 2, "HARD": 3}.get(str(difficulty or "NORMAL").upper(), 2)

    data = load_progress(progress_path)
    prof = _ensure_profile(data)

    prev_stars = int(prof.get("stars", {}).get(str(lid), 0) or 0)
    new_stars = max(prev_stars, diff_stars)
    prof.setdefault("stars", {})[str(lid)] = new_stars

    unlocked = set(prof.get("unlocked_levels") or [1])
    unlocked.add(lid)
    if next_level_id is not None:
        try:
            nlid = int(next_level_id)
            if nlid >= 1:
                unlocked.add(nlid)
        except (TypeError, ValueError):
            pass
    prof["unlocked_levels"] = sorted(unlocked)

    save_progress(data, progress_path)

    gv = _get_global_vars()
    if gv is not None:
        if not isinstance(getattr(gv, "campaign_level_stars", None), dict):
            gv.campaign_level_stars = {}
        gv.campaign_level_stars[lid] = max(int(gv.campaign_level_stars.get(lid, 0) or 0), new_stars)

    return prof


def get_saved_allocations(progress_path: str = None) -> tuple:
    """Return (hero_upgrades_dict, item_upgrades_dict) remembered for the active profile."""
    data = load_progress(progress_path)
    prof = _ensure_profile(data)
    return dict(prof.get("last_hero_upgrades") or {}), dict(prof.get("last_item_upgrades") or {})


def save_allocations(hero_alloc: dict, item_alloc: dict, progress_path: str = None) -> None:
    """Persist last-used Hero & Item upgrade allocations for convenience across runs."""
    data = load_progress(progress_path)
    prof = _ensure_profile(data)
    prof["last_hero_upgrades"] = {str(k): int(v) for k, v in (hero_alloc or {}).items() if int(v) > 0}
    prof["last_item_upgrades"] = {str(k): int(v) for k, v in (item_alloc or {}).items() if int(v) > 0}
    save_progress(data, progress_path)


def get_saved_loadout(progress_path: str = None) -> dict:
    """Return persisted hero name, equipped item base names, and Hero/Item upgrade allocations."""
    data = load_progress(progress_path)
    prof = _ensure_profile(data)
    return {
        "hero_name": prof.get("last_hero_name"),
        "equipped_items": list(prof.get("last_equipped_items") or ()),
        "hero_upgrades": dict(prof.get("last_hero_upgrades") or {}),
        "item_upgrades": dict(prof.get("last_item_upgrades") or {}),
    }


def save_loadout(hero_name: str, equipped_items: list, hero_alloc: dict, item_alloc: dict, progress_path: str = None) -> None:
    """Persist hero selection, equipped items, and Hero/Item upgrade allocations for the active profile."""
    data = load_progress(progress_path)
    prof = _ensure_profile(data)
    prof["last_hero_name"] = str(hero_name).strip() if isinstance(hero_name, str) and hero_name.strip() else None
    seen = set()
    cleaned_items = []
    for entry in (equipped_items or ()):
        name = entry.strip() if isinstance(entry, str) else ""
        if name and name not in seen:
            seen.add(name)
            cleaned_items.append(name)
    prof["last_equipped_items"] = cleaned_items
    prof["last_hero_upgrades"] = {str(k): int(v) for k, v in (hero_alloc or {}).items() if int(v) > 0}
    prof["last_item_upgrades"] = {str(k): int(v) for k, v in (item_alloc or {}).items() if int(v) > 0}
    save_progress(data, progress_path)


def reset_profile_progress(progress_path: str = None) -> None:
    """Reset the active profile's Campaign unlocks & stars (keeps file valid)."""
    data = load_progress(progress_path)
    pkey = _get_profile_key()
    data.setdefault("profiles", {})[pkey] = _default_profile_entry()
    save_progress(data, progress_path)
