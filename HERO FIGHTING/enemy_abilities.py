"""
enemy_abilities.py — Data-driven Enemy Abilities, Telegraphed Ground Zones,
and Projectile VFX for HERO FIGHTING Campaign Mode.

Ability definitions live in `campaign_abilities.json` (exposed via
`campaign_level_data.ABILITY_CATALOG`) and can also be overridden per enemy
spawn inside wave JSON definitions.
"""

import copy
import random

import pygame

import campaign_level_data as cld
import global_vars


_ACTIVE_ZONES = []
_TIMED_STATUSES = []   # list of dicts: {'target', 'status', 'source', 'until'}
_ORB_CACHE = {}        # (rgb_tuple, radius) -> (normal_frames, flipped_frames)


def _is_god_protected(target) -> bool:
    return (
        bool(getattr(global_vars, "DEV_MODE", False))
        and bool(getattr(global_vars, "DEV_GOD_MODE", False))
        and getattr(target, "player_type", 0) == 1
    )


def _is_target_invulnerable(target) -> bool:
    if target is None:
        return True
    if _is_god_protected(target):
        return True
    if hasattr(target, "is_invulnerable") and target.is_invulnerable():
        return True
    return False


def _is_target_cc_immune(target) -> bool:
    if target is None:
        return True
    if _is_god_protected(target):
        return True
    if hasattr(target, "is_cc_immune") and target.is_cc_immune():
        return True
    return False


