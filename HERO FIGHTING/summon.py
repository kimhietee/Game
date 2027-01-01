"""
summon.py — Dynamic, config-driven Summon base class and SummonManager coordinator.

Summons inherit full Player combat/status/platform compatibility while cleanly
handling ownership, lifetimes, active caps, victory exclusion, modular AI modes,
and dynamic forward-compatible attributes via SummonConfig.
"""

from dataclasses import dataclass, field, fields
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
import copy
import pygame

import global_vars
from global_vars import (
    BASIC_FRAME_DURATION,
    DEFAULT_ANIMATION_SPEED,
    DEFAULT_GRAVITY,
    DEFAULT_JUMP_FORCE,
    DEFAULT_X_POS,
    DEFAULT_Y_POS,
    FPS,
    JUMP_DELAY,
    RUNNING_ANIMATION_SPEED,
    RUNNING_SPEED,
)
from path_helper import resource_path
from player import Player


_CONFIG_FIELD_NAMES = None  # populated right after SummonConfig definition
SUMMON_REGISTRY: Dict[str, type] = {}


def register_summon_class(summon_type: str, cls: type) -> None:
    """Register a concrete Summon subclass by summon_type key for LAN/factory lookup."""
    if summon_type:
        SUMMON_REGISTRY[str(summon_type)] = cls


def get_summon_class(summon_type: str) -> type:
    """Resolve a registered Summon subclass by type, lazy-loading built-ins if needed."""
    key = str(summon_type)
    if key not in SUMMON_REGISTRY and key == "skeleton":
        try:
            import summons.skeleton  # noqa: F401
        except Exception:
            pass
    return SUMMON_REGISTRY.get(key, Summon)


@dataclass
class SummonConfig:
    """Declarative, extensible configuration for any Summon subclass or instance.

    Any unrecognized keyword arguments passed via `from_dict()` or `merge()` are
    automatically preserved in `extra_attrs` and bound onto the Summon instance,
    allowing future hero/engine features to work without modifying Summon.__init__.
    """

    # Identity & Lifecycle
    name: str = "Summon"
    summon_type: str = "basic"
    duration_ms: Optional[int] = None
    max_active_per_owner: Optional[int] = 3
    max_active_per_type: Optional[int] = None
    die_with_owner: bool = True
    counts_for_victory: bool = False

    # Base Stats & Physics
    strength: float = 20.0
    agility: float = 15.0
    intelligence: float = 0.0
    max_health: Optional[float] = None
    basic_attack_damage: Optional[float] = None
    speed: float = RUNNING_SPEED * 0.8
    jump_force: float = DEFAULT_JUMP_FORCE
    gravity: float = DEFAULT_GRAVITY
    hitbox_size: Tuple[int, int] = (40, 80)
    hp_scale: float = 1.0
    dmg_scale: float = 1.0
    inherit_owner_stats: Optional[Dict[str, Tuple[str, float]]] = None

    # AI & Combat
    ai_mode: str = "chase_melee"  # chase_melee | kiting_ranged | guard_owner | stationary_turret
    attack_range: float = 55.0
    preferred_range: float = 180.0
    aggro_range: Optional[float] = None
    leash_distance: Optional[float] = None
    attack_cooldown: int = 1000
    attack_frame_duration: float = BASIC_FRAME_DURATION
    attack_speed_anim: float = DEFAULT_ANIMATION_SPEED
    projectile_speed: float = 0.0
    attack_moving: bool = False
    attack_offset: Tuple[int, int] = (40, 0)
    attack_hitbox_scale: Tuple[float, float] = (1.0, 1.0)
    is_basic_attack: bool = True
    platform_aware: bool = True
    abilities: List[Dict[str, Any]] = field(default_factory=list)

    # Status, Synergy & Hooks
    status_immunities: Tuple[str, ...] = ()
    grants_owner_special_ratio: float = 0.0
    triggers_owner_lifesteal: bool = False
    damage_reduce: float = 0.0
    damage_increase: float = 0.0
    health_regen: float = 0.0
    temp_hp: float = 0.0
    hooks: Dict[str, Callable[..., Any]] = field(default_factory=dict)
    extra_attrs: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SummonConfig":
        """Build a SummonConfig from a dict, capturing unknown keys into extra_attrs."""
        valid = {f.name for f in fields(cls)}
        known = {}
        extra = dict(data.get("extra_attrs", {}))
        for k, v in data.items():
            if k == "extra_attrs":
                continue
            if k in valid:
                known[k] = v
            else:
                extra[k] = v
        known["extra_attrs"] = extra
        return cls(**known)

    def merge(self, **overrides: Any) -> "SummonConfig":
        """Return a shallow-copied config with overrides applied (unknown keys -> extra_attrs)."""
        cfg = copy.copy(self)
        cfg.abilities = [dict(a) for a in self.abilities]
        cfg.hooks = dict(self.hooks)
        cfg.extra_attrs = dict(self.extra_attrs)
        if self.inherit_owner_stats is not None:
            cfg.inherit_owner_stats = dict(self.inherit_owner_stats)

        valid = {f.name for f in fields(type(self))}
        for k, v in overrides.items():
            if k == "extra_attrs" and isinstance(v, dict):
                cfg.extra_attrs.update(v)
            elif k in valid:
                setattr(cfg, k, v)
            else:
                cfg.extra_attrs[k] = v
        return cfg


