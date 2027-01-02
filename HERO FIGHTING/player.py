import pygame
from path_helper import resource_path

from global_vars import (
    width, height, icon, FPS, clock, screen, hero1, hero2, BASIC_SLASH_ANIMATION, BASIC_SLASH_SIZE, ICON_WIDTH, ICON_HEIGHT, BASIC_ATK_POSX, BASIC_ATK_POSY, BASIC_ATK_POSX_END, BASIC_SLASH_SIZE_BIG,
    white, red, black, green, cyan2, gold, MAX_SPECIAL, BASIC_ATK_COOLDOWN, MAIN_VOLUME,
    DEFAULT_HEALTH_REGENERATION, DEFAULT_MANA_REGENERATION,
    LITERAL_HEALTH_DEAD, DEFAULT_ANIMATION_SPEED, DEFAULT_ANIMATION_SPEED_FOR_JUMPING, RUNNING_ANIMATION_SPEED,
    JUMP_DELAY, RUNNING_SPEED, TEXT_ANTI_ALIASING,
    X_POS_SPACING, DEFAULT_X_POS, DEFAULT_Y_POS,
    DEFAULT_GRAVITY, DEFAULT_JUMP_FORCE, JUMP_LOGIC_EXECUTE_ANIMATION,
    WHITE_BAR_SPEED_HP, WHITE_BAR_SPEED_MANA, TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
    ZERO_WIDTH, TOTAL_WIDTH,
    attack_display
)
from sprite_loader import SpriteSheet, SpriteSheet_Flipped
# from attack import Attacks, Attack_Display
import random
import weakref
import global_vars
import key

#AS OF 4/23/25 (12:15 AM)

# Global Damage / Mana / Cooldown Reduction caps (edit these to rebalance limits)
PVP_MAX_DAMAGE_REDUCTION = 0.40        # Hard cap for Damage Reduction / Armor / MR in PvP (no soft cap)
CAMPAIGN_MAX_DAMAGE_REDUCTION = 0.85   # Anti-immortality DR guardrail in Campaign mode
PVP_MAX_MANA_REDUCE = None             # None = uncapped (clamped at 1.0 so mana cost never goes < 0)
PVP_MAX_CD_REDUCE = None               # None = uncapped (clamped at 1.0 so cooldown never goes < 0)


def apply_soft_cap(raw: float, soft: float, hard: float, is_campaign: bool = False, campaign_cap: float | None = None) -> float:
    """Apply linear scaling up to `soft` and hyperbolic diminishing returns toward `hard`.

    In Campaign mode, soft-cap diminishing returns are bypassed (capped at `campaign_cap` if given).
    """
    if raw <= 0.0:
        return raw
    if is_campaign:
        return min(raw, float(campaign_cap)) if campaign_cap is not None else raw
    if raw <= soft:
        return raw
    excess = raw - soft
    span = hard - soft
    if span <= 0.0:
        return hard
    return soft + (span * excess) / (excess + span)


_GRIEVOUS_VFX_CACHE = None
_SLOW_BURN_VFX_CACHE = None
_STATUS_EFFECTS_DATA_CACHE = None


def load_status_effects_data(force_reload=False):
    """Load per-skill and per-item status effect metadata from status_effects_data.json."""
    global _STATUS_EFFECTS_DATA_CACHE
    if _STATUS_EFFECTS_DATA_CACHE is not None and not force_reload:
        return _STATUS_EFFECTS_DATA_CACHE
    import json as _json
    try:
        path = resource_path('status_effects_data.json')
        with open(path, 'r', encoding='utf-8') as f:
            _STATUS_EFFECTS_DATA_CACHE = _json.load(f) or {}
    except Exception:
        _STATUS_EFFECTS_DATA_CACHE = {}
    return _STATUS_EFFECTS_DATA_CACHE


def get_skill_status_meta(hero_name, is_special, skill_name, status_key,
                          fallback_name, fallback_desc,
                          fallback_is_buff=False, fallback_border_mode='drain'):
    """Look up (name, is_buff, border_mode, desc) for a hero's skill status effect."""
    data = load_status_effects_data()
    skills_root = data.get('skill_status_effects', {})
    hero_tbl = skills_root.get(hero_name or '', {})
    mode_key = 'special' if is_special else 'basic'
    other_key = 'basic' if is_special else 'special'
    entry = (
        hero_tbl.get(mode_key, {}).get(skill_name or '', {}).get(status_key)
        or hero_tbl.get(other_key, {}).get(skill_name or '', {}).get(status_key)
    )
    if isinstance(entry, dict):
        return (
            entry.get('name', fallback_name),
            bool(entry.get('is_buff', fallback_is_buff)),
            entry.get('border_mode', fallback_border_mode),
            entry.get('desc', fallback_desc),
        )
    return fallback_name, fallback_is_buff, fallback_border_mode, fallback_desc


def _lookup_named_status_meta(section, key, fallback_name, fallback_desc,
                              fallback_is_buff, fallback_border_mode='drain', **fmt):
    """Look up (name, is_buff, border_mode, desc) from item_status_effects or global_status_effects."""
    data = load_status_effects_data()
    entry = data.get(section, {}).get(key, {})
    if isinstance(entry, dict) and entry:
        name = entry.get('name', fallback_name)
        is_buff = bool(entry.get('is_buff', fallback_is_buff))
        bmode = entry.get('border_mode', fallback_border_mode)
        desc = entry.get('desc', fallback_desc)
        if fmt:
            try:
                desc = desc.format(**fmt)
            except Exception:
                pass
        return name, is_buff, bmode, desc
    return fallback_name, fallback_is_buff, fallback_border_mode, fallback_desc


def _get_grievous_vfx_frames():
    """Lazily build and cache lightweight poison ring/droplet frames for Grievous Wounds."""
    global _GRIEVOUS_VFX_CACHE
    if _GRIEVOUS_VFX_CACHE is not None:
        return _GRIEVOUS_VFX_CACHE
    import math
    frames = []
    size = 64
    cx, cy = size // 2, size // 2
    for idx in range(8):
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        pulse = 0.5 + 0.5 * math.sin((idx / 8.0) * math.tau)
        ring_r = int(20 + 4 * pulse)
        pygame.draw.circle(surf, (80, 210, 90, 120), (cx, cy + 6), ring_r, 3)
        # Rising toxic droplets around the target
        for k in range(3):
            angle = (idx * 0.785) + k * 2.094
            dx = int(cx + math.cos(angle) * 16)
            dy = int(cy + 6 - ((idx * 4 + k * 9) % 24))
            pygame.draw.circle(surf, (130, 255, 110, 200), (dx, dy), 3)
        frames.append(surf)
    _GRIEVOUS_VFX_CACHE = frames
    return frames


def emit_lan_vfx_event(kind, target_hero=None, source_hero=None, x=None, y=None, extra=None):
    """Host (P1) only: emit a lossless item/trait VFX event to Client P2."""
    nc = global_vars.active_net_client
    if nc is None or getattr(nc, 'phase', None) != 'playing' or getattr(nc, 'my_player_type', None) != 1:
        return
    if not hasattr(nc, 'send_vfx_event'):
        return
    t_pt = getattr(target_hero, 'player_type', None) if target_hero is not None else 1
    if t_pt not in (1, 2):
        if x is None or y is None:
            return
        t_pt = 1
    s_pt = getattr(source_hero, 'player_type', t_pt) if source_hero is not None else t_pt
    if s_pt not in (1, 2):
        s_pt = t_pt
    nc.send_vfx_event(kind=kind, target_hero=t_pt, source_hero=s_pt, x=x, y=y, extra=extra)


# Non-direct damage sources that pierce evasive i-frames (skill/dash/ult/stealth),
# while still being blocked by hard invulnerability (revive, immortality, Unbound Shackle, Dev God Mode).
NON_DIRECT_DAMAGE_SOURCES = frozenset({'return', 'dot', 'self_cost'})


def apply_grievous_wounds_effect(target, duration_ms=4000, reduction=0.50, dps=2.5, attacker=None):
    """Apply or refresh Grievous Wounds (+ poison DoT) on any combat entity without duplicating its VFX."""
    if target is None or (hasattr(target, 'is_dead') and target.is_dead()):
        return
    if hasattr(target, 'is_invulnerable') and target.is_invulnerable():
        return
    now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
    prev_until = getattr(target, 'grievous_wounds_until', 0)
    target.grievous_wounds_until = max(prev_until, now_ms + int(duration_ms))
    target.grievous_wounds_duration_ms = int(duration_ms)
    if now_ms < prev_until:
        target.grievous_wounds_reduction = max(getattr(target, 'grievous_wounds_reduction', 0.0), float(reduction))
        target.grievous_wounds_dps = max(getattr(target, 'grievous_wounds_dps', 0.0), float(dps))
        if attacker is not None:
            target._grievous_attacker = attacker
    else:
        target.grievous_wounds_reduction = float(reduction)
        target.grievous_wounds_dps = float(dps)
        target._grievous_attacker = attacker
        target._grievous_next_tick_ms = now_ms + 1000

    frames = _get_grievous_vfx_frames()
    n_frames = max(1, len(frames))
    target_frame_ms = 80
    repeat_count = max(1, int(round(duration_ms / (n_frames * target_frame_ms))))
    per_frame_ms = max(16, int(round(duration_ms / (n_frames * repeat_count))))
    vfx = getattr(target, '_grievous_vfx', None)
    if vfx is not None and vfx.alive():
        vfx.frame_duration = per_frame_ms
        vfx.repeat_animation = repeat_count
        vfx.frame_index = 0
        vfx.current_repeat = 0
        vfx.last_update_time = pygame.time.get_ticks()
        vfx.image = frames[0]
        return

    from heroes import Attack_Display
    bx, by = target.get_body_center() if hasattr(target, 'get_body_center') else target.hitbox_rect.center
    vfx = Attack_Display(
        x=bx, y=by,
        frames=frames,
        frame_duration=per_frame_ms,
        repeat_animation=repeat_count,
        dmg=0, final_dmg=0,
        who_attacks=target, who_attacked=[],
        speed=0, moving=False, heal=False,
        continuous_dmg=False, per_end_dmg=(False, False),
        disable_collide=True, stun=(False, 0),
        sound=(False, None, None, None), kill_collide=False,
        follow=(False, True), follow_self=True, follow_offset=(0, 0)
    )
    vfx._kill_on_owner_dead = True
    target._grievous_vfx = vfx
    attack_display.add(vfx)


def tick_grievous_wounds_dot(target):
    """Deal Venom Vial's 1-second poison damage ticks while Grievous Wounds is active."""
    if target is None or (hasattr(target, 'is_dead') and target.is_dead()) or getattr(target, 'reviving', False):
        if target is not None:
            vfx = getattr(target, '_grievous_vfx', None)
            if vfx is not None and vfx.alive():
                vfx.kill_self()
            target._grievous_vfx = None
            target.grievous_wounds_dps = 0.0
            target.grievous_wounds_until = 0
        return
    if global_vars.active_net_client is not None and global_vars.active_net_client.my_player_type == 2:
        return
    dps = float(getattr(target, 'grievous_wounds_dps', 0.0) or 0.0)
    if dps <= 0.0:
        return
    now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
    until = int(getattr(target, 'grievous_wounds_until', 0) or 0)
    next_tick = int(getattr(target, '_grievous_next_tick_ms', 0) or 0)
    if next_tick <= 0:
        target._grievous_next_tick_ms = now_ms + 1000
        return
    attacker = getattr(target, '_grievous_attacker', None)
    while next_tick <= now_ms and next_tick <= until:
        if hasattr(target, 'is_dead') and target.is_dead():
            break
        try:
            target.take_damage(dps, enemy=attacker, damage_source='dot')
        except TypeError:
            try:
                target.take_damage(dps, enemy=attacker)
            except Exception:
                pass
        next_tick += 1000
    target._grievous_next_tick_ms = next_tick
    if (hasattr(target, 'is_dead') and target.is_dead()) or now_ms >= until:
        target.grievous_wounds_dps = 0.0
        if hasattr(target, 'is_dead') and target.is_dead():
            vfx = getattr(target, '_grievous_vfx', None)
            if vfx is not None and vfx.alive():
                vfx.kill_self()
            target._grievous_vfx = None
            target.grievous_wounds_until = 0


def _get_slow_burn_vfx_frames():
    """Lazily build and cache compact flame frames for Fire Wizard's Slow Burn trait."""
    global _SLOW_BURN_VFX_CACHE
    if _SLOW_BURN_VFX_CACHE is not None:
        return _SLOW_BURN_VFX_CACHE
    frames = []
    folder = resource_path(r'assets\attacks\fire wizard\atk2')
    for i in range(53):
        img_path = rf"{folder}\{str(i + 1).zfill(2)}.png"
        try:
            img = pygame.image.load(img_path).convert_alpha()
            img = pygame.transform.rotozoom(img, 0, 0.18)
            frames.append(img)
        except FileNotFoundError:
            break
    _SLOW_BURN_VFX_CACHE = frames
    return frames


def add_slow_burn_stack_effect(target, total_dmg, attacker=None, now_ms=None, duration_ms=None, tick_interval_ms=None):
    """Apply an independent non-refreshing Slow Burn stack (default 5.0s, ticks every 0.5s) with 1 shared flame VFX."""
    if target is None or total_dmg is None or total_dmg <= 0 or (hasattr(target, 'is_dead') and target.is_dead()):
        return
    if hasattr(target, 'is_invulnerable') and target.is_invulnerable():
        return
    if now_ms is None:
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)

    dur_ms = int(duration_ms if duration_ms is not None else getattr(attacker, 'slow_burn_duration_ms', 5000))
    tick_ms = max(50, int(tick_interval_ms if tick_interval_ms is not None else getattr(attacker, 'slow_burn_tick_interval_ms', 500)))
    total_ticks = max(1, int(round(dur_ms / float(tick_ms))))

    stacks = getattr(target, '_slow_burn_stacks', None)
    if stacks is None:
        stacks = []
        target._slow_burn_stacks = stacks

    att_id = id(attacker) if attacker is not None else 0
    merged = False
    for st in reversed(stacks):
        if st['attacker_id'] == att_id and st['ticks_left'] > 0 and (int(now_ms) - st['created_ms']) < 200:
            st['remaining_dmg'] += float(total_dmg)
            merged = True
            break
    if not merged:
        stacks.append({
            'attacker': attacker,
            'attacker_id': att_id,
            'created_ms': int(now_ms),
            'expires_at': int(now_ms) + dur_ms,
            'next_tick': int(now_ms) + tick_ms,
            'tick_interval_ms': tick_ms,
            'duration_ms': dur_ms,
            'ticks_left': total_ticks,
            'remaining_dmg': float(total_dmg),
        })

    if getattr(target, '_slow_burn_icon', None) is None and attacker is not None:
        atks = getattr(attacker, 'attacks', None) or []
        if len(atks) > 1:
            target._slow_burn_icon = getattr(atks[1], 'skill_img', None)

    vfx = getattr(target, '_slow_burn_vfx', None)
    if vfx is None or not vfx.alive():
        frames = _get_slow_burn_vfx_frames()
        if frames:
            from heroes import Attack_Display
            bx, by = target.get_body_center() if hasattr(target, 'get_body_center') else target.hitbox_rect.center
            vfx = Attack_Display(
                x=bx, y=by,
                frames=frames,
                frame_duration=28,
                repeat_animation=999,
                dmg=0, final_dmg=0,
                who_attacks=target, who_attacked=[],
                speed=0, moving=False, heal=False,
                continuous_dmg=False, per_end_dmg=(False, False),
                disable_collide=True, stun=(False, 0),
                sound=(False, None, None, None), kill_collide=False,
                follow=(False, True), follow_self=True, follow_offset=(0, 0),
            )
            vfx._kill_on_owner_dead = True
            target._slow_burn_vfx = vfx
            attack_display.add(vfx)


def tick_slow_burn_dot(target):
    """Process all active Slow Burn stacks on their configured tick interval (default 0.5s; one summed hit per attacker)."""
    if target is None or (hasattr(target, 'is_dead') and target.is_dead()) or getattr(target, 'reviving', False):
        if target is not None:
            target._slow_burn_stacks = []
            vfx = getattr(target, '_slow_burn_vfx', None)
            if vfx is not None and vfx.alive():
                vfx.kill_self()
            target._slow_burn_vfx = None
        return
    if global_vars.active_net_client is not None and global_vars.active_net_client.my_player_type == 2:
        return

    stacks = getattr(target, '_slow_burn_stacks', None)
    if not stacks:
        vfx = getattr(target, '_slow_burn_vfx', None)
        if vfx is not None and vfx.alive():
            vfx.kill_self()
            target._slow_burn_vfx = None
        return

    now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
    due_by_attacker = {}
    kept = []
    for st in stacks:
        tick_step = max(50, int(st.get('tick_interval_ms', 500)))
        while st['ticks_left'] > 0 and st['next_tick'] <= now_ms:
            chunk = st['remaining_dmg'] / st['ticks_left']
            att = st['attacker']
            aid = st['attacker_id']
            if aid not in due_by_attacker:
                due_by_attacker[aid] = [att, 0.0]
            due_by_attacker[aid][1] += chunk
            st['remaining_dmg'] = max(0.0, st['remaining_dmg'] - chunk)
            st['ticks_left'] -= 1
            st['next_tick'] += tick_step
        if st['ticks_left'] > 0 and st['remaining_dmg'] > 1e-6 and now_ms < st['expires_at'] + 100:
            kept.append(st)

    target._slow_burn_stacks = kept
    if not kept:
        vfx = getattr(target, '_slow_burn_vfx', None)
        if vfx is not None and vfx.alive():
            vfx.kill_self()
            target._slow_burn_vfx = None

    from global_vars import SPECIAL_MULTIPLIER
    is_non_hero = bool(getattr(target, 'is_enemy', False) or getattr(target, 'is_summon', False) or not isinstance(target, Player))
    non_hero_scale = 0.20 if is_non_hero else 1.0
    for att, total_due in due_by_attacker.values():
        if total_due <= 0.0 or (hasattr(target, 'is_dead') and target.is_dead()):
            continue
        if hasattr(target, 'is_hard_invulnerable'):
            if target.is_hard_invulnerable():
                continue
        elif hasattr(target, 'is_invulnerable') and target.is_invulnerable():
            continue
        dealt = 0.0
        try:
            res = target.take_damage(total_due, enemy=att, is_basic_attack=False, damage_source='dot')
            dealt = float(total_due) if res is None else float(res)
        except TypeError:
            try:
                res = target.take_damage(total_due, enemy=att)
                dealt = float(total_due) if res is None else float(res)
            except Exception:
                dealt = 0.0
        if dealt > 0.0 and att is not None and not (hasattr(att, 'is_dead') and att.is_dead()):
            try:
                att.take_special(total_due * SPECIAL_MULTIPLIER)
                if (not getattr(att, 'is_summon', False)) and getattr(att, 'mana_refund', 0) > 0:
                    qm = total_due * att.mana_refund * non_hero_scale
                    if hasattr(att, 'queue_mana_essence'):
                        att.queue_mana_essence(qm, now_ms)
            except Exception:
                pass

    if hasattr(target, 'is_dead') and target.is_dead():
        target._slow_burn_stacks = []
        vfx = getattr(target, '_slow_burn_vfx', None)
        if vfx is not None and vfx.alive():
            vfx.kill_self()
        target._slow_burn_vfx = None


def compute_effective_slow_rate(sources, rate_map) -> float:
    """Multiply ungrouped speed modifiers while taking only the strongest slow per slow_group_id."""
    eff_rate = 1.0
    grouped_slows = {}
    for src in (sources or ()):
        r = float((rate_map or {}).get(id(src), 0.5))
        gid = getattr(src, 'slow_group_id', None) if r < 1.0 else None
        if gid is not None:
            prev = grouped_slows.get(gid)
            if prev is None or r < prev:
                grouped_slows[gid] = r
        else:
            eff_rate *= r
    for gr in grouped_slows.values():
        eff_rate *= gr
    return max(0.1, min(2.5, eff_rate))


_DYNAMIC_SOUNDS = weakref.WeakSet()


def _effective_sfx_volume(scale: float = 1.0) -> float:
    """Compute live SFX volume respecting global_vars.MUTE and global_vars.MAIN_VOLUME."""
    if getattr(global_vars, 'MUTE', False):
        return 0.0
    try:
        main_vol = float(getattr(global_vars, 'MAIN_VOLUME', 0.85))
    except (TypeError, ValueError):
        main_vol = 0.85
    return max(0.0, min(1.0, main_vol * float(scale)))


class _DynamicVolumeSound:
    """Proxy around pygame.mixer.Sound that reads live global_vars.MAIN_VOLUME & MUTE on play."""
    def __init__(self, sound, scale: float = 1.0):
        self._sound = sound
        self._scale = float(scale)
        _DYNAMIC_SOUNDS.add(self)
        self.sync_volume()

    def sync_volume(self) -> float:
        vol = _effective_sfx_volume(self._scale)
        self._sound.set_volume(vol)
        return vol

    def play(self, *args, **kwargs):
        vol = self.sync_volume()
        if getattr(global_vars, 'MUTE', False) or vol <= 0.0:
            return None
        return self._sound.play(*args, **kwargs)

    def set_volume(self, value: float):
        self._scale = float(value)
        return self.sync_volume()

    def __getattr__(self, name):
        return getattr(self._sound, name)


def sync_all_sfx_volumes():
    """Apply live MAIN_VOLUME and MUTE immediately to every loaded SFX and active mixer channels."""
    muted = bool(getattr(global_vars, 'MUTE', False))
    for snd in list(_DYNAMIC_SOUNDS):
        try:
            snd.sync_volume()
        except Exception:
            pass
    if muted:
        try:
            if pygame.mixer.get_init():
                pygame.mixer.stop()
        except Exception:
            pass

'''SPECIAL LASTS 16-17 SECONDS
 if you don't do anything :))'''
'''
fire wizard
ult 64 w/ + damage
3rd 24
2nd 57-62 full duration
1st skill up 16

special
1st 22 center
2nd 52 full duration
3rd 28.5
ult 68


wanderer magician
1st idk it depends 7.5 - 30
heal 28
3rd 26
ult 52  

special
1st idk man it depends but increase dmg
heal 35
3rd 32
ult 65


fire knight dmg
1st 9
2nd 20
3rd 35
4th 55

special
1st 7.5
2nd 36
3rd 28-38 final (38 total)
4th 60-70 (70 total)


wind hashashin
1st 8
2nd 20
3rd 27
4th 60

special
1st 10
2nd 27  
3rd 29-32
4th 70
'''

def display_inputs(key):
        preset = ["^", r"\/", "<", ">"]
        for index, i in enumerate(["UP", "DOWN", "LEFT", "RIGHT"]):
            if i == key:
                return preset[index]
        return key



        


_CRIT_LIGHTNING_BASE = None
_CRIT_LIGHTNING_CACHE = {}


def get_crit_lightning_icon(target_height: int):
    """Return cached red lightning bolt icon scaled to match damage-number text height."""
    global _CRIT_LIGHTNING_BASE
    h = max(12, int(round(target_height * 0.92)))
    cached = _CRIT_LIGHTNING_CACHE.get(h)
    if cached is not None:
        return cached
    if _CRIT_LIGHTNING_BASE is None:
        try:
            _CRIT_LIGHTNING_BASE = pygame.image.load(
                resource_path("assets/UI/crit_lightning.png")
            ).convert_alpha()
        except Exception:
            return None
    bw, bh = _CRIT_LIGHTNING_BASE.get_size()
    w = max(8, int(round(bw * (h / max(1, bh)))))
    scaled = pygame.transform.smoothscale(_CRIT_LIGHTNING_BASE, (w, h))
    _CRIT_LIGHTNING_CACHE[h] = scaled
    return scaled