def _get_orb_frames(color: tuple, radius: int = 16) -> tuple:
    """Build and cache glowing 4-frame pulsing orb projectile sprites."""
    rgb = tuple(int(max(0, min(255, c))) for c in (color or (255, 120, 50))[:3])
    r = max(8, min(36, int(radius)))
    key = (rgb, r)
    cached = _ORB_CACHE.get(key)
    if cached is not None:
        return cached

    normal, flipped = [], []
    size = r * 2 + 12
    cx = cy = size // 2
    for idx in range(4):
        pulse = (idx % 2) * 2
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        pygame.draw.circle(surf, (*rgb, 65), (cx, cy), r + 4 - pulse)
        pygame.draw.circle(surf, (*rgb, 165), (cx, cy), max(4, r - pulse))
        core = (min(255, rgb[0] + 95), min(255, rgb[1] + 95), min(255, rgb[2] + 95), 245)
        pygame.draw.circle(surf, core, (cx, cy), max(3, r // 2))
        normal.append(surf)
        flipped.append(pygame.transform.flip(surf, True, False))

    _ORB_CACHE[key] = (normal, flipped)
    return _ORB_CACHE[key]


def apply_timed_status(target, status_type: int, source, duration_ms: int, slow_rate: float = 0.5):
    """Apply a status effect that automatically removes itself after duration_ms."""
    if target is None or (hasattr(target, "is_dead") and target.is_dead()):
        return
    if _is_god_protected(target):
        return
    if hasattr(target, "movement_status"):
        target.movement_status(status_type, source=source, slow_rate=slow_rate)

    until = pygame.time.get_ticks() + max(100, int(duration_ms))
    for entry in _TIMED_STATUSES:
        if entry["target"] is target and entry["status"] == status_type and entry["source"] is source:
            entry["until"] = max(entry["until"], until)
            return
    _TIMED_STATUSES.append({
        "target": target,
        "status": status_type,
        "source": source,
        "until": until,
    })


class EnemyGroundZone:
    """Telegraphed AoE ground zone for ground_slow, ground_root, ground_slam, and ally_heal."""

    def __init__(
        self,
        x: float,
        y: float,
        kind: str,
        color=(90, 190, 255),
        radius: float = 75.0,
        damage: float = 0.0,
        duration_ms: int = 3000,
        telegraph_ms: int = 650,
        slow_rate: float = 0.55,
        stun_lift: float = 20.0,
        caster=None,
        allies_ref=None,
        heal_base: float = 10.0,
        heal_hp_pct: float = 0.15,
        boss_heal_hp_pct: float = 0.065,
        heal_pulses: int = 4,
    ):
        self.x = float(x)
        self.y = float(y)
        self.kind = str(kind)
        self.color = tuple(int(max(0, min(255, c))) for c in color[:3])
        self.radius = max(25.0, float(radius))
        self.damage = max(0.0, float(damage))
        self.duration_ms = max(200, int(duration_ms))
        self.telegraph_ms = max(0, int(telegraph_ms))
        self.slow_rate = float(slow_rate)
        self.stun_lift = float(stun_lift)
        self.caster = caster

        now = pygame.time.get_ticks()
        self.created_at = now
        self.activate_at = now + self.telegraph_ms
        self.expires_at = self.activate_at + self.duration_ms

        self._slam_triggered = False
        self._damaged_targets = set()
        self._cc_targets = set()

        # Ally heal AoE over time parameters
        self.allies_ref = allies_ref
        self.heal_base = float(heal_base)
        self.heal_hp_pct = float(heal_hp_pct)
        self.boss_heal_hp_pct = float(boss_heal_hp_pct)
        self.heal_pulses = max(1, int(heal_pulses))
        self._pulse_interval_ms = max(250, self.duration_ms // self.heal_pulses)
        self._pulses_left = 0
        self._next_heal_tick = now

        if self.kind == "ally_heal":
            self.telegraph_ms = 0
            self.duration_ms = max(1200, int(duration_ms))
            self.activate_at = now
            self.expires_at = now + self.duration_ms
            self._pulse_interval_ms = max(250, self.duration_ms // self.heal_pulses)
            self._pulses_left = self.heal_pulses
            self._apply_heal_pulse()
            self._pulses_left -= 1
            self._next_heal_tick = now + self._pulse_interval_ms

    def _status_code(self):
        if self.kind == "ground_slow":
            return 3
        if self.kind == "ground_root":
            return 2
        return None

    def _in_zone(self, target) -> bool:
        if target is None or (hasattr(target, "is_dead") and target.is_dead()):
            return False
        dx = abs(float(target.x_pos) - self.x)
        dy = abs(float(target.y_pos) - self.y)
        return dx <= self.radius and dy <= 95.0

    def shift_timers(self, dt: int):
        self.created_at += dt
        self.activate_at += dt
        self.expires_at += dt
        if self.kind == "ally_heal":
            self._next_heal_tick += dt

    def _apply_heal_pulse(self):
        """Heal wounded living allies (and caster) currently inside the green AoE radius."""
        pool = []
        seen = set()
        for cand in list(self.allies_ref or ()) + ([self.caster] if self.caster is not None else []):
            if cand is None or id(cand) in seen:
                continue
            seen.add(id(cand))
            if hasattr(cand, "is_dead") and cand.is_dead():
                continue
            if abs(float(cand.x_pos) - self.x) <= self.radius and abs(float(cand.y_pos) - self.y) <= 115.0:
                if cand.health < cand.max_health:
                    pool.append(cand)
        for ally in pool:
            pct = self.boss_heal_hp_pct if getattr(ally, "is_boss", False) else self.heal_hp_pct
            total_heal = max(self.heal_base, float(ally.max_health) * pct)
            pulse_amt = round(total_heal / float(self.heal_pulses), 2)
            if pulse_amt > 0:
                ally.take_heal(pulse_amt)

    def cleanup(self):
        st = self._status_code()
        if st is not None:
            for tgt in list(self._cc_targets):
                if tgt is not None and hasattr(tgt, "remove_movement_status"):
                    try:
                        tgt.remove_movement_status(st, source=self)
                    except Exception:
                        pass
        self._cc_targets.clear()

    def update(self, now: int, targets: list) -> bool:
        """Return True while still alive, False when expired."""
        if now >= self.expires_at:
            self.cleanup()
            return False

        if self.kind == "ally_heal":
            while self._pulses_left > 0 and now >= self._next_heal_tick:
                self._apply_heal_pulse()
                self._pulses_left -= 1
                self._next_heal_tick += self._pulse_interval_ms
            return True

        if now < self.activate_at:
            return True

        valid_targets = [t for t in (targets or []) if t is not None and hasattr(t, "is_dead") and not t.is_dead()]

        if self.kind == "ground_slam":
            if not self._slam_triggered:
                self._slam_triggered = True
                for tgt in valid_targets:
                    if not self._in_zone(tgt):
                        continue
                    if not _is_target_invulnerable(tgt) and self.damage > 0 and hasattr(tgt, "take_damage"):
                        tgt.take_damage(self.damage, enemy=self.caster)
                    if not _is_target_cc_immune(tgt) and hasattr(tgt, "stun"):
                        tgt.stun(True, tgt.x_pos, tgt.y_pos, self.stun_lift, source=self.caster)
            return True

        st = self._status_code()
        currently_inside = set()
        for tgt in valid_targets:
            if self._in_zone(tgt):
                if not _is_target_invulnerable(tgt):
                    if tgt not in self._damaged_targets and self.damage > 0 and hasattr(tgt, "take_damage"):
                        self._damaged_targets.add(tgt)
                        tgt.take_damage(self.damage, enemy=self.caster)
                if not _is_target_cc_immune(tgt):
                    currently_inside.add(tgt)
                    if st is not None and tgt not in self._cc_targets and hasattr(tgt, "movement_status"):
                        tgt.movement_status(st, source=self, slow_rate=self.slow_rate)
                        self._cc_targets.add(tgt)

        if st is not None:
            for tgt in list(self._cc_targets):
                if tgt not in currently_inside:
                    if hasattr(tgt, "remove_movement_status"):
                        try:
                            tgt.remove_movement_status(st, source=self)
                        except Exception:
                            pass
                    self._cc_targets.discard(tgt)
        return True

    def draw(self, surface: pygame.Surface):
        now = pygame.time.get_ticks()
        r = int(self.radius)
        h = max(14, r // 4)
        rect = pygame.Rect(int(self.x - r), int(self.y - h // 2), r * 2, h)

        if self.kind == "ally_heal":
            rem = max(0.0, (self.expires_at - now) / max(1.0, float(self.duration_ms)))
            fill_alpha = int(max(30, min(115, 110 * rem)))
            edge_alpha = int(max(70, min(235, 225 * rem)))
            pad_top = 42
            zone_surf = pygame.Surface((rect.width, rect.height + pad_top), pygame.SRCALPHA)
            ellipse_rect = (0, pad_top, rect.width, rect.height)
            pygame.draw.ellipse(zone_surf, (*self.color, fill_alpha), ellipse_rect)
            pygame.draw.ellipse(zone_surf, (*self.color, edge_alpha), ellipse_rect, 2)

            # Expanding inner healing wave synchronized to each pulse interval
            pulse_prog = ((now - self.created_at) % max(200, self._pulse_interval_ms)) / max(200.0, float(self._pulse_interval_ms))
            rw = max(12, int(rect.width * pulse_prog))
            rh = max(6, int(rect.height * pulse_prog))
            rx = (rect.width - rw) // 2
            ry = pad_top + (rect.height - rh) // 2
            ring_alpha = int(max(0, min(210, 210 * (1.0 - pulse_prog) * rem)))
            pygame.draw.ellipse(zone_surf, (170, 255, 195, ring_alpha), (rx, ry, rw, rh), 2)

            # Small green '+' healing crosses drifting softly upward inside the AoE
            elapsed = max(0, now - self.created_at)
            for idx, frac in enumerate((-0.72, -0.44, -0.16, 0.16, 0.44, 0.72)):
                phase = ((elapsed + idx * 340) % 1300) / 1300.0
                px = int(rect.width // 2 + frac * (r * 0.85))
                py = int(pad_top + rect.height // 2 - phase * 36.0)
                ca = int(max(0, min(230, 230 * (1.0 - phase) * rem)))
                col_cross = (155, 255, 185, ca)
                pygame.draw.line(zone_surf, col_cross, (px - 4, py), (px + 4, py), 2)
                pygame.draw.line(zone_surf, col_cross, (px, py - 4), (px, py + 4), 2)

            surface.blit(zone_surf, (rect.x, rect.y - pad_top))
            return

        if now < self.activate_at:
            prog = (now - self.created_at) / max(1.0, float(self.telegraph_ms))
            prog = max(0.0, min(1.0, prog))
            overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.ellipse(overlay, (*self.color, 55), (0, 0, rect.width, rect.height))
            pygame.draw.ellipse(overlay, (*self.color, 210), (0, 0, rect.width, rect.height), 2)
            inner_w = max(8, int(rect.width * prog))
            inner_h = max(4, int(rect.height * prog))
            ix = (rect.width - inner_w) // 2
            iy = (rect.height - inner_h) // 2
            pygame.draw.ellipse(overlay, (*self.color, 130), (ix, iy, inner_w, inner_h), 1)
            surface.blit(overlay, rect.topleft)
            return

        rem = max(0.0, (self.expires_at - now) / max(1.0, float(self.duration_ms)))
        alpha = int(max(35, min(175, 165 * rem)))
        overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.ellipse(overlay, (*self.color, alpha), (0, 0, rect.width, rect.height))
        pygame.draw.ellipse(overlay, (*self.color, min(255, alpha + 60)), (0, 0, rect.width, rect.height), 2)
        surface.blit(overlay, rect.topleft)


def _get_enemy_projectile_cls():
    """Lazily define EnemyProjectileDisplay subclassing heroes.Attack_Display."""
    from heroes import Attack_Display

    class EnemyProjectileDisplay(Attack_Display):
        def __init__(self, *args, on_hit_effects=None, **kwargs):
            super().__init__(*args, **kwargs)
            self.on_hit_effects = dict(on_hit_effects or {})
            self._applied_on_hit = set()

        def _apply_damage(self, enemy, damage_amount, is_final=False):
            dealt = super()._apply_damage(enemy, damage_amount, is_final=is_final)
            if enemy is None or enemy in self._applied_on_hit:
                return dealt
            if hasattr(enemy, "is_dead") and enemy.is_dead():
                return dealt
            if _is_target_invulnerable(enemy) or (dealt is not None and dealt <= 0.0):
                return dealt
            self._applied_on_hit.add(enemy)
            eff = self.on_hit_effects
            if eff.get("burn_dmg", 0) > 0 and hasattr(enemy, "add_slow_burn_stack"):
                enemy.add_slow_burn_stack(float(eff["burn_dmg"]), self.who_attacks)
            if eff.get("slow_duration_ms", 0) > 0 and not _is_target_cc_immune(enemy):
                apply_timed_status(
                    enemy, 3, self,
                    int(eff["slow_duration_ms"]),
                    slow_rate=float(eff.get("slow_rate", 0.65)),
                )
            if eff.get("gw_duration_ms", 0) > 0 and hasattr(enemy, "apply_grievous_wounds"):
                enemy.apply_grievous_wounds(
                    duration_ms=int(eff["gw_duration_ms"]),
                    reduction=0.50,
                    source=self.who_attacks,
                    dps=float(eff.get("gw_dps", 2.0)),
                )
            return dealt

    return EnemyProjectileDisplay


class EnemyAbilityRunner:
    """Resolves and triggers modular fixed abilities attached to an Enemy."""

    def __init__(self, owner, ability_specs=None):
        self.owner = owner
        self.slots = []
        self._summoned_refs = []
        self._summoned_by_type = {}
        self.set_abilities(ability_specs or [])

    def set_abilities(self, ability_specs):
        self.slots.clear()
        now = pygame.time.get_ticks()
        catalog = cld.ABILITY_CATALOG
        expanded = []
        for spec in (ability_specs or []):
            if isinstance(spec, str) and spec == "summon_minions" and spec not in catalog:
                # Resolve legacy "summon_minions" key onto owner's default_abilities or first summon entry
                eid = getattr(self.owner, "enemy_id", "") or ""
                defaults = (cld.ENEMY_CATALOG.get(eid) or {}).get("default_abilities") or ()
                matched = [
                    aid for aid in defaults
                    if isinstance(aid, str) and (catalog.get(aid) or {}).get("kind") == "summon_minions"
                ]
                if not matched:
                    matched = [k for k, v in catalog.items() if (v or {}).get("kind") == "summon_minions"][:1]
                expanded.extend(matched)
            else:
                expanded.append(spec)

        for idx, spec in enumerate(expanded):
            if isinstance(spec, str):
                base = catalog.get(spec)
                if not base:
                    continue
                cfg = copy.deepcopy(base)
            elif isinstance(spec, dict):
                base = catalog.get(spec.get("id", ""), {})
                cfg = copy.deepcopy(base)
                cfg.update(copy.deepcopy(spec))
                if "kind" not in cfg:
                    continue
            else:
                continue

            cd = max(400, int(cfg.get("cooldown_ms", 5000)))
            # Stagger initial readiness slightly so waves don't spam frame 0
            stagger = 900 + idx * 650 + random.randint(0, 450)
            self.slots.append({
                "cfg": cfg,
                "cooldown_ms": cd,
                "last_used": now - max(0, cd - stagger),
            })

    def shift_timers(self, dt: int):
        for slot in self.slots:
            slot["last_used"] += dt

    def _trigger_satisfied(self, trigger: str) -> bool:
        hp_ratio = self.owner.health / max(1.0, float(self.owner.max_health))
        if trigger == "hp_below_75":
            return hp_ratio <= 0.75
        if trigger == "hp_below_50":
            return hp_ratio <= 0.50
        if trigger == "hp_below_30":
            return hp_ratio <= 0.30
        return True

    def try_cast(self, now: int, target, allies=None) -> bool:
        if not self.slots or self.owner.is_dead() or not self.owner.can_act():
            return False

        for slot in self.slots:
            cfg = slot["cfg"]
            cd = slot["cooldown_ms"]
            if now - slot["last_used"] < cd:
                continue
            if not self._trigger_satisfied(str(cfg.get("trigger", "cooldown"))):
                continue

            max_rng = float(cfg.get("range", 400))
            if target is not None and abs(target.x_pos - self.owner.x_pos) > max_rng:
                if cfg.get("kind") not in ("ally_heal", "shield_guard", "summon_minions"):
                    continue

            if self._execute_slot(now, cfg, target, allies):
                slot["last_used"] = now
                return True
        return False

    def _execute_slot(self, now: int, cfg: dict, target, allies) -> bool:
        kind = cfg.get("kind", "")
        dmg_scale = float(getattr(self.owner, "_dmg_mult_applied", 1.0))
        dmg = float(cfg.get("damage", 0.0)) * dmg_scale
        color = tuple(cfg.get("color", [120, 200, 255])[:3])

        if kind in ("ground_slow", "ground_root", "ground_slam"):
            if target is None:
                return False
            zx = self.owner.x_pos if kind == "ground_slam" else target.x_pos
            zy = self.owner.y_pos if kind == "ground_slam" else target.y_pos
            _ACTIVE_ZONES.append(EnemyGroundZone(
                x=zx,
                y=zy,
                kind=kind,
                color=color,
                radius=float(cfg.get("radius", 75.0)),
                damage=dmg,
                duration_ms=int(cfg.get("duration_ms", 2800)),
                telegraph_ms=int(cfg.get("telegraph_ms", 650)),
                slow_rate=float(cfg.get("slow_rate", 0.55)),
                stun_lift=float(cfg.get("stun_lift", 20.0)),
                caster=self.owner,
            ))
            return True

        if kind == "projectile":
            if target is None:
                return False
            dx = target.x_pos - self.owner.x_pos
            self.owner.facing_right = (dx >= 0)
            proj_cls = _get_enemy_projectile_cls()
            orb_norm, orb_flip = _get_orb_frames(color, radius=int(cfg.get("radius", 16)))
            frames = orb_norm if self.owner.facing_right else orb_flip
            spd = float(cfg.get("projectile_speed", 9.0))
            vel = spd if self.owner.facing_right else -spd
            spawn_x = self.owner.x_pos + (24 if self.owner.facing_right else -24)
            spawn_y = self.owner.hitbox_rect.centery - 4
            targets = [t for t in self.owner.enemy if t is not None and hasattr(t, "is_dead") and not t.is_dead()]
            if not targets:
                return False
            on_hit = {
                "burn_dmg": round(float(cfg.get("burn_dmg", 0.0)) * dmg_scale, 2),
                "slow_rate": float(cfg.get("slow_rate", 0.65)),
                "slow_duration_ms": int(cfg.get("slow_duration_ms", 0)),
                "gw_duration_ms": int(cfg.get("gw_duration_ms", 0)),
                "gw_dps": round(float(cfg.get("gw_dps", 2.0)) * dmg_scale, 2),
            }
            global_vars.attack_display.add(proj_cls(
                x=spawn_x,
                y=spawn_y,
                frames=list(frames),
                frame_duration=65,
                repeat_animation=26,
                speed=vel,
                dmg=dmg,
                final_dmg=0,
                who_attacks=self.owner,
                who_attacked=targets,
                moving=True,
                kill_collide=True,
                is_basic_attack=False,
                on_hit_effects=on_hit,
            ))
            return True

        if kind == "dash_strike":
            if target is None or not self.owner.can_move():
                return False
            dist = float(cfg.get("dash_distance", 160.0))
            dir_sign = 1.0 if target.x_pos >= self.owner.x_pos else -1.0
            half = self.owner.hitbox_w / 2.0
            max_x = float(getattr(self.owner, "arena_width", global_vars.width)) - half
            self.owner.x_pos = max(half, min(max_x, self.owner.x_pos + dir_sign * dist))
            self.owner.facing_right = (target.x_pos >= self.owner.x_pos)
            if abs(target.x_pos - self.owner.x_pos) <= self.owner.attack_range + 45 and abs(target.y_pos - self.owner.y_pos) <= 95:
                if dmg > 0 and not _is_target_invulnerable(target) and hasattr(target, "take_damage"):
                    target.take_damage(dmg, enemy=self.owner)
            return True

        if kind == "shield_guard":
            base_amt = float(cfg.get("shield_amount", 22.0))
            is_boss = bool(getattr(self.owner, "is_boss", False))
            pct = float(cfg.get("boss_shield_hp_pct", 0.09) if is_boss else cfg.get("shield_hp_pct", 0.18))
            amt = max(base_amt, round(float(self.owner.max_health) * pct, 1))
            dur = int(cfg.get("duration_ms", 3000))
            dr = float(cfg.get("damage_reduce", 0.35))
            self.owner.take_temp_hp(amt)
            self.owner.shield_until = now + dur
            self.owner._shield_dr = max(getattr(self.owner, "_shield_dr", 0.0), dr)
            return True

        if kind == "ally_heal":
            rad = float(cfg.get("radius", 320.0))
            base_amt = float(cfg.get("heal_amount", 10.0))
            reg_pct = float(cfg.get("heal_hp_pct", 0.15))
            boss_pct = float(cfg.get("boss_heal_hp_pct", 0.065))
            dur_ms = int(cfg.get("duration_ms", 0) or 0)
            if dur_ms <= 0:
                dur_ms = 3000
            pool = list(allies or [])
            if self.owner not in pool:
                pool.append(self.owner)
            wounded = [
                a for a in pool
                if a is not None and hasattr(a, "is_dead") and not a.is_dead()
                and a.health < a.max_health * 0.90
                and abs(a.x_pos - self.owner.x_pos) <= rad
            ]
            if not wounded:
                return False
            _ACTIVE_ZONES.append(EnemyGroundZone(
                x=self.owner.x_pos,
                y=self.owner.y_pos,
                kind="ally_heal",
                color=color,
                radius=rad,
                duration_ms=dur_ms,
                telegraph_ms=0,
                caster=self.owner,
                allies_ref=pool,
                heal_base=base_amt,
                heal_hp_pct=reg_pct,
                boss_heal_hp_pct=boss_pct,
                heal_pulses=4,
            ))
            return True

        if kind == "summon_minions":
            cb = getattr(self.owner, "spawn_callback", None)
            if not callable(cb):
                return False
            stype = str(cfg.get("summon_type", "GreenSlime"))
            type_refs = [m for m in self._summoned_by_type.get(stype, ()) if m is not None and not m.is_dead()]
            self._summoned_by_type[stype] = type_refs
            max_sum = int(cfg.get("max_summons", 4))
            avail = max_sum - len(type_refs)
            if avail <= 0:
                return False
            count = min(avail, max(1, int(cfg.get("summon_count", 2))))
            max_x = float(getattr(self.owner, "arena_width", global_vars.width)) - 40.0
            spawned = 0
            for i in range(count):
                offset = -75 if i % 2 == 0 else 75
                sx = max(40.0, min(max_x, self.owner.x_pos + offset * (1 + i // 2)))
                minion = cb(stype, sx, self.owner.y_pos, hp_mult=0.75, dmg_mult=0.80)
                if minion is not None:
                    type_refs.append(minion)
                    spawned += 1
            self._summoned_refs = [m for lst in self._summoned_by_type.values() for m in lst if m is not None and not m.is_dead()]
            return spawned > 0

        return False


def update_enemy_zones(targets: list):
    """Tick active ground zones and expire timed projectile status effects."""
    now = pygame.time.get_ticks()
    still_alive = []
    for zone in _ACTIVE_ZONES:
        if zone.update(now, targets):
            still_alive.append(zone)
    _ACTIVE_ZONES[:] = still_alive

    kept_statuses = []
    for entry in _TIMED_STATUSES:
        tgt = entry["target"]
        if now >= entry["until"] or tgt is None or (hasattr(tgt, "is_dead") and tgt.is_dead()):
            if tgt is not None and hasattr(tgt, "remove_movement_status"):
                try:
                    tgt.remove_movement_status(entry["status"], source=entry["source"])
                except Exception:
                    pass
        else:
            kept_statuses.append(entry)
    _TIMED_STATUSES[:] = kept_statuses


def draw_enemy_zones(surface: pygame.Surface):
    for zone in _ACTIVE_ZONES:
        zone.draw(surface)


def shift_enemy_zone_timers(dt: int):
    for zone in _ACTIVE_ZONES:
        zone.shift_timers(dt)
    for entry in _TIMED_STATUSES:
        entry["until"] += dt


def clear_enemy_zones():
    for zone in _ACTIVE_ZONES:
        zone.cleanup()
    _ACTIVE_ZONES.clear()
    for entry in _TIMED_STATUSES:
        tgt = entry["target"]
        if tgt is not None and hasattr(tgt, "remove_movement_status"):
            try:
                tgt.remove_movement_status(entry["status"], source=entry["source"])
            except Exception:
                pass
    _TIMED_STATUSES.clear()