class Summon(Player):
    """Player-compatible summon entity with configurable AI, lifetimes, and dynamic attrs."""

    DEFAULT_CONFIG = SummonConfig()

    def __init__(
        self,
        player_type: int,
        enemy: Any,
        summon_type: str = "basic",
        owner: Optional[Any] = None,
        config: Optional[SummonConfig] = None,
        **overrides: Any,
    ):
        super().__init__(player_type, enemy)

        base_cfg = config if config is not None else getattr(self, "DEFAULT_CONFIG", SummonConfig())
        if summon_type != "basic" and config is None and "summon_type" not in overrides:
            overrides["summon_type"] = summon_type
        self.config: SummonConfig = base_cfg.merge(**overrides) if overrides else base_cfg.merge()

        # Identity & ownership
        self.is_summon = True
        self.counts_for_victory = bool(self.config.counts_for_victory)
        self.owner = owner
        self.summon_type = self.config.summon_type
        self.name = self.config.name if self.config.name != "Summon" else f"Summoned {self.summon_type.capitalize()}"
        self.winner = None
        self.net_id: int = 0
        self._net_attack_seq: int = 0
        self._last_synced_attack_seq: int = 0

        # Lifecycle timers
        now = pygame.time.get_ticks()
        self.spawn_time = now
        self.duration_ms = self.config.duration_ms
        self._despawned = False
        self._registered_opponents: List[Any] = []

        # Base stats + config scaling
        self.strength = self.config.strength
        self.agility = self.config.agility
        self.intelligence = self.config.intelligence
        raw_hp = self.config.max_health if self.config.max_health is not None else (self.strength * self.str_mult)
        raw_dmg = self.config.basic_attack_damage if self.config.basic_attack_damage is not None else (self.agility * self.agi_mult)
        self.max_health = max(1.0, raw_hp * self.config.hp_scale)
        self.basic_attack_damage = raw_dmg * self.config.dmg_scale
        self.mana = 0
        self.max_mana = 0
        self.special = 0
        self.special_active = False

        # Defense / regen / shield
        self.damage_reduce = self.config.damage_reduce
        self.damage_increase = self.config.damage_increase
        self.health_regen = self.config.health_regen
        self.temp_hp = self.config.temp_hp
        self.max_temp_hp = self.config.temp_hp

        # Owner stat inheritance
        self._apply_owner_inheritance()

        self.health = self.max_health
        self.last_health = self.health
        self.last_temp_hp = self.temp_hp

        # Position / physics
        if owner is not None:
            self.limit_movement_left = getattr(owner, 'limit_movement_left', self.limit_movement_left)
            self.limit_movement_right = getattr(owner, 'limit_movement_right', self.limit_movement_right)
        self.x_pos = float(DEFAULT_X_POS // 2 if player_type == 1 else DEFAULT_X_POS - 100)
        self.y_pos = float(DEFAULT_Y_POS)
        self._prev_y_pos = self.y_pos
        self.y_velocity = 0.0
        self.jumping = False
        self.running = False
        self.facing_right = (player_type == 1)
        self.speed = self.config.speed
        self.default_speed = self.config.speed
        self.jump_force = self.config.jump_force
        self.gravity = self.config.gravity

        # AI / combat
        self.attack_range = self.config.attack_range
        self.attack_cooldown = self.config.attack_cooldown
        self.last_attack_time = -self.attack_cooldown
        self.attacking = False
        self._ability_last_used: Dict[int, int] = {}

        # Hitbox / rect
        hb_w, hb_h = self.config.hitbox_size
        self.hitbox_rect = pygame.Rect(0, 0, hb_w, hb_h)
        self.rect = self.hitbox_rect.copy()
        self.rect.midbottom = (int(self.x_pos), int(self.y_pos))
        self.update_hitbox()

        # Animation frame lists (populated in subclasses)
        self.idle_frames: List[pygame.Surface] = []
        self.idle_frames_flipped: List[pygame.Surface] = []
        self.run_frames: List[pygame.Surface] = []
        self.run_frames_flipped: List[pygame.Surface] = []
        self.attack_frames: List[pygame.Surface] = []
        self.attack_frames_flipped: List[pygame.Surface] = []
        self.death_frames: List[pygame.Surface] = []
        self.death_frames_flipped: List[pygame.Surface] = []

        self.idle_index = self.idle_index_flipped = 0
        self.run_index = self.run_index_flipped = 0
        self.attack_index = self.attack_index_flipped = 0
        self.death_index = self.death_index_flipped = 0
        self.animation_speed = self.config.attack_speed_anim

        # Status & items
        self.items = []
        self.stunned = self.frozen = self.rooted = self.slowed = self.silenced = False
        self.status_immunities = {s.lower() for s in self.config.status_immunities}
        self._last_jump_time = -JUMP_DELAY

        # Dynamic forward-compatible feature binding
        self.apply_dynamic_config(self.config)

    # ═══════════════════════════════════════════════════════
    #  DYNAMIC CONFIGURATION & INHERITANCE
    # ═══════════════════════════════════════════════════════

    def _apply_owner_inheritance(self) -> None:
        if self.owner is None or not self.config.inherit_owner_stats:
            return
        for target_attr, spec in self.config.inherit_owner_stats.items():
            if isinstance(spec, (tuple, list)) and len(spec) == 2:
                owner_attr, ratio = spec
                owner_val = getattr(self.owner, owner_attr, None)
                if isinstance(owner_val, (int, float)):
                    base_val = getattr(self, target_attr, 0.0)
                    setattr(self, target_attr, max(0.0, base_val + owner_val * float(ratio)))

    def apply_dynamic_config(self, cfg: SummonConfig) -> None:
        """Apply arbitrary extra_attrs onto this summon so future features bind cleanly."""
        for attr, val in (cfg.extra_attrs or {}).items():
            setattr(self, attr, val)

    # ═══════════════════════════════════════════════════════
    #  LIFECYCLE, DAMAGE & STATUS OVERRIDES
    # ═══════════════════════════════════════════════════════

    def is_expired(self, now_ms: Optional[int] = None) -> bool:
        if self.duration_ms is None or self.duration_ms <= 0:
            return False
        now = pygame.time.get_ticks() if now_ms is None else now_ms
        return (now - self.spawn_time) >= self.duration_ms

    def shift_timers(self, dt: int) -> None:
        """Freeze summon lifetime and attack cooldowns across pauses."""
        if dt <= 0:
            return
        self.spawn_time += dt
        if self.last_attack_time > 0:
            self.last_attack_time += dt
        for idx, ts in list(self._ability_last_used.items()):
            self._ability_last_used[idx] = ts + dt

    def movement_status(self, type, source=None, slow_rate=0.5):
        type_names = {1: "freeze", 2: "root", 3: "slow", 4: "silence"}
        if type_names.get(type, "") in getattr(self, "status_immunities", set()):
            return
        super().movement_status(type, source=source, slow_rate=slow_rate)

    def stun(self, stunned, x_pos, y_pos, adjust_y_pos, jump_force=DEFAULT_JUMP_FORCE, gravity=DEFAULT_GRAVITY):
        if "stun" in getattr(self, "status_immunities", set()):
            return
        super().stun(stunned, x_pos, y_pos, adjust_y_pos, jump_force=jump_force, gravity=gravity)

    def take_heal(self, heal):
        if self.is_dead():
            return
        effective_heal = heal * self.get_heal_multiplier()
        self.health = min(self.max_health, max(0.0, self.health + effective_heal))

    def take_special(self, amount):
        if self.is_dead():
            return
        ratio = getattr(self.config, "grants_owner_special_ratio", 0.0)
        if ratio > 0 and self.owner is not None and hasattr(self.owner, "take_special") and not self.owner.is_dead():
            self.owner.take_special(amount * ratio)
        self.special = max(0.0, self.special + amount)

    def take_damage(self, damage, add_mana_to_self=False, enemy=None, add_mana_to_enemy=False, mana_multiplier=1, is_basic_attack=False, damage_source='other'):
        if self.is_dead() or self._despawned:
            return 0.0
        dealt = super().take_damage(
            damage,
            add_mana_to_self=add_mana_to_self,
            enemy=enemy,
            add_mana_to_enemy=add_mana_to_enemy,
            mana_multiplier=mana_multiplier,
            is_basic_attack=is_basic_attack,
            damage_source=damage_source,
        )
        # Summons never end a match
        self.winner = None
        if dealt and dealt > 0:
            hook = self.config.hooks.get("on_damage_taken")
            if callable(hook):
                hook(self, damage, enemy)
        return float(dealt or 0.0)

    def play_death_animation(self):
        # Clean immediate death unless subclass overrides death animation playback
        pass

    def die(self):
        if self._despawned:
            return
        self._despawned = True
        self.health = 0
        self.winner = None
        hook = self.config.hooks.get("on_death")
        if callable(hook):
            hook(self)
        SummonManager._unregister_summon(self)
        self.kill()

    def despawn(self):
        """Force-remove an expired or replaced summon cleanly."""
        self.die()

    # ═══════════════════════════════════════════════════════
    #  ANIMATION HELPERS
    # ═══════════════════════════════════════════════════════

    def animate(self, frames, index, loop=True):
        if not frames:
            return index, False
        index += 1
        if index >= len(frames):
            index = 0 if loop else len(frames) - 1
        self.image = frames[index]
        return index, index >= len(frames) - 1

    def idle_animation(self):
        frames = self.idle_frames if self.facing_right else self.idle_frames_flipped
        index_attr = "idle_index" if self.facing_right else "idle_index_flipped"
        idx, _ = self.animate(frames, getattr(self, index_attr), loop=True)
        setattr(self, index_attr, idx)

    def run_animation(self, anim_speed=RUNNING_ANIMATION_SPEED):
        frames = self.run_frames if self.facing_right else self.run_frames_flipped
        index_attr = "run_index" if self.facing_right else "run_index_flipped"
        idx, _ = self.animate(frames, getattr(self, index_attr), loop=True)
        setattr(self, index_attr, idx)

    def attack_animation(self):
        frames = self.attack_frames if self.facing_right else self.attack_frames_flipped
        index_attr = "attack_index" if self.facing_right else "attack_index_flipped"
        new_index, done = self.animate(frames, getattr(self, index_attr), loop=False)
        setattr(self, index_attr, new_index)
        if done:
            self.attacking = False
            setattr(self, index_attr, 0)

    # ═══════════════════════════════════════════════════════
    #  MODULAR AI & ABILITY SYSTEM
    # ═══════════════════════════════════════════════════════

    def _select_target(self) -> Optional[Any]:
        candidates = [
            e for e in (self.enemy or [])
            if e is not None and hasattr(e, "rect") and (not hasattr(e, "is_dead") or not e.is_dead())
        ]
        if not candidates:
            return None
        nearest = min(candidates, key=lambda e: abs(self.rect.centerx - e.rect.centerx))
        if self.config.aggro_range is not None:
            if abs(nearest.rect.centerx - self.rect.centerx) > self.config.aggro_range:
                return None
        return nearest

    def _try_platform_jump(self, target: Any, current_time: int) -> None:
        if not self.config.platform_aware or not self.is_grounded():
            return
        if current_time - self._last_jump_time <= JUMP_DELAY:
            return
        dy = target.rect.bottom - self.y_pos
        if dy < -45:
            self.jumping = True
            self.on_platform = None
            self.y_velocity = self.jump_force
            self._last_jump_time = current_time

    def _move_towards_x(self, dest_x: float, stop_threshold: float) -> bool:
        """Move horizontally toward dest_x; returns True if still moving."""
        dx = dest_x - self.x_pos
        if abs(dx) > stop_threshold:
            self.running = True
            self.facing_right = dx > 0
            self.x_pos += self.speed if dx > 0 else -self.speed
            return True
        self.running = False
        self.facing_right = dx >= 0 if dx != 0 else self.facing_right
        return False

    def move_towards_enemy(self):
        """Execute configured AI mode movement (backward-compatible entrypoint)."""
        self.running = False
        if not self.can_move() or self.attacking:
            return

        mode = self.config.ai_mode
        current_time = pygame.time.get_ticks()

        if mode == "stationary_turret":
            target = self._select_target()
            if target is not None:
                self.facing_right = target.rect.centerx >= self.rect.centerx
            return

        # Guard-owner leash check
        if mode == "guard_owner" and self.owner is not None and self.config.leash_distance is not None:
            dist_to_owner = abs(self.x_pos - self.owner.x_pos)
            if dist_to_owner > self.config.leash_distance:
                self._move_towards_x(self.owner.x_pos, 40)
                return

        target = self._select_target()
        if target is None:
            if mode == "guard_owner" and self.owner is not None:
                self._move_towards_x(self.owner.x_pos, 50)
            return

        dx = target.rect.centerx - self.rect.centerx
        dist = abs(dx)
        self.facing_right = dx >= 0

        if mode == "kiting_ranged":
            pref = self.config.preferred_range
            if dist < pref * 0.5:
                # Back away while facing enemy
                self.running = True
                self.x_pos -= self.speed if dx > 0 else -self.speed
            elif dist > self.attack_range:
                self._move_towards_x(target.rect.centerx, self.attack_range)
                self._try_platform_jump(target, current_time)
            else:
                self.running = False
            return

        # Default: chase_melee / guard_owner within leash
        if dist > self.attack_range:
            self._move_towards_x(target.rect.centerx, self.attack_range)
            self._try_platform_jump(target, current_time)
        else:
            self.running = False

    def _spawn_attack_display(self, **kwargs) -> None:
        from heroes import Attack_Display

        atk = Attack_Display(**kwargs)
        global_vars.attack_display.add(atk)

    def _try_abilities(self, target: Any, current_time: int) -> bool:
        """Attempt any extra configured abilities in SummonConfig.abilities."""
        if not self.config.abilities or target is None or self.is_silenced():
            return False
        dist = abs(target.rect.centerx - self.rect.centerx)
        for idx, ab in enumerate(self.config.abilities):
            cd = ab.get("cooldown", 3000)
            last_t = self._ability_last_used.get(idx, -cd)
            if current_time - last_t < cd:
                continue
            ab_range = ab.get("range", self.attack_range)
            if dist > ab_range:
                continue
            frames = ab.get("frames") or (self.attack_frames if self.facing_right else self.attack_frames_flipped)
            if not frames:
                continue
            off_x, off_y = ab.get("offset", self.config.attack_offset)
            spd = ab.get("speed", 0)
            self._spawn_attack_display(
                x=self.rect.centerx + (off_x if self.facing_right else -off_x),
                y=self.rect.centery + off_y,
                frames=frames[:],
                frame_duration=ab.get("frame_duration", self.config.attack_frame_duration),
                repeat_animation=ab.get("repeat_animation", 1),
                speed=spd if self.facing_right else -spd,
                dmg=ab.get("dmg", self.basic_attack_damage),
                final_dmg=ab.get("final_dmg", 0),
                who_attacks=self,
                who_attacked=self.enemy,
                moving=ab.get("moving", spd != 0),
                stun=ab.get("stun", (False, 0)),
                stop_movement=ab.get("stop_movement", (False, 0, 0)),
                hitbox_scale_x=ab.get("hitbox_scale_x", 1.0),
                hitbox_scale_y=ab.get("hitbox_scale_y", 1.0),
                is_basic_attack=ab.get("is_basic_attack", False),
            )
            self._ability_last_used[idx] = current_time
            self.attacking = True
            self._net_attack_seq += 1
            return True
        return False

    def trigger_mirror_attack_visual(self) -> None:
        """Spawn a visual-only Attack_Display on P2 when the host summon attacks."""
        frames = self.attack_frames if self.facing_right else self.attack_frames_flipped
        if frames:
            off_x, off_y = self.config.attack_offset
            spd = self.config.projectile_speed
            self._spawn_attack_display(
                x=self.rect.centerx + (off_x if self.facing_right else -off_x),
                y=self.rect.centery + off_y,
                frames=frames[:],
                frame_duration=self.config.attack_frame_duration,
                repeat_animation=1,
                speed=spd if self.facing_right else -spd,
                dmg=self.basic_attack_damage,
                final_dmg=0,
                who_attacks=self,
                who_attacked=self.enemy,
                moving=self.config.attack_moving or (spd != 0),
                hitbox_scale_x=self.config.attack_hitbox_scale[0],
                hitbox_scale_y=self.config.attack_hitbox_scale[1],
                is_basic_attack=self.config.is_basic_attack,
            )
        self.attacking = True
        self.attack_index = 0
        self.attack_index_flipped = 0

    def attack_if_ready(self):
        if self.is_frozen() or self.stunned or self.attacking:
            return
        target = self._select_target()
        if target is None:
            return
        dist = abs(target.rect.centerx - self.rect.centerx)
        current_time = pygame.time.get_ticks()

        if self._try_abilities(target, current_time):
            return

        if dist > self.attack_range:
            return

        if current_time - self.last_attack_time >= self.attack_cooldown:
            frames = self.attack_frames if self.facing_right else self.attack_frames_flipped
            if not frames:
                return
            self.facing_right = target.rect.centerx >= self.rect.centerx
            off_x, off_y = self.config.attack_offset
            spd = self.config.projectile_speed
            self._spawn_attack_display(
                x=self.rect.centerx + (off_x if self.facing_right else -off_x),
                y=self.rect.centery + off_y,
                frames=frames[:],
                frame_duration=self.config.attack_frame_duration,
                repeat_animation=1,
                speed=spd if self.facing_right else -spd,
                dmg=self.basic_attack_damage,
                final_dmg=0,
                who_attacks=self,
                who_attacked=self.enemy,
                moving=self.config.attack_moving or (spd != 0),
                hitbox_scale_x=self.config.attack_hitbox_scale[0],
                hitbox_scale_y=self.config.attack_hitbox_scale[1],
                is_basic_attack=self.config.is_basic_attack,
            )
            self.last_attack_time = current_time
            self.attacking = True
            self.attack_index = 0
            self.attack_index_flipped = 0
            self._net_attack_seq += 1
            hook = self.config.hooks.get("on_attack")
            if callable(hook):
                hook(self, target)

    # ═══════════════════════════════════════════════════════
    #  PHYSICS, PLATFORMS & MAIN UPDATE
    # ═══════════════════════════════════════════════════════

    def _update_physics_and_platforms(self) -> None:
        self.y_velocity += self.gravity
        self.y_pos += self.y_velocity

        landed_platform = None
        active_platforms = getattr(global_vars, "active_platforms", None)
        if active_platforms:
            prev_plat = getattr(self, "on_platform", None)
            if prev_plat is not None:
                if prev_plat.active and not getattr(prev_plat, "_broken", False):
                    self.x_pos += getattr(prev_plat, "delta_x", 0.0)
                    hitbox = prev_plat.hitbox_rect
                    in_bounds = (hitbox.left - prev_plat.edge_forgiveness) <= self.x_pos <= (hitbox.right + prev_plat.edge_forgiveness)
                    if self.y_velocity >= 0 and in_bounds:
                        self.y_pos = hitbox.top
                        self.y_velocity = 0
                        self.jumping = False
                        if self.stunned:
                            self.stunned = False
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
                landed_platform.apply_effects(self, just_landed=(prev_plat is not landed_platform))
            else:
                self.on_platform = None

        if self.y_pos >= DEFAULT_Y_POS:
            self.y_pos = float(DEFAULT_Y_POS)
            self.y_velocity = 0.0
            self.jumping = False
            self.on_platform = None
            if self.stunned:
                self.stunned = False
        elif landed_platform is None and self.y_pos < DEFAULT_Y_POS and self.y_velocity > 0:
            self.jumping = True

        self.move_to_screen()
        self._sync_rect_to_pos()
        self._prev_y_pos = self.y_pos

    def draw_hud(self, screen: pygame.Surface) -> None:
        if self.is_dead():
            return
        self.draw_movement_status(screen)
        if global_vars.SHOW_MINI_HEALTH_BAR:
            self.draw_health_bar(screen)
        if global_vars.SHOW_HITBOX:
            self.draw_hitbox(screen)
        self.update_damage_numbers(screen)

    def update(self):
        nc = global_vars.active_net_client
        if nc is not None and nc.phase == "playing" and nc.my_player_type == 2:
            if self._despawned:
                return
            self._sync_rect_to_pos()
            self.detect_and_display_damage()
            if self.attacking:
                self.attack_animation()
            elif self.running:
                self.run_animation()
            else:
                self.idle_animation()
            return

        if self.is_dead() or self._despawned:
            return

        if self.config.die_with_owner and self.owner is not None:
            if hasattr(self.owner, "is_dead") and self.owner.is_dead():
                self.despawn()
                return

        if self.is_expired():
            self.despawn()
            return

        if self.health_regen > 0 and self.health > 0:
            self.health = min(self.max_health, self.health + self.health_regen / FPS)

        self.handle_speed()

        hook = self.config.hooks.get("on_tick")
        if callable(hook):
            hook(self)

        self.move_towards_enemy()
        if not self.running:
            self.attack_if_ready()

        self._update_physics_and_platforms()

        self.detect_and_display_damage()

        if self.attacking:
            self.attack_animation()
        elif self.running:
            self.run_animation()
        else:
            self.idle_animation()


class SummonManager:
    """Central lifecycle coordinator for all active summons in PvP, Campaign, and tests."""

    _next_net_id: int = 0

    @staticmethod
    def _prune_dead_from_lists() -> None:
        nc = global_vars.active_net_client
        if nc is not None and nc.phase == "playing" and nc.my_player_type == 2:
            return
        for s in list(global_vars.summon_display):
            if s.is_dead() or getattr(s, "_despawned", False):
                SummonManager._unregister_summon(s)
                s.kill()

    @staticmethod
    def _unregister_summon(summon: Summon) -> None:
        if summon in global_vars.summon_display:
            global_vars.summon_display.remove(summon)
        for opp in list(getattr(summon, "_registered_opponents", [])):
            enemies = getattr(opp, "enemy", None)
            if isinstance(enemies, list):
                while summon in enemies:
                    enemies.remove(summon)
        summon._registered_opponents.clear()

    @staticmethod
    def _sync_opponents(summon: Summon, opponents: Iterable[Any]) -> None:
        for opp in opponents:
            if opp is None or opp is summon:
                continue
            if getattr(opp, "player_type", None) == summon.player_type:
                continue
            enemies = getattr(opp, "enemy", None)
            if isinstance(enemies, list) and summon not in enemies:
                enemies.append(summon)
            if opp not in summon._registered_opponents:
                summon._registered_opponents.append(opp)

    @staticmethod
    def _enforce_caps(owner: Any, summon_type: str, cfg: SummonConfig) -> None:
        active = list(global_vars.summon_display)
        if cfg.max_active_per_owner is not None and owner is not None:
            owned = [s for s in active if getattr(s, "owner", None) is owner and not s.is_dead()]
            while len(owned) >= cfg.max_active_per_owner:
                oldest = owned.pop(0)
                oldest.despawn()
        if cfg.max_active_per_type is not None:
            typed = [
                s for s in list(global_vars.summon_display)
                if getattr(s, "summon_type", None) == summon_type
                and getattr(s, "owner", None) is owner
                and not s.is_dead()
            ]
            while len(typed) >= cfg.max_active_per_type:
                oldest = typed.pop(0)
                oldest.despawn()

    @staticmethod
    def spawn(
        summon_cls,
        owner: Any,
        enemy_list: Optional[List[Any]] = None,
        config: Optional[SummonConfig] = None,
        x: Optional[float] = None,
        y: Optional[float] = None,
        net_id: Optional[int] = None,
        **overrides: Any,
    ) -> Summon:
        """Spawn a summon, enforce caps, register in summon_display, and wire targeting."""
        player_type = getattr(owner, "player_type", 1) if owner is not None else overrides.pop("player_type", 1)
        enemies = list(enemy_list) if enemy_list is not None else list(getattr(owner, "enemy", []) or [])

        base_cfg = config if config is not None else getattr(summon_cls, "DEFAULT_CONFIG", SummonConfig())
        merged_cfg = base_cfg.merge(**overrides) if overrides else base_cfg.merge()
        if net_id is None:
            SummonManager._enforce_caps(owner, merged_cfg.summon_type, merged_cfg)

        summon = summon_cls(
            player_type=player_type,
            enemy=enemies,
            owner=owner,
            config=merged_cfg,
        )

        if net_id is not None:
            summon.net_id = int(net_id)
            SummonManager._next_net_id = max(SummonManager._next_net_id, summon.net_id)
        else:
            SummonManager._next_net_id += 1
            summon.net_id = SummonManager._next_net_id

        if x is not None:
            summon.x_pos = float(x)
        elif owner is not None:
            offset = 60 if getattr(owner, "facing_right", True) else -60
            summon.x_pos = float(owner.x_pos + offset)
            summon.facing_right = getattr(owner, "facing_right", True)

        if y is not None:
            summon.y_pos = float(y)
        elif owner is not None:
            summon.y_pos = float(owner.y_pos)

        summon._prev_y_pos = summon.y_pos
        summon._sync_rect_to_pos()

        global_vars.summon_display.add(summon)
        SummonManager._sync_opponents(summon, enemies)

        hook = merged_cfg.hooks.get("on_spawn")
        if callable(hook):
            hook(summon)
        return summon

    @staticmethod
    def sync_enemy_lists(participants: Optional[Iterable[Any]] = None) -> None:
        """Keep active summons in opposing units' enemy lists (safe for Campaign per-frame rebuilds)."""
        if not global_vars.summon_display:
            return
        SummonManager._prune_dead_from_lists()
        units = list(participants) if participants is not None else []
        for s in list(global_vars.summon_display):
            if units:
                SummonManager._sync_opponents(s, units)
            s.enemy = [
                e for e in (s.enemy or [])
                if e is not None and (not hasattr(e, "is_dead") or not e.is_dead())
            ]

    @staticmethod
    def update(screen: Optional[pygame.Surface] = None) -> None:
        if not global_vars.summon_display:
            return
        global_vars.summon_display.update()
        SummonManager._prune_dead_from_lists()

    @staticmethod
    def draw(screen: pygame.Surface) -> None:
        if not global_vars.summon_display:
            return
        global_vars.summon_display.draw(screen)
        for s in list(global_vars.summon_display):
            if hasattr(s, "draw_hud"):
                s.draw_hud(screen)

    @staticmethod
    def shift_timers(dt: int) -> None:
        if not global_vars.summon_display or dt <= 0:
            return
        for s in list(global_vars.summon_display):
            if hasattr(s, "shift_timers"):
                s.shift_timers(dt)

    @staticmethod
    def clear() -> None:
        for s in list(global_vars.summon_display):
            SummonManager._unregister_summon(s)
            s.kill()
        global_vars.summon_display.empty()
        SummonManager._next_net_id = 0


def create_summon_bot(summon_class, player_type, enemy, **kwargs):
    """Backward-compatible helper to instantiate a standalone summon."""
    return summon_class(player_type, enemy, **kwargs)