class Player(pygame.sprite.Sprite):
    def __init__(self, player_type, enemy):
        super().__init__()
        # print('from player itself. player:', player_type)
        # print(enemy)
        self.enemy = enemy if type(enemy) is list else [enemy]
        self.player_type = player_type # 1 for player 1, 2 for player 2
        self.name = "Unknown"
        self._net_keys = None   # None = use keyboard; dict = use network inputs
        self.items = [] # contains 3 or less than 3 item classes. ex. 
                            # self.items = [Item("War Helmet", r"assets\item icons\in use\Icons_40.png", ["str", "str flat", "hp regen"], [0.05, 1, 0.04])]
        self.damage_reduce = 0
        self.damage_increase = 0
        self.campaign_damage_mult = 1.0  # Campaign outgoing damage buff (does not affect damage taken)
        self.is_campaign = False
        self.spell_power = 0.0
        self.move_speed_flat = 0.0
        self.outgoing_damage_per = 0.0
        self.heal_received_per = 0.0
        self.mana_restore_per = 0.0
        self.dr_pierce_per = 0.0
        self.special_duration_per = 0.0
        hero_cfg = getattr(self, 'HERO_CONFIG', None) or {}
        self.base_armor = float(hero_cfg.get('base_armor', 0.0) or 0.0)
        self.base_magic_resist = float(hero_cfg.get('base_magic_resist', 0.0) or 0.0)
        self._item_armor_per = 0.0
        self._item_magic_resist_per = 0.0
        self.armor_per = 0.0
        self.magic_resist_per = 0.0
        self.cd_reduce_effective = 0.0
        self.mana_reduce_effective = 0.0
        self.on_platform = None
        self.special_increase = 0 # how fast the special increases
        self.lifesteal = 0
        self.mana_refund = 0
        self.crit_chance = 0
        self.crit_damage = 0
        self.stunned = False
        self.frozen = False
        self.freeze_source = None
        self.rooted = False
        self.root_source = None
        self.speed_multiplier = 1.0
        self.slowed = False
        self.slow_source = None
        self.slow_speed = 0
        self.silenced = False
        # Hero-specific buff/visibility flags. Defined on the base class with safe
        # defaults so they exist on EVERY hero (network sync reads these). Heroes
        # that use them overwrite these defaults after super().__init__() runs.
        self.hasted = False
        self.flying = False
        self.invisible = False
        self.mana_burn_per = [0, 0] # [0] = mana burned, [1] = mana to damage
        self.mana_burn_flat = [0, 0] # [0] = mana burned, [1] = mana to damage
        self.health_cost = 0
        self.spell_lifesteal = 0
        
        self.max_temp_hp = 0
        self.temp_hp = self.max_temp_hp
        self.spell_barrier = 0.0
        self.max_spell_barrier = 0.0
        self.static_spell_barrier = 0.0
        self.arcane_orb_cap = 0.0
        self.physical_barrier = 0.0
        self.max_physical_barrier = 0.0
        self.static_physical_barrier = 0.0
        self.crimson_orb_cap = 0.0
        self.banner_static_temp_hp = 0.0
        self.banner_temp_hp = 0.0
        self.banner_temp_hp_cap = 0.0
        self.banner_regen_rate = 1.2
        self.banner_ooc_delay = 6.0
        self.wrench_temp_hp = 0.0
        self.wrench_temp_hp_cap = 18.0
        self.last_damage_taken_time = -999999.0
        self._banner_last_tick_s = None
        self._banner_regenerating = False
        self._iron_bulwark_was_active = False
        self._pending_crit_popup = False
        self._hp_crit_popup = False
        self._mana_essence_pool = 0.0
        self._mana_essence_ticks_left = 0
        self._mana_essence_next_tick_ms = 0
        self._mana_essence_end_ms = 0
        self._elixir_buff_until_s = 0.0
        self._elixir_buff_hp = 0.0
        self._elixir_buff_mp = 0.0
        self._wrench_buff_until_s = 0.0
        self._sp_cast_is_special = False

        self.immortality_activated = False
        self.immortality_duration = 0
        self.immortality_health_regen_multiplier = 2
        self.reviving = False
        self.revive_start_time = 0
        self.revive_duration_ms = 5000
        self.REVIVE_HP_RATIO = 0.45
        self._revive_last_tick_ms = 0
        self._revive_paused_total_start = 0

        self._last_breath_active = False
        self._last_breath_remaining_base = 0.0
        self._last_breath_rate_base = 0.0
        self._last_breath_end_time_s = 0.0
        self._last_breath_last_tick_s = 0.0

        self._mana_burn_icd = {}
        self._damage_group_hits = {}
        self.grievous_wounds_until = 0
        self.grievous_wounds_reduction = 0.0
        self.grievous_wounds_apply = 0.0
        self.grievous_wounds_dps = 0.0
        self.venom_vial_dps = 0.0
        self._grievous_next_tick_ms = 0
        self._grievous_attacker = None
        self._grievous_vfx = None
        self._slow_burn_stacks = []
        self._slow_burn_vfx = None
        self._slow_burn_icon = None
        self._stun_source = None
        self._slow_source_rates = {}
        self.damage_immune_until = 0
        self.outgoing_damage_zero_until = 0
        self.has_venom_vial = False
        self.shatter_cleaver_shielded = 0.0
        self.shatter_cleaver_unshielded = 0.0
        self.has_iron_bulwark = False
        self.has_unbound_shackle = False
        self.unbound_shackle_duration = 1.5
        self.titans_fang_pct = 0.0
        self.titans_fang_boss_cap = 5.0
        self.mercy_flintlock_max = 0.0
        self.mercy_flintlock_min = -0.20
        self.mercy_flintlock_min_hp = 0.30
        self.mercy_flintlock_max_hp = 1.00

        self.universal_dash_cd_ms = 4500
        self.last_universal_dash_time = -999999
        self.universal_dash_dist = 70
        self._prev_dash_key = False
        self._prev_active_keys = [False, False]

        self.damage_return = 0



        self.str_mult = 5.0
        self.int_mult = 5
        
        self.hp_regen_per_str = 0.05
        self.mana_regen_per_int = 0.05
        self.agi_mult = 0.2
        # fire knight bas = 20

        # attack speed stuff
        # base atk speed for every hero, modify each if you want to set base 
        self.base_attack_speed = 100 
        self.base_attack_time = 1700
        


        # stat
        self.strength = 40
        self.intelligence = 40
        self.agility = 40


        self.mana_regen = self.regen_per_second(DEFAULT_MANA_REGENERATION)
        self.health_regen = self.regen_per_second(DEFAULT_HEALTH_REGENERATION)
        self.last_health_regen = self.health_regen

        # Attack Speed Calculation
        self.bonus_attack_speed_flat = 0
        self.bonus_attack_speed_per = 0.0
        #self.flat_as_reduction = 0
        #self.percent_as_reduction = 0.0
        self.last_basic_attack_time = -BASIC_ATK_COOLDOWN  # Ready initially (use your existing BASIC_ATK_COOLDOWN as fallback)

        # will be phased out soon
        self.basic_attack_cooldown = BASIC_ATK_COOLDOWN

        self.base_animation_speed = 120
        self.attack_speed = self.calculate_effective_as()
        self.recalculate_resistances()
        self.min_animation_speed = 80
        self.attack_speed_modifier = 0.5

        self.basic_attack_animation_speed = self.calculate_attack_animation_speed()
        self.default_animation_speed = self.base_animation_speed

        

        attr_size = (24,24)
        # Strength icon
        self.strength_attribute_icon = pygame.transform.scale(
            pygame.image.load(resource_path('assets/icons/Strength_attribute_symbol.webp')).convert_alpha(),
            (attr_size[0], attr_size[1])
        )
        # Agility icon
        self.agility_attribute_icon = pygame.transform.scale(
            pygame.image.load(resource_path('assets/icons/Agility_attribute_symbol.webp')).convert_alpha(),
            (attr_size[0], attr_size[1])
        )
        # Intelligence icon
        self.intelligence_attribute_icon = pygame.transform.scale(
            pygame.image.load(resource_path('assets/icons/Intelligence_attribute_symbol.webp')).convert_alpha(),
            (attr_size[0], attr_size[1])
        )

        # Strength icon
        self.attack_speed_icon = pygame.transform.scale(
            pygame.image.load(resource_path('assets/icons/atk spd icon.png')).convert_alpha(),
            (attr_size[0], attr_size[1])
        )
        # Agility icon
        self.attack_time_icon = pygame.transform.scale(
            pygame.image.load(resource_path('assets/icons/atk time icon.png')).convert_alpha(),
            (attr_size[0], attr_size[1])
        )
        # Intelligence icon
        self.attack_damage_icon = pygame.transform.scale(
            pygame.image.load(resource_path('assets/icons/atk dmg icon.png')).convert_alpha(),
            (attr_size[0], attr_size[1])
        )

        
        # Base Stats
        self.max_health = 0
        self.max_mana = 0
        self.health = self.max_health
        self.mana = self.max_mana
        self.basic_attack_damage = 0

        self.max_special = MAX_SPECIAL
        self.special = 0
        self.special_active = False

        # Player Position
        self.x = 0
        self.y = 0
        self.width = 0

        #dmg
        self.atk1_cooldown = 0
        self.atk2_cooldown = 0
        self.atk3_cooldown = 0
        self.sp_cooldown = 0

        #self.damage_list = []
        #FORMULA = DESIRED DMG / TOTAL FRAME EX. dmg=25/34 == 0.6944
        self.atk1_damage = (0, 0)
        self.atk2_damage = (0, 0) # 60 total if ur in the center + the multiplier = 64
        self.atk3_damage = (0, 0)# 25+something 
        self.sp_damage = (0, 0) # (47.6, 14) = 61.6


        self.dmg_mult = 0

        self.atk1_damage = self.atk1_damage[0] + (self.atk1_damage[0] * self.dmg_mult), self.atk1_damage[1] + (self.atk1_damage[1] * self.dmg_mult)
        self.atk2_damage = self.atk2_damage[0] + (self.atk2_damage[0] * self.dmg_mult), self.atk2_damage[1] + (self.atk2_damage[1] * self.dmg_mult)
        self.atk3_damage = self.atk3_damage[0] + (self.atk3_damage[0] * self.dmg_mult), self.atk3_damage[1] + (self.atk3_damage[1] * self.dmg_mult)
        self.sp_damage = self.sp_damage[0] + (self.sp_damage[0] * self.dmg_mult), self.sp_damage[1] + (self.sp_damage[1] * self.dmg_mult)

        # Player Animation Source
        jump_ani = None
        run_ani = None
        idle_ani= None
        atk1_ani= None
        sp_ani= None
        death_ani= None

        # Player Skill Sounds Effects Source
        # self.atk1_sound = pygame.mixer.Sound(None)
        # self.atk2_sound = pygame.mixer.Sound(None)
        # self.atk3_sound = pygame.mixer.Sound(None)
        # self.sp_sound = pygame.mixer.Sound(None)
        # self.atk1_sound.set_volume(0.5)
        # self.atk2_sound.set_volume(0.1)
        # self.atk3_sound.set_volume(0.5)
        # self.sp_sound.set_volume(0.5)

        # Player Skill Animations Source
        atk1 = None
        atk2 = None
        atk3 = None
        sp = None

        # Player Skill Icons Source
        skill_1 = None
        skill_2 = None
        skill_3 = None
        skill_4 = None

        # Player Icon Rects
        self.skill_1_rect = skill_1
        self.skill_2_rect = skill_2
        self.skill_3_rect = skill_3
        self.skill_4_rect = skill_4

        # Player Attack Animations Load
        self.atk1 = atk1
        self.atk2 = atk2
        self.atk3 = atk3
        self.sp = sp

        # Player Animations Load
        self.player_basic = None
        self.player_basic_flipped = None

        self.player_jump = None
        self.player_jump_flipped = None
        self.player_idle = None
        self.player_idle_flipped = None
        self.player_run = None
        self.player_run_flipped = None
        self.player_atk1 = None
        self.player_atk1_flipped = None
        self.player_atk2 = None
        self.player_atk2_flipped = None
        self.player_atk3 = None
        self.player_atk3_flipped = None
        self.player_sp = None
        self.player_sp_flipped = None
        self.player_death = None
        self.player_death_flipped = None

        # Player Image and Rect
        self.image = None
        self.rect = None # (midbottom = (self.x_pos, self.y_pos)) if p2
        self.hitbox_rect = pygame.Rect(0, 0, 50, 50)
        
        # Player Animation States
        self.player_basic_index = 0
        self.player_basic_index_flipped = 0
        
        self.player_jump_index = 0
        self.player_jump_index_flipped = 0
        self.player_idle_index = 0
        self.player_idle_index_flipped = 0
        self.player_run_index = 0
        self.player_run_index_flipped = 0
        self.player_atk1_index = 0
        self.player_atk1_index_flipped = 0
        self.player_atk2_index = 0
        self.player_atk2_index_flipped = 0
        self.player_atk3_index = 0
        self.player_atk3_index_flipped = 0
        self.player_sp_index = 0
        self.player_sp_index_flipped = 0
        self.player_death_index = 0
        self.player_death_index_flipped = 0

        self.player_fly_index = 0
        self.player_fly_index_flipped = 0

        self.player_surf_index = 0
        self.player_surf_index_flipped = 0
        
        self.player_atk1_2nd_index = 0
        self.player_atk1_2nd_index_flipped = 0

        # Player Attacking States
        self.attacking1 = False
        self.attacking2 = False
        self.attacking3 = False
        self.sp_attacking = False
        self.basic_attacking = False

        self.basic_attacking = False

        # ...
        self.last_atk_time = 0

        # Player Position
        self.x_pos = X_POS_SPACING if self.player_type == 1 else DEFAULT_X_POS
        self.y_pos = DEFAULT_Y_POS

        # Gravity
        self.y_velocity = 0
        self.jumping = False

        # Mana Values
        self.mana_cost_list = []

        # Modify
        self.lowest_mana_cost = 0

        # Skills
        self.attacks = []

        # # Regen Rate
        # self.hp_regen_rate = DEFAULT_HEALTH_REGENERATION # Health regeneration rate per frame
        # self.mana_regen_rate = DEFAULT_MANA_REGENERATION  # Mana regeneration rate per frame

        # After Bar Reduces
        self.white_health_p1 = self.health
        self.white_mana_p1 = self.mana   

        self.white_health_p2 = self.health
        self.white_mana_p2 = self.mana   

        # Main Inheritance
        self.running = False
        self.jumping = False
        self.facing_right = True 
        self.speed = RUNNING_SPEED
        self.default_speed = self.speed
        self.running_animation_speed = RUNNING_ANIMATION_SPEED
        
        
        

        self.mana_costs = []

        self.y_velocity = 0
        self.jumping = False

        self.target = None


        skill1_name = "Skill name 1"
        skill2_name = "Skill name 2"
        skill3_name = "Skill name 3"
        skill4_name = "Skill name 4"

        self.skill_name = '@'

        self.skill_name.join([skill1_name, skill2_name, skill3_name, skill4_name])
            
        self.skill_desc = ''''''


        #Attack-------------------------------------------------------------

        basic_slash = [resource_path('assets/attacks/Basic Attack/1'), BASIC_SLASH_ANIMATION, 1]
        self.basic_slash = self.load_img_frames_tile_method(basic_slash[0], basic_slash[1], basic_slash[2], BASIC_SLASH_SIZE)
        self.basic_slash_flipped = self.load_img_frames_flipped_tile_method(basic_slash[0], basic_slash[1], basic_slash[2], BASIC_SLASH_SIZE)

        self.basic_slash_big = self.load_img_frames_tile_method(basic_slash[0], basic_slash[1], basic_slash[2], BASIC_SLASH_SIZE_BIG)
        self.basic_slash_flipped_big = self.load_img_frames_flipped_tile_method(basic_slash[0], basic_slash[1], basic_slash[2], BASIC_SLASH_SIZE_BIG)


        basic_slash2 = [resource_path('assets/attacks/Basic Attack/2'), BASIC_SLASH_ANIMATION, 1]
        self.basic_slash2 = self.load_img_frames_tile_method(basic_slash2[0], basic_slash2[1], basic_slash2[2], BASIC_SLASH_SIZE_BIG)
        self.basic_slash2_flipped = self.load_img_frames_flipped_tile_method(basic_slash2[0], basic_slash2[1], basic_slash2[2], BASIC_SLASH_SIZE_BIG)

        basic_slash3 = [resource_path('assets/attacks/Basic Attack/3 small'), 2, 1]
        self.basic_slash3 = self.load_img_frames_tile_method(basic_slash3[0], basic_slash3[1], basic_slash3[2], BASIC_SLASH_SIZE_BIG)
        self.basic_slash3_flipped = self.load_img_frames_flipped_tile_method(basic_slash3[0], basic_slash3[1], basic_slash3[2], BASIC_SLASH_SIZE_BIG)
        
        # melee
        self.basic_icon = pygame.transform.scale(pygame.image.load(resource_path('assets/icons/Blade_Dance_icon.webp')).convert_alpha(), (ICON_WIDTH / 1.5, ICON_HEIGHT / 1.5))

        # ranged
        self.basic_icon2 = pygame.transform.scale(pygame.image.load(resource_path('assets/icons/aghanims-scepter-from-dota-2-made-in-blender-v0-ew9qzvl10s2d1.webp')).convert_alpha(), (ICON_WIDTH / 1.5, ICON_HEIGHT / 1.5))  
        self.basic_icon3 = pygame.transform.scale(pygame.image.load(resource_path('assets/icons/arrow image ICON.jpg')).convert_alpha(), (ICON_WIDTH / 1.5, ICON_HEIGHT / 1.5))  
        
        self.basic_sound = _DynamicVolumeSound(
            pygame.mixer.Sound(resource_path('assets/sound effects/jump.swing-whoosh-110410.mp3')),
            scale=0.5
        )
        
        # modify in hero
        if self.player_type == 1:
            self.basic_icon_rect = self.basic_icon.get_rect(center=(BASIC_ATK_POSX, BASIC_ATK_POSY))
        if self.player_type == 2:
            self.basic_icon_rect = self.basic_icon.get_rect(center=(BASIC_ATK_POSX_END, BASIC_ATK_POSY))

        
        self.special_sound = _DynamicVolumeSound(
            pygame.mixer.Sound(resource_path(r'assets\sound effects\heart-beat-137135.mp3')),
            scale=1.0
        )

        #Attack-------------------------------------------------------------
        self.last_health = self.health
        self.last_mana = self.mana
        self.last_temp_hp = self.temp_hp
        # self.just_spawned = True
        self.damage_numbers = []

        self.damage_font = global_vars.get_font(30)  # preload font


        # for reset_all() function
        self.health_bar_p1_after =0
        self.health_bar_p2_after =0
        self.mana_bar_p1_after =0
        self.mana_bar_p2_after =0
        

        # Player Status positioning
        self.player_1_x = 101    
        self.player_1_y = 150
        self.player_2_x = 96
        self.player_2_y = 150

        # Player Movement Limitations and Settings
        self.limit_movement_left = ZERO_WIDTH
        '''Prevent player moving left.'''
        self.limit_movement_right = TOTAL_WIDTH
        '''Prevent player moving right.'''
        self.jump_force = DEFAULT_JUMP_FORCE
        '''Jump strength/force of player.'''
        # self.detect_ground = DEFAULT_Y_POS
        # '''Limit where player detects the ground at y level.'''

        self.hitbox_removed = False


        self.get_last_position = 0
        self.dash_distance_covered = 0
        self.dash_start_time = 0
        self.dash_delay_triggered = False
        self.perform_dash = False

        # to detect
        self.dashing = False

        self.DEBUG_DASH = True

        self.skill_iframes_config = {
            'attacking1': False,   
            'attacking2': False,  
            'attacking3': False,  
            'sp_attacking': False, 
            'dashing': False       
        }
        # Turns to true if iframes is on, disabling auto restore hitbox while alive.
        self.iframes_tr = False
        # show logs
        self.DEBUG_IFRAMES = False

        # Platform tracking: previous feet Y for accurate swept landing with custom gravity
        self._prev_y_pos = self.y_pos

        # Mouse skill casting state (rising-edge for skills 1-4/special, hold for basic)
        self._prev_mouse_left = False
        self._mouse_input_frame = -1
        self._cached_mouse_inputs = {
            'skill1': False, 'skill2': False, 'skill3': False,
            'skill4': False, 'basic': False, 'special': False,
        }

    
    

    # def i_frames(self):
    #     # Check for attack iframes for specific heroes and skills
    #     attack_iframe = False
    #     if self.__class__.__name__ == 'Forest_Ranger' and (self.attacking1 or self.sp_attacking):
    #         attack_iframe = True
    #     elif self.__class__.__name__ == 'Wind_Hashashin' and (self.sp_attacking):
    #         attack_iframe = True
        
    #     if self.dashing or attack_iframe:
    #         if not self.hitbox_removed:
    #             self.prev_hitbox_size = self.hitbox_rect.size
    #             self.hitbox_rect.size = (0, 0)
    #             self.hitbox_removed = True
    #     else:
    #         if self.hitbox_removed:
    #             self.hitbox_rect.size = self.prev_hitbox_size
    #             self.hitbox_removed = False




    def trigger_dash(self, attacking:str, speed:int, max_distance:int, delay:int=0, facing:bool=True, reverse:bool=False, forced:tuple[bool | str]=(False, 'left')):
        """Handles dash movement when dash is activated.

        NOTE: Make sure you animate the animation first before calling the trigger_dash, or else the max_distance will not work.
        ex.\n
        if self.attacking1:\n
            self.atk1_animation()\n
            self.trigger_dash()\n

        Guide:
            attacking                      - Pass the attacking to disable when max distance is reached.
            speed, max_distance            - Provide the speed and max_distance of the dash.
            delay                          - If delay is provided, set the duration for the delay
            facing                         - Hero dashes the direction its facing.
            forced                         - If forced is provided, choose direction as tuple.
        """
        current_time = pygame.time.get_ticks()
        self.running = False

        nc = global_vars.active_net_client
        is_lan_p2_opponent = (
            nc is not None and nc.phase == 'playing'
            and nc.my_player_type == 2 and getattr(self, 'player_type', None) == 1
        )

        if self.get_last_position == 0 and not self.dash_delay_triggered:
            self.get_last_position = self.x_pos
            self.dash_start_time = pygame.time.get_ticks()

        if not self.dash_delay_triggered:
            if current_time - self.dash_start_time < delay:
                return
            else:
                self.dash_delay_triggered = True
        else:
            if is_lan_p2_opponent:
                # Host owns P1's dash position and attacking termination flag.
                self.dashing = True
                return
            get_current_position = self.x_pos
            self.dash_distance_covered = abs(get_current_position - self.get_last_position)
            if self.dash_distance_covered >= max_distance:
                self.get_last_position = 0
                self.dash_start_time = 0
                self.dash_delay_triggered = False
                self.dash_distance_covered = 0
                self.dashing = False
                self.reset_dash()
                setattr(self, attacking, False)
                return
            else:
                self.dashing = True
                if facing:
                    self.x_pos += (speed if self.facing_right else -speed)
                elif forced[0]:
                    self.x_pos += (-speed if forced[1] == 'left' else speed)
            # print(dash_distance_covered >= max_distance, 'vro')
            # print(self.get_last_position, get_current_position, dash_distance_covered)

    def reset_dash(self):
        self.dashing = False
        self.get_last_position = 0
        self.dash_start_time = 0
        self.dash_delay_triggered = False
        self.dash_distance_covered = 0
        # Reset animation indices when dash ends
        # self.player_atk1_index = 0
        # self.player_atk1_index_flipped = 0


    # def trigger_dash(
    #     self,
    #     attacking: str,
    #     speed: int,
    #     max_distance: int,
    #     delay: int = 0,
    #     facing: bool = True,
    #     forced: tuple[bool | str] = (False, 'left')
    # ):
    #     current_time = pygame.time.get_ticks()
    #     self.running = False

    #     if self.DEBUG_DASH:
    #         print("\n--- DASH UPDATE ---")
    #         print(f"time={current_time}  x_pos={self.x_pos}")

    #     # Dash start
    #     if self.get_last_position == 0:
    #         self.get_last_position = self.x_pos
    #         self.dash_start_time = current_time

    #         if self.DEBUG_DASH:
    #             print("DASH START")
    #             print(f"  start_pos={self.get_last_position}")
    #             print(f"  facing_right={self.facing_right}")

    #     # Delay phase
    #     if not self.dash_delay_triggered:
    #         elapsed = current_time - self.dash_start_time

    #         if self.DEBUG_DASH:
    #             print("DASH DELAY")
    #             print(f"  elapsed={elapsed} / delay={delay}")

    #         if elapsed < delay:
    #             return
    #         else:
    #             self.dash_delay_triggered = True
    #             if self.DEBUG_DASH:
    #                 print("DELAY FINISHED → DASH ACTIVE")

    #     # Dash movement phase
    #     else:
    #         get_current_position = self.x_pos
    #         self.dash_distance_covered = abs(
    #             get_current_position - self.get_last_position
    #         )

    #         if self.DEBUG_DASH:
    #             print("DASH MOVING")
    #             print(f"  current_pos={get_current_position}")
    #             print(f"  start_pos={self.get_last_position}")
    #             print(f"  distance={self.dash_distance_covered} / {max_distance}")

    #         # Dash end
    #         if self.dash_distance_covered >= max_distance:
    #             if self.DEBUG_DASH:
    #                 print("DASH END")

    #             self.get_last_position = 0
    #             self.dash_start_time = 0
    #             self.dash_delay_triggered = False
    #             self.dash_distance_covered = 0
    #             setattr(self, attacking, False)
    #             return

    #         # Dash movement
    #         if facing:
    #             move = speed if self.facing_right else -speed
    #         elif forced[0]:
    #             move = -speed if forced[1] == 'left' else speed
    #         else:
    #             move = 0

    #         self.x_pos += move

    #         if self.DEBUG_DASH:
    #             print(f"  MOVE={move} → new_x={self.x_pos}")


    def display_damage(self, damage, interval=30, color=(255, 0, 0), size=None, health_modify=False, mana_modify=False, is_crit=False):
        if not hasattr(self, 'rect'):
            return  # Safety check
        # Don't show healing text if player is already at max health or at the start of the game
        if not hasattr(self, "spawn_time") or pygame.time.get_ticks() - self.spawn_time < 50:
            return
        
        if health_modify:
            if self.health >= self.max_health:
                return
        if mana_modify:
            if self.mana >= self.max_mana:
                return
        # Don't show healing text if player is already at max health
        # Color (0,255,0) is used for heal display elsewhere
        
        if color == cyan2 and self.mana >= self.max_mana:
            return
        if color == gold and self.special >= self.max_special:
            return
        # if self.health > self.max_health: # don't show hp dmg when  game starts
        #     return

        # Random offset so numbers don’t overlap each other
        offset_x = random.randint(-20, 20)
        
        # Offset Y based on damage (higher damage = higher text)
        if damage > 20:
            offset_y = random.randint(90,100)
        elif damage > 10:
            offset_y = random.randint(70, 80)
        elif damage > 5:
            offset_y = random.randint(50, 60)
        else:
            offset_y = random.randint(10, 20)

        x = self.hitbox_rect.centerx + offset_x
        y = self.hitbox_rect.top - offset_y

        # Font size 
        if size is None:
            if damage > 20:
                size = size or (30 + int(damage))  # Big damage just adds to base size
            elif damage > 5:
                size = size or int(20 + damage * 2)  # Medium scaling
            else:
                size = size or int(20 + damage * 3)  # Small damage gets boosted 

        font = global_vars.get_font(size)

        # Format floating numbers cleanly
        if isinstance(damage, float):
            display_text = f"{damage:.1f}".rstrip('0').rstrip('.')  # E.g., 0.33 or 1.2
        elif abs(damage) < 0.001:
            display_text = "0"
        else:
            display_text = str(damage)

        self.damage_numbers.append({
            'text': display_text,
            'x': x,
            'y': y,
            'alpha': 255,
            'interval': interval,
            'color': color,
            'font': font,
            'is_crit': bool(is_crit),
        })

       

    def update_damage_numbers(self, screen):
         # if getattr(self, "just_spawned", False):
        #         self.last_health = self.health
        #         self.just_spawned = False
        #         return
        if not hasattr(self, "spawn_time"):
            self.spawn_time = pygame.time.get_ticks()

        for dmg in self.damage_numbers[:]:
            # # Skip rendering and remove healing text if health is already at max
            dmg['y'] -= 1  # Move the text upward
            fade_amount = int(255 / dmg['interval'])
            dmg['alpha'] = max(0, dmg['alpha'] - fade_amount)

            if dmg['alpha'] <= 0:
                self.damage_numbers.remove(dmg)
                continue

            surf = dmg['font'].render(str(dmg['text']), TEXT_ANTI_ALIASING, dmg['color'])
            surf.set_alpha(dmg['alpha'])
            text_x = dmg['x'] - surf.get_width() // 2
            text_y = dmg['y']
            if dmg.get('is_crit'):
                c_icon = get_crit_lightning_icon(surf.get_height())
                if c_icon is not None:
                    c_icon.set_alpha(dmg['alpha'])
                    ix = text_x - c_icon.get_width() - 2
                    iy = text_y + (surf.get_height() - c_icon.get_height()) // 2
                    screen.blit(c_icon, (ix, iy))
            screen.blit(surf, (text_x, text_y))


    def detect_and_display_damage(self, interval=30):
        # This function only for health, check other call for display_damage()
        # print(self.health, self.last_health, 'ahah')
        # print(self.health >= self.max_health)
        # if self.temp_hp > 0:
        #     delta = self.temp_hp - self.last_health
        # else:
        delta = self.health - self.last_health
        hp_crit = bool(getattr(self, '_hp_crit_popup', False))
        self._hp_crit_popup = False

        # print(delta)
        if delta < 0:
            self.display_damage(-delta, interval=interval, health_modify=True, is_crit=hp_crit)  # Normal damage (red)
        elif delta > max(self.health_regen, self.get_effective_health_regen()) * 10:  # Only show healing if it's significant (not just natural regen)
            self.display_damage(delta, interval=interval, color=(0, 255, 0), health_modify=True)  # Green heal
        # On P2 in LAN, take_damage() is skipped so temp_hp & barrier absorb/gain popups are rendered via snapshot deltas.
        nc = global_vars.active_net_client
        if nc is not None and nc.my_player_type == 2 and not self.is_dead():
            prev_temp = getattr(self, 'last_temp_hp', self.temp_hp)
            if self.temp_hp < prev_temp - 0.05:
                self.display_damage(prev_temp - self.temp_hp, interval=interval, health_modify=True)
            elif self.temp_hp > prev_temp + 2.5:
                self.display_damage(self.temp_hp - prev_temp, color=gold, size=25)
            prev_pb = getattr(self, 'last_physical_barrier', self.physical_barrier)
            if self.physical_barrier < prev_pb - 0.05:
                self.display_damage(prev_pb - self.physical_barrier, interval=interval, health_modify=True)
            elif self.physical_barrier > prev_pb + 0.5:
                self.display_damage(self.physical_barrier - prev_pb, color=(235, 85, 110), size=25)
            prev_sb = getattr(self, 'last_spell_barrier', self.spell_barrier)
            if self.spell_barrier < prev_sb - 0.05:
                self.display_damage(prev_sb - self.spell_barrier, interval=interval, health_modify=True)
            elif self.spell_barrier > prev_sb + 0.5:
                self.display_damage(self.spell_barrier - prev_sb, color=(90, 175, 255), size=25)
        self.last_health = self.health
        self.last_temp_hp = self.temp_hp
        self.last_physical_barrier = self.physical_barrier
        self.last_spell_barrier = self.spell_barrier

    def detect_and_display_mana(self, interval=30):
        # This function only for health, check other call for display_damage()
        # print(self.health, self.last_health, 'ahah')
        # print(self.health >= self.max_health)
        delta = self.mana - self.last_mana
        # print(delta)
        if delta < 0:
            pass # Do nothing if mana consumed (annoying display)
        elif delta > self.mana_regen*10:  # Only show healing if it's significant (not just natural regen)
            self.display_damage(delta, interval=interval, color=cyan2, mana_modify=True)  # Green heal
        self.last_mana = self.mana

    # def detect_and_display_temp_hp(self, interval=30):
    #     # This function only for health, check other call for display_damage()
    #     # print(self.health, self.last_health, 'ahah')
    #     # print(self.health >= self.max_health)
    #     delta = self.mana - self.last_mana
    #     # print(delta)
    #     if delta < 0:
    #         pass # Do nothing if mana consumed (annoying display)
    #     elif delta > DEFAULT_MANA_REGENERATION*10:  # Only show healing if it's significant (not just natural regen)
    #         self.display_damage(delta, interval=interval, color=cyan2, mana_modify=True)  # Green heal
    #     self.last_mana = self.mana


            
    def get_body_center(self):
        """Return the centralized body/hitbox center (cx, cy), immune to sprite canvas height and i-frame hitbox removal."""
        hb_h = self.hitbox_rect.height
        if hb_h <= 0:
            prev = getattr(self, 'prev_hitbox_size', None)
            hb_h = prev[1] if prev and prev[1] > 0 else 90
        return (int(self.x_pos), int(self.y_pos - hb_h * 0.5))

    def update_hitbox(self):
        # Ground-aligned hitbox centered horizontally on x_pos and resting cleanly on y_pos
        self.hitbox_rect.midbottom = (round(self.x_pos), round(self.y_pos))

    def draw_hitbox(self, screen):
        pygame.draw.rect(screen, (255, 0, 0), self.hitbox_rect, 2)  # Red outline for debugging

    def display_items(self):
        pass

    def apply_stat_regen_rates(self, rate, stat):
        '''Called by apply_item_bonuses() after the stats(str,int, agi) is done calculated.'''
        return rate * stat
    
    def calculate_regen(self, base_regen=None, rate=0, stat=0, basic_attack=False):
        '''CALCULATES BOTH REGEN AND ATTACK DAMAGE! (sorry)

        - If base regen is None, applies the base_regen for the hero. (startup calculation)
        - Leave blank if only apply the rate and stat.(for adding item bonuses)

        For calculating the attack damage, make the basic_attack True so it doesn't divide into fps (will use actual value)
        
        base_attack_damage + agility * agi_mult : is the attack damage '''
        if base_regen is not None:
            if basic_attack: # don't divide into fps (actual value)
                return base_regen + self.apply_stat_regen_rates(rate, stat)
            else: # for hp and mana
                return self.regen_per_second(base_regen + self.apply_stat_regen_rates(rate, stat))
        else:# only for adding bonuses (doesn't use base_regen) 
            if basic_attack:  # don't divide into fps (actual value)
                return self.apply_stat_regen_rates(rate, stat)
            else: # for hp and mana
                return self.regen_per_second(self.apply_stat_regen_rates(rate, stat))

    def _scale_spell_power(self, mult: float) -> None:
        """Scale all hero skill damages/heals, DoTs/burns, and tooltip values by (1 + spell_power)."""
        if mult == 1.0:
            return

        def _scale_val(v):
            if isinstance(v, tuple):
                return tuple(x * mult for x in v)
            return v * mult

        skill_attrs = (
            'atk1_damage', 'atk2_damage', 'atk3_damage', 'sp_damage',
            'atk1_damage_2nd', 'atk2_damage_2nd', 'atk3_damage_2nd',
            'sp_damage_2nd', 'sp_damage_3rd',
            'sp_atk1_damage', 'sp_atk2_damage', 'sp_atk3_damage', 'sp_atk4_damage',
            'sp_atk1_damage_2nd', 'sp_atk2_damage_2nd', 'sp_atk2_damage_3rd',
            'sp_atk3_damage_2nd', 'sp_atk4_damage_2nd',
            'special_sp_damage1', 'special_sp_damage2',
            'burn_damage', 'basic_attack_burn_damage',
            'atk1_burn_damage', 'atk2_burn_damage', 'atk3_burn_damage', 'atk4_burn_damage',
        )
        for attr in skill_attrs:
            if hasattr(self, attr):
                setattr(self, attr, _scale_val(getattr(self, attr)))

        skill_count = min(4, len(self.attacks), len(self.attacks_special))
        for i in range(skill_count):
            self.attacks[i].damage = round(self.attacks[i].damage * mult, 2)
            self.attacks_special[i].damage = round(self.attacks_special[i].damage * mult, 2)
            self.attacks[i].mana_refund = round(self.attacks[i].mana_refund * mult, 2)
            self.attacks_special[i].mana_refund = round(self.attacks_special[i].mana_refund * mult, 2)

    def apply_item_bonuses(self):
        '''Apply item bonuses in deterministic pipeline order:
        Base -> Primary Flat -> Primary % -> Delta-derived -> Derived Flat -> Derived % -> Caps & Sync.
        '''
        bonuses = {typ: 0.0 for typ in set(t for item in self.items for t in item.bonus_type)}
        for item in self.items:
            for typ, val in item.info.items():
                bonuses[typ] += val

        is_campaign = bool(getattr(self, 'is_campaign', False))
        # Snapshot true pre-item base attributes once for live hero tooltip breakdowns
        if not hasattr(self, '_base_strength'):
            self._base_strength = float(self.strength)
            self._base_intelligence = float(self.intelligence)
            self._base_agility = float(self.agility)
            self._base_speed = float(getattr(self, 'default_speed', self.speed))
        prev_max_health = self.max_health
        prev_max_mana = self.max_mana
        was_full_hp = abs(self.health - prev_max_health) < 1e-6
        was_full_mana = abs(self.mana - prev_max_mana) < 1e-6

        # ── Stage 1: Primary Flat ───────────────────────────────────────────
        all_flat = bonuses.get('all_stats_flat', 0.0)
        d_str_flat = all_flat + bonuses.get('str_flat', 0.0)
        d_int_flat = all_flat + bonuses.get('int_flat', 0.0)
        d_agi_flat = all_flat + bonuses.get('agi_flat', 0.0)

        self.strength += d_str_flat
        self.intelligence += d_int_flat
        self.agility += d_agi_flat

        # ── Stage 2: Primary Percentage ─────────────────────────────────────
        all_per = bonuses.get('all_stats_per', 0.0)
        d_str_per = self.strength * (all_per + bonuses.get('str_per', 0.0))
        d_int_per = self.intelligence * (all_per + bonuses.get('int_per', 0.0))
        d_agi_per = self.agility * (all_per + bonuses.get('agi_per', 0.0))

        self.strength += d_str_per
        self.intelligence += d_int_per
        self.agility += d_agi_per

        # ── Stage 3: Delta Derived Updates (never overwrite hero bonuses) ───
        d_str_total = d_str_flat + d_str_per
        d_int_total = d_int_flat + d_int_per
        d_agi_total = d_agi_flat + d_agi_per

        if d_str_total != 0.0:
            self.max_health += d_str_total * self.str_mult
            self.health_regen += self.calculate_regen(rate=self.hp_regen_per_str, stat=d_str_total)
        if d_int_total != 0.0:
            self.max_mana += d_int_total * self.int_mult
            self.mana_regen += self.calculate_regen(rate=self.mana_regen_per_int, stat=d_int_total)
        if d_agi_total != 0.0:
            self.basic_attack_damage += d_agi_total * self.agi_mult

        # Snapshot attribute-derived pools BEFORE flat/% health, mana, and attack items
        self._str_derived_max_health = float(self.max_health)
        self._int_derived_max_mana = float(self.max_mana)
        self._agi_derived_atk_dmg = float(self.basic_attack_damage)
        self._item_hp_flat = float(bonuses.get('hp_flat', 0.0))
        self._item_mana_flat = float(bonuses.get('mana_flat', 0.0))
        self._item_atk_flat = float(bonuses.get('atk_flat', 0.0))
        self._item_hp_per = float(bonuses.get('hp_per', 0.0))
        self._item_mana_per = float(bonuses.get('mana_per', 0.0))
        self._item_atk_per = float(bonuses.get('atk_per', 0.0))

        # ── Stage 4: Derived Flat ───────────────────────────────────────────
        self.max_health += bonuses.get('hp_flat', 0.0)
        self.max_mana += bonuses.get('mana_flat', 0.0)
        self.basic_attack_damage += bonuses.get('atk_flat', 0.0)
        if 'hp_regen_flat' in bonuses:
            self.health_regen += self.regen_per_second(bonuses['hp_regen_flat'])
        if 'mana_regen_flat' in bonuses:
            self.mana_regen += self.regen_per_second(bonuses['mana_regen_flat'])
        if 'atk_speed_flat' in bonuses:
            self.bonus_attack_speed_flat += bonuses['atk_speed_flat']
        if 'move_speed_flat' in bonuses:
            ms_flat = bonuses['move_speed_flat']
            self.move_speed_flat += ms_flat
            self.speed += ms_flat

        if 'mana_burn_flat' in bonuses:
            self.mana_burn_flat[0] += bonuses['mana_burn_flat']
        if 'mana_burn_flat_dmg_per' in bonuses:
            self.mana_burn_flat[1] += bonuses['mana_burn_flat_dmg_per']

        if 'extra_temp_hp' in bonuses:
            self.temp_hp += bonuses['extra_temp_hp']
            self.banner_static_temp_hp += bonuses['extra_temp_hp']
            self.max_temp_hp = self.temp_hp
        if 'banner_temp_hp' in bonuses:
            b_val = bonuses['banner_temp_hp']
            self.banner_temp_hp_cap += b_val
            self.banner_temp_hp += b_val
            self.temp_hp += b_val
            self.max_temp_hp = self.temp_hp
            best_reg_rate = 0.0
            best_delay = None
            for _it in self.items:
                if 'banner_temp_hp' in getattr(_it, 'bonus_type', ()):
                    rd = getattr(_it, 'raw_data', None) or {}
                    base_delay = float(rd.get('banner_ooc_delay', getattr(_it, 'cooldown', 5.0) or 5.0))
                    base_rate = float(rd.get('banner_regen_rate', 2.0))
                    _it.last_used = -float(getattr(_it, 'cooldown', base_delay) or base_delay)
                    reg_mult = float(getattr(_it, 'forge_banner_regen_mult', 1.0) or 1.0)
                    best_reg_rate = max(best_reg_rate, base_rate * reg_mult)
                    fd = getattr(_it, 'forge_banner_delay', None)
                    eff_delay = float(fd) if fd is not None else base_delay
                    best_delay = eff_delay if best_delay is None else min(best_delay, eff_delay)
            self.banner_regen_rate = round(best_reg_rate if best_reg_rate > 0.0 else 2.0, 3)
            self.banner_ooc_delay = best_delay if best_delay is not None else 5.0
        if 'temp_hp_increase' in bonuses:
            w_cap_total = 0.0
            for _it in self.items:
                if 'temp_hp_increase' in getattr(_it, 'bonus_type', ()):
                    rd = getattr(_it, 'raw_data', None) or {}
                    base_cap = float(rd.get('shield_cap', 30.0))
                    w_cap_total += base_cap * float(getattr(_it, 'forge_shield_cap_mult', 1.0) or 1.0)
            if w_cap_total > 0.0:
                self.wrench_temp_hp_cap = round(w_cap_total, 2)
        if 'spell_barrier_flat' in bonuses:
            self.static_spell_barrier += bonuses['spell_barrier_flat']
            self.spell_barrier += bonuses['spell_barrier_flat']
            self.max_spell_barrier += bonuses['spell_barrier_flat']
        if 'physical_barrier_flat' in bonuses:
            self.static_physical_barrier += bonuses['physical_barrier_flat']
            self.physical_barrier += bonuses['physical_barrier_flat']
            self.max_physical_barrier += bonuses['physical_barrier_flat']
        if 'spell_barrier_increase' in bonuses:
            orb_cap_sum = 0.0
            for _it in self.items:
                if 'spell_barrier_increase' in getattr(_it, 'bonus_type', ()):
                    rd = getattr(_it, 'raw_data', None) or {}
                    base_cap = float(rd.get('barrier_cap', 30.0))
                    orb_cap_sum += base_cap * float(getattr(_it, 'forge_barrier_cap_mult', 1.0) or 1.0)
            self.arcane_orb_cap += max(30.0, orb_cap_sum)
            self.max_spell_barrier = self.static_spell_barrier + self.arcane_orb_cap
        if 'physical_barrier_increase' in bonuses:
            orb_cap_sum = 0.0
            for _it in self.items:
                if 'physical_barrier_increase' in getattr(_it, 'bonus_type', ()):
                    rd = getattr(_it, 'raw_data', None) or {}
                    base_cap = float(rd.get('barrier_cap', 30.0))
                    orb_cap_sum += base_cap * float(getattr(_it, 'forge_barrier_cap_mult', 1.0) or 1.0)
            self.crimson_orb_cap += max(30.0, orb_cap_sum)
            self.max_physical_barrier = self.static_physical_barrier + self.crimson_orb_cap

        # ── Stage 5: Derived Percentage & Combat Modifiers ──────────────────
        if 'hp_per' in bonuses:
            self.max_health = max(1.0, self.max_health * (1.0 + bonuses['hp_per']))
        if 'mana_per' in bonuses:
            self.max_mana = max(1.0, self.max_mana * (1.0 + bonuses['mana_per']))
        if 'atk_per' in bonuses:
            self.basic_attack_damage = max(0.0, self.basic_attack_damage * (1.0 + bonuses['atk_per']))
        if 'hp_regen_per' in bonuses:
            self.health_regen *= (1.0 + bonuses['hp_regen_per'])
        if 'mana_regen_per' in bonuses:
            self.mana_regen *= (1.0 + bonuses['mana_regen_per'])
        if 'move_speed_per' in bonuses:
            ms_per = bonuses['move_speed_per']
            self.speed *= (1.0 + ms_per)
            self.running_animation_speed += 10 * ms_per
        if 'atk_speed_per' in bonuses:
            self.bonus_attack_speed_per += bonuses['atk_speed_per']

        if 'mana_burn_per' in bonuses:
            self.mana_burn_per[0] += bonuses['mana_burn_per']
        if 'mana_burn_per_dmg' in bonuses:
            self.mana_burn_per[1] += bonuses['mana_burn_per_dmg']

        self.lifesteal += bonuses.get('lifesteal_per', 0.0)
        self.spell_lifesteal += bonuses.get('spell_lifesteal_per', 0.0)
        self.health_cost += bonuses.get('health_cost_per', 0.0)
        self.damage_increase += bonuses.get('dmg_increase_per', 0.0)
        self.special_increase += bonuses.get('sp_increase_per', 0.0)
        self.special_duration_per += bonuses.get('sp_duration_per', 0.0)
        self.mana_refund += bonuses.get('mana_refund_per', 0.0)
        self.crit_chance += bonuses.get('crit_chance_per', 0.0)
        self.crit_damage += bonuses.get('crit_dmg_per', 0.0)
        self.damage_return += bonuses.get('dmg_return_per', 0.0)
        self.outgoing_damage_per += bonuses.get('outgoing_damage_per', 0.0)
        self.heal_received_per += bonuses.get('heal_received_per', 0.0)
        self.mana_restore_per += bonuses.get('mana_restore_per', 0.0)
        self.dr_pierce_per += bonuses.get('dr_pierce_per', 0.0)

        # Spell Power (uncapped; accepts both spell_power_per and legacy spell_dmg_per)
        sp_bonus = bonuses.get('spell_power_per', 0.0) + bonuses.get('spell_dmg_per', 0.0)
        if sp_bonus != 0.0:
            self.spell_power += sp_bonus
            self._scale_spell_power(1.0 + sp_bonus)

        # Counterplay passives
        if 'grievous_wounds' in bonuses:
            self.has_venom_vial = True
            self.grievous_wounds_apply = max(self.grievous_wounds_apply, bonuses['grievous_wounds'])
        if 'venom_dps' in bonuses:
            self.venom_vial_dps += bonuses['venom_dps']
        if 'shatter_cleaver' in bonuses:
            self.shatter_cleaver_shielded += bonuses['shatter_cleaver']
        if 'shatter_cleaver_base' in bonuses:
            self.shatter_cleaver_unshielded += bonuses['shatter_cleaver_base']
        if 'disable_guard' in bonuses:
            self.has_iron_bulwark = True
            for _it in self.items:
                if 'disable_guard' in getattr(_it, 'bonus_type', ()):
                    rd = getattr(_it, 'raw_data', None) or {}
                    if isinstance(rd.get('disable_guard_dr'), dict):
                        self.iron_bulwark_dr_tiers = dict(rd['disable_guard_dr'])
        if 'unbound_shackle' in bonuses:
            self.has_unbound_shackle = True
            self.unbound_shackle_duration = max(self.unbound_shackle_duration, bonuses['unbound_shackle'])
        if 'max_hp_on_hit' in bonuses:
            self.titans_fang_pct += bonuses['max_hp_on_hit']
            tf_cap = 5.0
            for _it in self.items:
                if 'max_hp_on_hit' in getattr(_it, 'bonus_type', ()):
                    fc = getattr(_it, 'forge_titans_boss_cap', None)
                    if fc is not None:
                        tf_cap = max(tf_cap, float(fc))
            self.titans_fang_boss_cap = tf_cap
        if 'execute_basic_atk' in bonuses:
            self.mercy_flintlock_max += bonuses['execute_basic_atk']
            for _it in self.items:
                if 'execute_basic_atk' in getattr(_it, 'bonus_type', ()):
                    rd = getattr(_it, 'raw_data', None) or {}
                    if 'flintlock_min_mod' in rd:
                        self.mercy_flintlock_min = float(rd['flintlock_min_mod'])
                    if 'flintlock_min_hp' in rd:
                        self.mercy_flintlock_min_hp = float(rd['flintlock_min_hp'])
                    if 'flintlock_max_hp' in rd:
                        self.mercy_flintlock_max_hp = float(rd['flintlock_max_hp'])

        # ── Stage 6: Reduction Caps & Derived Engine Sync ───────────────────
        self.bind_skill_hero_refs()
        skill_count = min(4, len(self.attacks), len(self.attacks_special))

        camp_caps = {}
        if is_campaign:
            try:
                from campaign_upgrades import get_campaign_caps
                camp_caps = get_campaign_caps()
            except Exception:
                camp_caps = {}
        raw_camp_dr = camp_caps.get('dmg_reduce_per', CAMPAIGN_MAX_DAMAGE_REDUCTION) if is_campaign else None
        raw_camp_cdr = camp_caps.get('cd_reduce_per', None) if is_campaign else None
        raw_camp_mcr = camp_caps.get('mana_reduce_per', None) if is_campaign else None
        camp_dr_cap = float(raw_camp_dr) if raw_camp_dr is not None else None
        camp_cdr_cap = float(raw_camp_cdr) if raw_camp_cdr is not None else None
        camp_mcr_cap = float(raw_camp_mcr) if raw_camp_mcr is not None else None

        # Mana Cost Reduction: uncapped (only clamped <= 1.0 so mana cost never goes negative)
        raw_mcr = bonuses.get('mana_reduce_per', 0.0)
        if raw_mcr > 0.0:
            mcr_limit = camp_mcr_cap if is_campaign else PVP_MAX_MANA_REDUCE
            eff_mcr = min(raw_mcr, float(mcr_limit)) if mcr_limit is not None else raw_mcr
            eff_mcr = max(0.0, min(1.0, eff_mcr))
            self.mana_reduce_effective = eff_mcr
            for i in range(skill_count):
                self.attacks[i].mana_cost = int(round(self.attacks[i].mana_cost * (1.0 - eff_mcr)))
                self.attacks_special[i].mana_cost = int(round(self.attacks_special[i].mana_cost * (1.0 - eff_mcr)))

        # Cooldown Reduction: uncapped (only clamped <= 1.0 so cooldown never goes negative)
        raw_cdr = bonuses.get('cd_reduce_per', 0.0)
        if raw_cdr > 0.0:
            cdr_limit = camp_cdr_cap if is_campaign else PVP_MAX_CD_REDUCE
            eff_cdr = min(raw_cdr, float(cdr_limit)) if cdr_limit is not None else raw_cdr
            eff_cdr = max(0.0, min(1.0, eff_cdr))
            self.cd_reduce_effective = eff_cdr
            for i in range(skill_count):
                self.attacks[i].cooldown = int(round(self.attacks[i].cooldown * (1.0 - eff_cdr)))
                self.attacks_special[i].cooldown = int(round(self.attacks_special[i].cooldown * (1.0 - eff_cdr)))

        # Damage Reduction / Armor / Magic Resist: NO soft cap, hard-capped at 40% in PvP (85% in Campaign)
        dr_limit = camp_dr_cap if is_campaign else PVP_MAX_DAMAGE_REDUCTION
        self.damage_reduce = max(0.0, self.damage_reduce + bonuses.get('dmg_reduce_per', 0.0))
        if dr_limit is not None:
            self.damage_reduce = min(self.damage_reduce, dr_limit)

        self._item_armor_per = float(bonuses.get('armor_per', 0.0))
        self._item_magic_resist_per = float(bonuses.get('magic_resist_per', 0.0))
        self.recalculate_resistances(dr_limit=dr_limit)

        if is_campaign:
            if camp_caps.get('crit_chance_per') is not None:
                self.crit_chance = min(float(camp_caps['crit_chance_per']), self.crit_chance)
            if camp_caps.get('crit_dmg_per') is not None:
                self.crit_damage = min(float(camp_caps['crit_dmg_per']), self.crit_damage)
            if camp_caps.get('lifesteal_per') is not None:
                self.lifesteal = min(float(camp_caps['lifesteal_per']), self.lifesteal)
            if camp_caps.get('spell_lifesteal_per') is not None:
                self.spell_lifesteal = min(float(camp_caps['spell_lifesteal_per']), self.spell_lifesteal)

        self.speed = max(0.5, self.speed)
        self.default_speed = self.speed

        self.attack_speed = self.calculate_effective_as()
        self.basic_attack_cooldown = max(0.2, self.calculate_basic_attack_interval())
        self.basic_attack_animation_speed = max(20, self.calculate_attack_animation_speed())
        if len(self.attacks) > 4:
            self.attacks[4].cooldown = self.basic_attack_cooldown
        if len(self.attacks_special) > 4:
            self.attacks_special[4].cooldown = self.basic_attack_cooldown

        # Sync health / mana safely after max changes
        self.health = self.max_health if was_full_hp else min(self.health, self.max_health)
        self.mana = self.max_mana if was_full_mana else min(self.mana, self.max_mana)
        self.last_health = self.health
        self.last_mana = self.mana
        self.last_temp_hp = self.temp_hp
        self.white_health_p1 = self.health
        self.white_health_p2 = self.health
        self.white_mana_p1 = self.mana
        self.white_mana_p2 = self.mana

        # Sync hero-specific derived attributes
        if hasattr(self, 'arrow_stuck_damage'):
            self.arrow_stuck_damage = (self.basic_attack_damage * 0.3) - 0.05
        if hasattr(self, 'base_max_mana'):
            self.base_max_mana = self.max_mana
        if hasattr(self, 'special_bonus_mana'):
            self.special_bonus_mana = self.max_mana + 60

        self.last_health_regen = self.health_regen
        self.get_current_atk_speed = self.basic_attack_animation_speed
        
    def get_atk_speed(self): # pls dont change this variable
        return self.get_current_atk_speed # im tired debugging
     

        # print(self.basic_attack_damage)

        # self.max_health = self.strength * self.str_mult
        # self.health = self.max_health
        # self.max_mana = self.intelligence * self.int_mult
        # self.mana = self.max_mana
        # self.basic_attack_damage = self.agility * self.agi_mult

    # def apply_item_bonuses(self):
    #     for item in self.items:
    #         for bonus_type, bonus_value in zip(item.bonus_type, item.bonus_value):
    #             if bonus_type == "hp":  # Percentage-based health bonus
    #                 self.max_health += self.max_health * bonus_value
    #                 self.health = self.max_health  # Update current health to match max health
    #             elif bonus_type == "hp_flat":  # Flat health bonus
    #                 self.max_health += bonus_value
    #                 self.health = self.max_health
    #             elif bonus_type == "mana":  # Percentage-based mana bonus
    #                 self.max_mana += self.max_mana * bonus_value
    #                 self.mana = self.max_mana  # Update current mana to match max mana
    #             elif bonus_type == "mana_flat":  # Flat mana bonus
    #                 self.max_mana += bonus_value
    #                 self.mana = self.max_mana
    #             elif bonus_type == "atk":  # Percentage-based attack bonus
    #                 self.basic_attack_damage += self.basic_attack_damage * bonus_value
    #             elif bonus_type == "atk_flat":  # Flat attack bonus
    #                 self.basic_attack_damage += bonus_value

    # Documentation

        # # First, gather primary stat bonuses
        # str_bonus = 0
        # int_bonus = 0
        # agi_bonus = 0

        # # First pass: apply percentage and flat bonuses to primary stats
        # for item in self.items:
        #     for bonus_type, bonus_value in zip(item.bonus_type, item.bonus_value):
        #         if bonus_type == "str":
        #             str_bonus += self.strength * bonus_value
        #         elif bonus_type == "str_flat":
        #             str_bonus += bonus_value
        #         elif bonus_type == "int":
        #             int_bonus += self.intelligence * bonus_value
        #         elif bonus_type == "int_flat":
        #             int_bonus += bonus_value
        #         elif bonus_type == "agi":
        #             agi_bonus += self.agility * bonus_value
        #         elif bonus_type == "agi_flat":
        #             agi_bonus += bonus_value

        # # Apply stat bonuses
        # self.strength += str_bonus
        # self.intelligence += int_bonus
        # self.agility += agi_bonus

        # # Recalculate derived stats based on new primary stats
        # self.max_health = self.strength * self.str_mult
        # self.max_mana = self.intelligence * self.int_mult
        # self.basic_attack_damage = self.agility * self.agi_mult
        # self.health = self.max_health
        # self.mana = self.max_mana

        # # Second pass: apply derived stat bonuses
        # for item in self.items:
        #     for bonus_type, bonus_value in zip(item.bonus_type, item.bonus_value):
        #         if bonus_type == "hp":
        #             self.max_health += self.max_health * bonus_value
        #             self.health = self.max_health
        #         elif bonus_type == "hp_flat":
        #             self.max_health += bonus_value
        #             self.health = self.max_health
        #         elif bonus_type == "mana":
        #             self.max_mana += self.max_mana * bonus_value
        #             self.mana = self.max_mana
        #         elif bonus_type == "mana_flat":
        #             self.max_mana += bonus_value
        #             self.mana = self.max_mana
        #         elif bonus_type == "atk":
        #             self.basic_attack_damage += self.basic_attack_damage * bonus_value
        #         elif bonus_type == "atk_flat":
        #             self.basic_attack_damage += bonus_value

    r'''
    Image Loading Function Reference
    Each function loads a sequence of .png images from a specified folder, applies optional scaling and rotation, and returns a list of Pygame surfaces (frames). Use the correct function depending on the numbering format and modifications like flipping or rotating.

    📁 1. Basic Numbering (1.png, 2.png, 3.png, etc.)
    load_img_frames(folder, count, starts_at_zero=False, size=1)
    Use for: Simple numbered files like Attack_1_1.png, Attack_1_2.png, ...

    Modifiers: 🔹Scale only

    load_img_frames_rotate(folder, count, starts_at_zero=False, size=1, rotate=0)
    Same as above but adds 🔄 rotation

    load_img_frames_flipped(folder, count, starts_at_zero=False, size=1)
    Same as load_img_frames, but applies a horizontal 🔁 flip

    load_img_frames_flipped_rotate(folder, count, starts_at_zero=False, size=1, rotate=0)
    Combination of flipping + rotation

    📌 Example usage:

    python
    Copy
    Edit
    folder = r"assets\characters\Fire wizard\slash pngs\Attack_1_"
    frames = load_img_frames(folder, 9)
    🔢 2. Padded Numbering (01.png, 02.png, 03.png, etc.)
    load_img_frames_numbering_method_simple(folder, count, starts_at_zero=False, size=1)
    Use for: Padded filenames like 00.png, 01.png, ...

    Path format: folder + '01.png'

    Windows/Mac compatible path format

    load_img_frames_numbering_method(folder, count, starts_at_zero=False, size=1)
    Same as above, but forces backslash \ in path (Windows-specific)

    Path format: folder\01.png

    📌 Example usage:

    python
    Copy
    Edit
    folder = r"assets\attacks\fire wizard\atk2\"
    frames = load_img_frames_numbering_method_simple(folder, 5)
    🧱 3. Tile Format (tile000.png, tile001.png, ...)
    load_img_frames_tile_method(folder, count, starts_at_zero=False, size=1)
    Use for: tile000.png, tile001.png, ...

    Applies scale and returns frames

    Stops if file is not found

    load_img_frames_flipped_tile_method(folder, count, starts_at_zero=False, size=1)
    Same as above, but applies a horizontal 🔁 flip

    📌 Example usage:

    python
    Copy
    Edit
    folder = r"assets\attacks\fire wizard\atk1\"
    frames = load_img_frames_tile_method(folder, 10)
    📝 Notes
    count is the number of frames you want to load.

    starts_at_zero=True will start from 0, otherwise starts from 1.

    size=1 means no scaling (1.5 means 150% size, 0.5 means half size).

    rotate=0 means no rotation (positive = clockwise, negative = counterclockwise).

    Use raw string (r"your\path") or double backslashes ("your\\path") to avoid issues on Windows.

    '''

    def load_sound(self, path, max_volume=1.0):
        return _DynamicVolumeSound(pygame.mixer.Sound(path), scale=max_volume)
    
    def load_img_scaled(self, path, size=75):
        image = pygame.image.load(path).convert_alpha()
        image = pygame.transform.scale(image, size)
        return image
    
    def setup_skill_icon_rects(self, skill_icons:list, special_icon, special_skill_icons:list, x_pos_spacing, start_offset_x, spacing_x, skill_y_offset, default_x_pos):
        # # Player Icon Rects
        # if self.player_type == 1:
        #     self.skill_1_rect = skill_1.get_rect(center=(X_POS_SPACING + START_OFFSET_X, SKILL_Y_OFFSET))
        #     self.skill_2_rect = skill_2.get_rect(center=(X_POS_SPACING + START_OFFSET_X + SPACING_X, SKILL_Y_OFFSET))
        #     self.skill_3_rect = skill_3.get_rect(center=(X_POS_SPACING + START_OFFSET_X + SPACING_X * 2, SKILL_Y_OFFSET))
        #     self.skill_4_rect = skill_4.get_rect(center=(X_POS_SPACING + START_OFFSET_X + SPACING_X * 3, SKILL_Y_OFFSET))

        #     self.special_rect = special_icon.get_rect(center=(X_POS_SPACING + START_OFFSET_X + SPACING_X * 4 + 50, SKILL_Y_OFFSET))

        #     self.special_skill_1_rect = special_skill_1.get_rect(center=(X_POS_SPACING + START_OFFSET_X, SKILL_Y_OFFSET))
        #     self.special_skill_2_rect = special_skill_2.get_rect(center=(X_POS_SPACING + START_OFFSET_X + SPACING_X, SKILL_Y_OFFSET))
        #     self.special_skill_3_rect = special_skill_3.get_rect(center=(X_POS_SPACING + START_OFFSET_X + SPACING_X * 2, SKILL_Y_OFFSET))
        #     self.special_skill_4_rect = special_skill_4.get_rect(center=(X_POS_SPACING + START_OFFSET_X + SPACING_X * 3, SKILL_Y_OFFSET))

        # elif self.player_type == 2:
        #     self.special_rect = special_icon.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X - SPACING_X * 4 - 50, SKILL_Y_OFFSET))

        #     self.special_skill_1_rect = special_skill_1.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X - SPACING_X * 3, SKILL_Y_OFFSET))
        #     self.special_skill_2_rect = special_skill_2.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X - SPACING_X * 2, SKILL_Y_OFFSET))
        #     self.special_skill_3_rect = special_skill_3.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X - SPACING_X, SKILL_Y_OFFSET))
        #     self.special_skill_4_rect = special_skill_4.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X, SKILL_Y_OFFSET))

        #     self.skill_1_rect = skill_1.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X - SPACING_X * 3, SKILL_Y_OFFSET))
        #     self.skill_2_rect = skill_2.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X - SPACING_X * 2, SKILL_Y_OFFSET))
        #     self.skill_3_rect = skill_3.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X - SPACING_X, SKILL_Y_OFFSET))
        #     self.skill_4_rect = skill_4.get_rect(center=(DEFAULT_X_POS - START_OFFSET_X, SKILL_Y_OFFSET))
        if self.player_type == 1:
            for i, icon in enumerate(skill_icons):
                setattr(self, f'skill_{i+1}_rect', icon.get_rect(center=(x_pos_spacing + start_offset_x + spacing_x * i, skill_y_offset)))
            self.special_rect = special_icon.get_rect(center=(x_pos_spacing + start_offset_x + spacing_x * 4 + 50, skill_y_offset))
            for i, icon in enumerate(special_skill_icons):
                setattr(self, f'special_skill_{i+1}_rect', icon.get_rect(center=(x_pos_spacing + start_offset_x + spacing_x * i, skill_y_offset)))
        elif self.player_type == 2:
            self.special_rect = special_icon.get_rect(center=(default_x_pos - start_offset_x - spacing_x * 4 - 50, skill_y_offset))
            for i, icon in enumerate(special_skill_icons):
                setattr(self, f'special_skill_{i+1}_rect', icon.get_rect(center=(default_x_pos - start_offset_x - spacing_x * (3 - i), skill_y_offset)))
            for i, icon in enumerate(skill_icons):
                setattr(self, f'skill_{i+1}_rect', icon.get_rect(center=(default_x_pos - start_offset_x - spacing_x * (3 - i), skill_y_offset)))



    def load_img_frames_v2(self, folder:str, count:int | tuple, starts_at_zero=False, size=1, typ='frames', flipped=False, rotate=0):
        ''' Can be used as loading attack frames and loading a spritesheet, provided that count is tuple
        
        - folder: path of single frame, without the numbering.
        
                if spritesheet, provide the spritesheet path (typ != 'frames')
        - count: int if typ == 'frames' (frame count)

                tuple if typ == 'spritesheet' (ROWS, COLUMNS)
        '''
        if typ == "frames":
            images = []
            for i in range(count):
                img_path = (fr'{folder}{i + 1 - starts_at_zero}.png')
                image = pygame.transform.flip(pygame.image.load(img_path).convert_alpha(), flipped, False)
                image = pygame.transform.rotozoom(image, 0, size)
                images.append(image)
            return images
            
        else: # spritesheeet
            from heroes import load_attack, load_attack_flipped 
            if not flipped: # normal
                return load_attack(
                    filepath=folder,
                    rows=count[0], 
                    columns=count[1], 
                    scale=size, 
                    rotation=rotate)
            else:
                return load_attack_flipped(
                    filepath=folder,
                    rows=count[0],
                    columns=count[1],
                    scale=size, 
                    rotation=rotate)
            
    def load_img_frames(self, folder, count, starts_at_zero=False, size=1):
        r'''
        assets\characters\Fire wizard\slash pngs\Attack_1_1.png
        assets\characters\Fire wizard\slash pngs\Attack_1_2.png
        '''
        images = []
        for i in range(count):
            img_path = (fr'{folder}{i + 1 - starts_at_zero}.png')
            image = pygame.image.load(img_path).convert_alpha()
            image = pygame.transform.rotozoom(image, 0, size)
            images.append(image)
        return images
    
    def load_img_frames_rotate(self, folder, count, starts_at_zero=False, size=1, rotate=0):
        r'''
        assets\characters\Fire wizard\slash pngs\Attack_1_1.png
        assets\characters\Fire wizard\slash pngs\Attack_1_2.png
        ''' # same, add rotate
        images = []
        for i in range(count):
            img_path = (fr'{folder}{i + 1 - starts_at_zero}.png')
            image = pygame.image.load(img_path).convert_alpha()
            image = pygame.transform.rotozoom(image, rotate, size)
            images.append(image)
        return images
    
    def load_img_frames_numbering_method_simple(self, folder, count, starts_at_zero=False, size=1, rotate=0, flip=False):
        '''
        assets\attacks\fire wizard\atk2\01.png
        assets\attacks\fire wizard\atk2\02.png
        '''
        images = []
        for i in range(count):
            frame_number = i + (0 if starts_at_zero else 1)
            # 01 02
            img_path = (fr'{folder}{str(frame_number).zfill(2)}.png')
            # print(img_path)
            image = pygame.transform.flip(pygame.image.load(img_path).convert_alpha(), flip, False)
            image = pygame.transform.rotozoom(image, rotate, size)
            images.append(image)
        return images
    
    def load_img_frames_numbering_method(self, folder, count, starts_at_zero=False, size=1):
        '''
        assets\attacks\fire wizard\atk2\01.png
        ''' #same but force backslash
        images = []
        for i in range(count):
            frame_number = i + (0 if starts_at_zero else 1)
            # \01 \02
            img_path = (fr'{folder}\{str(frame_number).zfill(2)}.png')
            image = pygame.image.load(img_path).convert_alpha()
            image = pygame.transform.rotozoom(image, 0, size)
            images.append(image)
        return images
    
    
    def load_img_frames_flipped(self, folder, count, starts_at_zero=False, size=1):
        r'''
        assets\characters\Fire wizard\slash pngs\Attack_1_1.png
        assets\characters\Fire wizard\slash pngs\Attack_1_2.png
        ''' # same but rotate flip
        images = []
        for i in range(count):
            # 1 2 3
            img_path = (fr'{folder}{i + 1 - starts_at_zero}.png')
            image = pygame.transform.flip(pygame.image.load(img_path).convert_alpha(), True, False)
            image = pygame.transform.rotozoom(image, 0, size)
            images.append(image)
        return images
    
    def load_img_frames_flipped_rotate(self, folder, count, starts_at_zero=False, size=1, rotate=0):
        r'''
        assets\characters\Fire wizard\slash pngs\Attack_1_1.png
        assets\characters\Fire wizard\slash pngs\Attack_1_2.png
        ''' # same but rotate flip
        images = []
        for i in range(count):
            # 1 2 3
            img_path = (fr'{folder}{i + 1 - starts_at_zero}.png')
            image = pygame.transform.flip(pygame.image.load(img_path).convert_alpha(), True, False)
            image = pygame.transform.rotozoom(image, rotate, size)
            images.append(image)
        return images

    def load_img_frames_tile_method(self, folder, count, starts_at_zero=False, size=1):
        '''
        assets\attacks\fire wizard\atk1\tile000.png
        assets\attacks\fire wizard\atk1\tile001.png
        '''
        images = []
        for i in range(count):
            # Generate zero-padded file name (e.g., 0010)
            frame_number = i + (0 if starts_at_zero else 1)
            img_path = fr"{folder}\tile{frame_number:03d}.png"  # Zero-pad to 4 digits
            try:
                image = pygame.image.load(img_path).convert_alpha()
                image = pygame.transform.rotozoom(image, 0, size)
                images.append(image)
            except FileNotFoundError:
                print(f"File not found: {img_path}")
                break
        return images
    
    def load_img_frames_flipped_tile_method(self, folder, count, starts_at_zero=False, size=1, angle=0, flip_y=False, flip_x=True):
        '''
        assets\attacks\fire wizard\atk1\tile000.png
        assets\attacks\fire wizard\atk1\tile001.png
        ''' # same but flip
        images = []
        for i in range(count):
            # Generate zero-padded file name (e.g., 0010)
            frame_number = i + (0 if starts_at_zero else 1)
            img_path = fr"{folder}\tile{frame_number:03d}.png"  # Zero-pad to 4 digits
            try:
                image = pygame.transform.flip(pygame.image.load(img_path).convert_alpha(), flip_x, flip_y)
                image = pygame.transform.rotozoom(image, angle, size)
                images.append(image)
            except FileNotFoundError:
                print(f"File not found: {img_path}")
                break
        return images
    
    def load_attack_class(self, filepath, frame_width, frame_height, rows, columns, scale=1, rotation=0, frame_duration=30):
        spritesheet = pygame.image.load(filepath).convert_alpha()
        spritesheet_width = spritesheet.get_width()
        spritesheet_height = spritesheet.get_height()
        # Debugging: Print the spritesheet dimensions and frame dimensions
        # print(f"Spritesheet size: {spritesheet_width}x{spritesheet_height}")
        calculated_frame_width = spritesheet_width // columns
        calculated_frame_height = spritesheet_height // rows
        # print(f"Calculated frame size: {calculated_frame_width}x{calculated_frame_height}")
        # Check if the provided frame dimensions match the calculated ones
        if frame_width != calculated_frame_width or frame_height != calculated_frame_height:
            # print(
            #     f"Warning: Provided frame dimensions ({frame_width}x{frame_height}) "
            #     f"do not match calculated dimensions ({calculated_frame_width}x{calculated_frame_height})."
            # )
            frame_width = calculated_frame_width
            frame_height = calculated_frame_height

        spritesheet = SpriteSheet(filepath, frame_width, frame_height, rows, columns, scale, rotation)
        frames = spritesheet.get_frames()
        return frames
    
    # def animate(self, frames, index, loop=True, basic_atk=False):
    #     current_time = pygame.time.get_ticks()
    #     #print(f"{self.__class__.__name__} animation speed: {self.basic_attack_animation_speed}")
    #     frame_duration = self.default_animation_speed if not self.basic_attacking else self.basic_attack_animation_speed
    #     #print(f"Animation type: {'basic' if self.basic_attacking else 'default'}, Duration: {frame_duration}")
    #     if current_time - self.last_atk_time > frame_duration:
    #         self.last_atk_time = current_time
    #         self.image = frames[int(index)]
    #         index += 1
    #         #print(basic_atk)
    #         if index >= len(frames):
    #             if loop:
    #                 index = 0  # Restart the animation
    #             else:
    #                 index = len(frames) - 1  # Stay on the last frame
    #                 return index, False  # Animation finished
    #     return index, True  # Animation stzill active
    
    def animate(self, frames, index, loop=True, basic_atk=False):
        if not frames:
            return 0, False
        frame_duration = self.basic_attack_animation_speed if self.basic_attacking else self.default_animation_speed
        # clamp index
        if index < 0:
            index = 0
        if index >= len(frames):
            index = 0 if loop else len(frames) - 1

        current_time = pygame.time.get_ticks()
        if current_time - self.last_atk_time > frame_duration:
            self.last_atk_time = current_time
            self.image = frames[int(index)]
            index += 1
            if index >= len(frames):
                if loop:
                    index = 0
                else:
                    index = len(frames) - 1
                    if self.dash_delay_triggered: # bug fix where the values wont reset if animation ended before reaching the max distance
                        self.get_last_position = 0
                        self.dash_start_time = 0
                        self.dash_delay_triggered = False
                        self.dash_distance_covered = 0
                    return index, False  # finished (non-loop)
                    
        return index, True
    
    def jump_animation(self):
        if self.facing_right:
            self.player_jump_index, _ = self.animate(self.player_jump, self.player_jump_index, loop=False)
        else:
            self.player_jump_index_flipped, _ = self.animate(self.player_jump_flipped, self.player_jump_index_flipped, loop=False)
        
        self.last_atk_time -= DEFAULT_ANIMATION_SPEED_FOR_JUMPING  # Animation Speed Reduced

    def simple_idle_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_idle_index, _ = self.animate(self.player_idle, self.player_idle_index, loop=True)
        else:
            self.player_idle_index_flipped, _ = self.animate(self.player_idle_flipped, self.player_idle_index_flipped, loop=True)

        self.last_atk_time -= animation_speed
        
    def run_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_run_index, _ = self.animate(self.player_run, self.player_run_index, loop=True)
        else:
            self.player_run_index_flipped, _ = self.animate(self.player_run_flipped, self.player_run_index_flipped, loop=True)

        self.last_atk_time -= animation_speed
        
    def _reconcile_p2_attack_flag(self, local_flag, host_attr):
        """Problem 1 helper. On the non-host client (P2) the host owns the attack
        flags. If the local non-looping animation just finished (local_flag is
        False) but the host's last snapshot still reports this attack active,
        keep the flag True so the animation loops smoothly instead of freezing
        and then restarting when a delayed snapshot re-flips it on.

        Returns the flag value to actually store. On P1 / local play this is a
        no-op and just returns local_flag unchanged."""
        nc = global_vars.active_net_client
        if nc is None or nc.my_player_type != 2:
            return local_flag
        if (not local_flag) and getattr(self, host_attr, False):
            return True
        return local_flag

    def atk1_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_atk1_index, self.attacking1 = self.animate(self.player_atk1, self.player_atk1_index, loop=False)
            self.player_atk1_index_flipped = self.player_atk1_index
        else:
            self.player_atk1_index_flipped, self.attacking1 = self.animate(self.player_atk1_flipped, self.player_atk1_index_flipped, loop=False)
            self.player_atk1_index = self.player_atk1_index_flipped
        self.attacking1 = self._reconcile_p2_attack_flag(self.attacking1, '_host_attacking1')

        self.last_atk_time -= animation_speed
        
    def atk2_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_atk2_index, self.attacking2 = self.animate(self.player_atk2, self.player_atk2_index, loop=False)
            self.player_atk2_index_flipped = self.player_atk2_index
        else:
            self.player_atk2_index_flipped, self.attacking2 = self.animate(self.player_atk2_flipped, self.player_atk2_index_flipped, loop=False)
            self.player_atk2_index = self.player_atk2_index_flipped
        self.attacking2 = self._reconcile_p2_attack_flag(self.attacking2, '_host_attacking2')

        self.last_atk_time -= animation_speed
        
    def atk3_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_atk3_index, self.attacking3 = self.animate(self.player_atk3, self.player_atk3_index, loop=False)
            self.player_atk3_index_flipped = self.player_atk3_index
        else:
            self.player_atk3_index_flipped, self.attacking3 = self.animate(self.player_atk3_flipped, self.player_atk3_index_flipped, loop=False)
            self.player_atk3_index = self.player_atk3_index_flipped
        self.attacking3 = self._reconcile_p2_attack_flag(self.attacking3, '_host_attacking3')

        self.last_atk_time -= animation_speed
        
    def sp_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_sp_index, self.sp_attacking = self.animate(self.player_sp, self.player_sp_index, loop=False)
            self.player_sp_index_flipped = self.player_sp_index
        else:
            self.player_sp_index_flipped, self.sp_attacking = self.animate(self.player_sp_flipped, self.player_sp_index_flipped, loop=False)
            self.player_sp_index = self.player_sp_index_flipped
        self.sp_attacking = self._reconcile_p2_attack_flag(self.sp_attacking, '_host_sp_attacking')

        self.last_atk_time -= animation_speed

    def basic_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_basic_index, self.basic_attacking = self.animate(self.player_basic, self.player_basic_index, loop=False, basic_atk=True)
            self.player_basic_index_flipped = self.player_basic_index
        else:
            self.player_basic_index_flipped, self.basic_attacking = self.animate(self.player_basic_flipped, self.player_basic_index_flipped, loop=False, basic_atk=True)
            self.player_basic_index = self.player_basic_index_flipped
        self.basic_attacking = self._reconcile_p2_attack_flag(self.basic_attacking, '_host_basic_attacking')

        self.last_atk_time -= animation_speed

        
    def play_death_animation(self):
        if self.is_dead():
            if self.facing_right:
                # Play normal death animation for facing right
                if self.player_death_index < len(self.player_death):  # If animation is still ongoing
                    current_time = pygame.time.get_ticks()
                    if current_time - self.last_atk_time > 140:  # Adjust frame duration as needed
                        self.last_atk_time = current_time
                        self.image = self.player_death[self.player_death_index]
                        self.player_death_index += 1
                else:
                    # Display the last frame of the death animation
                    self.image = self.player_death[-1]
            else:
                # Play flipped death animation for facing left
                if self.player_death_index < len(self.player_death_flipped):  # If animation is still ongoing
                    current_time = pygame.time.get_ticks()
                    if current_time - self.last_atk_time > 140:  # Adjust frame duration as needed
                        self.last_atk_time = current_time
                        self.image = self.player_death_flipped[self.player_death_index]
                        self.player_death_index += 1
                else:
                    # Display the last frame of the flipped death animation
                    self.image = self.player_death_flipped[-1]
                    

    def has_skill_iframes(self) -> bool:
        """Return True while an active skill or dash has i-frames enabled in skill_iframes_config."""
        cfg = getattr(self, 'skill_iframes_config', None)
        if not cfg:
            return False
        return bool(
            (getattr(self, 'attacking1', False) and cfg.get('attacking1', False))
            or (getattr(self, 'attacking2', False) and cfg.get('attacking2', False))
            or (getattr(self, 'attacking3', False) and cfg.get('attacking3', False))
            or (getattr(self, 'sp_attacking', False) and cfg.get('sp_attacking', False))
            or (getattr(self, 'dashing', False) and cfg.get('dashing', False))
        )

    def is_hard_invulnerable(self) -> bool:
        """Return True during absolute invulnerability that blocks ALL damage (direct & non-direct):
        reviving, immortality, post-revive grace / Unbound Shackle stasis, or Dev God Mode."""
        if (
            getattr(global_vars, 'DEV_MODE', False)
            and getattr(global_vars, 'DEV_GOD_MODE', False)
            and global_vars.active_net_client is None
            and getattr(self, 'player_type', None) == 1
            and not getattr(self, 'is_summon', False)
        ):
            return True
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        return bool(
            getattr(self, 'reviving', False)
            or getattr(self, 'immortality_activated', False)
            or now_ms < getattr(self, 'damage_immune_until', 0)
        )

    def is_invulnerable(self) -> bool:
        """Return True while immune to direct hits (hard invulnerability OR evasive skill/dash i-frames)."""
        return self.is_hard_invulnerable() or self.has_skill_iframes()

    def is_damage_immune(self, damage_source: str = 'other') -> bool:
        """Return True if damage from `damage_source` should be blocked.

        - Non-direct effects (`return`, `dot`, `self_cost`) pierce evasive i-frames/stealth
          and are only blocked by `is_hard_invulnerable()`.
        - Direct hits (`other`, `spell`, `basic`, etc.) are blocked by full `is_invulnerable()`.
        """
        if damage_source in NON_DIRECT_DAMAGE_SOURCES:
            return self.is_hard_invulnerable()
        return self.is_invulnerable()

    def is_cc_immune(self) -> bool:
        """Return True while the player is untargetable / immune to hostile CC (skill i-frames, revive/grace, Dev God Mode; excludes damage-only Unbound Shackle)."""
        if (
            getattr(global_vars, 'DEV_MODE', False)
            and getattr(global_vars, 'DEV_GOD_MODE', False)
            and global_vars.active_net_client is None
            and getattr(self, 'player_type', None) == 1
            and not getattr(self, 'is_summon', False)
        ):
            return True
        if self.has_skill_iframes():
            return True
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        return bool(
            getattr(self, 'reviving', False)
            or getattr(self, 'immortality_activated', False)
            or now_ms < getattr(self, '_revive_invuln_until', 0)
        )

    def draw_health_bar(self, screen):
        """Draws a small health bar 10px above the player's hitbox (hidden while invulnerable)."""
        if self.is_invulnerable():
            return
        bar_width = 50
        bar_height = 6

        # Health ratio (0.0 to 1.0)
        hp_ratio = max(0, min(1, self.health / self.max_health))

        # Calculate extension for temp_hp
        extension_width = int((self.temp_hp / self.max_health) * bar_width)

        # Health bar position (centered)
        bar_x = self.hitbox_rect.centerx - bar_width // 2
        bar_y = self.hitbox_rect.top - 14 - bar_height

        # Background (black bar)
        pygame.draw.rect(screen, black, (bar_x, bar_y, bar_width, bar_height))

        # Foreground (green health)
        green_width = int(bar_width * hp_ratio)
        pygame.draw.rect(screen, green, (bar_x, bar_y, green_width, bar_height))

        # Temp HP (gold), Spell Barrier (blue), Physical Barrier (crimson) extensions
        ext_x = bar_x + green_width
        if self.temp_hp > 0:
            temp_width = max(1, int((self.temp_hp / self.max_health) * bar_width))
            pygame.draw.rect(screen, gold, (ext_x, bar_y, temp_width, bar_height))
            ext_x += temp_width
        if getattr(self, 'spell_barrier', 0.0) > 0:
            sb_width = max(1, int((self.spell_barrier / self.max_health) * bar_width))
            pygame.draw.rect(screen, (90, 175, 255), (ext_x, bar_y, sb_width, bar_height))
            ext_x += sb_width
        if getattr(self, 'physical_barrier', 0.0) > 0:
            pb_width = max(1, int((self.physical_barrier / self.max_health) * bar_width))
            pygame.draw.rect(screen, (235, 85, 110), (ext_x, bar_y, pb_width, bar_height))
    def draw_mana_bar(self, screen):
        """Draws a small health bar 10px above the player's hitbox."""
        bar_width = 50
        bar_height = 4

        # Health ratio (0.0 to 1.0)
        mana_ratio = max(0, min(1, self.mana / self.max_mana))

        # Health bar position (10px above hitbox)
        bar_x = self.hitbox_rect.centerx - bar_width // 2
        bar_y = self.hitbox_rect.top - 10 - bar_height

        # Background (black bar)
        pygame.draw.rect(screen, black, (bar_x, bar_y, bar_width, bar_height))

        # Foreground (green health)
        blue_width = int(bar_width * mana_ratio)
        pygame.draw.rect(screen, cyan2, (bar_x, bar_y, blue_width, bar_height))
    def draw_special_bar(self, screen):
        """Draws a small health bar 10px above the player's hitbox."""
        bar_width = 50
        bar_height = 2

        # Health ratio (0.0 to 1.0)
        special_ratio = max(0, min(1, self.special / self.max_special))

        # Health bar position (10px above hitbox)
        bar_x = self.hitbox_rect.centerx - bar_width // 2
        bar_y = self.hitbox_rect.top - 20 - bar_height

        # Background (black bar)
        pygame.draw.rect(screen, black, (bar_x, bar_y, bar_width, bar_height))

        # Foreground (green health)
        gold_width = int(bar_width * special_ratio)
        pygame.draw.rect(screen, ('purple' if self.special == self.max_special else 'blue' if self.special_active else gold),
                          (bar_x, bar_y, gold_width, bar_height))

    def draw_regen_rate(self, screen, hp_regen, mana_regen, p1_posx=0, p1_posy=0, p2_posx1=0, p2_posx2=0, p2_posy=0):
        """
        Must call player_status first to initialize the variables passed.
        
        Draws the current health and mana regeneration rates on the health and mana bars.
        The text is green, half the size of the default font, and positioned slightly adjusted
        based on the player type (right for Player 1, left for Player 2).
        """
        font = global_vars.get_font(15)  # Half the default size
        regen_hp_color = green 
        regen_mana_color = cyan2

        # Health regeneration text
        health_regen_text = font.render(f"+{hp_regen * FPS:.2f}/s", True, regen_hp_color)
        mana_regen_text = font.render(f"+{mana_regen * FPS:.2f}/s", True, regen_mana_color)

        if self.player_type == 1:
            # Player 1: Adjust text slightly to the right
            screen.blit(health_regen_text, (p1_posx - health_regen_text.get_width() - 25, p1_posy + 7))
            screen.blit(mana_regen_text, (p1_posx - health_regen_text.get_width() - 25, p1_posy+50 + 7))
        elif self.player_type == 2:
            # Player 2: Adjust text slightly to the left
            screen.blit(health_regen_text, (p2_posx1+p2_posx2 + 15, p2_posy + 7))
            screen.blit(mana_regen_text, (p2_posx1+p2_posx2 + 15, p2_posy+50 + 7))
    
    # def draw_icon_and_value(self, screen, )
    def draw_stats(self, screen, stats=None, posy=50, gap=25, icon_gap=6):
        """
        Draws stats with icons on the screen.
        
        If stats is None, uses default strength, intelligence, agility.
        Otherwise, uses the provided list of dicts, each with:
        - 'icon': pygame.Surface
        - 'value': int/float
        - 'color': tuple (RGB)
        
        Example custom stats:
        stats = [
            {'icon': some_icon, 'value': 100, 'color': (255, 0, 0)},
            # ...
        ]
        """
        font = global_vars.get_font(15)

        if stats is None:
            # Default stats
            stats = [
                {'icon': self.strength_attribute_icon, 'value': self.strength, 'color': red},
                {'icon': self.intelligence_attribute_icon, 'value': self.intelligence, 'color': cyan2},
                {'icon': self.agility_attribute_icon, 'value': self.agility, 'color': green}
            ]

        posx1 = 135
        posx2 = width - posx1

        start_x = posx1 if self.player_type == 1 else posx2
        direction = 1 if self.player_type == 1 else -1

        x = start_x

        for attr in stats:
            icon = attr['icon']
            value = attr['value']
            color = attr['color']

            text = font.render(str(value), True, color)

            icon_y = posy + (text.get_height() - icon.get_height()) // 2

            if direction == 1:
                screen.blit(icon, (x, icon_y))
                screen.blit(text, (x + icon.get_width() + icon_gap, posy))
                x += icon.get_width() + text.get_width() + gap
            else:
                screen.blit(icon, (x - icon.get_width(), icon_y))
                screen.blit(text, (x - icon.get_width() - icon_gap - text.get_width(), posy))
                x -= icon.get_width() + text.get_width() + gap

            # Player 2: Adjust text slightly to the left
            # screen.blit(strength_text, (p2_posx1+p2_posx2 + 15, p2_posy + 27))
            # screen.blit(mana_regen_text, (p2_posx1+p2_posx2 + 15, p2_posy+50 + 27))
    
    # def draw_profile(self, center_pos, small=False, hero_sp=False):
    #     """
    #     Draw the player's current image as profile icon with border.
        
    #     Args:
    #         center_pos (tuple): Center position for the icon.
    #         small (bool or str): If True, use small size (50x50). If 'smallest', use 25x25.
    #         hero_sp (bool): If True, use gold border for special active.
    #     """
    #     if self.image is None:
    #         return
        
    #     if small == 'smallest':
    #         profile = pygame.transform.scale(self.image, (25, 25))
    #         offset = (15, 15)
    #         border = (30, 30)
    #     elif small:
    #         profile = pygame.transform.scale(self.image, (50, 50))
    #         offset = (25, 25)
    #         border = (60, 60)
    #     else:
    #         profile = pygame.transform.scale(self.image, (75, 75))
    #         offset = (37, 37)
    #         border = (85, 85)
        
    #     if hero_sp:
    #         color = gold
    #     else:
    #         color = black
        
    #     rect = profile.get_rect(center=center_pos)
    #     decor = pygame.Rect(rect.centerx - offset[0], rect.centery - offset[1], border[0], border[1])
    #     # pygame.draw.rect(screen, color, decor)
    #     screen.blit(profile, rect)

    def player_status(self, health, mana, special):
        # print(self.temp_hp)
        orange = 'orange'
        self.attack_stats = [
                {'icon': self.attack_speed_icon, 'value': f'{self.attack_speed:.0f}', 'color': orange},
                {'icon': self.attack_time_icon, 'value': f'{f'{self.basic_attack_cooldown / 1000:.2f}'}s', 'color': orange},
                {'icon': self.attack_damage_icon, 'value': f'{self.basic_attack_damage * (global_vars.DEFAULT_BASIC_ATK_DMG_BONUS if self.special_active else 1):.1f}', 'color': orange}
            ]
        
        self.attribute_stats = [
                {'icon': self.strength_attribute_icon, 'value': f'{self.strength:.0f}', 'color': red},
                {'icon': self.intelligence_attribute_icon, 'value': f'{self.intelligence:.0f}', 'color': cyan2},
                {'icon': self.agility_attribute_icon, 'value': f'{self.agility:.0f}', 'color': green}
            ]
        

        font = global_vars.get_font(20)
        p1_x = self.player_1_x
        p1_y = self.player_1_y
        p2_x = self.player_2_x
        p2_y = self.player_2_y

        # Re-declaring the values
        self.health = health
        self.mana = mana
        self.special = special

        # Color Definitions
        dark_red = 'darkred'  # Dark Red
        crimson = 'crimson'  # Crimson Red
        dark_olive_green = 'chartreuse'  # Dark Olive Green
        dim_gray = 'gray20'  # Dim Gray for decor

        if self.player_type == 1:
            sb_w = max(0.0, float(getattr(self, 'spell_barrier', 0.0)))
            pb_w = max(0.0, float(getattr(self, 'physical_barrier', 0.0)))
            total_hp_units = max(1.0, float(self.max_health) + float(self.temp_hp) + sb_w + pb_w)
            is_camp = bool(getattr(self, 'is_campaign', False))
            hp_scale = min(1.0, 215.0 / total_hp_units) if is_camp else 1.0
            mana_scale = min(1.0, 215.0 / max(1.0, float(self.max_mana))) if is_camp else 1.0

            if hp_scale < 1.0:
                hp_w = max(0, int(round(self.health * hp_scale)))
                whp_w = max(0, int(round(self.white_health_p1 * hp_scale)))
                tmp_w = max(0, int(round(self.temp_hp * hp_scale)))
                sb_px = max(0, int(round(sb_w * hp_scale)))
                pb_px = max(0, int(round(pb_w * hp_scale)))
                self.hpdecor_end_p1 = (total_hp_units * hp_scale) + 10.0
            else:
                hp_w = self.health
                whp_w = self.white_health_p1
                tmp_w = self.temp_hp
                sb_px = sb_w
                pb_px = pb_w
                self.hpdecor_end_p1 = self.max_health + self.temp_hp + sb_w + pb_w + 10

            if mana_scale < 1.0:
                mp_w = max(0, int(round(self.mana * mana_scale)))
                wmp_w = max(0, int(round(self.white_mana_p1 * mana_scale)))
                self.manadecor_end_p1 = (self.max_mana * mana_scale) + 10.0
            else:
                mp_w = self.mana
                wmp_w = self.white_mana_p1
                self.manadecor_end_p1 = self.max_mana + 10

            self.health_bar_p1 = pygame.Rect(p1_x, p1_y, hp_w, 20)
            self.health_bar_p1_after = pygame.Rect(p1_x, p1_y, whp_w, 20)
            self.mana_bar_p1 = pygame.Rect(p1_x, p1_y+50, mp_w, 20)
            self.mana_bar_p1_after = pygame.Rect(p1_x, p1_y+50, wmp_w, 20)

            self.special_bar_p1 = pygame.Rect(p1_x, p1_y-25, self.special, 10)

            self.temp_hp_bar_p1 = pygame.Rect(self.health_bar_p1.x + self.health_bar_p1.width, self.health_bar_p1.y, tmp_w, 20)
            self.spell_barrier_bar_p1 = pygame.Rect(self.temp_hp_bar_p1.right, self.health_bar_p1.y, sb_px, 20)
            self.phys_barrier_bar_p1 = pygame.Rect(self.spell_barrier_bar_p1.right, self.health_bar_p1.y, pb_px, 20)

            self.hp_decor_p1 = pygame.Rect(p1_x-6, p1_y-5, self.hpdecor_end_p1, 30)
            self.mana_decor_p1 = pygame.Rect(p1_x-6, p1_y-5 + 50, self.manadecor_end_p1, 30)  # Fixed width for mana decor

            self.special_decor_p1 = pygame.Rect(p1_x-6, p1_y-5 - 25, self.max_special + 10, 20)

            # White rects
            if self.health < self.white_health_p1:
                self.white_health_p1 -= WHITE_BAR_SPEED_HP
            if self.health > self.white_health_p1:
                self.white_health_p1 += WHITE_BAR_SPEED_HP
            if self.mana < self.white_mana_p1:
                self.white_mana_p1 -= WHITE_BAR_SPEED_MANA
            if self.mana > self.white_mana_p1:
                self.white_mana_p1 += WHITE_BAR_SPEED_MANA

            # Health limit
            if self.health > self.max_health:
                self.health = self.max_health
            # Mana limit
            if self.mana > self.max_mana:
                self.mana = self.max_mana

            if self.special > self.max_special:
                self.special = self.max_special
            
            if self.special < 0:
                self.special = 0

            # Health and Mana Text Color Change
            # Health color logic based on percentage
            _invuln = self.is_invulnerable()
            _rev_fallen = False
            if getattr(self, 'reviving', False):
                _now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
                _rev_dur = max(1, int(getattr(self, 'revive_duration_ms', 4000)))
                _rev_prog = max(0.0, (_now_ms - int(getattr(self, 'revive_start_time', _now_ms))) / _rev_dur)
                _rev_fallen = _rev_prog < 0.70

            if _invuln:
                health_color = gold
                bar_color = gold
                fill_color = gold
            elif self.health < (self.max_health * 0.2):  # Below 20%
                health_color = crimson
                bar_color = crimson
                fill_color = white
            elif self.health < (self.max_health * 0.4):  # Below 40%
                health_color = (255,200,200)
                bar_color = dark_olive_green  # Slight mix of green and dark red
                fill_color = dark_red
            else:  # Above 40%
                health_color = white
                bar_color = green
                fill_color = red

            mana_color = red if self.mana < self.lowest_mana_cost else white

            if self.special == self.max_special:
                special_color = 'purple'
            elif self.special_active:
                special_color = 'blue'
            else:
                special_color = 'yellow'

            # Health and Mana Text
            self.health_display_text_p1 = font.render(f'[{int(self.health + self.temp_hp)}]', TEXT_ANTI_ALIASING, health_color)
            self.mana_display_text_p1 = font.render(f'[{int(self.mana)}]', TEXT_ANTI_ALIASING, mana_color)

            self.special_display_text_p1 = font.render(f'[{int(self.special)}]', TEXT_ANTI_ALIASING, special_color)

            # Blit Texts (hide health text while invulnerable)
            if not _invuln:
                screen.blit(self.health_display_text_p1, (
                    self.hp_decor_p1.right + TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
                    self.hp_decor_p1.top + (self.hp_decor_p1.height // 2 - self.health_display_text_p1.get_height() // 2)
                    ))

            screen.blit(self.mana_display_text_p1, (
                self.mana_decor_p1.right + TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
                self.mana_decor_p1.top + (self.mana_decor_p1.height // 2 - self.mana_display_text_p1.get_height() // 2)
                ))
            
            screen.blit(self.special_display_text_p1, (
                self.special_decor_p1.right + TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
                self.special_decor_p1.top + (self.special_decor_p1.height // 2 - self.health_display_text_p1.get_height() // 2)
                ))

            # Draw Rects (hide HP fill during fallen revive phase; show gold bar while fast-regen/invuln)
            pygame.draw.rect(screen, dim_gray, self.hp_decor_p1)  # Slightly brighter decor color
            if not _invuln:
                pygame.draw.rect(screen, fill_color, self.health_bar_p1_after)  # Design when hp is low
                pygame.draw.rect(screen, bar_color, self.health_bar_p1)  # Design when hp is low
            elif not _rev_fallen:
                pygame.draw.rect(screen, bar_color, self.health_bar_p1)

            pygame.draw.rect(screen, dim_gray, self.mana_decor_p1)  # Decor
            pygame.draw.rect(screen, white, self.mana_bar_p1_after)  # Design when mana is low
            pygame.draw.rect(screen, cyan2, self.mana_bar_p1)  # Design when mana is low

            pygame.draw.rect(screen, dim_gray, self.special_decor_p1)
            pygame.draw.rect(screen, special_color, self.special_bar_p1)

            pygame.draw.rect(screen, gold, self.temp_hp_bar_p1)
            if getattr(self, 'spell_barrier', 0.0) > 0:
                pygame.draw.rect(screen, (90, 175, 255), self.spell_barrier_bar_p1)
            if getattr(self, 'physical_barrier', 0.0) > 0:
                pygame.draw.rect(screen, (235, 85, 110), self.phys_barrier_bar_p1)


            # show health regen (call player_status() firsts)
            self.draw_regen_rate(
                screen,
                self.get_effective_health_regen(),
                0.0 if getattr(global_vars, 'DISABLE_MANA_REGEN', False) else self.mana_regen,
                p1_posx=self.player_1_x,
                p1_posy=self.player_1_y,
            )
            # self.draw_stats(screen, 20, 70)




        elif self.player_type == 2:
            # Start positions aligned to the right
            sb_w2 = max(0.0, float(getattr(self, 'spell_barrier', 0.0)))
            pb_w2 = max(0.0, float(getattr(self, 'physical_barrier', 0.0)))
            self.hpdecor_end_p2 = self.max_health + self.temp_hp + sb_w2 + pb_w2 + 10
            self.manadecor_end_p2 = self.max_mana + 10  # Fixing mana decor width based on max mana

            self.specialdecor_end_p2 = self.max_special + 10






            self.healthdecor_p2_starting = width - self.hpdecor_end_p2 - p2_x
            self.manadecor_p2_starting = width - self.manadecor_end_p2 - p2_x

            self.specialdecor_p2_starting = width - self.specialdecor_end_p2 - p2_x

            # Decorations
            self.hp_decor_p2 = pygame.Rect(self.healthdecor_p2_starting, p2_y-5, self.hpdecor_end_p2, 30)
            self.mana_decor_p2 = pygame.Rect(self.manadecor_p2_starting, p2_y+50-5, self.manadecor_end_p2, 30)  # Fixed width for mana decor

            self.special_decor_p2 = pygame.Rect(self.specialdecor_p2_starting, p2_y-5 - 25, self.specialdecor_end_p2, 20)

            # Adjust bar starting x-position to align inside the decor with a 5px padding
            bar_x_start = self.hp_decor_p2.left + 5
            mana_bar_max_width = self.mana_decor_p2.width - 10

            special_bar_max_width = self.special_decor_p2.width - 10


            # Calculate dynamic bar widths based on percentage of current value
            self.special_bar_p2_width = int((self.special / self.max_special) * special_bar_max_width)
            
            self.mana_bar_p2_width = int((self.mana / self.max_mana) * mana_bar_max_width)
            self.white_mana_p2_width = int((self.white_mana_p2 / self.max_mana) * mana_bar_max_width)

            # Health and Mana Rects (bars should start from right side and shrink towards left)
            self.health_bar_p2 = pygame.Rect(self.hp_decor_p2.right - self.health - 5, p2_y, self.health, 20)
            self.health_bar_p2_after = pygame.Rect(self.hp_decor_p2.right - self.white_health_p2 - 5, p2_y, self.white_health_p2, 20)

            self.temp_hp_bar_p2 = pygame.Rect(self.health_bar_p2.x - self.temp_hp, self.health_bar_p2.y, self.temp_hp + (1 if self.temp_hp > 0 else 0), 20)
            self.spell_barrier_bar_p2 = pygame.Rect(self.temp_hp_bar_p2.x - sb_w2, self.health_bar_p2.y, sb_w2 + (1 if sb_w2 > 0 else 0), 20)
            self.phys_barrier_bar_p2 = pygame.Rect(self.spell_barrier_bar_p2.x - pb_w2, self.health_bar_p2.y, pb_w2 + (1 if pb_w2 > 0 else 0), 20)
            
            self.mana_bar_p2 = pygame.Rect(self.mana_decor_p2.right - self.mana_bar_p2_width - 5, p2_y+50, self.mana_bar_p2_width, 20)
            self.mana_bar_p2_after = pygame.Rect(self.mana_decor_p2.right - self.white_mana_p2_width - 5, p2_y+50, self.white_mana_p2_width, 20)


            self.special_bar_p2 = pygame.Rect(self.special_decor_p2.right - self.special_bar_p2_width - 5, p2_y-25, self.special_bar_p2_width, 10)

            

            # White rects update logic
            if self.health > self.white_health_p2:
                self.white_health_p2 += WHITE_BAR_SPEED_HP
            if self.health < self.white_health_p2:
                self.white_health_p2 -= WHITE_BAR_SPEED_HP
            if self.mana > self.white_mana_p2:
                self.white_mana_p2 += WHITE_BAR_SPEED_MANA
            if self.mana < self.white_mana_p2:
                self.white_mana_p2 -= WHITE_BAR_SPEED_MANA

            # # Limits
            # self.health = min(self.health, self.max_health)
            # self.mana = min(self.mana, self.max_mana)

            # self.special = min(self.special, self.max_special)

            # Health limit
            if self.health > self.max_health:
                self.health = self.max_health
            # Mana limit
            if self.mana > self.max_mana:
                self.mana = self.max_mana

            if self.special > self.max_special:
                self.special = self.max_special
            
            if self.special < 0:
                self.special = 0

            # Texts
            _invuln_p2 = self.is_invulnerable()
            _rev_fallen_p2 = False
            if getattr(self, 'reviving', False):
                _now_ms_p2 = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
                _rev_dur_p2 = max(1, int(getattr(self, 'revive_duration_ms', 4000)))
                _rev_prog_p2 = max(0.0, (_now_ms_p2 - int(getattr(self, 'revive_start_time', _now_ms_p2))) / _rev_dur_p2)
                _rev_fallen_p2 = _rev_prog_p2 < 0.70

            if _invuln_p2:
                health_color_p2 = gold
                bar_color_p2 = gold
                fill_color_p2 = gold
            elif self.health < (self.max_health * 0.2):  # Below 20%
                health_color_p2 = crimson
                bar_color_p2 = crimson
                fill_color_p2 = white
            elif self.health < (self.max_health * 0.4):  # Below 40%
                health_color_p2 = (255,200,200)
                bar_color_p2 = dark_olive_green  # Slight mix of green and dark red
                fill_color_p2 = dark_red
            else:  # Above 40%
                health_color_p2 = white
                bar_color_p2 = green
                fill_color_p2 = red

            mana_color_p2 = red if self.mana < self.lowest_mana_cost else white

            if self.special == self.max_special:
                special_color_p2 = 'purple'
            elif self.special_active:
                special_color_p2 = 'blue'
            else:
                special_color_p2 = 'yellow'

            self.health_display_text_p2 = font.render(f'[{int(self.health + self.temp_hp)}]', TEXT_ANTI_ALIASING, health_color_p2)
            self.mana_display_text_p2 = font.render(f'[{int(self.mana)}]', TEXT_ANTI_ALIASING, mana_color_p2)

            self.special_display_text_p2 = font.render(f'[{int(self.special)}]', TEXT_ANTI_ALIASING, special_color_p2)

            

            # Blit Texts (hide health text while invulnerable)
            if not _invuln_p2:
                screen.blit(self.health_display_text_p2, (
                    self.hp_decor_p2.left - self.health_display_text_p2.get_width() - TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
                    self.hp_decor_p2.top + (self.hp_decor_p2.height // 2 - self.health_display_text_p2.get_height() // 2)
                ))
            screen.blit(self.mana_display_text_p2, (
                self.mana_decor_p2.left - self.mana_display_text_p2.get_width() - TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
                self.mana_decor_p2.top + (self.mana_decor_p2.height // 2 - self.mana_display_text_p2.get_height() // 2)
            ))

            screen.blit(self.special_display_text_p2, (
                self.special_decor_p2.left - self.special_display_text_p2.get_width() - TEXT_DISTANCE_BETWEEN_STATUS_AND_TEXT,
                self.special_decor_p2.top + (self.special_decor_p2.height // 2 - self.health_display_text_p2.get_height() // 2)
            ))

            
 

            # Draw Rects (hide HP fill during fallen revive phase; show gold bar while fast-regen/invuln)
            pygame.draw.rect(screen, dim_gray, self.hp_decor_p2)
            if not _invuln_p2:
                pygame.draw.rect(screen, fill_color_p2, self.health_bar_p2_after)
                pygame.draw.rect(screen, bar_color_p2, self.health_bar_p2)
            elif not _rev_fallen_p2:
                pygame.draw.rect(screen, bar_color_p2, self.health_bar_p2)

            pygame.draw.rect(screen, dim_gray, self.mana_decor_p2)
            pygame.draw.rect(screen, white, self.mana_bar_p2_after)
            pygame.draw.rect(screen, cyan2, self.mana_bar_p2)

            pygame.draw.rect(screen, dim_gray, self.special_decor_p2)
            pygame.draw.rect(screen, special_color_p2, self.special_bar_p2)

            pygame.draw.rect(screen, gold, self.temp_hp_bar_p2)
            if getattr(self, 'spell_barrier', 0.0) > 0:
                pygame.draw.rect(screen, (90, 175, 255), self.spell_barrier_bar_p2)
            if getattr(self, 'physical_barrier', 0.0) > 0:
                pygame.draw.rect(screen, (235, 85, 110), self.phys_barrier_bar_p2)


            # show health regen (call player_status() firsts)
            self.draw_regen_rate(
                screen,
                self.get_effective_health_regen(),
                0.0 if getattr(global_vars, 'DISABLE_MANA_REGEN', False) else self.mana_regen,
                p2_posx1=self.healthdecor_p2_starting,
                p2_posx2=self.hpdecor_end_p2,
                p2_posy=self.player_2_y,
            )
            

        

        # Variables are outside the class
        # Health and Mana Icon Draw
        # screen.blit(hp_icon, hp_icon_p1_rect)
        # screen.blit(hp_icon, hp_icon_p2_rect)
        # screen.blit(mana_icon, mana_icon_p1_rect)
        # screen.blit(mana_icon, mana_icon_p2_rect)

        self.draw_stats(screen,
                        self.attribute_stats,
                        posy=50,
                        gap=25,
                        icon_gap=6
                        )
        
        self.draw_stats(screen,
                        self.attack_stats,
                        posy=20,
                        gap=25,
                        icon_gap=6
                        )
        
        
        if self.health <= 0:
            self.health = 0
            self.winner = 2 if self.player_type == 1 else 1

            return self.winner
    
    # Don't forget to have input method on the players since their attacks are specific :))
    def input(self, hotkey1, hotkey2, hotkey3, hotkey4, right_hotkey, left_hotkey, jump_hotkey, basic_hotkey, special_hotkey):
        pass
                    # print(f"Attack did not execute: {self.mana}:")   
                # print('Skill 4 used')
                

            # if skill_1_rect.collidepoint(self.mouse_pos) and self.mouse_press[0]:
            #     self.attacking1 = True
            # if skill_2_rect.collidepoint(self.mouse_pos) and self.mouse_press[0]:
            #     self.attacking2 = True
            # if skill_3_rect.collidepoint(self.mouse_pos) and self.mouse_press[0]:
            #     self.attacking3 = True
            # if skill_4_rect.collidepoint(self.mouse_pos) and self.mouse_press[0]:
            #     self.sp_attacking = True


    def is_skill_clicked(self, mouse_pos, mana):
        """
        Checks if a skill rect is clicked and if the player has enough mana.

        Args:
            mouse_pos (tuple): The current mouse position.
            mana (int): The player's current mana.

        Returns:
            int: The index of the clicked skill, or -1 if no skill is clicked or not enough mana.
        """
        for i, rect in enumerate(self.rects):
            if (rect.collidepoint(mouse_pos)):
                if mana >= self.mana_costs[i]:
                    return i
                else:
                    print("Not enough mana!")
                    return -1
        return -1

    def can_die(self, damage):
        '''returns true if the damage taken can kill the player.'''
        return damage >= self.health

    def get_heal_multiplier(self) -> float:
        """Return effective heal multiplier including Healing Received and Grievous Wounds."""
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        grievous = (1.0 - self.grievous_wounds_reduction) if now_ms < getattr(self, 'grievous_wounds_until', 0) else 1.0
        return max(0.0, 1.0 + getattr(self, 'heal_received_per', 0.0)) * max(0.0, grievous)

    def get_mana_restore_multiplier(self) -> float:
        """Return effective mana restoration multiplier (Elixir + stacking restoration items)."""
        return max(0.0, 1.0 + getattr(self, 'mana_restore_per', 0.0))

    def get_effective_health_regen(self) -> float:
        """Return per-frame HP regen scaled by Grievous Wounds (0 while reviving or regen disabled)."""
        if getattr(self, 'reviving', False) or getattr(global_vars, 'DISABLE_HEAL_REGEN', False):
            return 0.0
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        grievous = (1.0 - self.grievous_wounds_reduction) if now_ms < getattr(self, 'grievous_wounds_until', 0) else 1.0
        return self.health_regen * max(0.0, grievous)

    def get_special_drain(self) -> float:
        """Return per-frame Special drain scaled by sp_duration_per (0 while reviving)."""
        if getattr(self, 'reviving', False):
            return 0.0
        return global_vars.SPECIAL_DURATION / (1.0 + max(0.0, getattr(self, 'special_duration_per', 0.0)))

    def _get_disable_guard_dr(self) -> float:
        """Return Iron Bulwark's highest active disable damage reduction."""
        if not getattr(self, 'has_iron_bulwark', False):
            return 0.0
        tiers = getattr(self, 'iron_bulwark_dr_tiers', None) or {}
        if getattr(self, 'frozen', False) or getattr(self, 'stunned', False):
            return float(tiers.get('freeze_stun', 0.20))
        if getattr(self, 'rooted', False):
            return float(tiers.get('root', 0.15))
        if getattr(self, 'slowed', False) and getattr(self, 'speed_multiplier', 1.0) < 1.0:
            return float(tiers.get('slow', 0.10))
        if getattr(self, 'silenced', False):
            return float(tiers.get('silence', 0.08))
        return 0.0

    def _consume_temp_hp(self, amount: float) -> float:
        """Consume universal temp_hp while keeping tracked banner/wrench sub-pools in sync."""
        absorbed = min(amount, max(0.0, self.temp_hp))
        if absorbed <= 0.0:
            return 0.0
        self.temp_hp -= absorbed
        rem = absorbed
        if self.banner_temp_hp > 0.0:
            take = min(rem, self.banner_temp_hp)
            self.banner_temp_hp -= take
            rem -= take
        if rem > 0.0 and self.wrench_temp_hp > 0.0:
            take = min(rem, self.wrench_temp_hp)
            self.wrench_temp_hp -= take
            rem -= take
        if rem > 0.0 and self.banner_static_temp_hp > 0.0:
            take = min(rem, self.banner_static_temp_hp)
            self.banner_static_temp_hp -= take
        return absorbed

    def take_damage(self, damage, add_mana_to_self=False, enemy:object=None, add_mana_to_enemy=False, mana_multiplier=1, is_basic_attack=False, damage_source='other'):
        is_crit = bool(getattr(self, '_pending_crit_popup', False))
        self._pending_crit_popup = False
        if self.is_dead() or damage is None or damage <= 0:
            return 0.0

        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        if self.is_damage_immune(damage_source):
            return 0.0

        current_time = now_ms / 1000.0
        self.last_damage_taken_time = current_time
        # Reset Unwavering Banner's 5s out-of-combat cooldown indicator whenever damaged
        for _it in getattr(self, 'items', []) or []:
            if 'banner_temp_hp' in getattr(_it, 'bonus_type', ()):
                _it.last_used = current_time

        # Distinct mitigation layers:
        # 1) Universal Damage Reduction (base DR + Iron Bulwark Disable Guard), capped at 40% PvP / 85% Campaign.
        # 2) Typed Resistance (Armor on basic attacks, Magic Resistance on skills/spells), independently capped at 40% PvP / 85% Campaign.
        max_layer_dr = CAMPAIGN_MAX_DAMAGE_REDUCTION if getattr(self, 'is_campaign', False) else PVP_MAX_DAMAGE_REDUCTION
        univ_mult = 1.0
        if self.damage_reduce > 0:
            univ_mult *= max(0.0, 1.0 - self.damage_reduce)
        disable_dr = self._get_disable_guard_dr()
        if disable_dr > 0.0:
            univ_mult *= (1.0 - disable_dr)
        eff_univ_dr = min(max_layer_dr, max(0.0, 1.0 - univ_mult))

        typed_raw = float(getattr(self, 'armor_per', 0.0)) if is_basic_attack else float(getattr(self, 'magic_resist_per', 0.0))
        eff_typed_dr = min(max_layer_dr, max(0.0, typed_raw))

        # Attacker Damage Reduction Pierce (e.g. Siegebreaker ignores 35% of DR, Armor, and Magic Resistance)
        dr_pierce = 0.0
        if (eff_univ_dr > 0.0 or eff_typed_dr > 0.0) and enemy is not None:
            dr_pierce = min(0.75, max(0.0, float(getattr(enemy, 'dr_pierce_per', 0.0))))
        if eff_univ_dr > 0.0:
            eff_univ_dr *= (1.0 - dr_pierce)
            damage *= (1.0 - eff_univ_dr)
        if eff_typed_dr > 0.0:
            eff_typed_dr *= (1.0 - dr_pierce)
            damage *= (1.0 - eff_typed_dr)
        if self.damage_increase > 0:
            damage += (damage * self.damage_increase)

        dealt_damage = max(0.0, float(damage))
        if dealt_damage <= 0.0:
            return 0.0

        # Reflect damage back to attacker (guarded against recursive return loops)
        if damage_source != 'return' and self.damage_return > 0 and enemy is not None and hasattr(enemy, 'take_damage'):
            enemy.take_damage(damage * self.damage_return, damage_source='return')

        # Absorb with attack-type-specific barrier first, then universal temp_hp
        if is_basic_attack and getattr(self, 'physical_barrier', 0.0) > 0:
            pb_absorb = min(damage, self.physical_barrier)
            self.physical_barrier -= pb_absorb
            damage -= pb_absorb
            if pb_absorb > 0:
                self.display_damage(pb_absorb, color=(235, 85, 110), is_crit=(is_crit and damage <= 0))
        elif (not is_basic_attack) and getattr(self, 'spell_barrier', 0.0) > 0:
            sb_absorb = min(damage, self.spell_barrier)
            self.spell_barrier -= sb_absorb
            damage -= sb_absorb
            if sb_absorb > 0:
                self.display_damage(sb_absorb, color=(90, 175, 255), is_crit=(is_crit and damage <= 0))

        if self.temp_hp > 0 and damage > 0:
            temp_absorb = self._consume_temp_hp(damage)
            damage -= temp_absorb
            if temp_absorb > 0:
                self.display_damage(temp_absorb, color=gold, is_crit=(is_crit and damage <= 0))

        # adds mana to the attacker
        if add_mana_to_self and enemy is not None:
            self.add_mana(damage, enemy, mana_mult=mana_multiplier)

        # adds mana to the attacked player (which is self)
        if add_mana_to_enemy:
            self.add_mana(damage, mana_mult=mana_multiplier)

        projected_hp = self.health - damage

        if is_crit and damage > 0:
            self._hp_crit_popup = True

        # Last Breath check Hook (Phase 2 wires full smooth 5s heal; Phase 1/2 compatible)
        if hasattr(self, '_try_trigger_last_breath') and self._try_trigger_last_breath(projected_hp, current_time):
            self.health = max(1.0, projected_hp)
            return dealt_damage

        # Ancient Elixir lethality check AFTER DR, barriers & temp_hp
        if projected_hp <= 0:
            if hasattr(self, '_try_trigger_ancient_elixir') and self._try_trigger_ancient_elixir(current_time, now_ms):
                return dealt_damage

        self.health = max(0, projected_hp)

        if self.health <= 0:
            self.die()  # Trigger the death process
            self.play_death_animation()  # Play death animation
        return dealt_damage

    def take_mana(self, mana, mana_burn=False):
        if self.is_dead():
            return
        self.mana = max(0, self.mana - mana)  # Ensure health doesn't go below 0

    def take_mana_burn(self, enemy, amount, burn_per:int=0):
        """Burn up to available mana and deal damage strictly from actual mana burned."""
        if self.is_dead() or self.is_invulnerable() or amount <= 0:
            return 0.0
        actual_burned = min(max(0.0, self.mana), amount)
        if actual_burned <= 0.0:
            return 0.0
        self.mana = max(0.0, self.mana - actual_burned)
        mana_to_damage = actual_burned * burn_per
        if mana_to_damage > 0 and enemy is not None and hasattr(enemy, 'take_damage'):
            enemy.take_damage(mana_to_damage, enemy=None, damage_source='mana_burn')
        return actual_burned

    def is_dead(self):
        return hasattr(self, "health") and self.health <= LITERAL_HEALTH_DEAD
    
    def take_heal(self, heal): # add health
        if self.is_dead() or heal <= 0:
            return
        effective_heal = heal * self.get_heal_multiplier()
        if effective_heal <= 0:
            return
        self.health = min(self.max_health, max(0, self.health + effective_heal))

    def take_temp_hp(self, temp_heal): # add health
        if self.is_dead():
            return
        self.temp_hp = max(0, self.temp_hp + temp_heal)
        self.display_damage(temp_heal, color=gold, size=25)

    def add_mana(self, mana, enemy:object=None, mana_mult=1): # add mana
        if enemy is not None: #called by take damage, adds mana to attacker if enemy is not None
            m_boost = enemy.get_mana_restore_multiplier() if hasattr(enemy, 'get_mana_restore_multiplier') else 1.0
            enemy.mana = max(0, min(enemy.max_mana, enemy.mana + (mana * mana_mult * m_boost)))
        else:
            m_boost = self.get_mana_restore_multiplier()
            self.mana = max(0, min(self.max_mana, self.mana + (mana * mana_mult * m_boost))) # add mana to hero

    def queue_mana_essence(self, amount: float, now_ms: int = None):
        """O(1) buffered Mana Essence refund: queues mana paid over 5 ticks (1s interval), refreshing duration on hit."""
        if amount <= 0.0 or self.is_dead():
            return
        if now_ms is None:
            now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        self._mana_essence_pool = float(getattr(self, '_mana_essence_pool', 0.0)) + float(amount)
        self._mana_essence_ticks_left = 5
        self._mana_essence_end_ms = int(now_ms) + 5000
        if int(getattr(self, '_mana_essence_next_tick_ms', 0) or 0) <= 0:
            self._mana_essence_next_tick_ms = int(now_ms) + 1000

    def take_special(self, amount):
        if self.is_dead() or getattr(self, 'reviving', False):
            return
        if amount > 0:
            if getattr(self, 'is_campaign', False):
                amount *= getattr(global_vars, 'CAMPAIGN_SPECIAL_GAIN_MULT', 0.20)
            if getattr(self, 'special_active', False):
                amount *= getattr(global_vars, 'SPECIAL_ACTIVE_GAIN_MULT', 0.20)
            if self.special_increase > 0:
                amount += (amount * self.special_increase)
        self.special = max(0, min(self.max_special, self.special + amount))

    def draw_distance(self, enemy): # self.enemy_distance = int(abs(self.player.x_pos - self.x_pos))
        # Accept either a single enemy object or a list of enemies
        font = global_vars.get_font(20)
        target = None
        # If a list was passed, pick the nearest valid enemy
        if isinstance(enemy, (list, tuple)):
            candidates = [e for e in enemy if e is not None and hasattr(e, 'x_pos')]
            if not candidates:
                return
            target = min(candidates, key=lambda e: abs(self.x_pos - getattr(e, 'x_pos', self.x_pos)))
        else:
            target = enemy

        if target is None or not hasattr(target, 'x_pos'):
            return

        try:
            enemy_distance = int(abs(self.x_pos - target.x_pos))
        except Exception:
            return

        w_surf = getattr(global_vars, 'WORLD_SURFACE', None) or screen
        enemy_distance_surf = font.render(str(enemy_distance), TEXT_ANTI_ALIASING, 'Red')
        w_surf.blit(enemy_distance_surf, (self.x_pos, self.y_pos - 120))
        left = self.x_pos if target.x_pos > self.x_pos else target.x_pos
        line_rect = pygame.rect.Rect((left), self.y_pos - 60, enemy_distance, 2)
        pygame.draw.rect(w_surf, 'Red', line_rect)
    
    def stun(self, stunned, x_pos, y_pos, adjust_y_pos, jump_force=DEFAULT_JUMP_FORCE, gravity=DEFAULT_GRAVITY, source=None):
        """Highest lockdown: knock-up/airborne stun locks movement, basic attacks, and ALL skills until landing."""
        if self.is_dead():
            return
        _is_hostile = (source is None) or (getattr(source, 'who_attacks', None) is not self)
        if stunned and _is_hostile and self.is_cc_immune():
            return
        if stunned:
            self.stunned = True
            if source is not None:
                self._stun_source = source
            self.jumping = True
            self.on_platform = None
            self.running = False
            self.attacking1 = False
            self.attacking2 = False
            self.attacking3 = False
            self.basic_attacking = False
            self.y_velocity = 0
            target_y = y_pos - adjust_y_pos
            # Ensure knock-up/airborne stun never lifts any hero's hitbox above the stun attack's hitbox
            if source is not None and hasattr(source, 'hitbox_rect') and source.hitbox_rect.height > 0:
                min_y = source.hitbox_rect.top + 16
                if target_y < min_y:
                    target_y = min_y
            self.y_pos = target_y
            self.x_pos = x_pos
            if _is_hostile:
                self._try_trigger_unbound_shackle()
            
        
    def movement_status(self, type, source=None, slow_rate=0.5):
        '''
        Apply frozen or rooted status
        type: freeze/root, 1=freeze, 2=root, 3=slow:tuple(slow, slow rate)
        mode: (or type)
            1 - while collides player, effect active, else none (collision only)
            2 - when collides player, effect active, until attack ends (if hit once)
            3 - effect active, until attack ends (full duration)
        '''
        if self.is_dead():
            return

        # Ensure storage structures exist
        if not hasattr(self, "_freeze_sources"):
            self._freeze_sources = []
        if not hasattr(self, "_root_sources"):
            self._root_sources = []
        if not hasattr(self, "_slow_sources"):
            self._slow_sources = []
        if not hasattr(self, "_silence_sources"):
            self._silence_sources = []

        _is_hostile = (source is None) or (getattr(source, 'who_attacks', None) is not self)
        if _is_hostile and self.is_cc_immune() and not (type == 3 and float(slow_rate) >= 1.0):
            return

        if type == 1:  # Freeze
            # add source if not already present
            if source not in self._freeze_sources:
                self._freeze_sources.append(source)
            # set flag if not already
            if not getattr(self, "frozen", False):
                self.running = False
                self.frozen = True
            if _is_hostile:
                self._try_trigger_unbound_shackle()

        elif type == 2:  # Root
            if source not in self._root_sources:
                self._root_sources.append(source)
            if not getattr(self, "rooted", False):
                self.running = False
                self.rooted = True
            if _is_hostile:
                self._try_trigger_unbound_shackle()

        if type == 3:  # Slow (only slow_rate < 1.0 is an actual slow; >= 1.0 is a speed buff/haste!)
            if not hasattr(self, "_slow_source_rates"):
                self._slow_source_rates = {}
            new_rate = float(slow_rate)
            changed = (source not in self._slow_sources) or (self._slow_source_rates.get(id(source)) != new_rate)
            if source not in self._slow_sources:
                self._slow_sources.append(source)
            self._slow_source_rates[id(source)] = new_rate
            if changed:
                self._recompute_slow_state()
            if _is_hostile and new_rate < 1.0:
                self._try_trigger_unbound_shackle()

        if type == 4:  # Silence (does NOT restrict movement -> does not trigger Unbound Shackle)
            if source not in self._silence_sources:
                self._silence_sources.append(source)
            if not getattr(self, "silenced", False):
                self.silenced = True

    def _recompute_slow_state(self):
        """Prune dead slow/haste sources and recompute speed_multiplier across remaining sources."""
        if not hasattr(self, "_slow_sources"):
            self._slow_sources = []
        rates = getattr(self, "_slow_source_rates", None)
        if rates is None:
            rates = {}
            self._slow_source_rates = rates
        alive_sources = []
        for src in self._slow_sources:
            if src is not None and hasattr(src, "alive") and not src.alive():
                rates.pop(id(src), None)
                continue
            alive_sources.append(src)
        self._slow_sources = alive_sources
        base_spd = getattr(self, 'default_speed', getattr(self, 'speed', 0))
        if getattr(self, 'was_hasted', False):
            h_ms = getattr(self, '_active_haste_ms', getattr(self, 'haste_move_speed', 1.0))
            base_spd = base_spd * h_ms
        if not alive_sources:
            self.slowed = False
            self.speed_multiplier = 1.0
            self.slow_speed = base_spd
            return
        self.slowed = True
        self.speed_multiplier = compute_effective_slow_rate(alive_sources, rates)
        self.slow_speed = base_spd * self.speed_multiplier

        # print(f"APPLY status {'freeze' if type == 1 else 'root' if type == 2 else 'slow'} from {source} in {self._freeze_sources if type == 1 else self._root_sources if type == 2 else self._slow_sources}")
    def remove_movement_status(self, type, source=None, slow_rate=1.0):
        """
        Remove frozen or rooted status only if *all* sources are cleared.
        """
        """
        Remove the named status only for the given source.
        If source is None, force-remove all sources and the status.
        """
        # Ensure storage structures exist
        if not hasattr(self, "_freeze_sources"):
            self._freeze_sources = []
        if not hasattr(self, "_root_sources"):
            self._root_sources = []
        if not hasattr(self, "_slow_sources"):
            self._slow_sources = []
        if not hasattr(self, "_silence_sources"):
            self._silence_sources = []

        if type == 1:  # Freeze
            if source is None:
                # force remove all freezes
                self._freeze_sources.clear()
            else:
                # remove specific source if present
                try:
                    self._freeze_sources.remove(source)
                except ValueError:
                    pass
            # clear flag only if no other sources remain
            if len(self._freeze_sources) == 0:
                self.frozen = False
                # additional cleanup
                self.running = getattr(self, "running", False)
                # optional: reset velocities if relevant (or let physics resume)
                # self.velocity = pygame.math.Vector2(whatever)  # if you want

        elif type == 2:  # Root
            if source is None:
                self._root_sources.clear()
            else:
                try:
                    self._root_sources.remove(source)
                except ValueError:
                    pass

            if len(self._root_sources) == 0:
                self.rooted = False
                self.running = getattr(self, "running", False)

        elif type == 3:
            if not hasattr(self, "_slow_source_rates"):
                self._slow_source_rates = {}
            if source is None:
                self._slow_sources.clear()
                self._slow_source_rates.clear()
            else:
                try:
                    self._slow_sources.remove(source)
                except ValueError:
                    pass
                self._slow_source_rates.pop(id(source), None)
            self._recompute_slow_state()
            
        elif type == 4:  # Silence
            if source is None:
                self._silence_sources.clear()
            else:
                try:
                    self._silence_sources.remove(source)
                except ValueError:
                    pass
            if len(self._silence_sources) == 0:
                self.silenced = False

        # print(f"REMOVE status {'freeze' if type == 1 else 'root' if type == 2 else 'slow'} from {source} in {self._freeze_sources if type == 1 else self._root_sources if type == 2 else self._slow_sources}")
                
    def draw_movement_status(self, screen, display=False):
        if display:
            if self.frozen or self.rooted:
                # Calculate overlay dimensions: 1/4 height from ground up
                overlay_height = self.hitbox_rect.height // (4 if self.rooted else 1)
                overlay_rect = pygame.Rect(
                    self.hitbox_rect.x,
                    self.hitbox_rect.bottom - overlay_height,  # from ground up
                    self.hitbox_rect.width,
                    overlay_height
                )

                # Choose color based on status
                if self.frozen:
                    color = (0, 100, 255, 50) # translucent blue
                elif self.rooted:
                    color = (139, 69, 19, 50) # brown, translucent
                elif self.silenced:
                    color = (100, 100, 100, 50)  # gray
                else:
                    color = (255, 255, 255, 0) # ???


                # Create surface for transparency
                overlay = pygame.Surface((overlay_rect.width, overlay_rect.height), pygame.SRCALPHA)
                overlay.fill(color)
                screen.blit(overlay, overlay_rect.topleft)

        # Optional: Draw hitbox outline (for debugging)
        # pygame.draw.rect(screen, (0, 255, 0), self.hitbox_rect, 2)

    def handle_speed(self):
        if self.slowed:
            self.speed = self.slow_speed
        else:
            base_spd = self.default_speed
            if getattr(self, 'was_hasted', False):
                h_ms = getattr(self, '_active_haste_ms', getattr(self, 'haste_move_speed', 1.0))
                base_spd = base_spd * h_ms
            self.speed = base_spd
            
    def animate_reverse(self, frames, progress):
        """Return frame from `frames` indexed in reverse for progress in [0.0, 1.0]."""
        if not frames:
            return None
        n = len(frames)
        rev_idx = max(0, min(n - 1, int(round((1.0 - max(0.0, min(1.0, progress))) * (n - 1)))))
        return frames[rev_idx]

    def update_revive(self):
        """Animate Ancient Elixir 5.0s revive state, ramp HP to REVIVE_HP_RATIO, and pause action/CDs."""
        if not getattr(self, 'reviving', False):
            return

        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        last_ms = getattr(self, '_revive_last_tick_ms', now_ms)
        dt_ms = max(0, now_ms - last_ms)
        self._revive_last_tick_ms = now_ms

        # Lock out all actions/movement while reviving
        self.running = False
        self.attacking1 = False
        self.attacking2 = False
        self.attacking3 = False
        self.sp_attacking = False
        self.basic_attacking = False

        # Pause skill cooldowns and item cooldowns by advancing timestamps
        if dt_ms > 0:
            for sk in list(getattr(self, 'attacks', [])) + list(getattr(self, 'attacks_special', [])):
                if hasattr(sk, 'last_used_time'):
                    sk.last_used_time += dt_ms
            if hasattr(self, 'last_basic_attack_time'):
                self.last_basic_attack_time += dt_ms
            dt_s = dt_ms / 1000.0
            for it in getattr(self, 'items', []) or []:
                if hasattr(it, 'last_used'):
                    it.last_used += dt_s

        dur_ms = max(1, int(getattr(self, 'revive_duration_ms', 4000)))
        elapsed_ms = max(0, now_ms - int(getattr(self, 'revive_start_time', now_ms)))
        progress = min(1.0, elapsed_ms / dur_ms)

        _is_lan_p2 = (
            global_vars.active_net_client is not None
            and global_vars.active_net_client.my_player_type == 2
        )
        target_hp = self.max_health * float(getattr(self, 'REVIVE_HP_RATIO', 0.35))
        if not _is_lan_p2:
            # 0.0s-3.5s (progress < 0.70): collapsed & fallen, HP holds at 1.0 (hidden while invulnerable).
            # 3.5s-5.0s (progress >= 0.70): reverse animation plays and HP regenerates fast to target_hp.
            if progress < 0.70:
                self.health = 1.0
            else:
                rev_p = (progress - 0.70) / 0.30
                self.health = max(1.0, min(self.max_health, 1.0 + (target_hp - 1.0) * rev_p))
            self.last_health = self.health

        death_frames = self.player_death if self.facing_right else getattr(self, 'player_death_flipped', self.player_death)
        if death_frames:
            n = len(death_frames)
            if progress < 0.30:
                idx = max(0, min(n - 1, int((progress / 0.30) * n)))
                self.image = death_frames[idx]
            elif progress < 0.70:
                self.image = death_frames[-1]
            else:
                rev_p = (progress - 0.70) / 0.30
                frame = self.animate_reverse(death_frames, rev_p)
                if frame is not None:
                    self.image = frame

        if elapsed_ms >= dur_ms:
            self.reviving = False
            if not _is_lan_p2:
                self.health = max(self.health, min(self.max_health, target_hp))
                self.last_health = self.health
                self.white_health_p1 = self.health
                self.white_health_p2 = self.health
                # 1.0s free invulnerability grace after reviving (6.0s total from lethal trigger)
                self.damage_immune_until = max(getattr(self, 'damage_immune_until', 0), now_ms + 1000)
            self.player_death_index = 0
            if hasattr(self, 'player_death_index_flipped'):
                self.player_death_index_flipped = 0

    def _try_trigger_last_breath(self, projected_hp, current_time):
        """Trigger Last Breath at <=30% HP (including lethal burst) for a smooth animation-synced heal."""
        if getattr(self, 'reviving', False) or self.is_dead():
            return False
        _is_lan_p2 = (
            global_vars.active_net_client is not None
            and global_vars.active_net_client.my_player_type == 2
        )
        if _is_lan_p2:
            return False
        if projected_hp > self.max_health * 0.30:
            return False
        for item in getattr(self, 'items', []) or []:
            if 'heal_when_low' in item.bonus_type and (current_time - item.last_used) >= item.cooldown:
                heal_mult = float(item.info['heal_when_low'])
                total_base_heal = max(0.0, self.strength * heal_mult)
                frames = getattr(item, 'attack_frames', None)
                if frames:
                    dur_s = (len(frames) * float(item.attack_frame_duration) * float(item.attack_repeat)) / 1000.0
                else:
                    dur_s = 5.0
                dur_s = max(0.1, dur_s)

                item.last_used = current_time
                self._last_breath_active = True
                self._last_breath_remaining_base = total_base_heal
                self._last_breath_rate_base = total_base_heal / dur_s
                self._last_breath_dur_s = dur_s
                self._last_breath_end_time_s = current_time + dur_s
                self._last_breath_last_tick_s = current_time

                if frames:
                    from heroes import Attack_Display
                    bx, by = self.get_body_center()
                    attack_display.add(Attack_Display(
                        x=bx, y=by,
                        frames=frames,
                        frame_duration=item.attack_frame_duration,
                        repeat_animation=item.attack_repeat,
                        dmg=0, final_dmg=0,
                        who_attacks=self, who_attacked=self.enemy,
                        speed=0, moving=False, heal=False,
                        continuous_dmg=False, per_end_dmg=(False, False),
                        disable_collide=True, stun=(False, 0),
                        sound=(False, None, None, None), kill_collide=False,
                        follow=(False, True), follow_self=True, follow_offset=(0, 0)
                    ))
                    emit_lan_vfx_event('last_breath', target_hero=self)
                return True
        return False

    def _try_trigger_ancient_elixir(self, current_time, now_ms):
        """Trigger Ancient Elixir on lethal blow after DR/barriers/Temp HP."""
        if getattr(self, 'reviving', False) or self.is_dead():
            return False
        _is_lan_p2 = (
            global_vars.active_net_client is not None
            and global_vars.active_net_client.my_player_type == 2
        )
        if _is_lan_p2:
            return False
        for item in getattr(self, 'items', []) or []:
            if 'immortality' in item.bonus_type and (current_time - item.last_used) >= item.cooldown:
                frames = getattr(item, 'attack_frames', None)
                if frames:
                    revive_ms = int(round(len(frames) * float(item.attack_frame_duration) * float(item.attack_repeat)))
                else:
                    revive_ms = 4000
                item.last_used = current_time
                rd = getattr(item, 'raw_data', None) or {}
                base_rev = float(rd.get('revive_hp_ratio', 0.45))
                forge_rev = getattr(item, 'forge_revive_hp_ratio', None)
                self.REVIVE_HP_RATIO = float(forge_rev) if forge_rev is not None else base_rev
                revive_dur = max(1000, revive_ms)
                self.health = 1.0
                self.last_health = 1.0
                self.white_health_p1 = 0.0
                self.white_health_p2 = 0.0
                self.reviving = True
                self.revive_start_time = now_ms
                self.revive_duration_ms = revive_dur
                self._revive_last_tick_ms = now_ms
                # Full 6.0s invulnerability (5.0s revive animation + 1.0s free grace after standing up)
                self._revive_invuln_dur_ms = revive_dur + 1000
                self._revive_invuln_until = now_ms + self._revive_invuln_dur_ms
                self.damage_immune_until = max(getattr(self, 'damage_immune_until', 0), self._revive_invuln_until)
                self.running = False
                self.attacking1 = False
                self.attacking2 = False
                self.attacking3 = False
                self.sp_attacking = False
                self.basic_attacking = False

                if frames:
                    from heroes import Attack_Display
                    bx, by = self.get_body_center()
                    attack_display.add(Attack_Display(
                        x=bx, y=by,
                        frames=frames,
                        frame_duration=item.attack_frame_duration,
                        repeat_animation=item.attack_repeat,
                        dmg=0, final_dmg=0,
                        who_attacks=self, who_attacked=self.enemy,
                        speed=0, moving=False, heal=False,
                        continuous_dmg=False, per_end_dmg=(False, False),
                        disable_collide=True, stun=(False, 0),
                        sound=(False, None, None, None), kill_collide=False,
                        follow=(False, True), follow_self=True, follow_offset=(0, 0)
                    ))
                    emit_lan_vfx_event('ancient_elixir', target_hero=self)
                return True
        return False

    def _try_trigger_unbound_shackle(self):
        """Grant brief damage immunity & zero outgoing damage when hit by a movement-restricting disable (Freeze, Stun, Slow, Root)."""
        if not getattr(self, 'has_unbound_shackle', False) or self.is_dead() or getattr(self, 'reviving', False):
            return False
        _is_lan_p2 = (
            global_vars.active_net_client is not None
            and global_vars.active_net_client.my_player_type == 2
        )
        if _is_lan_p2:
            return False
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        current_time = now_ms / 1000.0
        for item in getattr(self, 'items', []) or []:
            if 'unbound_shackle' in item.bonus_type and (current_time - item.last_used) >= item.cooldown:
                item.last_used = current_time
                dur_ms = int(float(getattr(self, 'unbound_shackle_duration', item.info.get('unbound_shackle', 1.5))) * 1000)
                self._shackle_immune_dur_ms = dur_ms
                self._shackle_immune_until = now_ms + dur_ms
                self.damage_immune_until = max(getattr(self, 'damage_immune_until', 0), self._shackle_immune_until)
                self.outgoing_damage_zero_until = now_ms + dur_ms

                frames = getattr(item, 'attack_frames', None)
                if frames:
                    from heroes import Attack_Display
                    n_frames = max(1, len(frames))
                    repeat_cnt = max(1, int(getattr(item, 'attack_repeat', 2)))
                    frame_dur = max(16.0, dur_ms / float(n_frames * repeat_cnt))
                    while frame_dur > 100.0:
                        repeat_cnt += 1
                        frame_dur = max(16.0, dur_ms / float(n_frames * repeat_cnt))
                    bx, by = self.get_body_center()
                    attack_display.add(Attack_Display(
                        x=bx, y=by,
                        frames=frames,
                        frame_duration=frame_dur,
                        repeat_animation=repeat_cnt,
                        dmg=0, final_dmg=0,
                        who_attacks=self, who_attacked=self.enemy,
                        speed=0, moving=False, heal=False,
                        continuous_dmg=False, per_end_dmg=(False, False),
                        disable_collide=True, stun=(False, 0),
                        sound=(False, None, None, None), kill_collide=False,
                        follow=(False, True), follow_self=True, follow_offset=(0, 0)
                    ))
                    emit_lan_vfx_event('unbound_shackle', target_hero=self, extra={'dur_ms': dur_ms})
                return True
        return False

    def apply_grievous_wounds(self, duration_ms=4000, reduction=0.50, source=None, dps=2.5):
        """Inflict or refresh Grievous Wounds (+ poison DoT) with a single non-duplicating VFX overlay."""
        apply_grievous_wounds_effect(self, duration_ms=duration_ms, reduction=reduction, dps=dps, attacker=source)

    def add_slow_burn_stack(self, total_dmg, attacker, now_ms=None, duration_ms=None, tick_interval_ms=None):
        """Queue an independent non-refreshing Slow Burn stack from Fire Wizard spells."""
        add_slow_burn_stack_effect(
            self, total_dmg, attacker, now_ms=now_ms,
            duration_ms=duration_ms, tick_interval_ms=tick_interval_ms,
        )

    def get_trait_mana_regen_mult(self) -> float:
        """Override on heroes with trait multipliers on mana regen (e.g. Wanderer Magician)."""
        return 1.0

    def bind_skill_hero_refs(self):
        """Ensure every Attacks entry on self.attacks and self.attacks_special holds hero=self."""
        for lst_name in ('attacks', 'attacks_special'):
            for sk in getattr(self, lst_name, None) or ():
                if getattr(sk, 'hero', None) is None:
                    sk.hero = self

    def die(self):
        if not self.is_dead():  # Check if the player is already dead
            self.health = 0  # Ensure the health is set to 0 when dying
            self.winner = 2 if self.player_type == 1 else 1  # Set the winner

    def move_to_screen(self): # drag the player when out of bounds
        right_bound = getattr(self, 'limit_movement_right', width)
        left_bound = getattr(self, 'limit_movement_left', 0)
        if self.x_pos > right_bound:
            self.x_pos -= 3
        if self.x_pos < left_bound:
            self.x_pos += 3













    def calculate_effective_as(self):
        """Effective Attack Speed.
        
        calculates:
        (base attack speed + attack speed from agility + flat attack speed from items) * attack speed multiplier

        required:
        - current agility
        - base attack speed
        - attack speed from items
        - attack speed multiplier

        """
        as_from_agility = self.agility * global_vars.AGILITY_AS_BONUS
        base_with_agility = self.base_attack_speed + as_from_agility
        effective_as = base_with_agility + self.bonus_attack_speed_flat# - self.flat_as_reduction
        total_percent = 1 + self.bonus_attack_speed_per# - self.percent_as_reduction
        effective_as *= max(0.0, total_percent)
        max_as = global_vars.MAX_ATTACK_SPEED
        if getattr(self, 'is_campaign', False):
            try:
                from campaign_upgrades import get_campaign_caps
                camp_as_cap = get_campaign_caps().get('attack_speed')
                if camp_as_cap is not None:
                    max_as = min(max_as, float(camp_as_cap))
            except Exception:
                pass
        return max(global_vars.MIN_ATTACK_SPEED, min(max_as, effective_as))

    _DEFENSE_CAP_AUTO = object()

    def get_defense_cap(self):
        """Return active per-layer cap for DR, Armor, and Magic Resistance (40% PvP, 85% Campaign)."""
        if getattr(self, 'is_campaign', False):
            try:
                from campaign_upgrades import get_campaign_caps
                raw_cap = get_campaign_caps().get('dmg_reduce_per', CAMPAIGN_MAX_DAMAGE_REDUCTION)
                return float(raw_cap) if raw_cap is not None else None
            except Exception:
                return CAMPAIGN_MAX_DAMAGE_REDUCTION
        return PVP_MAX_DAMAGE_REDUCTION

    def calculate_effective_armor(self, dr_limit=_DEFENSE_CAP_AUTO):
        """Compute live Armor = clamp(base_armor + agility * AGILITY_ARMOR_BONUS + item_armor, 0, dr_limit)."""
        if dr_limit is self._DEFENSE_CAP_AUTO:
            dr_limit = self.get_defense_cap()
        raw = (
            float(getattr(self, 'base_armor', 0.0) or 0.0)
            + float(getattr(self, 'agility', 0.0) or 0.0) * float(getattr(global_vars, 'AGILITY_ARMOR_BONUS', 0.0))
            + float(getattr(self, '_item_armor_per', 0.0) or 0.0)
        )
        val = max(0.0, raw)
        if dr_limit is not None:
            val = min(val, float(dr_limit))
        return val

    def calculate_effective_magic_resist(self, dr_limit=_DEFENSE_CAP_AUTO):
        """Compute live Magic Resistance = clamp(base_magic_resist + intelligence * INTELLIGENCE_MR_BONUS + item_mr, 0, dr_limit)."""
        if dr_limit is self._DEFENSE_CAP_AUTO:
            dr_limit = self.get_defense_cap()
        raw = (
            float(getattr(self, 'base_magic_resist', 0.0) or 0.0)
            + float(getattr(self, 'intelligence', 0.0) or 0.0) * float(getattr(global_vars, 'INTELLIGENCE_MR_BONUS', 0.0))
            + float(getattr(self, '_item_magic_resist_per', 0.0) or 0.0)
        )
        val = max(0.0, raw)
        if dr_limit is not None:
            val = min(val, float(dr_limit))
        return val

    def recalculate_resistances(self, dr_limit=_DEFENSE_CAP_AUTO):
        """Recompute live armor_per and magic_resist_per from base values, AGI/INT scaling, and item bonuses."""
        self.armor_per = self.calculate_effective_armor(dr_limit=dr_limit)
        self.magic_resist_per = self.calculate_effective_magic_resist(dr_limit=dr_limit)

    def calculate_basic_attack_interval(self):
        """Interval in ms: BAT / (AS / 100).
        
        base attack time / (total attack speed / 100)"""
        effective_as = self.calculate_effective_as()
        return self.base_attack_time / (effective_as / 100)

    def can_basic_attack(self):
        """Check if interval has passed and player is able to basic attack."""
        if self.is_dead() or self.frozen or self.stunned or getattr(self, 'reviving', False):
            return False
        current_time = pygame.time.get_ticks()
        return current_time - self.last_basic_attack_time >= self.calculate_basic_attack_interval()

    def calculate_attack_animation_speed(self):
        '''handles how fast the basic animation when attacking.
        
        requires:
            - attack speed: total attack speed
            - base attack speed: hero attack speed
            - attack speed modifier: how fast the animation is going (ratio)
        returns -> animation speed for basic attack 
        '''
        attack_speed = self.attack_speed / self.base_attack_speed
        reduced_value = attack_speed ** self.attack_speed_modifier
        return max(self.min_animation_speed, self.base_animation_speed / reduced_value)








            
    # ------------------------ HELPERS ------------------------
    def is_busy_attacking(self):
        """Returns True if the player is currently performing any attack."""
        return self.attacking1 or self.attacking2 or self.attacking3 or self.sp_attacking or self.basic_attacking

    def is_not_attacking(self):
        """Returns True if the player is not performing any skill or attack."""
        return not self.is_busy_attacking()
    
    def is_pressing(self, hotkey):
        '''Returns True if hotkey provided is pressed'''
        return hotkey

    def is_in_basic_mode(self):
        '''Return True if not special active.'''
        return not self.special_active
    
    def is_in_special_mode(self):
        '''Return True if special active.'''
        return self.special_active

    def is_slowed(self):
        '''return true if slowed'''
        return self.slowed
    
    def is_frozen(self):
        '''return true if frozen'''
        return self.frozen
    
    def is_silenced(self):
        '''return true if silenced'''
        return self.silenced

    def is_stunned(self):
        '''return true if stunned/knocked-up airborne'''
        return self.stunned
    
    def can_move(self):
        """Return True if the player can move (not frozen, rooted, stunned, reviving, or dead)."""
        return not (self.is_dead() or self.frozen or self.rooted or self.stunned or getattr(self, 'reviving', False))

    def can_cast(self):
        """Return True if the player can use skills (not frozen, silenced, stunned, reviving, or dead)."""
        return not (self.is_dead() or self.frozen or self.silenced or self.stunned or getattr(self, 'reviving', False))
    
    def draw_hp(self):
        pass

    def is_using_skill_1(self):
        """Returns True if the player is currently performing skill 1."""
        return self.attacking1

    def is_using_skill_2(self):
        """Returns True if the player is currently performing skill 2."""
        return self.attacking2

    def is_using_skill_3(self):
        """Returns True if the player is currently performing skill 3."""
        return self.attacking3
    
    def is_using_skill_4(self):
            """Returns True if the player is performing the special attack."""
            return self.sp_attacking
    
    def is_using_basic_attack(self):
        """Returns True if the player is performing a basic attack."""
        return self.basic_attacking

    def can_cast_skill(self):
        """
        Returns True if the player is able to cast a skill.
        Handles silenced/frozen/stunned/reviving states automatically.
        """
        if self.is_dead() or self.frozen or self.silenced or self.stunned or getattr(self, 'reviving', False):
            return False
        return True

    def _effective_skill_mana_cost(self, attack_obj, is_special=None):
        """Return actual required mana for casting, accounting for hero-specific mana traits."""
        if attack_obj is None:
            return 0
        cost = getattr(attack_obj, 'mana_cost', 0)
        if is_special is None:
            is_special = (attack_obj in getattr(self, 'attacks_special', ()))
        if not getattr(attack_obj, 'special_skill', False) and hasattr(self, 'get_effective_mana_cost'):
            try:
                return float(self.get_effective_mana_cost(cost, is_special))
            except Exception:
                pass
        return cost

    def can_cast_specific_skill(self, skill_index):
        """Returns True if the specific skill is ready and player can cast it."""
        atk = self.attacks[skill_index]
        return self.can_cast_skill() and atk.is_ready() and self.mana >= self._effective_skill_mana_cost(atk, False)

    def is_special_active(self):
        """Returns True if the player is in special mode."""
        return self.special_active

    def is_jumping(self):
        """Returns True if player is jumping."""
        return self.jumping

    def is_moving(self) -> bool:
        """Returns True if player is currently moving horizontally."""
        return self.running

    def is_facing_right(self):
        """Returns True if player is currently facing right."""
        return self.facing_right
    
    def regen_per_second(self, amount, fps=FPS) -> float:
        return amount / fps


    # ------------------------ Attack_Display class HELPERS ------------------------
    def attack_frame_count(self, default:pygame.Surface| list, flipped:pygame.Surface | list=None):
        """Returns the default frames when player is facing right, otherwise returns the flipped frames, as long as the flipped is provided.
        \nWhen only default is provided, always returns the default value. \n\nAccepts a list of attack frames.
        - default = surface list
        - flipped (optiona = flipped surface list"""
        return default if self.facing_right else flipped if flipped is not None else default
        
    def attack_position(self, target:object, axis:str='x', offset:int=0, require_facing:bool=False, positioning:str='centerx') -> int:
        """Returns x/y coordinate based on the target and offset starting from player.
        \nSet the offset either positive/negative values.
        - self.rect = starting position from player
        - self.target = starting position from detected enemy player
        - target (int value returned by particular method (self.target_enemy())) = starting position at specific position (probably the target)"""
        if axis == 'x':
            if positioning == 'centerx':
                position = target.centerx
        elif axis == 'y':
            #default to centery, for now.
            positioning = 'centery'
            if positioning == 'centery':
                position = target.centery
        # -----------------------------------------
        # Just checking the additional value if center x/y is not provided.
        if positioning not in ['centerx', 'centery']:
            if positioning == 'bottom':
                position = target.bottom
            elif positioning == 'left':
                position = target.left
            elif positioning == 'right':
                position = target.right
            elif positioning == 'top':
                position = target.top
        # -----------------------------------------
        if require_facing:
            final_position = position + offset if self.facing_right else position - offset
        else:
            final_position = position + offset
        return final_position

    def calculate_hitbox_size(self, attack_surfaces:list[pygame.Surface], hitbox_modifier=0.6):
        hitbox_size = attack_surfaces[0].get_width() * hitbox_modifier
        # print(hitbox_size)
        # print(attack_surfaces[0].get_width())
        # print(hitbox_size/2)
        return hitbox_size/2

    def calculate_attack_range(self, cast_range, attack_hitbox_size, speed, frame_count, frame_duration, fps=global_vars.FPS, repeat=1):
        total_life_seconds = (frame_count * (frame_duration * repeat)) / 1000
        total_ticks = total_life_seconds * fps
        distance = speed * total_ticks
        
        return int(cast_range + distance + attack_hitbox_size)
    
    def get_frame_duration(total_seconds, frames, repeat_animation):
        return (total_seconds * 1000) / (frames * repeat_animation)

    def dmg_per_frame(self, total_dmg, frames):
        '''calculates damage per frame based on how many frames the attack has.'''
        return total_dmg / max(1, len(frames))

    def count_atk_frames(self, frames):
        '''counts how many frames in a single attack list.'''
        return len(frames)
    
    def directional_speed(self, speed):
        '''Automatically computes speed if facing right or not.
        
        Can be negative value if reversing.'''
        return speed if self.facing_right else -speed
    def is_skill_ready(self, attack_mode, skill):
        '''Check if skill is ready and have enough mana to use.

        Guide:
            0 - skill 1
            1 - skill 2
            2 - skill 3
            3 - skill 4
            4 - basic attack
            5 - activate special (basic mode only)'''
        atk = attack_mode[skill]
        is_sp = (attack_mode is getattr(self, 'attacks_special', None))
        return self.mana >= self._effective_skill_mana_cost(atk, is_sp) and atk.is_ready()

    def consume_mana(self, attack_mode, skill):
        '''Consumes mana when skill is used.

        Guide:
            0 - skill 1
            1 - skill 2
            2 - skill 3
            3 - skill 4
            4 - basic attack
            5 - activate special (basic mode only)'''
        self.mana -= attack_mode[skill].mana_cost
        
    def reset_skill_cooldown(self, attack_mode, skill, current_time):
        '''Sets the skill cooldown.

        Guide:
            0 - skill 1
            1 - skill 2
            2 - skill 3
            3 - skill 4
            4 - basic attack
            5 - activate special (basic mode only)'''
        attack_mode[skill].last_used_time = current_time
        # Stamp originating skill icon & name onto all newly spawned Attack_Display sprites for this skill
        # so debuff/stun icons persist for the full debuff lifetime and never turn gray after cast finishes.
        try:
            sk_obj = attack_mode[skill]
            sk_icon = getattr(sk_obj, 'skill_img', None)
            sk_name = getattr(sk_obj, 'skill_name', None)
            hero_name = self.__class__.__name__.replace('_', ' ')
            is_sp_skill = (attack_mode is getattr(self, 'attacks_special', None))
            if skill == 3:
                self._sp_cast_is_special = is_sp_skill
            for atk in attack_display:
                if getattr(atk, 'who_attacks', None) is self and getattr(atk, '_source_skill_icon', None) is None:
                    atk._source_skill_icon = sk_icon
                    atk._source_skill_name = sk_name
                    atk._source_hero_name = hero_name
                    atk._source_is_special = is_sp_skill
                    atk._source_skill_idx = skill
        except Exception:
            pass
        nc = global_vars.active_net_client
        if (
            nc is not None
            and nc.phase == 'playing'
            and nc.my_player_type == 1
            and getattr(self, 'player_type', None) in (1, 2)
            and not getattr(self, 'is_summon', False)
            and not getattr(self, '_replaying_skill_event', False)
        ):
            nc.send_skill_event(
                hero=int(self.player_type),
                skill=skill + 1,
                special_active=(attack_mode is self.attacks_special),
                x=getattr(self, 'x_pos', None),
                y=getattr(self, 'y_pos', None),
                facing_right=getattr(self, 'facing_right', True),
                jumping=getattr(self, 'jumping', False),
                flying=getattr(self, 'flying', False),
                invisible=getattr(self, 'invisible', False),
            )
        elif (
            nc is not None
            and nc.phase == 'playing'
            and nc.my_player_type == 2
            and getattr(self, 'player_type', None) == 2
            and not getattr(self, 'is_summon', False)
            and not getattr(self, '_replaying_skill_event', False)
        ):
            casts = getattr(self, '_p2_local_cast_ms', None)
            if casts is None:
                casts = {}
                self._p2_local_cast_ms = casts
            casts[(skill + 1, bool(attack_mode is self.attacks_special))] = pygame.time.get_ticks()

    def modify_current_state(self, running:bool, animation:str, ani_index:str, ani_index_flipped:str=None):
        '''Sets current state to whats provided.

        if ani_index_flipped is provided, it will also reset the flipped version
        if not provided, only resets the default animation
        
        Guide:
            running (bool): False if stop player from running when attacking.
            animation (str): name of the attacking state, sets animation state to True.
            player_index & player_index_flipped: set the provided index to 0

        '''
        # resets animation flags
        self.running = running
        setattr(self, animation, True)

        setattr(self, ani_index + "_index", 0)
        # also set the flipping to 0 if animation has flipped version
        if ani_index_flipped is not None:
            setattr(self, ani_index_flipped + "_index_flipped", 0)

    def calculate_attack_delay(self, delay):
        return self.basic_attack_animation_speed * (delay / self.base_animation_speed)
    
    
    def modify_attack_state(self, current_time, type='basic'):
        '''modify basic attacking state
        
        type: 
            'basic'
                - set basic attacking to True, and set the attack cooldown
            'simple'
                - set basic attacking to True only, used for skills that use basic animation speed'''
        self.basic_attacking = True
        if type == 'simple':
            return
        self.last_basic_attack_time = current_time

    def skill_duration(
        self,
        set_mode: tuple[str, int | float],
        frame_count: int = None,
        repeat_animation: int = 1,
        frame_divisor: int = 1,
        set_max_frame_duration: int = 100,
        print_values: bool = False
    ) -> tuple[float, int]:
        """
        Calculate animation frame duration and repeat count.

        set_mode:
            ('seconds', total_ms)
                - total_ms: total animation duration in milliseconds
                - requires frame_count

            ('frames', frame_duration)
                - frame_duration: duration of each frame in milliseconds

        frame_count:
            - Number of animation frames (used only in 'seconds' mode)

        repeat_animation:
            - How many times the animation repeats

        frame_divisor:
            - Divides frame duration and multiplies repeat count
            - Example: 2 = faster frames, more repeats

        set_max_frame_duration:
            - Maximum allowed duration per frame (ms)
            - Auto-increases repeat_animation if exceeded

        Returns:
            (frame_duration, repeat_animation)
        """


        if frame_divisor <= 0:
            raise ValueError("frame_divisor must be greater than 0")

        if set_mode[0] == 'seconds':
            if frame_count is None or frame_count <= 0:
                raise ValueError("frame_count must be greater than 0 when using 'seconds' mode")

            total_ms = set_mode[1]

            frame_duration = total_ms / frame_count

            # Manual divisor
            frame_duration /= frame_divisor
            repeat_animation *= frame_divisor

            # Auto-adjust if too slow
            safety = 0
            while frame_duration > set_max_frame_duration and safety < 10:
                repeat_animation += 1
                frame_duration = total_ms / (frame_count * repeat_animation)
                safety += 1

        elif set_mode[0] == 'frames':
            frame_duration = set_mode[1]

        else:
            raise ValueError("set_mode[0] must be 'seconds' or 'frames'")

        frame_duration = round(frame_duration, 2)

        if print_values:
            print(
                f"frame_duration={frame_duration}, "
                f"frame_count={frame_count}, "
                f"repeat_animation={repeat_animation}"
            )

        return frame_duration, repeat_animation

    # def damage_per_second(self, dps, frame_count)


    # ------------------------ Targeting HELPERS ------------------------
    def single_target(self): # for single target spells, updates self.target when called.
        """Chooses a single enemy target (nearest living enemy)"""
        valid_enemies = [e for e in self.enemy if e is not None] if self.enemy else []
        if not valid_enemies:
            self.target = None
            return

        if len(valid_enemies) == 1:
            self.target = valid_enemies[0]
        else:
            # Find closest living enemy
            closest_enemy = None
            closest_distance = float('inf')
            alive_enemies = [e for e in valid_enemies if hasattr(e, 'is_dead') and not e.is_dead()]
            for enemy in alive_enemies:
                distance = abs(self.rect.centerx - enemy.rect.centerx)
                if distance < closest_distance:
                    closest_distance = distance
                    closest_enemy = enemy
            if closest_enemy:
                self.target = closest_enemy
            elif alive_enemies:
                self.target = random.choice(alive_enemies)
            else:
                self.target = random.choice(valid_enemies)
    def face_selective_target(self):
        '''Pls call self.single_target() to update the self.target.
        
        Returns the targett and the detected target, store it to variable.'''
        # one liner is getting hard, took codes from bot_ai
        if self.target is None:
            return (self.rect.centerx + (300 if self.facing_right else -300)), False
        self.enemy_on_right = self.x_pos < (self.target.x_pos)
        self.enemy_on_left = self.x_pos > (self.target.x_pos)
        enemy_pos = (self.target.x_pos)
        target_detected = False
        if self.enemy_on_right and self.facing_right:
            target = enemy_pos
            target_detected = True
        elif self.enemy_on_right and not self.facing_right:
            target = self.rect.centerx + 300 if self.facing_right else self.rect.centerx - 300
        elif self.enemy_on_left and not self.facing_right:
            target = enemy_pos
            target_detected = True
        else:
            target = self.rect.centerx + 300 if self.facing_right else self.rect.centerx - 300
        return target, target_detected

    def target_enemy(self, position_fallback:int=150):
        """Returns a tuple (target, target_detected) store to variable depends on u.
        \n[0] - Returns the closest enemy position detected when facing the enemy in x-axis -> int.
        \n[1] - Returns if enemy is detected -> bool
        \nIf facing away from enemy/enemy not detected, targets the ground at provided position in x-axis."""
        self.single_target()
        target, target_detected = self.face_selective_target()
        if not target_detected:
            target = self.rect.centerx + (position_fallback if self.facing_right else -position_fallback)  # Default to casting in front
        return target, target_detected
    
    # ------------------------ Core Player Input Methods ------------------------
    
    def can_accept_mouse_skills(self) -> bool:
        """Return True when this entity may be controlled by clicking its HUD skill icons."""
        if (
            global_vars.PAUSED
            or getattr(global_vars, 'LAN_PAUSE_OPEN', False)
            or self.is_dead()
            or getattr(self, 'stunned', False)
            or getattr(self, 'reviving', False)
            or getattr(self, 'is_summon', False)
        ):
            return False
        nc = global_vars.active_net_client
        if nc is not None:
            return nc.phase == 'playing' and self.player_type == nc.my_player_type
        if global_vars.SINGLE_MODE_ACTIVE:
            if self.player_type == 2:
                return False
            if self.player_type == 1 and global_vars.HERO1_BOT:
                return False
        return True

    def get_mouse_skill_inputs(self, mouse_pos=None, mouse_pressed=None, frame_id=None) -> dict:
        """Poll HUD skill icon clicks/holds.

        Skills 1-4 and Special fire on left-button rising edge; Basic Attack can be held.
        Passing frame_id caches once per rendered frame so LAN send_input() and
        Player.inputs() never consume the same rising edge twice.
        """
        empty = {
            'skill1': False, 'skill2': False, 'skill3': False,
            'skill4': False, 'basic': False, 'special': False,
        }
        if frame_id is not None and frame_id == self._mouse_input_frame and mouse_pos is None and mouse_pressed is None:
            return self._cached_mouse_inputs

        if not self.can_accept_mouse_skills() or not hasattr(self, 'attacks'):
            self._prev_mouse_left = False
            if frame_id is not None:
                self._mouse_input_frame = frame_id
                self._cached_mouse_inputs = empty
            return empty

        pos = pygame.mouse.get_pos() if mouse_pos is None else mouse_pos
        left_down = bool(pygame.mouse.get_pressed()[0]) if mouse_pressed is None else bool(mouse_pressed[0])
        just_clicked = left_down and not self._prev_mouse_left
        self._prev_mouse_left = left_down

        active_list = self.attacks_special if getattr(self, 'special_active', False) else self.attacks
        res = dict(empty)
        for i in range(4):
            if i < len(active_list) and active_list[i].skill_rect.collidepoint(pos):
                res[f'skill{i + 1}'] = just_clicked
        if len(active_list) > 4 and active_list[4].skill_rect.collidepoint(pos):
            res['basic'] = left_down
        if not getattr(self, 'special_active', False) and len(self.attacks) > 5:
            if self.attacks[5].skill_rect.collidepoint(pos):
                res['special'] = just_clicked

        if frame_id is not None:
            self._mouse_input_frame = frame_id
            self._cached_mouse_inputs = res
        return res

    def try_universal_dash(self):
        """Execute optional ~70px forward short dash (4.5s CD, 0 mana) when enabled."""
        if not getattr(global_vars, 'ENABLE_UNIVERSAL_DASH', False):
            return False
        if self.is_dead() or self.stunned or getattr(self, 'reviving', False) or not self.can_move():
            return False
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        if now_ms - getattr(self, 'last_universal_dash_time', -999999) < getattr(self, 'universal_dash_cd_ms', 4500):
            return False
        dist = float(getattr(self, 'universal_dash_dist', 70))
        step = dist if self.facing_right else -dist
        half_w = self.hitbox_rect.width / 2.0
        new_x = self.x_pos + step
        self.x_pos = max(self.limit_movement_left + half_w, min(self.limit_movement_right - half_w, new_x))
        self.last_universal_dash_time = now_ms
        self._sync_rect_to_pos()
        return True

    def try_active_item(self, slot_idx: int):
        """Trigger equipped active item in `slot_idx` when Active Item Keys are enabled."""
        if not getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False):
            return False
        if self.is_dead() or self.stunned or getattr(self, 'reviving', False):
            return False
        active_items = [
            it for it in (getattr(self, 'items', []) or [])
            if getattr(it, 'category', 'normal') == 'active'
        ]
        if 0 <= slot_idx < len(active_items):
            act_fn = getattr(active_items[slot_idx], 'activate', None)
            if callable(act_fn):
                return bool(act_fn(self))
        return False

    def _handle_optional_utility_inputs(self, dash_pressed: bool, active1_pressed: bool, active2_pressed: bool):
        """Handle rising-edge triggers for optional dash and active item keys."""
        if dash_pressed and not getattr(self, '_prev_dash_key', False):
            self.try_universal_dash()
        prev_act = getattr(self, '_prev_active_keys', [False, False])
        if active1_pressed and not prev_act[0]:
            self.try_active_item(0)
        if active2_pressed and not prev_act[1]:
            self.try_active_item(1)
        self._prev_dash_key = bool(dash_pressed)
        self._prev_active_keys = [bool(active1_pressed), bool(active2_pressed)]

    def inputs(self,):
        """Base user input collection from saved hotkeys on controls.
        \nHandles input for all heroes"""
        if self.is_dead() or self.stunned or getattr(self, 'reviving', False):
            self.running = False
            return
        fid = global_vars.FRAME_COUNTER if getattr(global_vars, 'FRAME_COUNTER', 0) > 0 else None
        # ── NETWORK MULTIPLAYER OVERRIDE ──────────────────────────
        nc = global_vars.active_net_client
        if nc is not None and nc.phase == 'playing':
            if self.player_type == nc.my_player_type:
                if getattr(global_vars, 'LAN_PAUSE_OPEN', False):
                    return
                keybinds = key.read_settings()
                raw_keys = pygame.key.get_pressed()
                mouse_in = self.get_mouse_skill_inputs(frame_id=fid)
                dash_k = keybinds.get('dash_p1', (pygame.K_LSHIFT, 'LSHIFT'))[0]
                a1_k = keybinds.get('active_item_1_p1', (pygame.K_1, '1'))[0]
                a2_k = keybinds.get('active_item_2_p1', (pygame.K_2, '2'))[0]
                self._handle_optional_utility_inputs(
                    bool(getattr(global_vars, 'ENABLE_UNIVERSAL_DASH', False) and raw_keys[dash_k]),
                    bool(getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False) and raw_keys[a1_k]),
                    bool(getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False) and raw_keys[a2_k]),
                )
                sp_pressed = bool(raw_keys[keybinds['sp_skill_p1'][0]] or mouse_in['special'])
                if sp_pressed and not self.special_active and self.special >= getattr(self, 'max_special', MAX_SPECIAL):
                    self._local_special_activate_time = pygame.time.get_ticks()
                self.input(
                    raw_keys[keybinds['skill_1_p1'][0]] or mouse_in['skill1'],
                    raw_keys[keybinds['skill_2_p1'][0]] or mouse_in['skill2'],
                    raw_keys[keybinds['skill_3_p1'][0]] or mouse_in['skill3'],
                    raw_keys[keybinds['skill_4_p1'][0]] or mouse_in['skill4'],
                    raw_keys[keybinds['right_move_p1'][0]],
                    raw_keys[keybinds['left_move_p1'][0]],
                    raw_keys[keybinds['jump_p1'][0]],
                    raw_keys[keybinds['basic_atk_p1'][0]] or mouse_in['basic'],   # level-triggered: hold to spam
                    sp_pressed,
                )
                return
            if nc.my_player_type == 2:
                # P2 renders opponent hero1 solely via apply_hero_state() + lossless skill_event replay.
                return
            k = self._net_keys if (hasattr(self, '_net_keys') and self._net_keys) else {}
            if k:
                self._handle_optional_utility_inputs(
                    bool(k.get('dash', False)),
                    bool(k.get('active1', False)),
                    bool(k.get('active2', False)),
                )
                # P1 host processes remote keys level-triggered (matching local hero keyboard behavior).
                # When fresh P2 movement snapshots drive hero2 position on Host, skip double-applying
                # horizontal/jump movement keys so hero2 does not step twice then snap back.
                use_p2_pos = bool(nc.my_player_type == 1 and getattr(self, 'player_type', None) == 2 and getattr(self, '_host_use_p2_pos', False))
                self.input(
                    bool(k.get('skill1', False)),
                    bool(k.get('skill2', False)),
                    bool(k.get('skill3', False)),
                    bool(k.get('skill4', False)),
                    False if use_p2_pos else bool(k.get('right', False)),
                    False if use_p2_pos else bool(k.get('left', False)),
                    False if use_p2_pos else bool(k.get('up', False)),
                    bool(k.get('basic', False)),
                    bool(k.get('special', False)),
                )
            self._prev_net_keys = dict(k)
            return
        # ── END NETWORK OVERRIDE ───────────────────────────────────

        # ── Non-multiplayer _net_keys path (bot AI / offline testing) ─────────
        if hasattr(self, '_net_keys') and self._net_keys is not None:
            k = self._net_keys
            prev_k = getattr(self, '_prev_net_keys', {})
            def _re(key):
                return bool(k.get(key, False)) and not bool(prev_k.get(key, False))
            self._handle_optional_utility_inputs(
                bool(k.get('dash', False)),
                bool(k.get('active1', False)),
                bool(k.get('active2', False)),
            )
            self.input(
                _re('skill1'), _re('skill2'), _re('skill3'), _re('skill4'),
                k.get('right', False), k.get('left', False), k.get('up', False),
                k.get('basic', False), _re('special'),  # basic attack: level-triggered (hold to spam); skills stay rising-edge
            )
            self._prev_net_keys = dict(k)
            return
        # ── END NON-MULTIPLAYER _net_keys ──────────────────────────

        keybinds = key.read_settings()
        self.keys = pygame.key.get_pressed()
        mouse_in = self.get_mouse_skill_inputs(frame_id=fid)
        p = 'p1' if self.player_type == 1 else 'p2'
        dash_k = keybinds.get(f'dash_{p}', (pygame.K_LSHIFT if p == 'p1' else pygame.K_RSHIFT, ''))[0]
        a1_k = keybinds.get(f'active_item_1_{p}', (pygame.K_1 if p == 'p1' else pygame.K_9, ''))[0]
        a2_k = keybinds.get(f'active_item_2_{p}', (pygame.K_2 if p == 'p1' else pygame.K_0, ''))[0]
        self._handle_optional_utility_inputs(
            bool(getattr(global_vars, 'ENABLE_UNIVERSAL_DASH', False) and self.keys[dash_k]),
            bool(getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False) and self.keys[a1_k]),
            bool(getattr(global_vars, 'ENABLE_ACTIVE_ITEMS', False) and self.keys[a2_k]),
        )
        self.input(
            bool(self.keys[keybinds[f'skill_1_{p}'][0]]) or mouse_in['skill1'],
            bool(self.keys[keybinds[f'skill_2_{p}'][0]]) or mouse_in['skill2'],
            bool(self.keys[keybinds[f'skill_3_{p}'][0]]) or mouse_in['skill3'],
            bool(self.keys[keybinds[f'skill_4_{p}'][0]]) or mouse_in['skill4'],
            bool(self.keys[keybinds[f'right_move_{p}'][0]]),
            bool(self.keys[keybinds[f'left_move_{p}'][0]]),
            bool(self.keys[keybinds[f'jump_{p}'][0]]),
            bool(self.keys[keybinds[f'basic_atk_{p}'][0]]) or mouse_in['basic'],
            bool(self.keys[keybinds[f'sp_skill_{p}'][0]]) or mouse_in['special'],
        )
#sp=-0.1, default=-0.2 jump=-0.05
    def is_grounded(self):
        """Return True when standing on the ground or an active platform."""
        return self.y_pos >= DEFAULT_Y_POS or getattr(self, 'on_platform', None) is not None

    def player_movement(self, right_hotkey, left_hotkey, jump_hotkey, current_time, jump_force, speed_modifier=0, special_active_speed=0.1, jump_force_modifier=0):
        '''Handles the player movement using user input (jump, move left/right).
        \nModify jump_force to increase/decrease the jump force of the player when jumping.
        \n- right,left,jump_hotkey = user input (no change)
        \n- current_time = get current time (no change)
        \n- jump_force: self.jump_force = DEFAULT_Y_POS
        \n- speed_modifier: base speed = 0
        \n- special_active_speed: increase speed when special mode = 0.1 (10%)'''
        
        if self.is_not_attacking():
            if right_hotkey:  # Move right
                self.running = True
                self.facing_right = True
                self.x_pos += (self.speed + ((self.speed * special_active_speed) if self.special_active else (self.speed * speed_modifier)))
                if self.x_pos > self.limit_movement_right - (self.hitbox_rect.width/2):  # Prevent moving beyond the screen
                    self.x_pos = self.limit_movement_right - (self.hitbox_rect.width/2)
            elif left_hotkey:  # Move left
                self.running = True
                self.facing_right = False
                self.x_pos -= (self.speed + ((self.speed * special_active_speed) if self.special_active else (self.speed * speed_modifier)))
                if self.x_pos < (self.limit_movement_left + (self.hitbox_rect.width/2)):  # Prevent moving beyond the screen
                    self.x_pos = (self.limit_movement_left + (self.hitbox_rect.width/2))
            else:
                self.running = False

            if jump_hotkey and self.is_grounded() and current_time - self.last_atk_time > JUMP_DELAY:
                self.jumping = True
                self.on_platform = None
                self.y_velocity = jump_force * (1 + jump_force_modifier)
                self.last_atk_time = current_time  # Update the last jump time
    
    def item_activation(self, rect):
        'Update cooldown-based item passives (Burning Fury, Last Breath, Banner, Elixir, Wrench, Orbs, Iron Bulwark, Mana Essence).'
        if self.is_dead() or getattr(self, 'reviving', False):
            if self.is_dead():
                self._mana_essence_pool = 0.0
                self._mana_essence_ticks_left = 0
                self._mana_essence_next_tick_ms = 0
                self._mana_essence_end_ms = 0
                self._iron_bulwark_was_active = False
            return

        current_time_ticks = pygame.time.get_ticks() - global_vars.PAUSED_TOTAL_DURATION
        current_time = current_time_ticks / 1000.0
        _is_lan_p2 = (
            global_vars.active_net_client is not None
            and global_vars.active_net_client.my_player_type == 2
        )

        # ── Venom Vial Grievous Wounds poison DoT tick ──
        tick_grievous_wounds_dot(self)
        # ── Fire Wizard Slow Burn DoT ticks ──
        tick_slow_burn_dot(self)

        # ── Mana Essence O(1) buffered 5s mana refund (ticks every 1s) ──
        if not _is_lan_p2 and getattr(self, '_mana_essence_ticks_left', 0) > 0 and getattr(self, '_mana_essence_pool', 0.0) > 0.001:
            next_me = int(getattr(self, '_mana_essence_next_tick_ms', 0) or 0)
            while self._mana_essence_ticks_left > 0 and next_me > 0 and current_time_ticks >= next_me:
                chunk = self._mana_essence_pool / self._mana_essence_ticks_left
                if chunk > 0.0:
                    self.add_mana(chunk)
                self._mana_essence_pool = max(0.0, self._mana_essence_pool - chunk)
                self._mana_essence_ticks_left -= 1
                if self._mana_essence_ticks_left > 0:
                    next_me += 1000
                    self._mana_essence_next_tick_ms = next_me
                else:
                    self._mana_essence_pool = 0.0
                    self._mana_essence_next_tick_ms = 0
                    self._mana_essence_end_ms = 0
                    break

        # ── Iron Bulwark Disable Guard activation VFX (edge-triggered when disabled) ──
        if not _is_lan_p2:
            _ib_active_now = self._get_disable_guard_dr() > 0.0
            if _ib_active_now and not getattr(self, '_iron_bulwark_was_active', False):
                _ib_item = next(
                    (it for it in self.items if 'disable_guard' in getattr(it, 'bonus_type', ()) and getattr(it, 'attack_frames', None)),
                    None,
                )
                if _ib_item is not None:
                    from heroes import Attack_Display
                    bx, by = self.get_body_center()
                    attack_display.add(Attack_Display(
                        x=bx, y=by,
                        frames=_ib_item.attack_frames,
                        frame_duration=_ib_item.attack_frame_duration,
                        repeat_animation=_ib_item.attack_repeat,
                        dmg=0, final_dmg=0,
                        who_attacks=self, who_attacked=self.enemy,
                        speed=0, moving=False, heal=False,
                        continuous_dmg=False, per_end_dmg=(False, False),
                        disable_collide=True, stun=(False, 0),
                        sound=(False, None, None, None), kill_collide=False,
                        follow=(False, True), follow_self=True, follow_offset=(0, 0),
                    ))
                    emit_lan_vfx_event('iron_bulwark', target_hero=self)
            self._iron_bulwark_was_active = _ib_active_now

        # ── Smooth Last Breath heal tick over exact animation duration ──
        if not _is_lan_p2 and getattr(self, '_last_breath_active', False):
            last_tick = getattr(self, '_last_breath_last_tick_s', current_time)
            dt_s = max(0.0, min(0.25, current_time - last_tick))
            self._last_breath_last_tick_s = current_time
            if current_time >= getattr(self, '_last_breath_end_time_s', current_time):
                rem = max(0.0, getattr(self, '_last_breath_remaining_base', 0.0))
                if rem > 0.0:
                    self.take_heal(rem)
                self._last_breath_active = False
                self._last_breath_remaining_base = 0.0
            else:
                chunk = min(self._last_breath_remaining_base, self._last_breath_rate_base * dt_s)
                if chunk > 0.0:
                    self.take_heal(chunk)
                    self._last_breath_remaining_base = max(0.0, self._last_breath_remaining_base - chunk)

        # ── Unwavering Banner out-of-combat shield regen (+2.0/s after 5.0s, capped at banner cap) ──
        if not _is_lan_p2:
            self._banner_regenerating = False
            if getattr(self, 'banner_temp_hp_cap', 0.0) > 0.0:
                if self._banner_last_tick_s is None:
                    self._banner_last_tick_s = current_time
                dt_b = max(0.0, min(0.25, current_time - self._banner_last_tick_s))
                self._banner_last_tick_s = current_time
                ooc_delay = float(getattr(self, 'banner_ooc_delay', 5.0) or 5.0)
                reg_rate = float(getattr(self, 'banner_regen_rate', 2.0) or 2.0)
                if (current_time - self.last_damage_taken_time) >= ooc_delay and self.banner_temp_hp < self.banner_temp_hp_cap - 0.05:
                    self._banner_regenerating = True
                    gain = min(reg_rate * dt_b, self.banner_temp_hp_cap - self.banner_temp_hp)
                    if gain > 0.0:
                        self.banner_temp_hp += gain
                        self.temp_hp += gain
                        self.max_temp_hp = max(getattr(self, 'max_temp_hp', 0.0), self.temp_hp)

        for item in self.items:

            # Also check threshold here in case self-cost abilities dropped HP <= 30%
            if 'heal_when_low' in item.bonus_type and not getattr(self, '_last_breath_active', False):
                if self.health <= self.max_health * 0.30 and (current_time - item.last_used) >= item.cooldown:
                    self._try_trigger_last_breath(self.health, current_time)

            if 'temp_hp_increase' in item.bonus_type:
                # Guarantee 5.0s initial delay before first Wrench proc
                if not getattr(item, '_wrench_init', False):
                    item.last_used = current_time - (item.cooldown - 5.0) if item.cooldown > 0 else current_time
                    item._wrench_init = True
                if not _is_lan_p2 and current_time - item.last_used >= item.cooldown:
                    temp_hp_amount = float(item.info['temp_hp_increase'])
                    cap = float(getattr(self, 'wrench_temp_hp_cap', 30.0))
                    gain = min(temp_hp_amount, max(0.0, cap - self.wrench_temp_hp))
                    item.last_used = current_time
                    if gain > 0.0:
                        self.wrench_temp_hp += gain
                        self.take_temp_hp(gain)

                    if gain > 0.0 and getattr(item, 'attack_frames', None):
                        from heroes import Attack_Display
                        bx, by = self.get_body_center()
                        attack_display.add(Attack_Display(
                            x=bx, y=by,
                            frames=item.attack_frames,
                            frame_duration=item.attack_frame_duration,
                            repeat_animation=item.attack_repeat,
                            dmg=0, final_dmg=0,
                            who_attacks=self, who_attacked=self.enemy,
                            speed=0, moving=False, heal=False,
                            continuous_dmg=False, per_end_dmg=(False, False),
                            disable_collide=True, stun=(False, 0),
                            sound=(False, None, None, None), kill_collide=False,
                            follow=(False, True), follow_self=True, follow_offset=(0, 0)
                        ))
                        emit_lan_vfx_event('wrench', target_hero=self)

            if 'physical_barrier_increase' in item.bonus_type:
                # Guarantee 5.0s initial delay before first Crimson Orb proc
                if not getattr(item, '_crimson_orb_init', False):
                    item.last_used = current_time - (item.cooldown - 5.0) if item.cooldown > 0 else current_time
                    item._crimson_orb_init = True
                if not _is_lan_p2 and current_time - item.last_used >= item.cooldown:
                    pb_amount = float(item.info['physical_barrier_increase'])
                    cap = float(getattr(self, 'max_physical_barrier', 30.0) or 30.0)
                    gain = min(pb_amount, max(0.0, cap - self.physical_barrier))
                    item.last_used = current_time
                    if gain > 0.0:
                        self.physical_barrier += gain
                        self.display_damage(gain, color=(235, 85, 110), size=25)
                    if gain > 0.0 and getattr(item, 'attack_frames', None):
                        from heroes import Attack_Display
                        bx, by = self.get_body_center()
                        attack_display.add(Attack_Display(
                            x=bx, y=by,
                            frames=item.attack_frames,
                            frame_duration=item.attack_frame_duration,
                            repeat_animation=item.attack_repeat,
                            dmg=0, final_dmg=0,
                            who_attacks=self, who_attacked=self.enemy,
                            speed=0, moving=False, heal=False,
                            continuous_dmg=False, per_end_dmg=(False, False),
                            disable_collide=True, stun=(False, 0),
                            sound=(False, None, None, None), kill_collide=False,
                            follow=(False, True), follow_self=True, follow_offset=(0, 0),
                        ))
                        emit_lan_vfx_event('crimson_orb', target_hero=self)

            if 'spell_barrier_increase' in item.bonus_type:
                # Guarantee 5.0s initial delay before first Arcane Orb proc
                if not getattr(item, '_arcane_orb_init', False):
                    item.last_used = current_time - (item.cooldown - 5.0) if item.cooldown > 0 else current_time
                    item._arcane_orb_init = True
                if not _is_lan_p2 and current_time - item.last_used >= item.cooldown:
                    sb_amount = float(item.info['spell_barrier_increase'])
                    cap = float(getattr(self, 'max_spell_barrier', 30.0) or 30.0)
                    gain = min(sb_amount, max(0.0, cap - self.spell_barrier))
                    item.last_used = current_time
                    if gain > 0.0:
                        self.spell_barrier += gain
                        self.display_damage(gain, color=(90, 175, 255), size=25)
                    if gain > 0.0 and getattr(item, 'attack_frames', None):
                        from heroes import Attack_Display
                        bx, by = self.get_body_center()
                        attack_display.add(Attack_Display(
                            x=bx, y=by,
                            frames=item.attack_frames,
                            frame_duration=item.attack_frame_duration,
                            repeat_animation=item.attack_repeat,
                            dmg=0, final_dmg=0,
                            who_attacks=self, who_attacked=self.enemy,
                            speed=0, moving=False, heal=False,
                            continuous_dmg=False, per_end_dmg=(False, False),
                            disable_collide=True, stun=(False, 0),
                            sound=(False, None, None, None), kill_collide=False,
                            follow=(False, True), follow_self=True, follow_offset=(0, 0),
                        ))
                        emit_lan_vfx_event('arcane_orb', target_hero=self)

            if 'elixir_restore_hp' in item.bonus_type or 'elixir_restore_mana' in item.bonus_type:
                if not _is_lan_p2 and current_time - item.last_used >= item.cooldown:
                    item.last_used = current_time
                    hp_v = float(item.info.get('elixir_restore_hp', 0.0))
                    mp_v = float(item.info.get('elixir_restore_mana', 0.0))
                    if hp_v > 0.0:
                        self.take_heal(hp_v)
                    if mp_v > 0.0:
                        self.add_mana(mp_v)
                    if getattr(item, 'attack_frames', None):
                        from heroes import Attack_Display
                        bx, by = self.get_body_center()
                        attack_display.add(Attack_Display(
                            x=bx, y=by,
                            frames=item.attack_frames,
                            frame_duration=item.attack_frame_duration,
                            repeat_animation=item.attack_repeat,
                            dmg=0, final_dmg=0,
                            who_attacks=self, who_attacked=self.enemy,
                            speed=0, moving=False, heal=False,
                            continuous_dmg=False, per_end_dmg=(False, False),
                            disable_collide=True, stun=(False, 0),
                            sound=(False, None, None, None), kill_collide=False,
                            follow=(False, True), follow_self=True, follow_offset=(0, 0),
                        ))
                        emit_lan_vfx_event('elixir', target_hero=self)

            if 'spawn_flame' in item.bonus_type:
                if not _is_lan_p2 and current_time - item.last_used >= item.cooldown:
                    item.last_used = current_time
                    if getattr(item, 'attack_frames', None):
                        from heroes import Attack_Display
                        frame_cnt = max(1, len(item.attack_frames))
                        flame_mult = float(getattr(item, 'forge_flame_dmg_mult', 1.0) or 1.0)
                        per_frame_dmg = ((18.0 * flame_mult) / frame_cnt) * (1.0 + getattr(self, 'spell_power', 0.0))
                        group_id = f"burning_fury_{id(self)}_{int(current_time_ticks)}"
                        plat = getattr(self, 'on_platform', None)
                        bf_icon = getattr(item, 'image', None)
                        bf_positions = []
                        for x in [-150, -50, 50, 150]:
                            flame_x = self.rect.centerx + x
                            if plat is not None and plat.hitbox_rect.left <= flame_x <= plat.hitbox_rect.right:
                                flame_y = plat.hitbox_rect.top - 28
                            else:
                                flame_y = DEFAULT_Y_POS - 28
                            bf_positions.append([float(flame_x), float(flame_y)])
                            bf_atk = Attack_Display(
                                x=flame_x, y=flame_y,
                                frames=item.attack_frames,
                                frame_duration=item.attack_frame_duration,
                                repeat_animation=item.attack_repeat,
                                dmg=per_frame_dmg, final_dmg=0,
                                who_attacks=self, who_attacked=self.enemy,
                                speed=0, moving=False, heal=False,
                                continuous_dmg=False, per_end_dmg=(False, False),
                                disable_collide=False, stun=(False, 0),
                                sound=(False, None, None, None), kill_collide=False,
                                follow=(False, False), follow_self=False, follow_offset=(0, 0),
                                hitbox_scale_x=0.3, hitbox_scale_y=0.6,
                                add_mana=True, damage_group_id=group_id,
                                status_effect='item_enemy_zone'
                            )
                            bf_atk._source_item_key = 'burning_fury'
                            bf_atk._source_skill_icon = bf_icon
                            attack_display.add(bf_atk)
                        emit_lan_vfx_event('burning_fury', target_hero=self, source_hero=self, extra={'positions': bf_positions})

        if not _is_lan_p2 and self.immortality_activated and current_time_ticks >= self.immortality_duration:
            self.immortality_activated = False
            self.health_regen = self.last_health_regen
        

        # print(current_time_ticks, self.immortality_duration, self.immortality_activated)

    def build_ingame_hero_tooltip_data(self):
        """Build live, dynamically-updating (top_stats, item_stat_rows, trait_text) for in-game hero icon hover."""
        import math
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        now_s = now_ms / 1000.0

        def _fmt_num(val, dec=1):
            r = round(float(val), dec)
            if abs(r - int(round(r))) < 1e-6:
                return f"{int(round(r))}"
            return f"{r:g}"

        def _fmt_split(base_v, total_v, dec=1):
            delta = float(total_v) - float(base_v)
            if abs(delta) < 0.05:
                return _fmt_num(total_v, dec)
            sign = "+" if delta > 0 else "-"
            return f"{_fmt_num(base_v, dec)} {sign} {_fmt_num(abs(delta), dec)}"

        base_str = float(getattr(self, '_base_strength', self.strength))
        base_int = float(getattr(self, '_base_intelligence', self.intelligence))
        base_agi = float(getattr(self, '_base_agility', self.agility))
        base_spd = float(getattr(self, '_base_speed', getattr(self, 'default_speed', self.speed)))

        str_hp = float(getattr(self, '_str_derived_max_health', self.max_health))
        int_mana = float(getattr(self, '_int_derived_max_mana', self.max_mana))
        agi_atk = float(getattr(self, '_agi_derived_atk_dmg', self.basic_attack_damage))

        # Live movement speed (reflects Slow, Special speed boost, and item bonuses)
        live_speed = float(self.speed)
        if getattr(self, 'special_active', False) and not getattr(self, 'slowed', False):
            live_speed = float(self.speed) * 1.1
        spd_color = 'red' if live_speed < base_spd - 0.05 else ('green' if live_speed > base_spd + 0.05 else 'white')

        # Live health/mana regeneration per second: <base_regen> + <regen from attribute + items/modifiers>
        base_hp_regen = float(getattr(self, 'base_health_regen', DEFAULT_HEALTH_REGENERATION))
        base_mana_regen = float(getattr(self, 'base_mana_regen', DEFAULT_MANA_REGENERATION))
        live_hp_regen = float(self.get_effective_health_regen()) * FPS
        live_mana_regen = float(self.mana_regen) * float(self.get_trait_mana_regen_mult()) * FPS
        hp_regen_color = 'red' if now_ms < getattr(self, 'grievous_wounds_until', 0) else 'green'

        # Live attack speed: <baseAS> + <additional AS from agility/items/buffs>
        base_as = float(getattr(self, 'base_attack_speed', 100.0))
        live_as = float(self.attack_speed)

        # Live attack damage: <base attack damage from agi> + <other attack dmg improvements>
        sp_atk_mult = global_vars.DEFAULT_BASIC_ATK_DMG_BONUS if getattr(self, 'special_active', False) else 1.0
        live_atk_dmg = float(self.basic_attack_damage) * sp_atk_mult

        # Live Armor & Magic Resistance (base + AGI/INT + items, capped at 40% PvP / 85% Campaign)
        max_dr = self.get_defense_cap()
        if max_dr is None:
            max_dr = CAMPAIGN_MAX_DAMAGE_REDUCTION if getattr(self, 'is_campaign', False) else PVP_MAX_DAMAGE_REDUCTION
        armor_val = min(max_dr, max(0.0, float(getattr(self, 'armor_per', 0.0))))
        armor_txt = f"{_fmt_num(armor_val * 100, 1)}%"
        if armor_val >= max_dr - 0.001:
            armor_txt += " (Max)"
        mr_val = min(max_dr, max(0.0, float(getattr(self, 'magic_resist_per', 0.0))))
        mr_txt = f"{_fmt_num(mr_val * 100, 1)}%"
        if mr_val >= max_dr - 0.001:
            mr_txt += " (Max)"

        top_stats = {
            'Strength': (_fmt_split(base_str, self.strength, 1), 'red'),
            'Intelligence': (_fmt_split(base_int, self.intelligence, 1), 'cyan'),
            'Agility': (_fmt_split(base_agi, self.agility, 1), 'green'),
            'Movement Speed': (_fmt_split(base_spd, live_speed, 2), spd_color),
            'Max Health': (_fmt_split(str_hp, self.max_health, 1), 'red'),
            'Max Mana': (_fmt_split(int_mana, self.max_mana, 1), 'cyan'),
            'Health Regeneration': (f"{_fmt_split(base_hp_regen, live_hp_regen, 2)}/s", hp_regen_color),
            'Mana Regeneration': (f"{_fmt_split(base_mana_regen, live_mana_regen, 2)}/s", 'cyan'),
            'Attack Speed': (_fmt_split(base_as, live_as, 1), 'white'),
            'Attack Damage': (_fmt_split(agi_atk, live_atk_dmg, 1), 'red'),
            'Armor': (armor_txt, 'gold'),
            'Magic Resistance': (mr_txt, 'cyan'),
        }

        # Damage Barrier: <temp_hp: gold> <spell_barrier: magic_blue> <physical_barrier: light_crimson>
        barrier_segs = []
        if float(getattr(self, 'temp_hp', 0.0)) > 0.05:
            barrier_segs.append((_fmt_num(self.temp_hp, 1), 'gold'))
        if float(getattr(self, 'spell_barrier', 0.0)) > 0.05:
            barrier_segs.append((_fmt_num(self.spell_barrier, 1), 'magic_blue'))
        if float(getattr(self, 'physical_barrier', 0.0)) > 0.05:
            barrier_segs.append((_fmt_num(self.physical_barrier, 1), 'light_crimson'))
        if barrier_segs:
            top_stats['Damage Barrier'] = tuple(barrier_segs)

        # Middle section: Item Stats (live non-base modifiers with mini item icons)
        equipped = list(getattr(self, 'items', []) or [])

        def _icon_for(*bonus_keys):
            for it in equipped:
                btypes = getattr(it, 'bonus_type', ()) or ()
                if any(k in btypes for k in bonus_keys):
                    return getattr(it, 'small_image', None) or getattr(it, 'image', None)
            return None

        item_rows = []

        # Live effective Damage Reduction (base DR + active Disable Guard, capped at 40% PvP / 85% Campaign)
        disable_dr = self._get_disable_guard_dr()
        dr_mult = max(0.0, 1.0 - float(getattr(self, 'damage_reduce', 0.0))) * max(0.0, 1.0 - disable_dr)
        eff_dr = min(max_dr, max(0.0, 1.0 - dr_mult))
        if eff_dr > 0.001:
            dr_icon = _icon_for('dmg_reduce_per', 'disable_guard')
            dr_txt = f"{_fmt_num(eff_dr * 100, 1)}%"
            if eff_dr >= max_dr - 0.001:
                dr_txt += " (Max)"
            item_rows.append((dr_icon, 'Damage Reduction', dr_txt, 'green'))

        if float(getattr(self, 'damage_return', 0.0)) > 0.001:
            item_rows.append((_icon_for('dmg_return_per'), 'Damage Return', f"{_fmt_num(self.damage_return * 100, 1)}%", 'red'))

        if float(getattr(self, 'damage_increase', 0.0)) > 0.001:
            item_rows.append((_icon_for('dmg_increase_per'), 'Damage Taken', f"+{_fmt_num(self.damage_increase * 100, 1)}%", 'red'))

        # Live Outgoing Damage (dynamically reflects Unbound Shackle 0% lock & campaign buffs)
        if now_ms < getattr(self, 'outgoing_damage_zero_until', 0):
            item_rows.append((_icon_for('unbound_shackle'), 'Outgoing Damage', "0% (Locked)", 'red'))
        else:
            eff_out = (1.0 + float(getattr(self, 'outgoing_damage_per', 0.0))) * float(getattr(self, 'campaign_damage_mult', 1.0)) - 1.0
            if abs(eff_out) > 0.001:
                sign = "+" if eff_out > 0 else ""
                col = 'green' if eff_out > 0 else 'red'
                item_rows.append((_icon_for('outgoing_damage_per'), 'Outgoing Damage', f"{sign}{_fmt_num(eff_out * 100, 1)}%", col))

        # Live Spell Power
        sp_val = float(getattr(self, 'spell_power', 0.0))
        if abs(sp_val) > 0.001:
            sign = "+" if sp_val > 0 else ""
            col = 'cyan' if sp_val > 0 else 'red'
            item_rows.append((_icon_for('spell_power_per', 'spell_dmg_per'), 'Spell Power', f"{sign}{_fmt_num(sp_val * 100, 1)}%", col))

        # Live Healing Received (includes Grievous Wounds debuff dynamically!)
        eff_heal_delta = float(self.get_heal_multiplier()) - 1.0
        if abs(eff_heal_delta) > 0.005:
            sign = "+" if eff_heal_delta > 0 else ""
            col = 'green' if eff_heal_delta > 0 else 'red'
            heal_icon = _icon_for('heal_received_per')
            if heal_icon is None and now_ms < getattr(self, 'grievous_wounds_until', 0):
                try:
                    import heroes as _hm
                    _vv = next((it for it in _hm.items if 'grievous_wounds' in getattr(it, 'bonus_type', ())), None)
                    if _vv is not None:
                        heal_icon = _vv.small_image
                except Exception:
                    pass
            item_rows.append((heal_icon, 'Healing Received', f"{sign}{_fmt_num(eff_heal_delta * 100, 1)}%", col))

        if float(getattr(self, 'mana_restore_per', 0.0)) > 0.001:
            item_rows.append((_icon_for('mana_restore_per'), 'Mana Restoration', f"+{_fmt_num(self.mana_restore_per * 100, 1)}%", 'cyan'))

        if float(getattr(self, 'mana_reduce_effective', 0.0)) > 0.001:
            item_rows.append((_icon_for('mana_reduce_per'), 'Mana Cost Reduction', f"{_fmt_num(self.mana_reduce_effective * 100, 1)}%", 'cyan'))

        if float(getattr(self, 'cd_reduce_effective', 0.0)) > 0.001:
            item_rows.append((_icon_for('cd_reduce_per'), 'Cooldown Reduction', f"{_fmt_num(self.cd_reduce_effective * 100, 1)}%", 'cyan'))

        if float(getattr(self, 'lifesteal', 0.0)) > 0.001:
            item_rows.append((_icon_for('lifesteal_per'), 'Lifesteal', f"{_fmt_num(self.lifesteal * 100, 1)}%", 'green'))

        if float(getattr(self, 'spell_lifesteal', 0.0)) > 0.001:
            item_rows.append((_icon_for('spell_lifesteal_per'), 'Spell Lifesteal', f"{_fmt_num(self.spell_lifesteal * 100, 1)}%", 'cyan'))

        if float(getattr(self, 'mana_refund', 0.0)) > 0.001:
            item_rows.append((_icon_for('mana_refund_per'), 'Mana Refund', f"{_fmt_num(self.mana_refund * 100, 1)}%", 'cyan'))

        # Combined Mana Burn / Damage
        mb_flat = getattr(self, 'mana_burn_flat', [0, 0])
        if mb_flat and mb_flat[0] > 0:
            item_rows.append((
                _icon_for('mana_burn_flat', 'mana_burn_flat_dmg_per'),
                'Mana Burn / Damage',
                f"{_fmt_num(mb_flat[0], 1)} / {_fmt_num(mb_flat[1] * 100, 1)}%",
                'red',
            ))

        # Combined Critical Chance / Damage (100% base + bonus crit damage)
        if float(getattr(self, 'crit_chance', 0.0)) > 0.001:
            item_rows.append((
                _icon_for('crit_chance_per', 'crit_dmg_per'),
                'Critical Chance / Damage',
                f"{_fmt_num(self.crit_chance * 100, 1)}% / {_fmt_num((1.0 + self.crit_damage) * 100, 1)}%",
                'orange',
            ))

        if float(getattr(self, 'special_increase', 0.0)) > 0.001:
            item_rows.append((_icon_for('sp_increase_per'), 'Special Gain', f"+{_fmt_num(self.special_increase * 100, 1)}%", 'gold'))

        if float(getattr(self, 'special_duration_per', 0.0)) > 0.001:
            item_rows.append((_icon_for('sp_duration_per'), 'Special Duration', f"+{_fmt_num(self.special_duration_per * 100, 1)}%", 'gold'))

        if float(getattr(self, 'shatter_cleaver_shielded', 0.0)) > 0.001:
            item_rows.append((
                _icon_for('shatter_cleaver', 'shatter_cleaver_base'),
                'Shield Bonus Damage',
                f"+{_fmt_num(self.shatter_cleaver_shielded * 100, 1)}% / +{_fmt_num(self.shatter_cleaver_unshielded * 100, 1)}%",
                'orange',
            ))

        if float(getattr(self, 'dr_pierce_per', 0.0)) > 0.001:
            item_rows.append((
                _icon_for('dr_pierce_per'),
                'Damage Reduction Pierce',
                f"{_fmt_num(self.dr_pierce_per * 100, 1)}%",
                'orange',
            ))

        if float(getattr(self, 'titans_fang_pct', 0.0)) > 0.001:
            item_rows.append((_icon_for('max_hp_on_hit'), 'Max Health Damage', f"{_fmt_num(self.titans_fang_pct * 100, 1)}%", 'red'))

        if float(getattr(self, 'mercy_flintlock_max', 0.0)) > 0.001:
            fl_min_pct = float(getattr(self, 'mercy_flintlock_min', -0.20)) * 100.0
            fl_min_sign = "+" if fl_min_pct > 0 else ""
            item_rows.append((
                _icon_for('execute_basic_atk'),
                'Flintlock Damage',
                f"+{_fmt_num(self.mercy_flintlock_max * 100, 1)}% / {fl_min_sign}{_fmt_num(fl_min_pct, 1)}%",
                'orange',
            ))

        if float(getattr(self, 'venom_vial_dps', 0.0)) > 0.001:
            item_rows.append((_icon_for('venom_dps', 'grievous_wounds'), 'Poison Damage', f"{_fmt_num(self.venom_vial_dps, 1)}/s", 'red'))

        # Bottom section: Hero Trait
        hero_name = self.__class__.__name__.replace('_', ' ')
        trait_text = ""
        try:
            from heroes import HERO_INFO
            info_str = HERO_INFO.get(hero_name, "")
            if "Trait: " in info_str:
                trait_text = info_str.split("Trait: ")[-1]
        except Exception:
            pass
        trait_block = ("Trait:@" + trait_text) if trait_text else None

        return hero_name, top_stats, item_rows, trait_block

    def show_ingame_hero_tooltip(self, screen, mouse_pos, anchor='topleft', icon_surface=None):
        """Render the cached, live-updating Dota 2-style hero tooltip when hovering the in-game hero icon."""
        from button import DisplaySkillInfo
        import heroes as _heroes_mod

        hero_name, top_stats, item_rows, trait_block = self.build_ingame_hero_tooltip_data()
        cache_key = (
            hero_name,
            tuple(top_stats.items()),
            tuple((lbl, val, col) for _, lbl, val, col in item_rows),
            trait_block,
            anchor,
        )
        if getattr(self, '_ingame_hero_tooltip', None) is None or cache_key != getattr(self, '_ingame_hero_tooltip_key', None):
            icon_src = icon_surface
            if icon_src is None:
                try:
                    _, _, icon_src = _heroes_mod.get_hero_display_info(self.__class__)
                except Exception:
                    icon_src = None
            self._ingame_hero_tooltip = DisplaySkillInfo(
                image_path=_heroes_mod.text_box_img,
                pos=mouse_pos,
                skill_name=hero_name,
                skill_icon_path=icon_src,
                stats=top_stats,
                info_text=trait_block,
                font_path=global_vars.FONT_PATH,
                font_size=_heroes_mod.font_size * 1.1,
                text_color='white',
                anchor=anchor,
                text_scale=1.05,
                columns=2,
                stat_font_bump=2,
                item_stat_rows=item_rows if item_rows else None,
                item_section_title="Item Stats",
            )
            self._ingame_hero_tooltip_key = cache_key
        else:
            self._ingame_hero_tooltip.set_pos(mouse_pos, anchor=anchor)

        self._ingame_hero_tooltip.drawing_info(screen)

    def get_active_status_effects(self):
        """Return ordered list of active buff & debuff dicts for HUD status bar below the mana bar."""
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        raw_ticks = pygame.time.get_ticks()
        now_s = now_ms / 1000.0
        effects = []

        # Prune any dead Attack_Display sources so killed sprites never leave stuck status icons
        for attr_list, flag_name in (
            ('_freeze_sources', 'frozen'),
            ('_root_sources', 'rooted'),
            ('_silence_sources', 'silenced'),
        ):
            lst = getattr(self, attr_list, None)
            if lst:
                alive_lst = [s for s in lst if not (s is not None and hasattr(s, 'alive') and not s.alive())]
                if len(alive_lst) != len(lst):
                    setattr(self, attr_list, alive_lst)
                    if not alive_lst:
                        setattr(self, flag_name, False)
        _sl_lst = getattr(self, '_slow_sources', None)
        if _sl_lst and any(s is not None and hasattr(s, 'alive') and not s.alive() for s in _sl_lst):
            self._recompute_slow_state()

        def _global_item_icon(*bonus_keys):
            try:
                import heroes as _hm
                for it in getattr(self, 'items', []) or []:
                    btypes = getattr(it, 'bonus_type', ()) or ()
                    if any(k in btypes for k in bonus_keys):
                        return getattr(it, 'small_image', None) or getattr(it, 'image', None)
                for it in _hm.items:
                    btypes = getattr(it, 'bonus_type', ()) or ()
                    if any(k in btypes for k in bonus_keys):
                        return getattr(it, 'small_image', None) or getattr(it, 'image', None)
            except Exception:
                pass
            return None

        def _skill_icon(hero_obj, idx, special=False):
            try:
                lst = getattr(hero_obj, 'attacks_special' if special else 'attacks', None) or []
                if 0 <= idx < len(lst):
                    return getattr(lst[idx], 'skill_img', None)
            except Exception:
                pass
            return None

        def _source_timing(sources):
            """Estimate (remaining_s, max_s) from active Attack_Display status sources."""
            best_rem, best_max = None, None
            for src in (sources or []):
                frames = getattr(src, 'frames', None)
                fdur = float(getattr(src, 'frame_duration', 0) or 0)
                rep = int(getattr(src, 'repeat_animation', 1) or 1)
                if frames and fdur > 0:
                    total_frames = max(1, len(frames) * rep)
                    cur_f = int(getattr(src, 'current_repeat', 0) or 0) * len(frames) + int(getattr(src, 'frame_index', 0) or 0)
                    max_s = (total_frames * fdur) / 1000.0
                    rem_s = max(0.0, ((total_frames - cur_f) * fdur) / 1000.0)
                    if best_rem is None or rem_s > best_rem:
                        best_rem, best_max = rem_s, max_s
            return best_rem, best_max

        def _source_skill_meta(sources):
            """Return (icon_surf, skill_name, hero_name, is_special) from Attack_Display sources."""
            for src in reversed(sources or []):
                if src is None:
                    continue
                ic = getattr(src, '_source_skill_icon', None)
                sk_name = getattr(src, '_source_skill_name', None)
                h_name = getattr(src, '_source_hero_name', None)
                is_sp = getattr(src, '_source_is_special', None)
                if ic is not None or sk_name:
                    caster = getattr(src, 'who_attacks', None)
                    if is_sp is None:
                        is_sp = bool(getattr(caster, 'special_active', False)) if caster is not None else False
                    if not h_name and caster is not None:
                        h_name = caster.__class__.__name__.replace('_', ' ')
                    return ic, sk_name, h_name, bool(is_sp)
                caster = getattr(src, 'who_attacks', None)
                if caster is not None:
                    is_sp2 = bool(getattr(caster, 'special_active', False))
                    for flag, idx in (('attacking1', 0), ('attacking2', 1), ('attacking3', 2), ('sp_attacking', 3)):
                        if getattr(caster, flag, False):
                            ic2 = _skill_icon(caster, idx, special=is_sp2)
                            lst = getattr(caster, 'attacks_special' if is_sp2 else 'attacks', None) or []
                            sn2 = getattr(lst[idx], 'skill_name', None) if 0 <= idx < len(lst) else None
                            return ic2, sn2, caster.__class__.__name__.replace('_', ' '), is_sp2
            return None, None, None, False

        self_hero_name = self.__class__.__name__.replace('_', ' ')

        # ── DEBUFFS ──
        gw_until = int(getattr(self, 'grievous_wounds_until', 0) or 0)
        if now_ms < gw_until:
            rem_s = max(0.0, (gw_until - now_ms) / 1000.0)
            max_s = max(0.1, float(getattr(self, 'grievous_wounds_duration_ms', 4000)) / 1000.0)
            red_pct = int(round(float(getattr(self, 'grievous_wounds_reduction', 0.50)) * 100))
            gw_name, gw_buff, gw_bmode, gw_desc = _lookup_named_status_meta(
                'item_status_effects', 'grievous_wounds',
                'Grievous Wounds', f'Poisoned. Healing and health regeneration cut by {red_pct}%.',
                False, 'drain', pct=red_pct,
            )
            effects.append({
                'name': gw_name,
                'is_buff': gw_buff,
                'icon': _global_item_icon('grievous_wounds'),
                'remaining_s': None if gw_bmode == 'solid' else rem_s,
                'max_s': None if gw_bmode == 'solid' else max_s,
                'border_mode': gw_bmode,
                'desc': gw_desc,
            })

        sb_stacks = [
            st for st in (getattr(self, '_slow_burn_stacks', None) or ())
            if st.get('ticks_left', 0) > 0 and now_ms < st.get('expires_at', 0)
        ]
        if sb_stacks:
            max_exp = max(st['expires_at'] for st in sb_stacks)
            rem_s = max(0.0, (max_exp - now_ms) / 1000.0)
            sb_max_s = max(0.1, max(float(st.get('duration_ms', 5000)) for st in sb_stacks) / 1000.0)
            sb_name, sb_buff, sb_bmode, sb_desc = get_skill_status_meta(
                'Fire Wizard', False, 'Slow Burn', 'debuff',
                'Slow Burn', f'Taking +20% bonus spell damage over {sb_max_s:.1f}s (stacks independently).',
                fallback_is_buff=False, fallback_border_mode='drain',
            )
            if len(sb_stacks) > 1:
                sb_name = f"{sb_name} (x{len(sb_stacks)})"
            effects.append({
                'name': sb_name,
                'is_buff': sb_buff,
                'icon': getattr(self, '_slow_burn_icon', None),
                'remaining_s': None if sb_bmode == 'solid' else rem_s,
                'max_s': None if sb_bmode == 'solid' else sb_max_s,
                'border_mode': sb_bmode,
                'desc': sb_desc,
            })

        def _resolve_net_cc(status_key):
            """Fallback metadata & live countdown from Host LAN cc_meta when local CC sources are empty on P2."""
            meta_wrap = getattr(self, '_net_cc_meta', None)
            if not isinstance(meta_wrap, dict):
                return None, None, None, False, None, None
            entries = meta_wrap.get('entries')
            if not isinstance(entries, dict) or status_key not in entries:
                return None, None, None, False, None, None
            ent = entries[status_key]
            if not isinstance(ent, (list, tuple)) or len(ent) < 6:
                return None, None, None, False, None, None
            h_name, is_sp, sk_idx, sk_name, rem0, max0 = ent[0], bool(ent[1]), ent[2], ent[3], ent[4], ent[5]
            elapsed_s = max(0.0, (now_ms - int(meta_wrap.get('ts', now_ms))) / 1000.0)
            rem_s = max(0.0, float(rem0) - elapsed_s) if rem0 is not None else None
            max_s = float(max0) if max0 is not None else None
            ic = None
            if sk_idx is not None:
                try:
                    cands = list(self.enemy) if isinstance(self.enemy, (list, tuple)) else ([self.enemy] if self.enemy is not None else [])
                    cands.append(self)
                    for c in cands:
                        if c is None:
                            continue
                        cname = c.__class__.__name__.replace('_', ' ')
                        if not h_name or cname == h_name:
                            ic = _skill_icon(c, int(sk_idx), special=is_sp)
                            if ic is not None:
                                break
                except Exception:
                    ic = None
            return ic, sk_name, h_name, is_sp, rem_s, max_s

        if getattr(self, 'stunned', False):
            stun_src = getattr(self, '_stun_source', None)
            stun_srcs = [stun_src] if stun_src is not None else []
            s_ic, s_name, s_hero, s_sp = _source_skill_meta(stun_srcs)
            rem_s, max_s = _source_timing([s for s in stun_srcs if hasattr(s, 'alive') and s.alive()])
            if not stun_srcs:
                n_ic, n_name, n_hero, n_sp, n_rem, n_max = _resolve_net_cc('stunned')
                if n_ic is not None or n_name:
                    s_ic, s_name, s_hero, s_sp = n_ic, n_name, n_hero, n_sp
                if n_rem is not None:
                    rem_s, max_s = n_rem, n_max
            st_title, _, st_bmode, st_desc = get_skill_status_meta(
                s_hero, s_sp, s_name, 'Stunned',
                'Stunned', 'Airborne lockdown. Cannot move, attack, or cast.',
                fallback_is_buff=False, fallback_border_mode='drain',
            )
            if st_bmode == 'solid':
                rem_s, max_s = None, None
            effects.append({
                'name': st_title,
                'is_buff': False,
                'icon': s_ic,
                'remaining_s': rem_s,
                'max_s': max_s,
                'border_mode': st_bmode,
                'label_time': 'Airborne' if st_bmode != 'solid' else None,
                'desc': st_desc,
            })

        if getattr(self, 'frozen', False):
            f_srcs = getattr(self, '_freeze_sources', None)
            rem_s, max_s = _source_timing(f_srcs)
            f_ic, f_name, f_hero, f_sp = _source_skill_meta(f_srcs)
            if not f_srcs:
                n_ic, n_name, n_hero, n_sp, n_rem, n_max = _resolve_net_cc('frozen')
                if n_ic is not None or n_name:
                    f_ic, f_name, f_hero, f_sp = n_ic, n_name, n_hero, n_sp
                if n_rem is not None:
                    rem_s, max_s = n_rem, n_max
            fr_title, _, fr_bmode, fr_desc = get_skill_status_meta(
                f_hero, f_sp, f_name, 'Frozen',
                'Frozen', 'Cannot move, attack, or cast.',
                fallback_is_buff=False, fallback_border_mode='drain',
            )
            if fr_bmode == 'solid':
                rem_s, max_s = None, None
            effects.append({
                'name': fr_title,
                'is_buff': False,
                'icon': f_ic,
                'remaining_s': rem_s,
                'max_s': max_s,
                'border_mode': fr_bmode,
                'desc': fr_desc,
            })

        if getattr(self, 'rooted', False):
            r_srcs = getattr(self, '_root_sources', None)
            rem_s, max_s = _source_timing(r_srcs)
            r_ic, r_name, r_hero, r_sp = _source_skill_meta(r_srcs)
            if not r_srcs:
                n_ic, n_name, n_hero, n_sp, n_rem, n_max = _resolve_net_cc('rooted')
                if n_ic is not None or n_name:
                    r_ic, r_name, r_hero, r_sp = n_ic, n_name, n_hero, n_sp
                if n_rem is not None:
                    rem_s, max_s = n_rem, n_max
            rt_title, _, rt_bmode, rt_desc = get_skill_status_meta(
                r_hero, r_sp, r_name, 'Rooted',
                'Rooted', 'Cannot move.',
                fallback_is_buff=False, fallback_border_mode='drain',
            )
            if rt_bmode == 'solid':
                rem_s, max_s = None, None
            effects.append({
                'name': rt_title,
                'is_buff': False,
                'icon': r_ic,
                'remaining_s': rem_s,
                'max_s': max_s,
                'border_mode': rt_bmode,
                'desc': rt_desc,
            })

        if getattr(self, 'slowed', False) and float(getattr(self, 'speed_multiplier', 1.0)) < 1.0:
            raw_sl = getattr(self, '_slow_sources', None) or []
            sl_srcs = [s for s in raw_sl if getattr(s, 'status_effect', None) != 'enemy_stick']
            if sl_srcs or not raw_sl:
                rem_s, max_s = _source_timing(sl_srcs)
                sl_ic, sl_name, sl_hero, sl_sp = _source_skill_meta(sl_srcs)
                if not sl_srcs:
                    n_ic, n_name, n_hero, n_sp, n_rem, n_max = _resolve_net_cc('slowed')
                    if n_ic is not None or n_name:
                        sl_ic, sl_name, sl_hero, sl_sp = n_ic, n_name, n_hero, n_sp
                    if n_rem is not None:
                        rem_s, max_s = n_rem, n_max
                slow_pct = int(round((1.0 - float(getattr(self, 'speed_multiplier', 1.0))) * 100))
                sw_title, _, sw_bmode, sw_desc = get_skill_status_meta(
                    sl_hero, sl_sp, sl_name, 'Slowed',
                    'Slowed', f'Movement speed reduced by {slow_pct}%.',
                    fallback_is_buff=False, fallback_border_mode='drain',
                )
                if sw_bmode == 'solid':
                    rem_s, max_s = None, None
                effects.append({
                    'name': sw_title,
                    'is_buff': False,
                    'icon': sl_ic,
                    'remaining_s': rem_s,
                    'max_s': max_s,
                    'border_mode': sw_bmode,
                    'desc': sw_desc,
                })

        if getattr(self, 'silenced', False):
            si_srcs = getattr(self, '_silence_sources', None)
            rem_s, max_s = _source_timing(si_srcs)
            si_ic, si_name, si_hero, si_sp = _source_skill_meta(si_srcs)
            if not si_srcs:
                n_ic, n_name, n_hero, n_sp, n_rem, n_max = _resolve_net_cc('silenced')
                if n_ic is not None or n_name:
                    si_ic, si_name, si_hero, si_sp = n_ic, n_name, n_hero, n_sp
                if n_rem is not None:
                    rem_s, max_s = n_rem, n_max
            sc_title, _, sc_bmode, sc_desc = get_skill_status_meta(
                si_hero, si_sp, si_name, 'Silenced',
                'Silenced', 'Cannot cast skills.',
                fallback_is_buff=False, fallback_border_mode='drain',
            )
            if sc_bmode == 'solid':
                rem_s, max_s = None, None
            effects.append({
                'name': sc_title,
                'is_buff': False,
                'icon': si_ic,
                'remaining_s': rem_s,
                'max_s': max_s,
                'border_mode': sc_bmode,
                'desc': sc_desc,
            })

        # Scan active Attack_Display instances for sticking/zone/aura skill & item statuses
        stick_groups = {}
        enemy_zone_seen = {}
        item_enemy_zone_seen = {}
        aura_groups = {}
        self_zone_seen = {}
        for atk in attack_display:
            if atk is None or (hasattr(atk, 'alive') and not atk.alive()):
                continue
            dly = getattr(atk, 'delay', (False, 0))
            if dly and dly[0] and not getattr(atk, 'delay_triggered', False):
                continue
            se = getattr(atk, 'status_effect', None)
            if not se:
                continue
            if se == 'item_enemy_zone':
                if self in getattr(atk, 'who_attacked', ()) and atk.hitbox_rect.colliderect(self.hitbox_rect):
                    ikey = getattr(atk, '_source_item_key', 'burning_fury')
                    if ikey not in item_enemy_zone_seen:
                        item_enemy_zone_seen[ikey] = (atk, getattr(atk, '_source_skill_icon', None))
                continue
            ic, sk_name, h_name, is_sp = _source_skill_meta([atk])
            grp_key = (h_name or '', bool(is_sp), sk_name or '')

            if se == 'enemy_stick':
                es = getattr(atk, 'enemy_states', {})
                if self not in es:
                    continue
                fo = getattr(atk, 'follow', (False, False))
                if fo[0]:
                    is_stuck = bool(es[self].get('following', False))
                elif fo[1]:
                    fe = getattr(atk, '_followed_enemy', None)
                    is_stuck = (fe is self) or (fe is None and atk.hitbox_rect.colliderect(self.hitbox_rect))
                else:
                    is_stuck = False
                if is_stuck:
                    stick_groups.setdefault(grp_key, []).append(atk)
            elif se == 'enemy_zone':
                if self in getattr(atk, 'who_attacked', ()) and atk.hitbox_rect.colliderect(self.hitbox_rect):
                    if grp_key not in enemy_zone_seen:
                        enemy_zone_seen[grp_key] = (atk, ic, sk_name, h_name, is_sp)
            elif se == 'self_aura':
                if getattr(atk, 'who_attacks', None) is self:
                    aura_groups.setdefault(grp_key, []).append(atk)
            elif se == 'self_zone':
                if getattr(atk, 'who_attacks', None) is self and atk.hitbox_rect.colliderect(self.hitbox_rect):
                    if getattr(atk, '_require_standing_still', False) and hasattr(self, '_is_standing_in_aqua_mend'):
                        if not self._is_standing_in_aqua_mend():
                            continue
                    if grp_key not in self_zone_seen:
                        self_zone_seen[grp_key] = (atk, ic, sk_name, h_name, is_sp)

        for grp_key, grp_atks in stick_groups.items():
            h_name, is_sp, sk_name = grp_key
            ic = getattr(grp_atks[0], '_source_skill_icon', None)
            rem_s, max_s = _source_timing(grp_atks)
            st_title, st_buff, st_bmode, st_desc = get_skill_status_meta(
                h_name, is_sp, sk_name, 'enemy_stick',
                sk_name or 'Afflicted', f'Affected by {sk_name or "an ability"}.',
                fallback_is_buff=False, fallback_border_mode='drain',
            )
            if len(grp_atks) > 1:
                st_title = f'{st_title} (x{len(grp_atks)})'
            effects.append({
                'name': st_title,
                'is_buff': st_buff,
                'icon': ic,
                'remaining_s': None if st_bmode == 'solid' else rem_s,
                'max_s': None if st_bmode == 'solid' else max_s,
                'border_mode': st_bmode,
                'desc': st_desc,
            })

        for ikey, (atk, ic) in item_enemy_zone_seen.items():
            iz_name, iz_buff, iz_bmode, iz_desc = _lookup_named_status_meta(
                'item_status_effects', ikey,
                'Burning Fury', 'Standing inside Burning Fury flames, taking fire damage.',
                False, 'solid',
            )
            effects.append({
                'name': iz_name,
                'is_buff': iz_buff,
                'icon': ic or _global_item_icon('spawn_flame'),
                'remaining_s': None,
                'max_s': None,
                'border_mode': iz_bmode,
                'desc': iz_desc,
            })

        ez_buff_list = []
        for grp_key, (atk, ic, sk_name, h_name, is_sp) in enemy_zone_seen.items():
            ez_title, ez_buff, ez_bmode, ez_desc = get_skill_status_meta(
                h_name, is_sp, sk_name, 'enemy_zone',
                sk_name or 'Zone Effect', f'Affected by {sk_name or "area effect"}.',
                fallback_is_buff=False, fallback_border_mode='solid',
            )
            entry = {
                'name': ez_title,
                'is_buff': ez_buff,
                'icon': ic,
                'remaining_s': None,
                'max_s': None,
                'border_mode': ez_bmode,
                'desc': ez_desc,
            }
            if ez_buff:
                ez_buff_list.append(entry)
            else:
                effects.append(entry)

        # ── BUFFS ──
        effects.extend(ez_buff_list)

        if getattr(self, 'special_active', False) and float(getattr(self, 'max_special', 0)) > 0:
            drain_per_sec = max(0.001, float(self.get_special_drain()) * FPS)
            rem_s = max(0.0, float(self.special) / drain_per_sec)
            max_s = max(0.1, float(self.max_special) / drain_per_sec)
            sp_name, sp_buff, sp_bmode, sp_desc = _lookup_named_status_meta(
                'global_status_effects', 'special_mode',
                'Special Mode', 'Awakened form: empowered skills, +15% attack damage, bonus speed.',
                True, 'drain',
            )
            effects.append({
                'name': sp_name,
                'is_buff': sp_buff,
                'icon': _skill_icon(self, 5, special=False),
                'remaining_s': None if sp_bmode == 'solid' else rem_s,
                'max_s': None if sp_bmode == 'solid' else max_s,
                'border_mode': sp_bmode,
                'desc': sp_desc,
            })

        sh_until = int(getattr(self, '_shackle_immune_until', 0) or 0)
        if now_ms < sh_until:
            rem_s = max(0.0, (sh_until - now_ms) / 1000.0)
            max_s = max(0.1, float(getattr(self, '_shackle_immune_dur_ms', 1500)) / 1000.0)
            us_name, us_buff, us_bmode, us_desc = _lookup_named_status_meta(
                'item_status_effects', 'unbound_shackle',
                'Unbound Shackle', 'Bound in stasis. Damage immune, outgoing damage locked to 0%.',
                True, 'drain',
            )
            effects.append({
                'name': us_name,
                'is_buff': us_buff,
                'icon': _global_item_icon('unbound_shackle'),
                'remaining_s': None if us_bmode == 'solid' else rem_s,
                'max_s': None if us_bmode == 'solid' else max_s,
                'border_mode': us_bmode,
                'desc': us_desc,
            })

        rev_until = int(getattr(self, '_revive_invuln_until', 0) or 0)
        if getattr(self, 'reviving', False) or now_ms < rev_until:
            rem_s = max(0.0, (rev_until - now_ms) / 1000.0)
            max_s = max(0.1, float(getattr(self, '_revive_invuln_dur_ms', 5000)) / 1000.0)
            im_name, im_buff, im_bmode, im_desc = _lookup_named_status_meta(
                'item_status_effects', 'immortality',
                'Immortality', 'Defying death. Invulnerable while reviving.',
                True, 'drain',
            )
            effects.append({
                'name': im_name,
                'is_buff': im_buff,
                'icon': _global_item_icon('immortality'),
                'remaining_s': None if im_bmode == 'solid' else rem_s,
                'max_s': None if im_bmode == 'solid' else max_s,
                'border_mode': im_bmode,
                'desc': im_desc,
            })

        if getattr(self, '_last_breath_active', False):
            end_s = float(getattr(self, '_last_breath_end_time_s', now_s))
            rem_s = max(0.0, end_s - now_s)
            max_s = max(0.1, float(getattr(self, '_last_breath_dur_s', 5.0)))
            cv_name, cv_buff, cv_bmode, cv_desc = _lookup_named_status_meta(
                'item_status_effects', 'convalescent',
                'Convalescent', 'Clinging to life. Restoring health rapidly.',
                True, 'drain',
            )
            effects.append({
                'name': cv_name,
                'is_buff': cv_buff,
                'icon': _global_item_icon('heal_when_low'),
                'remaining_s': None if cv_bmode == 'solid' else rem_s,
                'max_s': None if cv_bmode == 'solid' else max_s,
                'border_mode': cv_bmode,
                'desc': cv_desc,
            })

        # Iron Bulwark active Disable Guard buff (shows live Bulwark DR % and total capped DR %)
        disable_dr = self._get_disable_guard_dr()
        if disable_dr > 0.0:
            bulwark_pct = int(round(disable_dr * 100))
            dr_mult = max(0.0, 1.0 - float(getattr(self, 'damage_reduce', 0.0))) * max(0.0, 1.0 - disable_dr)
            max_dr = CAMPAIGN_MAX_DAMAGE_REDUCTION if getattr(self, 'is_campaign', False) else PVP_MAX_DAMAGE_REDUCTION
            total_pct = int(round(min(max_dr, max(0.0, 1.0 - dr_mult)) * 100))
            ib_name, ib_buff, ib_bmode, ib_desc = _lookup_named_status_meta(
                'item_status_effects', 'iron_bulwark',
                'Iron Bulwark', f'Disable Guard active: +{bulwark_pct}% damage reduction (Total DR: {total_pct}%).',
                True, 'solid', bulwark_pct=bulwark_pct, total_pct=total_pct,
            )
            effects.append({
                'name': ib_name,
                'is_buff': ib_buff,
                'icon': _global_item_icon('disable_guard'),
                'remaining_s': None,
                'max_s': None,
                'border_mode': ib_bmode,
                'desc': ib_desc,
            })

        # Unwavering Banner: show Banner Shield (solid) while Temp HP > 0 AND Banner Regen (drain) while regenerating out of combat
        banner_total_cur = float(getattr(self, 'banner_temp_hp', 0.0)) + float(getattr(self, 'banner_static_temp_hp', 0.0))
        if banner_total_cur > 0.05:
            b_cur = round(banner_total_cur, 1)
            b_cap = round(max(b_cur, float(getattr(self, 'banner_temp_hp_cap', 14.0)) + 6.0), 1)
            bs_name, bs_buff, bs_bmode, bs_desc = _lookup_named_status_meta(
                'item_status_effects', 'banner_shield',
                'Banner Shield', f'Unwavering Banner Temp HP barrier active ({b_cur:g}/{b_cap:g} remaining).',
                True, 'solid', cur=f'{b_cur:g}', cap=f'{b_cap:g}',
            )
            effects.append({
                'name': bs_name,
                'is_buff': bs_buff,
                'icon': _global_item_icon('banner_temp_hp'),
                'remaining_s': None,
                'max_s': None,
                'border_mode': bs_bmode,
                'desc': bs_desc,
            })
        if getattr(self, '_banner_regenerating', False) and getattr(self, 'banner_temp_hp_cap', 0.0) > 0.0:
            b_cur = round(float(getattr(self, 'banner_temp_hp', 0.0)), 1)
            b_cap = round(float(getattr(self, 'banner_temp_hp_cap', 14.0)), 1)
            rem_s = max(0.0, (b_cap - b_cur) / 1.2)
            max_s = max(0.1, b_cap / 1.2)
            bn_name, bn_buff, bn_bmode, bn_desc = _lookup_named_status_meta(
                'item_status_effects', 'banner_regen',
                'Banner Regen', f'Regenerating Banner Temp HP (+1.2/s, {b_cur:g}/{b_cap:g}).',
                True, 'drain', cur=f'{b_cur:g}', cap=f'{b_cap:g}',
            )
            effects.append({
                'name': bn_name,
                'is_buff': bn_buff,
                'icon': _global_item_icon('banner_temp_hp'),
                'remaining_s': None if bn_bmode == 'solid' else rem_s,
                'max_s': None if bn_bmode == 'solid' else max_s,
                'border_mode': bn_bmode,
                'desc': bn_desc,
            })

        # Wrench of Protection: plain solid green buff while Wrench Temp HP barrier > 0 (removed when depleted)
        if float(getattr(self, 'wrench_temp_hp', 0.0)) > 0.05:
            w_cur = round(float(self.wrench_temp_hp), 1)
            w_cap = round(float(getattr(self, 'wrench_temp_hp_cap', 18.0)), 1)
            wr_name, wr_buff, wr_bmode, wr_desc = _lookup_named_status_meta(
                'item_status_effects', 'wrench_shield',
                'Safeguard', f'Wrench of Protection Temp HP barrier active ({w_cur:g}/{w_cap:g} remaining).',
                True, 'solid', cur=f'{w_cur:g}', cap=f'{w_cap:g}',
            )
            effects.append({
                'name': wr_name,
                'is_buff': wr_buff,
                'icon': _global_item_icon('temp_hp_increase'),
                'remaining_s': None,
                'max_s': None,
                'border_mode': wr_bmode,
                'desc': wr_desc,
            })

        # Active Physical Barrier & Spell Barrier buffs (shown while barrier > 0)
        if float(getattr(self, 'physical_barrier', 0.0)) > 0.05:
            pb_cur = round(float(self.physical_barrier), 1)
            pb_cap = round(float(getattr(self, 'max_physical_barrier', pb_cur) or pb_cur), 1)
            pb_name, pb_buff, pb_bmode, pb_desc = _lookup_named_status_meta(
                'item_status_effects', 'physical_barrier',
                'Physical Barrier', f'Absorbs incoming basic attack damage ({pb_cur:g}/{pb_cap:g} remaining).',
                True, 'solid', cur=f'{pb_cur:g}', cap=f'{pb_cap:g}',
            )
            effects.append({
                'name': pb_name,
                'is_buff': pb_buff,
                'icon': _global_item_icon('physical_barrier_increase', 'physical_barrier_flat'),
                'remaining_s': None,
                'max_s': None,
                'border_mode': pb_bmode,
                'desc': pb_desc,
            })

        if float(getattr(self, 'spell_barrier', 0.0)) > 0.05:
            sb_cur = round(float(self.spell_barrier), 1)
            sb_cap = round(float(getattr(self, 'max_spell_barrier', sb_cur) or sb_cur), 1)
            sb_name, sb_buff, sb_bmode, sb_desc = _lookup_named_status_meta(
                'item_status_effects', 'spell_barrier',
                'Spell Barrier', f'Absorbs incoming spell damage ({sb_cur:g}/{sb_cap:g} remaining).',
                True, 'solid', cur=f'{sb_cur:g}', cap=f'{sb_cap:g}',
            )
            effects.append({
                'name': sb_name,
                'is_buff': sb_buff,
                'icon': _global_item_icon('spell_barrier_increase', 'spell_barrier_flat'),
                'remaining_s': None,
                'max_s': None,
                'border_mode': sb_bmode,
                'desc': sb_desc,
            })

        # Active Mana Essence buffered mana-over-time refund (refreshes upward to 5.0s on hit)
        me_pool = float(getattr(self, '_mana_essence_pool', 0.0) or 0.0)
        me_ticks = int(getattr(self, '_mana_essence_ticks_left', 0) or 0)
        me_end = int(getattr(self, '_mana_essence_end_ms', 0) or 0)
        if me_pool > 0.001 and me_ticks > 0 and me_end > now_ms:
            rem_s = min(5.0, max(0.0, (me_end - now_ms) / 1000.0))
            me_rate = round(me_pool / max(1, me_ticks), 1)
            me_pend = round(me_pool, 1)
            me_name, me_buff, me_bmode, me_desc = _lookup_named_status_meta(
                'item_status_effects', 'mana_essence',
                'Mana Essence', f'Restoring +{me_rate:g}/s mana ({me_pend:g} pending).',
                True, 'drain', rate=f'{me_rate:g}', pending=f'{me_pend:g}',
            )
            effects.append({
                'name': me_name,
                'is_buff': me_buff,
                'icon': _global_item_icon('mana_refund_per'),
                'remaining_s': None if me_bmode == 'solid' else rem_s,
                'max_s': None if me_bmode == 'solid' else 5.0,
                'border_mode': me_bmode,
                'desc': me_desc,
            })

        # Active invulnerable ultimate cast self-buff (e.g. Wind Hashashin Omnislash/Mark of Death,
        # Water Princess Leviathan's Vortex/Maelstrom Surge, Phantom Assassin Thousand Cuts, etc.)
        if getattr(self, 'sp_attacking', False) and getattr(self, 'skill_iframes_config', {}).get('sp_attacking', False):
            sp_frames = getattr(self, 'player_sp', None) or []
            total_frames = max(1, len(sp_frames))
            cur_idx = int(getattr(self, 'player_sp_index', 0) if getattr(self, 'facing_right', True) else getattr(self, 'player_sp_index_flipped', 0))
            fd_ms = max(1.0, float(getattr(self, 'default_animation_speed', DEFAULT_ANIMATION_SPEED)))
            elapsed_cur = max(0.0, min(fd_ms, float(raw_ticks - getattr(self, 'last_atk_time', raw_ticks))))
            rem_frames = max(0, total_frames - cur_idx)
            rem_s = max(0.0, (rem_frames * fd_ms - elapsed_cur) / 1000.0)
            max_s = max(0.1, (total_frames * fd_ms) / 1000.0)
            sp_is_sp = bool(getattr(self, '_sp_cast_is_special', getattr(self, 'special_active', False)))
            sp_lst = getattr(self, 'attacks_special' if sp_is_sp else 'attacks', None) or []
            sp_sk_name = getattr(sp_lst[3], 'skill_name', 'Ultimate') if len(sp_lst) > 3 else 'Ultimate'
            cb_title, cb_buff, cb_bmode, cb_desc = get_skill_status_meta(
                self_hero_name, sp_is_sp, sp_sk_name, 'cast_buff',
                sp_sk_name, f'Invulnerable while casting {sp_sk_name}.',
                fallback_is_buff=True, fallback_border_mode='drain',
            )
            effects.append({
                'name': cb_title,
                'is_buff': cb_buff,
                'icon': _skill_icon(self, 3, special=sp_is_sp),
                'remaining_s': None if cb_bmode == 'solid' else rem_s,
                'max_s': None if cb_bmode == 'solid' else max_s,
                'border_mode': cb_bmode,
                'desc': cb_desc,
            })

        sl_srcs = getattr(self, '_slow_sources', None) or []
        sl_rates = getattr(self, '_slow_source_rates', None) or {}
        haste_boost_srcs = [s for s in sl_srcs if float(sl_rates.get(id(s), 0.5)) > 1.0]
        has_live_haste = bool(getattr(self, 'atk_hasted', False)) or bool(haste_boost_srcs)
        if has_live_haste:
            haste_end = float(getattr(self, 'atk_haste_duration', 0) or 0)
            h_sp = bool(getattr(self, '_haste_is_special', getattr(self, 'special_active', False)))
            haste_max = max(0.1, float(getattr(self, '_haste_max_s', 0) or (float(getattr(self, 'haste_duration', 4000) or 4000) / 1000.0)))
            rem_s = None
            if getattr(self, 'atk_hasted', False) and haste_end > now_ms:
                rem_s = min(haste_max, max(0.0, (haste_end - now_ms) / 1000.0))
            elif haste_boost_srcs:
                b_rem, b_max = _source_timing(haste_boost_srcs)
                if b_rem is not None:
                    rem_s, haste_max = b_rem, b_max
            if rem_s is not None or haste_boost_srcs:
                h_title, _, h_bmode, h_desc = get_skill_status_meta(
                    self_hero_name, h_sp, 'Haste', 'self_buff',
                    'Haste', 'Swift as the forest wind. Bonus attack & move speed.',
                    fallback_is_buff=True, fallback_border_mode='drain',
                )
                if h_bmode == 'solid':
                    rem_s, haste_max = None, None
                effects.append({
                    'name': h_title,
                    'is_buff': True,
                    'icon': _skill_icon(self, 0, special=h_sp),
                    'remaining_s': rem_s,
                    'max_s': haste_max if rem_s is not None else None,
                    'border_mode': h_bmode,
                    'desc': h_desc,
                })

        if getattr(self, 'flying', False):
            fly_end = float(getattr(self, 'flying_duration', 0) or 0)
            fly_clock = now_ms if getattr(self, '_fly_pause_aware', False) else raw_ticks
            f_sp = bool(getattr(self, '_flying_is_special', getattr(self, 'special_active', False)))
            fly_max = max(0.1, float(getattr(self, '_flying_max_s', 15.0 if f_sp else 10.0)))
            rem_s = min(fly_max, max(0.0, (fly_end - fly_clock) / 1000.0)) if fly_end > fly_clock else None
            fl_title, _, fl_bmode, fl_desc = get_skill_status_meta(
                self_hero_name, f_sp, 'Eldritch Flight', 'self_buff',
                'Flight', 'Soaring above on eldritch wings.',
                fallback_is_buff=True, fallback_border_mode='drain',
            )
            if fl_bmode == 'solid':
                rem_s, fly_max = None, None
            effects.append({
                'name': fl_title,
                'is_buff': True,
                'icon': _skill_icon(self, 0, special=f_sp),
                'remaining_s': rem_s,
                'max_s': fly_max if rem_s is not None else None,
                'border_mode': fl_bmode,
                'desc': fl_desc,
            })

        if getattr(self, 'invisible', False):
            inv_end = float(getattr(self, 'invisible_duration', 0) or 0)
            inv_clock = now_ms if getattr(self, '_invi_pause_aware', False) else raw_ticks
            i_sp = bool(getattr(self, '_invisible_is_special', getattr(self, 'special_active', False)))
            inv_max = max(0.1, float(getattr(self, '_invisible_max_s', 6.84)))
            rem_s = min(inv_max, max(0.0, (inv_end - inv_clock) / 1000.0)) if inv_end > inv_clock else None
            inv_lst = getattr(self, 'attacks_special' if i_sp else 'attacks', None) or []
            inv_sk_name = getattr(inv_lst[3], 'skill_name', 'Haunting Vanish' if i_sp else 'Spectral Veil') if len(inv_lst) > 3 else ('Haunting Vanish' if i_sp else 'Spectral Veil')
            iv_title, _, iv_bmode, iv_desc = get_skill_status_meta(
                self_hero_name, i_sp, inv_sk_name, 'self_buff',
                inv_sk_name, 'Vanished into the spirit realm.',
                fallback_is_buff=True, fallback_border_mode='drain',
            )
            if iv_bmode == 'solid':
                rem_s, inv_max = None, None
            effects.append({
                'name': iv_title,
                'is_buff': True,
                'icon': _skill_icon(self, 3, special=i_sp),
                'remaining_s': rem_s,
                'max_s': inv_max if rem_s is not None else None,
                'border_mode': iv_bmode,
                'desc': iv_desc,
            })

        for grp_key, grp_atks in aura_groups.items():
            h_name, is_sp, sk_name = grp_key
            ic = getattr(grp_atks[0], '_source_skill_icon', None)
            rem_s, max_s = _source_timing(grp_atks)
            au_title, au_buff, au_bmode, au_desc = get_skill_status_meta(
                h_name, is_sp, sk_name, 'self_aura',
                sk_name or 'Aura', f'{sk_name or "Ability"} active on self.',
                fallback_is_buff=True, fallback_border_mode='drain',
            )
            effects.append({
                'name': au_title,
                'is_buff': au_buff,
                'icon': ic,
                'remaining_s': None if au_bmode == 'solid' else rem_s,
                'max_s': None if au_bmode == 'solid' else max_s,
                'border_mode': au_bmode,
                'desc': au_desc,
            })

        for grp_key, (atk, ic, sk_name, h_name, is_sp) in self_zone_seen.items():
            sz_title, sz_buff, sz_bmode, sz_desc = get_skill_status_meta(
                h_name, is_sp, sk_name, 'self_zone',
                sk_name or 'Zone Buff', f'Empowered while standing inside {sk_name or "zone"}.',
                fallback_is_buff=True, fallback_border_mode='solid',
            )
            effects.append({
                'name': sz_title,
                'is_buff': sz_buff,
                'icon': ic,
                'remaining_s': None,
                'max_s': None,
                'border_mode': sz_bmode,
                'desc': sz_desc,
            })

        if float(getattr(self, 'campaign_damage_mult', 1.0)) > 1.001:
            pct = int(round((float(self.campaign_damage_mult) - 1.0) * 100))
            ps_name, ps_buff, ps_bmode, ps_desc = _lookup_named_status_meta(
                'global_status_effects', 'power_shard',
                'Power Shard', f'Empowered by crystal energy (+{pct}% damage).',
                True, 'solid', pct=pct,
            )
            effects.append({
                'name': ps_name,
                'is_buff': ps_buff,
                'icon': None,
                'remaining_s': None,
                'max_s': None,
                'border_mode': ps_bmode,
                'label_time': 'Wave',
                'desc': ps_desc,
            })

        return effects

    def draw_status_effects(self, screen, mouse_pos=None):
        """Draw active buff/debuff icons below the mana bar with top-to-bottom draining colored borders + hover tooltip."""
        if self.is_dead() and not getattr(self, 'reviving', False):
            return
        if global_vars.SINGLE_MODE_ACTIVE and self.player_type == 2 and not global_vars.show_bot_stats:
            return
        effects = self.get_active_status_effects()
        if not effects:
            return

        icon_size = 25
        border_w = 3
        step_x = icon_size + 10
        y_pos = (self.player_1_y if self.player_type == 1 else self.player_2_y) + 98
        start_x = self.player_1_x if self.player_type == 1 else (width - self.player_2_x - icon_size)

        hovered_entry = None
        hovered_rect = None

        for idx, eff in enumerate(effects):
            x_pos = start_x + idx * step_x if self.player_type == 1 else start_x - idx * step_x
            rect = pygame.Rect(int(x_pos), int(y_pos), icon_size, icon_size)

            # Icon fill (skill/item icon scaled to 25x25, or simple flat gray placeholder)
            ic = eff.get('icon')
            if ic is not None:
                try:
                    scaled_ic = pygame.transform.smoothscale(ic, (icon_size, icon_size))
                    screen.blit(scaled_ic, rect)
                except Exception:
                    pygame.draw.rect(screen, (95, 95, 105), rect)
            else:
                pygame.draw.rect(screen, (95, 95, 105), rect)

            # Draining square border (top-to-bottom: elapsed = black, remaining = green buff / red debuff)
            bmode = eff.get('border_mode', 'drain')
            rem_s = eff.get('remaining_s')
            max_s = eff.get('max_s')
            if bmode == 'solid':
                rem_ratio = 1.0
            elif rem_s is not None and max_s and max_s > 0:
                rem_ratio = max(0.0, min(1.0, float(rem_s) / float(max_s)))
            else:
                rem_ratio = 1.0

            active_col = (50, 220, 85) if eff.get('is_buff') else (235, 45, 45)
            dark_col = (15, 15, 18)
            outer = rect.inflate(border_w * 2, border_w * 2)

            # Base black frame around all 4 sides
            pygame.draw.rect(screen, dark_col, outer, border_w)

            # Smooth symmetric perimeter drain (top-center -> outward -> down both sides -> bottom-center).
            # Dynamically climbs back upward/inward whenever remaining duration/special rises!
            if rem_ratio > 0.005:
                half_w = outer.width / 2.0
                half_perim = outer.width + outer.height  # half_w (top) + height (side) + half_w (bottom)
                elapsed = (1.0 - rem_ratio) * half_perim
                cx = outer.centerx

                if elapsed < half_w:
                    # Top edge partially/fully colored (draining outward from top-center), full sides & bottom
                    gap = int(round(elapsed))
                    left_top_w = max(0, (cx - gap) - outer.left)
                    right_top_x = cx + gap
                    right_top_w = max(0, outer.right - right_top_x)
                    if left_top_w > 0:
                        pygame.draw.rect(screen, active_col, (outer.left, outer.top, left_top_w, border_w))
                    if right_top_w > 0:
                        pygame.draw.rect(screen, active_col, (right_top_x, outer.top, right_top_w, border_w))
                    pygame.draw.rect(screen, active_col, (outer.left, outer.top, border_w, outer.height))
                    pygame.draw.rect(screen, active_col, (outer.right - border_w, outer.top, border_w, outer.height))
                    pygame.draw.rect(screen, active_col, (outer.left, outer.bottom - border_w, outer.width, border_w))
                elif elapsed < half_w + outer.height:
                    # Top edge drained (black); both vertical sides drain downward symmetrically; bottom full
                    drop = int(round(elapsed - half_w))
                    fill_y = outer.top + drop
                    side_h = max(0, outer.bottom - fill_y)
                    if side_h > 0:
                        pygame.draw.rect(screen, active_col, (outer.left, fill_y, border_w, side_h))
                        pygame.draw.rect(screen, active_col, (outer.right - border_w, fill_y, border_w, side_h))
                    pygame.draw.rect(screen, active_col, (outer.left, outer.bottom - border_w, outer.width, border_w))
                else:
                    # Top & sides drained (black); bottom edge shrinks inward toward bottom-center
                    inward = int(round(elapsed - (half_w + outer.height)))
                    bot_x = outer.left + inward
                    bot_w = max(0, outer.width - inward * 2)
                    if bot_w > 0:
                        pygame.draw.rect(screen, active_col, (bot_x, outer.bottom - border_w, bot_w, border_w))

            if mouse_pos is not None and outer.collidepoint(mouse_pos):
                hovered_entry = eff
                hovered_rect = outer

        # Hover tooltip: Name | 3.0s | Brief description (omit timer when border_mode == 'solid')
        if hovered_entry is not None and hovered_rect is not None:
            font = global_vars.get_font(14)
            bmode = hovered_entry.get('border_mode', 'drain')
            rem_s = hovered_entry.get('remaining_s')
            lbl_t = hovered_entry.get('label_time')
            accent = (95, 240, 125) if hovered_entry.get('is_buff') else (255, 95, 95)
            if rem_s is not None:
                header_txt = f"{hovered_entry['name']}  |  {rem_s:.1f}s"
            elif bmode == 'solid' and not lbl_t:
                header_txt = hovered_entry['name']
            else:
                header_txt = f"{hovered_entry['name']}  |  {lbl_t or 'Active'}"
            header_s = font.render(header_txt, TEXT_ANTI_ALIASING, accent)
            desc_s = font.render(hovered_entry['desc'], TEXT_ANTI_ALIASING, (235, 235, 240))
            pad_x, pad_y = 10, 7
            box_w = max(header_s.get_width(), desc_s.get_width()) + pad_x * 2
            box_h = header_s.get_height() + desc_s.get_height() + 4 + pad_y * 2
            tip_rect = pygame.Rect(hovered_rect.left, hovered_rect.bottom + 6, box_w, box_h)
            if self.player_type == 2:
                tip_rect.right = hovered_rect.right
            tip_rect.clamp_ip(screen.get_rect())
            bg = pygame.Surface((box_w, box_h), pygame.SRCALPHA)
            bg.fill((16, 18, 24, 230))
            screen.blit(bg, tip_rect.topleft)
            pygame.draw.rect(screen, (78, 82, 92), tip_rect, 2)
            screen.blit(header_s, (tip_rect.left + pad_x, tip_rect.top + pad_y))
            screen.blit(desc_s, (tip_rect.left + pad_x, tip_rect.top + pad_y + header_s.get_height() + 4))

    def show_skill_info(self, screen, mouse_pos):
        self.bind_skill_hero_refs()
        if not self.special_active:
            for attack in self.attacks:
                attack.display_info(screen, mouse_pos)
            for attack in self.attacks:
                if attack.hovered:
                    attack.info_bubble.drawing_info(screen)
        else:
            for attack in self.attacks_special:
                attack.display_info(screen, mouse_pos)
            for attack in self.attacks_special:
                if attack.hovered:
                    attack.info_bubble.drawing_info(screen)
            


    def remove_hitbox(self):
        '''removes hitbox from the player'''
        if not self.hitbox_removed:
            self.prev_hitbox_size = self.hitbox_rect.size
            self.hitbox_rect.size = (0, 0)
            self.hitbox_removed = True
            # print('removed hitbox!')

    def restore_hitbox(self):
        '''restores hitbox from the player'''
        if self.hitbox_removed:
            self.hitbox_rect.size = self.prev_hitbox_size
            self.hitbox_removed = False
            # print('restored hitbox!')


    def i_frames(self):
        """
        Manage i-frames (invulnerability) based on skill_iframes_config.
        Only removes hitbox for skills that have i-frames enabled.
        """
        self.iframes_tr = self.has_skill_iframes()

        # Remove or restore hitbox based on i-frame status
        if self.iframes_tr:
            self.remove_hitbox()
            if hasattr(self, 'DEBUG_IFRAMES') and self.DEBUG_IFRAMES:
                print(f'[I-FRAMES] Active - attacking1:{self.attacking1}, attacking2:{self.attacking2}, attacking3:{self.attacking3}, sp_attacking:{self.sp_attacking}, dashing:{self.dashing}')
        else:
            self.restore_hitbox()

    def _sync_rect_to_pos(self):
        """Sync sprite rect and hitbox_rect to (self.x_pos, self.y_pos)."""
        self.rect.midbottom = (self.x_pos, self.y_pos)
        self.update_hitbox()

    # Phased out code (since I don't use super.init)
    def _draw_screen_hud(self):
        """Render screen-space skill icons and P1/P2 top HP/Mana/Special bars onto `screen`."""
        if not self.is_dead():
            if global_vars.SINGLE_MODE_ACTIVE and self.player_type == 2 and not global_vars.show_bot_skills:
                pass
            else:
                if not self.special_active:
                    for attack in self.attacks:
                        attack.update(screen, self.mana, self.special, self.player_type, player=self, mouse_pos=pygame.mouse.get_pos())
                else:
                    for attack in self.attacks_special:
                        attack.update(screen, self.mana, self.special, self.player_type, player=self, mouse_pos=pygame.mouse.get_pos())

        if global_vars.SINGLE_MODE_ACTIVE and self.player_type == 2 and not global_vars.show_bot_stats:
            pass
        else:
            self.player_status(self.health, self.mana, self.special)

    def update(self):
        if not getattr(self, '_hero_refs_bound', False):
            self.bind_skill_hero_refs()
            if getattr(self, 'attacks', None):
                self._hero_refs_bound = True
        self.i_frames()
        """Base player update: handles universal effects."""
        world_surf = getattr(global_vars, 'WORLD_SURFACE', None) or screen
        defer_hud = bool(getattr(self, '_defer_screen_hud', False))
        self.draw_movement_status(world_surf)
        self._sync_rect_to_pos()
        if not self.is_dead():
            # will not show if iframes is triggered (since the bar is bugged, moves it to the center of the hero) (I prefer to show it anyways as is on the spot)
            if not self.iframes_tr:
                self.draw_health_bar(world_surf) if global_vars.SHOW_MINI_HEALTH_BAR else None
                self.draw_mana_bar(world_surf) if global_vars.SHOW_MINI_MANA_BAR else None
                self.draw_special_bar(world_surf) if global_vars.SHOW_MINI_SPECIAL_BAR else None

            # -----------------------------------------------------------------------------------------------------
            self.item_activation(self.rect)
            # -----------------------------------------------------------------------------------------------------

            if not defer_hud:
                if global_vars.SINGLE_MODE_ACTIVE and self.player_type == 2 and not global_vars.show_bot_skills:
                    pass
                else:
                    if not self.special_active:
                        for attack in self.attacks:
                            attack.update(screen, self.mana, self.special, self.player_type, player=self, mouse_pos=pygame.mouse.get_pos())
                    else:
                        for attack in self.attacks_special:
                            attack.update(screen, self.mana, self.special, self.player_type, player=self, mouse_pos=pygame.mouse.get_pos())

            self.handle_speed() # thit shii finally worked! (coder: kimhietee)

            # auto restore hitbox while alive, (except for iframes)
            if not self.iframes_tr:
                if self.hitbox_removed:
                    # Restore previous hitbox size
                    self.hitbox_rect.size = self.prev_hitbox_size
                    self.hitbox_removed = False

        elif self.is_dead():
            if not self.hitbox_removed:
                # Capture previous hitbox size
                self.prev_hitbox_size = self.hitbox_rect.size
                self.hitbox_rect.size = (0, 0)
                self.hitbox_removed = True


            # if being alived, 
            if not self.is_dead() and  self.hitbox_removed:
                self.hitbox_rect.size = self.prev_hitbox_size
                self.hitbox_removed = False


        # This part updated the code anyways if player is dead or not
        # -----------------------------------------------------------
        # Updates display damage/mana
        self.detect_and_display_damage()
        self.detect_and_display_mana()
        self.update_damage_numbers(world_surf)
        # print(self.basic_attack_animation_speed)

        if not defer_hud:
            if global_vars.SINGLE_MODE_ACTIVE and self.player_type == 2 and not global_vars.show_bot_stats:
                pass
            else:
                # Update the player status (health and mana bars)
                self.player_status(self.health, self.mana, self.special)

        self._sync_rect_to_pos()

        # update neccesities
        if global_vars.DRAW_DISTANCE:
            self.draw_distance(self.enemy)
        if global_vars.SHOW_HITBOX:
            if not self.__class__.__name__ in global_vars.HITBOX_EXCLUDE_LIST:
                self.draw_hitbox(world_surf)

        
        # -----------------------------
        # Platform collision (only active when platforms are loaded in the level)
        landed_platform = None
        active_platforms = getattr(global_vars, 'active_platforms', None)
        if active_platforms:
            prev_plat = getattr(self, 'on_platform', None)
            if prev_plat is not None:
                if prev_plat.active and not getattr(prev_plat, '_broken', False):
                    self.x_pos += getattr(prev_plat, 'delta_x', 0.0)
                    hitbox = prev_plat.hitbox_rect
                    in_bounds = (hitbox.left - prev_plat.edge_forgiveness) <= self.x_pos <= (hitbox.right + prev_plat.edge_forgiveness)
                    # Stay cleanly latched onto moving platforms unless jumping upward or walking off edge
                    if self.y_velocity >= 0 and in_bounds:
                        self.y_pos = hitbox.top
                        self.y_velocity = 0
                        self.jumping = False
                        if self.stunned:
                            self.stunned = False
                            self._stun_source = None
                        landed_platform = prev_plat
                    else:
                        self.on_platform = None
                else:
                    self.on_platform = None
                    prev_plat = None

            if landed_platform is None and self.y_velocity > 0:
                for plat in active_platforms:
                    if plat.check_landing(self):
                        landed_platform = plat
                        break

            if landed_platform is not None:
                self.on_platform = landed_platform
                self.player_jump_index = 0
                self.player_jump_index_flipped = 0
                landed_platform.apply_effects(self, just_landed=(prev_plat is not landed_platform))
                self._sync_rect_to_pos()
            else:
                self.on_platform = None

        # Stop at the ground level
        if self.y_pos > DEFAULT_Y_POS:
            self.y_pos = DEFAULT_Y_POS
            self.y_velocity = 0
            self.jumping = False 
            self.on_platform = None
            if self.stunned:
                self.stunned = False
                self._stun_source = None
            self._sync_rect_to_pos()
        elif (
            landed_platform is None
            and self.y_pos < DEFAULT_Y_POS
            and self.y_velocity > 0
            and not self.is_busy_attacking()
            and not getattr(self, 'flying', False)
        ):
            # Walking off a platform edge triggers falling state
            self.jumping = True

        if self.y_pos > DEFAULT_Y_POS - JUMP_LOGIC_EXECUTE_ANIMATION:
            self.player_jump_index = 0
            self.player_jump_index_flipped = 0  
        self.inputs()
        self.move_to_screen()
        self._prev_y_pos = self.y_pos  



        self.attack_speed = self.calculate_effective_as()
        self.basic_attack_cooldown = self.calculate_basic_attack_interval()
        if len(getattr(self, 'attacks', [])) > 4:
            self.attacks[4].cooldown = self.basic_attack_cooldown
        if len(getattr(self, 'attacks_special', [])) > 4:
            self.attacks_special[4].cooldown = self.basic_attack_cooldown

        # self.i_frames()

        
        # if self.perform_dash:
        #     self.trigger_dash('attacking2', speed=20, max_distance=300, delay=500)




        # print(self.health_regen*60)
        # print(self.mana_regen*60)
        # print(self.basic_attack_damage)
        # print('aaaaaaaaaaaaaaaaaaaaaaaaa')
        # -----------------------------
            # print(self.slowed, 'default:', self.default_speed)
            # print('current:', self.speed)

            # if hasattr(self, 'hasted'):
            #     pass
            # print(self.enemy)
                # print(self.get_current_atk_speed)
                # print('jump pos:', self.get_jump_pos)
                # print(self.y_pos)
                # print('jump time:', pygame.time.get_ticks() - self.jump_attack_time)
                # print('jump done:', self.jump_done)
                
                #test delay
                # if self.attacking3:
                #     print('attack start')
                # print(pygame.time.get_ticks())
                # print(self.sp_mana_refund)
            # print(self.items)
            
            # if self.player_type == 1:
            #     print(self.enemy)
            # print(self.frozen, self.can_cast(), self.can_move())
                # print(self.silenced)

        # if dead, remove the hitbox (NOTE: when revived after death, hitbox still removed)
        
        # delete/remove/kill hero if died for too long
            # self.