"""
enemy.py - Lightweight, standalone Enemy entities for Campaign mode.

DESIGN
------
* Does NOT inherit from Player.  Implements only the duck-typed interface that
  Attack_Display (heroes.py) and the hero skill code expect from a target:
      x_pos, y_pos, rect, hitbox_rect, facing_right
      health / max_health / mana / special / temp_hp
      damage_reduce, damage_increase, damage_return, lifesteal, ...
      take_damage(), take_heal(), take_mana_burn(), take_special(), is_dead()
      movement_status() / remove_movement_status() / stun()
* Logic (update) and rendering (draw) are separated so the campaign loop can
  draw enemies at the right time and pause cleanly.
* Every timestamp is shiftable (shift_timers) so pausing does not fast-forward
  cooldowns or animations.
* Concrete enemies are declared with class-level data only (stats + an
  ANIMATIONS table).  Frames are cached once per class/scale and shared.
"""

import os
import random

import pygame

import global_vars
from global_vars import (
    width, screen,
    DEFAULT_GRAVITY, DEFAULT_JUMP_FORCE, DEFAULT_Y_POS, RUNNING_SPEED,
    LITERAL_HEALTH_DEAD, TEXT_ANTI_ALIASING,
    white, red, black, green, gold,
    BASIC_FRAME_DURATION,
)
from path_helper import resource_path


# ─────────────────────────────────────────────
#  AI STATES
# ─────────────────────────────────────────────
IDLE = "idle"
CHASE = "chase"
ATTACK = "attack"
HURT = "hurt"
DEAD = "dead"

# Animation keys every enemy may define
ANIM_KEYS = ("idle", "run", "attack", "hurt", "death")

# ─────────────────────────────────────────────
#  GLOBAL ASSET CACHES (load once, reuse forever)
# ─────────────────────────────────────────────
_FRAME_CACHE = {}       # (abs_folder, prefix, count, scale, flip) -> [Surface]
_TINT_CACHE = {}        # (id(surface), rgb) -> Surface
_SLASH_VFX_CACHE = {}   # 'slash' -> (frames, flipped_frames)

ELITE_TINT = (70, 0, 0)      # added to RGB of elite sprites (red glow)
HIT_FLASH_TINT = (140, 140, 140)
HIT_FLASH_MS = 90


def _load_frames(folder: str, prefix: str, count: int, scale: float = 1.0, flip: bool = False) -> list:
    """Load `prefix1.png .. prefixN.png` from folder (cached)."""
    folder = resource_path(folder)
    key = (folder, prefix, count, scale, flip)
    cached = _FRAME_CACHE.get(key)
    if cached is not None:
        return cached

    frames = []
    for i in range(1, count + 1):
        path = os.path.join(folder, f"{prefix}{i}.png")
        try:
            img = pygame.image.load(path).convert_alpha()
        except (FileNotFoundError, pygame.error):
            print(f"[Enemy] Missing frame: {path}")
            break
        if scale != 1.0:
            img = pygame.transform.scale(img, (int(img.get_width() * scale), int(img.get_height() * scale)))
        if flip:
            img = pygame.transform.flip(img, True, False)
        frames.append(img)

    _FRAME_CACHE[key] = frames
    return frames


def _tinted(img: pygame.Surface, rgb: tuple) -> pygame.Surface:
    """Return a cached copy of img with rgb added to every pixel (alpha preserved)."""
    key = (id(img), rgb)
    out = _TINT_CACHE.get(key)
    if out is None:
        out = img.copy()
        out.fill((*rgb, 0), special_flags=pygame.BLEND_RGBA_ADD)
        _TINT_CACHE[key] = out
    return out


def _load_slash_frames():
    """Basic slash VFX used by melee enemies (cached)."""
    if 'slash' not in _SLASH_VFX_CACHE:
        folder = resource_path(os.path.join('assets', 'attacks', 'Basic Attack', '1'))
        normal, flipped = [], []
        for i in range(5):
            path = os.path.join(folder, f'tile{i:03d}.png')
            try:
                img = pygame.image.load(path).convert_alpha()
            except (FileNotFoundError, pygame.error):
                print(f"[Enemy] Slash frame missing: {path}")
                continue
            img = pygame.transform.rotozoom(img, 0, 2.0)
            normal.append(img)
            flipped.append(pygame.transform.flip(img, True, False))
        _SLASH_VFX_CACHE['slash'] = (normal, flipped)
    return _SLASH_VFX_CACHE['slash']


def _load_arrow_frames():
    """Arrow projectile sprite used by ranged Forest Ranger enemies (cached)."""
    if 'arrow' not in _SLASH_VFX_CACHE:
        path = resource_path(os.path.join('assets', 'attacks', 'forest ranger', 'arrow.png'))
        try:
            img = pygame.image.load(path).convert_alpha()
            img = pygame.transform.rotozoom(img, 0, 2.0)
            _SLASH_VFX_CACHE['arrow'] = ([img], [pygame.transform.flip(img, True, False)])
        except (FileNotFoundError, pygame.error):
            print(f"[Enemy] Arrow sprite missing: {path}")
            _SLASH_VFX_CACHE['arrow'] = ([], [])
    return _SLASH_VFX_CACHE['arrow']


class Enemy(pygame.sprite.Sprite):
    """
    Base campaign enemy.  Subclasses only need to override the class constants
    below (stats, hitbox, asset table).  See CrystalMauler / GroundMonk.
    """

    # ── Identity ──
    NAME = "Enemy"

    # ── Hitbox / rendering ──
    HITBOX_W = 50
    HITBOX_H = 90
    FEET_OFFSET = 0          # px to push the sprite down so its feet touch the ground
    SPRITE_SCALE = 1.0

    # ── Stats ──
    MAX_HEALTH = 100.0
    HEALTH_REGEN = 0.4       # HP per second (small passive regen; reduced by Grievous Wounds)
    ATTACK_DAMAGE = 5.0
    SPEED_MULT = 0.6         # multiplier of RUNNING_SPEED
    ATTACK_RANGE = 60        # px between centres needed to start an attack
    PREFERRED_MIN_RANGE = 0  # ranged enemies kite back if target gets closer while on CD
    ATTACK_COOLDOWN = 1200   # ms between attack starts
    ATTACK_HIT_FRAME = 3     # attack animation frame on which the hit is spawned
    ANIMATION_SPEED = 120    # ms per frame

    # ── Hurt / stagger ──
    STAGGER_MIN_DAMAGE = 2.0   # hits smaller than this never stagger (DoT ticks)
    STAGGER_COOLDOWN = 900     # ms of "poise" after a stagger
    HURT_FRAME_MS = 55

    # ── Assets: key -> (sub_folder, file_prefix, frame_count) ──
    ASSET_ROOT = ""
    ANIMATIONS = {}

    def __init__(self, x: float, y: float, targets: list):
        super().__init__()

        # ── Position / physics ──
        self.x_pos = float(x)
        self.y_pos = float(y)
        self.y_velocity = 0.0
        self.facing_right = True
        self.jumping = False
        self.running = False
        self.on_platform = None
        self._prev_y_pos = self.y_pos

        self.name = self.NAME
        self.is_enemy = True
        self.is_elite = False

        # ── Stats ──
        self.max_health = float(self.MAX_HEALTH)
        self.health = self.max_health
        self.health_regen = float(self.HEALTH_REGEN) / global_vars.FPS
        self.basic_attack_damage = float(self.ATTACK_DAMAGE)
        self.speed = RUNNING_SPEED * self.SPEED_MULT
        self.default_speed = self.speed
        self.attack_range = self.ATTACK_RANGE
        self.attack_cooldown = self.ATTACK_COOLDOWN
        self.animation_speed = self.ANIMATION_SPEED

        # Stubs read by Attack_Display / hero code
        self.max_mana = 0.0
        self.mana = 0.0
        self.max_special = 0.0
        self.special = 0.0
        self.special_active = False
        self.temp_hp = 0.0
        self.max_temp_hp = 0.0
        self.damage_reduce = 0.0
        self.armor_per = 0.0
        self.magic_resist_per = 0.0
        self.spell_barrier = 0.0
        self.physical_barrier = 0.0
        self.damage_increase = 0.0   # NOTE: "damage taken" multiplier (same as Player)
        self.damage_return = 0.0
        self.health_cost = 0.0
        self.lifesteal = 0.0
        self.spell_lifesteal = 0.0
        self.heal_received_per = 0.0
        self.crit_chance = 0.0
        self.crit_damage = 0.0
        self.immortality_activated = False
        self.grievous_wounds_until = 0
        self.grievous_wounds_reduction = 0.0
        self._grievous_vfx = None
        self._damage_group_hits = {}
        self._mana_burn_icd = {}
        self.mana_burn_per = [0, 0]
        self.mana_burn_flat = [0, 0]
        self.items = []

        # ── Status effects (multi-source, mirrors Player) ──
        self.stunned = False
        self.frozen = False
        self.rooted = False
        self.slowed = False
        self.silenced = False
        self._freeze_sources = []
        self._root_sources = []
        self._slow_sources = []
        self._slow_source_rates = {}
        self._silence_sources = []
        self._stun_source = None
        self._damage_group_hits = {}
        self._slow_burn_stacks = []
        self._slow_burn_vfx = None
        self._slow_burn_icon = None
        self.slow_speed = 0.0

        # ── Targets this enemy attacks (list of heroes) ──
        self.enemy = targets if isinstance(targets, list) else [targets]

        # ── AI ──
        now = pygame.time.get_ticks()
        self._ai_state = IDLE
        self._last_attack_time = now - random.randint(0, self.attack_cooldown // 2)
        self._last_jump_time = now - 1600
        self._attack_hit_pending = False
        self._last_stagger_time = -10_000
        self._hurt_until = 0

        # ── Animation ──
        self.frames = {}
        self.load_animations()
        self._anim_key = "idle"
        self._anim_idx = 0
        self._last_frame_time = now
        self._death_finish_time = None
        self._hit_flash_until = 0

        self._slash_frames, self._slash_frames_flipped = _load_slash_frames()

        # ── Rects ──
        self.hitbox_rect = pygame.Rect(0, 0, self.HITBOX_W, self.HITBOX_H)
        first = self._frames_for("idle")
        self.image = first[0] if first else self._placeholder()
        self.rect = self.image.get_rect()
        self._update_rects()

        # ── Floating damage numbers ──
        self.damage_numbers = []
        self._spawn_time = now

    # ─────────────────────────────────────────────
    #  ASSETS
    # ─────────────────────────────────────────────
    @classmethod
    def _anim_frames(cls, key: str, flip: bool) -> list:
        spec = cls.ANIMATIONS.get(key)
        if not spec:
            return []
        sub, prefix, count = spec
        return _load_frames(os.path.join(cls.ASSET_ROOT, sub), prefix, count, scale=cls.SPRITE_SCALE, flip=flip)

    def load_animations(self):
        """Populate self.frames[key] = (frames, flipped_frames) from ANIMATIONS."""
        for key in ANIM_KEYS:
            self.frames[key] = (self._anim_frames(key, False), self._anim_frames(key, True))

    @classmethod
    def preload(cls):
        """Warm the frame cache for this enemy type (call before spawning)."""
        for key in ANIM_KEYS:
            cls._anim_frames(key, False)
            cls._anim_frames(key, True)

    @classmethod
    def preload_frames(cls):
        """Backwards-compatible alias for preload()."""
        cls.preload()

    def _frames_for(self, key: str) -> list:
        normal, flipped = self.frames.get(key, ([], []))
        return normal if self.facing_right else flipped

    def _placeholder(self) -> pygame.Surface:
        surf = pygame.Surface((self.HITBOX_W, self.HITBOX_H), pygame.SRCALPHA)
        surf.fill((180, 80, 80, 200))
        return surf

    # ─────────────────────────────────────────────
    #  COMBAT INTERFACE (Attack_Display / heroes call these)
    # ─────────────────────────────────────────────
    def take_damage(self, damage, add_mana_to_self=False, enemy=None,
                    add_mana_to_enemy=False, mana_multiplier=1,
                    is_basic_attack=False, damage_source='other'):
        is_crit = bool(getattr(self, '_pending_crit_popup', False))
        self._pending_crit_popup = False
        if self.is_dead() or self.immortality_activated or damage is None:
            return
        if damage <= 0:
            return

        if self.damage_reduce > 0:
            damage -= damage * self.damage_reduce
        if is_basic_attack and getattr(self, 'armor_per', 0.0) > 0:
            damage *= max(0.0, 1.0 - self.armor_per)
        elif (not is_basic_attack) and getattr(self, 'magic_resist_per', 0.0) > 0:
            damage *= max(0.0, 1.0 - self.magic_resist_per)
        if self.damage_increase > 0:
            damage += damage * self.damage_increase

        # Reflect damage back to the attacker (guarded against reflect loops)
        if damage_source != 'return' and self.damage_return > 0 and enemy is not None and hasattr(enemy, 'take_damage'):
            enemy.take_damage(damage * self.damage_return, damage_source='return')

        # Typed barriers absorb first, then Temp HP
        if is_basic_attack and getattr(self, 'physical_barrier', 0.0) > 0:
            absorbed = min(damage, self.physical_barrier)
            self.physical_barrier -= absorbed
            damage -= absorbed
        elif (not is_basic_attack) and getattr(self, 'spell_barrier', 0.0) > 0:
            absorbed = min(damage, self.spell_barrier)
            self.spell_barrier -= absorbed
            damage -= absorbed

        if self.temp_hp > 0:
            absorbed = min(damage, self.temp_hp)
            self.temp_hp -= absorbed
            damage -= absorbed

        # Hero gains mana for striking this enemy (Player.add_mana(enemy=None) -> self)
        if add_mana_to_self and enemy is not None and hasattr(enemy, 'add_mana'):
            enemy.add_mana(damage, mana_mult=mana_multiplier)

        self.health = max(0.0, self.health - damage)
        self._display_damage_number(damage, is_crit=is_crit)
        self._hit_flash_until = pygame.time.get_ticks() + HIT_FLASH_MS

        if self.is_dead():
            self._enter_death()
        else:
            self._try_stagger(damage)

    def get_heal_multiplier(self) -> float:
        """Return effective healing multiplier accounting for Grievous Wounds."""
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        grievous = (1.0 - self.grievous_wounds_reduction) if now_ms < getattr(self, 'grievous_wounds_until', 0) else 1.0
        return max(0.0, 1.0 + getattr(self, 'heal_received_per', 0.0)) * max(0.0, grievous)

    def take_heal(self, heal):
        if not self.is_dead() and heal > 0:
            effective_heal = heal * self.get_heal_multiplier()
            self.health = min(self.max_health, self.health + effective_heal)

    def apply_grievous_wounds(self, duration_ms=4000, reduction=0.50, source=None, dps=2.0):
        """Inflict or refresh Grievous Wounds (+ poison DoT) with a single non-duplicating VFX overlay."""
        from player import apply_grievous_wounds_effect
        apply_grievous_wounds_effect(self, duration_ms=duration_ms, reduction=reduction, dps=dps, attacker=source)

    def take_temp_hp(self, amount):
        if not self.is_dead() and amount > 0:
            self.temp_hp += amount

    def take_mana(self, amount, mana_burn=False):
        """Enemies have no mana."""

    def take_mana_burn(self, enemy, amount, burn_per: int = 0):
        """Mana burn converts burnt mana into damage; enemies have none to burn."""

    def take_special(self, amount):
        """Enemies have no special meter."""

    def add_mana(self, mana, enemy=None, mana_mult=1):
        """Enemies have no mana."""

    def display_damage(self, damage, *args, **kwargs):
        self._display_damage_number(damage)

    def is_dead(self) -> bool:
        return self.health <= LITERAL_HEALTH_DEAD

    def can_move(self) -> bool:
        return not (self.is_dead() or self.frozen or self.rooted or self.stunned)

    def can_act(self) -> bool:
        return not (self.is_dead() or self.frozen or self.stunned)

    # ─────────────────────────────────────────────
    #  STATUS EFFECTS (same semantics as Player)
    # ─────────────────────────────────────────────
    _STATUS_TABLE = {
        1: ('frozen', '_freeze_sources'),
        2: ('rooted', '_root_sources'),
        3: ('slowed', '_slow_sources'),
        4: ('silenced', '_silence_sources'),
    }
    _STATUS_ALIASES = {'freeze': 1, 'root': 2, 'slow': 3, 'silence': 4}

    def movement_status(self, type, source=None, slow_rate=0.5, **kwargs):
        """Apply status. type: 1=freeze 2=root 3=slow 4=silence.
        slow_rate is the remaining speed multiplier (0.8 == 20% slow), like Player."""
        if self.is_dead():
            return
        status = self._STATUS_ALIASES.get(type, type)
        entry = self._STATUS_TABLE.get(status)
        if entry is None:
            return
        flag, sources_attr = entry
        sources = getattr(self, sources_attr)
        if source not in sources:
            sources.append(source)
        if status == 3:
            rate = kwargs.get('rate', slow_rate)
            if rate is None or rate >= 1.0:
                rate = 0.5
            if not hasattr(self, '_slow_source_rates'):
                self._slow_source_rates = {}
            self._slow_source_rates[id(source)] = float(rate)
            self._recompute_slow_state()
        if status in (1, 2):
            self.running = False
        setattr(self, flag, True)

    def _recompute_slow_state(self):
        from player import compute_effective_slow_rate
        rates = getattr(self, '_slow_source_rates', {})
        alive = []
        for src in getattr(self, '_slow_sources', []):
            if src is not None and hasattr(src, 'alive') and not src.alive():
                rates.pop(id(src), None)
                continue
            alive.append(src)
        self._slow_sources = alive
        if not alive:
            self.slowed = False
            self.slow_speed = 0.0
            return
        eff_rate = compute_effective_slow_rate(alive, rates)
        self.slowed = True
        self.slow_speed = self.default_speed * eff_rate

    # Backwards-compatible alias used by older campaign code
    def add_movement_status(self, status, source=None, **kwargs):
        self.movement_status(status, source=source,
                             slow_rate=kwargs.get('rate', kwargs.get('slow_rate', 0.5)))

    def remove_movement_status(self, type, source=None, slow_rate=1.0, **kwargs):
        status = self._STATUS_ALIASES.get(type, type)
        entry = self._STATUS_TABLE.get(status)
        if entry is None:
            return
        flag, sources_attr = entry
        sources = getattr(self, sources_attr)
        if source is None:
            sources.clear()
        elif source in sources:
            sources.remove(source)
        if status == 3:
            rates = getattr(self, '_slow_source_rates', None)
            if rates is not None:
                if source is None:
                    rates.clear()
                else:
                    rates.pop(id(source), None)
            self._recompute_slow_state()
            return
        if not sources:
            setattr(self, flag, False)
            if status == 3:
                self.slow_speed = 0.0

    def clear_statuses(self):
        for status in self._STATUS_TABLE:
            self.remove_movement_status(status, source=None)
        self.stunned = False
        self._stun_source = None

    def add_slow_burn_stack(self, total_dmg, attacker, now_ms=None):
        """Queue an independent non-refreshing Slow Burn stack from Fire Wizard spells."""
        from player import add_slow_burn_stack_effect
        add_slow_burn_stack_effect(self, total_dmg, attacker, now_ms=now_ms)

    def stun(self, stunned, x_pos=None, y_pos=None, adjust_y_pos=0, *args, source=None, **kwargs):
        """Knock-up stun, mirrors Player.stun: lifted to the attack position and
        stunned until landing again."""
        if not stunned or self.is_dead():
            return
        self.stunned = True
        if source is not None:
            self._stun_source = source
        self.jumping = True
        self.running = False
        self._cancel_attack()
        if x_pos is not None:
            self.x_pos = float(x_pos)
        if y_pos is not None:
            try:
                target_y = min(float(DEFAULT_Y_POS), float(y_pos) - float(adjust_y_pos or 0))
                if source is not None and hasattr(source, 'hitbox_rect') and source.hitbox_rect.height > 0:
                    min_y = source.hitbox_rect.top + 16
                    if target_y < min_y:
                        target_y = min_y
                self.y_pos = target_y
            except (TypeError, ValueError):
                pass
        self.y_velocity = 0.0

    # ─────────────────────────────────────────────
    #  DIFFICULTY
    # ─────────────────────────────────────────────
    def apply_difficulty(self, hp_mult=1.0, dmg_mult=1.0, speed_mult=1.0, is_elite=False):
        """Scale stats before the enemy enters the field."""
        self.max_health *= hp_mult
        self.health = self.max_health
        self.basic_attack_damage *= dmg_mult
        self.speed *= speed_mult
        self.default_speed = self.speed
        self.is_elite = bool(is_elite)
        if self.is_elite:
            self.name = f"Elite {self.NAME}"
            self.health_regen *= 1.25

    # ─────────────────────────────────────────────
    #  AI
    # ─────────────────────────────────────────────
    def _get_target(self):
        alive = [t for t in self.enemy
                 if t is not None and hasattr(t, 'is_dead') and not t.is_dead()]
        if not alive:
            return None
        return min(alive, key=lambda t: abs(self.x_pos - t.x_pos))

    def _ai_tick(self, now: int):
        if self._ai_state in (DEAD, ATTACK, HURT) or not self.can_act():
            if not self.can_move():
                self.running = False
            return

        target = self._get_target()
        if target is None:
            self._set_state(IDLE)
            self.running = False
            return

        dx = target.x_pos - self.x_pos
        dy_up = self.y_pos - target.y_pos  # positive when target is above enemy
        if abs(dx) > 4:
            self.facing_right = dx > 0

        # Jump up to pursue a hero standing on a higher platform
        is_grounded = (self.y_pos >= DEFAULT_Y_POS - 1) or (self.on_platform is not None)
        if (dy_up > 45 and abs(dx) <= self.attack_range * 2.2
                and is_grounded and not self.jumping and self.can_move()
                and now - self._last_jump_time >= 1600):
            self.y_velocity = DEFAULT_JUMP_FORCE * 0.98
            self.jumping = True
            self.on_platform = None
            self._last_jump_time = now

        if abs(dx) > self.attack_range:
            if self.can_move():
                speed = self.slow_speed if self.slowed and self.slow_speed > 0 else self.speed
                step = min(speed, abs(dx) - self.attack_range + 1)
                self.x_pos += step if dx > 0 else -step
                self.running = True
                self._set_state(CHASE)
            else:
                self.running = False
                self._set_state(IDLE)
            return

        # Ranged kiting: if target gets too close while bow/ranged attack is on cooldown, step back
        if (self.PREFERRED_MIN_RANGE > 0
                and abs(dx) < self.PREFERRED_MIN_RANGE
                and now - self._last_attack_time < self.attack_cooldown
                and self.can_move()):
            speed = self.slow_speed if self.slowed and self.slow_speed > 0 else self.speed
            retreat_dir = -1 if dx >= 0 else 1
            new_x = self.x_pos + retreat_dir * speed
            half = self.HITBOX_W / 2
            if half < new_x < (float(width) - half):
                self.x_pos = new_x
                self.facing_right = (retreat_dir > 0)
                self.running = True
                self._set_state(CHASE)
                return

        # In horizontal range — only strike if vertically close enough to hit
        self.running = False
        vert_gap = abs(target.hitbox_rect.centery - self.hitbox_rect.centery)
        max_vert = 120 if self.attack_range >= 200 else 85
        if vert_gap <= max_vert and now - self._last_attack_time >= self.attack_cooldown:
            self._last_attack_time = now
            self._attack_hit_pending = True
            self._set_state(ATTACK)
            if not self._frames_for("attack"):
                self._spawn_melee_attack()
        else:
            self._set_state(IDLE)

    def _cancel_attack(self):
        self._attack_hit_pending = False
        if self._ai_state == ATTACK:
            self._set_state(IDLE)

    def _try_stagger(self, damage):
        """Brief take_hit reaction; elites have super-armor."""
        if self.is_elite or damage < self.STAGGER_MIN_DAMAGE:
            return
        now = pygame.time.get_ticks()
        if now - self._last_stagger_time < self.STAGGER_COOLDOWN:
            return
        hurt = self._frames_for("hurt")
        if not hurt:
            return
        self._last_stagger_time = now
        self._attack_hit_pending = False
        self._hurt_until = now + len(hurt) * self.HURT_FRAME_MS
        self._set_state(HURT)

    def _spawn_melee_attack(self):
        """Spawn the slash Attack_Display that actually deals the hit."""
        self._attack_hit_pending = False
        target = self._get_target()
        if target is None:
            return
        try:
            from heroes import Attack_Display
        except ImportError:
            return

        frames = self._slash_frames if self.facing_right else self._slash_frames_flipped
        reach = int(self.HITBOX_W * 0.5 + 25)
        x = self.x_pos + (reach if self.facing_right else -reach)
        if not frames:
            # No VFX available: resolve the hit directly with a simple range check
            if abs(target.x_pos - x) <= self.attack_range:
                target.take_damage(self.basic_attack_damage, enemy=self)
            return

        targets = [t for t in self.enemy if t is not None and hasattr(t, 'is_dead') and not t.is_dead()]
        if not targets:
            return

        global_vars.attack_display.add(Attack_Display(
            x=x,
            y=self.hitbox_rect.centery,
            frames=list(frames),
            frame_duration=BASIC_FRAME_DURATION,
            repeat_animation=1,
            speed=0,
            dmg=self.basic_attack_damage,
            final_dmg=0,
            who_attacks=self,
            who_attacked=targets,
            moving=True,          # moving + speed 0 → damage each target once
            is_basic_attack=True,
        ))

    # ─────────────────────────────────────────────
    #  ANIMATION
    # ─────────────────────────────────────────────
    def _set_state(self, state: str):
        if state == self._ai_state:
            return
        self._ai_state = state
        self._anim_idx = 0
        self._last_frame_time = pygame.time.get_ticks()

    def _enter_death(self):
        self._attack_hit_pending = False
        self.running = False
        self.clear_statuses()
        self._set_state(DEAD)

    def _advance(self, frames, now, frame_ms, loop=True) -> bool:
        """Advance animation index. Returns True when a non-looping anim has finished."""
        if not frames:
            return True
        if now - self._last_frame_time >= frame_ms:
            self._last_frame_time = now
            self._anim_idx += 1
            if self._anim_idx >= len(frames):
                if loop:
                    self._anim_idx = 0
                else:
                    self._anim_idx = len(frames) - 1
                    return True
        return False

    def _animate(self, now: int):
        state = self._ai_state

        if state == DEAD:
            frames = self._frames_for("death")
            finished = self._advance(frames, now, self.animation_speed * 0.7, loop=False)
            if finished:
                if self._death_finish_time is None:
                    self._death_finish_time = now
                elif now - self._death_finish_time >= 450:
                    self.kill()
            self._show(frames)
            return

        if self.frozen:
            # Frozen enemies hold their current pose
            self._show(self._frames_for(self._anim_key_for(state)))
            return

        if state == HURT:
            frames = self._frames_for("hurt")
            self._advance(frames, now, self.HURT_FRAME_MS, loop=False)
            self._show(frames)
            if now >= self._hurt_until:
                self._set_state(IDLE)
            return

        if state == ATTACK:
            frames = self._frames_for("attack")
            finished = self._advance(frames, now, self.animation_speed, loop=False)
            if self._attack_hit_pending and self._anim_idx >= min(self.ATTACK_HIT_FRAME, max(0, len(frames) - 1)):
                self._spawn_melee_attack()
            self._show(frames)
            if finished:
                self._attack_hit_pending = False
                self._set_state(IDLE)
            return

        key = "run" if (state == CHASE and self.running) else "idle"
        frames = self._frames_for(key)
        self._advance(frames, now, self.animation_speed, loop=True)
        self._show(frames)

    @staticmethod
    def _anim_key_for(state):
        return {CHASE: "run", ATTACK: "attack", HURT: "hurt", DEAD: "death"}.get(state, "idle")

    def _show(self, frames):
        if frames:
            self.image = frames[min(self._anim_idx, len(frames) - 1)]

    # ─────────────────────────────────────────────
    #  PHYSICS
    # ─────────────────────────────────────────────
    def _physics(self):
        if self.frozen and not self.jumping:
            return

        self._prev_y_pos = self.y_pos
        self.speed = self.default_speed

        # Carry along a moving platform before applying gravity
        prev_plat = self.on_platform
        if prev_plat is not None:
            if prev_plat.active and not getattr(prev_plat, '_broken', False):
                self.x_pos += getattr(prev_plat, 'delta_x', 0.0)
                self.y_pos += getattr(prev_plat, 'delta_y', 0.0)
            else:
                self.on_platform = None
                prev_plat = None

        self.y_velocity += DEFAULT_GRAVITY
        self.y_pos += self.y_velocity

        landed_platform = None
        active_platforms = getattr(global_vars, 'active_platforms', None)
        if active_platforms and self.y_velocity > 0:
            for plat in active_platforms:
                if plat.check_landing(self):
                    landed_platform = plat
                    break

        if landed_platform is not None:
            self.on_platform = landed_platform
            self.jumping = False
            self.stunned = False
            self._stun_source = None
            landed_platform.apply_effects(self, just_landed=(prev_plat is not landed_platform))
        else:
            if self.y_pos >= DEFAULT_Y_POS:
                self.y_pos = float(DEFAULT_Y_POS)
                self.y_velocity = 0.0
                self.jumping = False
                self.stunned = False
                self._stun_source = None
                self.on_platform = None
            else:
                self.on_platform = None

    def _keep_in_bounds(self):
        half = self.HITBOX_W / 2
        self.x_pos = max(half, min(float(width) - half, self.x_pos))

    def _update_rects(self):
        if self._ai_state == DEAD:
            # Remove hitbox while dying so projectiles pass through corpses
            self.hitbox_rect.size = (0, 0)
            self.hitbox_rect.center = (int(self.x_pos), int(self.y_pos))
        else:
            self.hitbox_rect.size = (self.HITBOX_W, self.HITBOX_H)
            self.hitbox_rect.midbottom = (int(self.x_pos), int(self.y_pos))
        self.rect = self.image.get_rect(midbottom=(int(self.x_pos), int(self.y_pos) + self.FEET_OFFSET))

    # ─────────────────────────────────────────────
    #  PAUSE SUPPORT
    # ─────────────────────────────────────────────
    def shift_timers(self, dt: int):
        """Shift every internal timestamp forward by dt ms (call after a pause)."""
        self._last_attack_time += dt
        self._last_jump_time += dt
        self._last_frame_time += dt
        self._last_stagger_time += dt
        self._hurt_until += dt
        self._hit_flash_until += dt
        self._spawn_time += dt
        if self._death_finish_time is not None:
            self._death_finish_time += dt

    # ─────────────────────────────────────────────
    #  UPDATE (logic only)
    # ─────────────────────────────────────────────
    def update(self):
        now = pygame.time.get_ticks()
        if self.is_dead() and self._ai_state != DEAD:
            self._enter_death()

        if self._ai_state != DEAD:
            from player import tick_grievous_wounds_dot, tick_slow_burn_dot
            tick_grievous_wounds_dot(self)
            tick_slow_burn_dot(self)
            if self.is_dead():
                self._enter_death()
        if self._ai_state != DEAD:
            if self.health_regen > 0 and self.health < self.max_health and not global_vars.DISABLE_HEAL_REGEN:
                self.take_heal(self.health_regen)
            self._physics()
            self._ai_tick(now)
            self._keep_in_bounds()

        self._animate(now)
        self._update_rects()

    # ─────────────────────────────────────────────
    #  RENDERING
    # ─────────────────────────────────────────────
    def draw(self, surface):
        now = pygame.time.get_ticks()
        img = self.image
        if self._ai_state != DEAD:
            if now < self._hit_flash_until:
                img = _tinted(img, HIT_FLASH_TINT)
            elif self.is_elite:
                img = _tinted(img, ELITE_TINT)
        surface.blit(img, self.rect)

        if self._ai_state != DEAD:
            self._draw_status_overlay(surface)
            self.draw_health_bar(surface)
            self.draw_name(surface)
        self._draw_damage_numbers(surface)

        if global_vars.SHOW_HITBOX:
            pygame.draw.rect(surface, (255, 0, 0), self.hitbox_rect, 2)
            pygame.draw.rect(surface, (0, 200, 255), self.rect, 1)

    def draw_elite_glow(self, surface):
        """Backwards-compatible no-op: elite tinting is now rendered directly in draw()."""
        pass

    def _draw_status_overlay(self, surface):
        if not (self.frozen or self.rooted or self.stunned):
            return
        hb = self.hitbox_rect
        if self.frozen:
            rect, color = hb, (0, 100, 255, 70)
        elif self.rooted:
            h = hb.height // 4
            rect, color = pygame.Rect(hb.x, hb.bottom - h, hb.width, h), (139, 69, 19, 90)
        else:
            rect, color = hb, (255, 255, 120, 40)
        overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
        overlay.fill(color)
        surface.blit(overlay, rect.topleft)

    def draw_health_bar(self, surface):
        bar_w = 70 if self.is_elite else 50
        bar_h = 7 if self.is_elite else 6
        ratio = max(0.0, min(1.0, self.health / max(1.0, self.max_health)))
        bx = self.hitbox_rect.centerx - bar_w // 2
        by = self.hitbox_rect.top - 18
        pygame.draw.rect(surface, black, (bx - 1, by - 1, bar_w + 2, bar_h + 2))
        pygame.draw.rect(surface, (90, 20, 20), (bx, by, bar_w, bar_h))
        pygame.draw.rect(surface, red if self.is_elite else green, (bx, by, int(bar_w * ratio), bar_h))
        if self.temp_hp > 0:
            ext = int(min(1.0, self.temp_hp / max(1.0, self.max_health)) * bar_w)
            pygame.draw.rect(surface, gold, (bx, by + bar_h - 2, ext, 2))

    def draw_name(self, surface):
        font = global_vars.get_font(14)
        name_surf = font.render(self.name, TEXT_ANTI_ALIASING, gold if self.is_elite else white)
        surface.blit(name_surf, (self.hitbox_rect.centerx - name_surf.get_width() // 2,
                                 self.hitbox_rect.top - 34))

    def _display_damage_number(self, damage, is_crit=False):
        if damage <= 0 or pygame.time.get_ticks() - self._spawn_time < 50:
            return
        size = max(20, min(50, int(20 + damage * 1.5)))
        self.damage_numbers.append({
            'text': f"{damage:.1f}".rstrip('0').rstrip('.'),
            'x': self.hitbox_rect.centerx + random.randint(-20, 20),
            'y': self.hitbox_rect.top - random.randint(40, 80),
            'alpha': 255,
            'interval': 30,
            'font': global_vars.get_font(size),
            'is_crit': bool(is_crit),
        })
        # keep the list bounded under heavy DoT
        if len(self.damage_numbers) > 25:
            del self.damage_numbers[0]

    def _draw_damage_numbers(self, surface):
        from player import get_crit_lightning_icon
        for dmg in self.damage_numbers[:]:
            dmg['y'] -= 1
            dmg['alpha'] = max(0, dmg['alpha'] - int(255 / dmg['interval']))
            if dmg['alpha'] <= 0:
                self.damage_numbers.remove(dmg)
                continue
            surf = dmg['font'].render(dmg['text'], TEXT_ANTI_ALIASING, red)
            surf.set_alpha(dmg['alpha'])
            text_x = dmg['x'] - surf.get_width() // 2
            text_y = dmg['y']
            if dmg.get('is_crit'):
                c_icon = get_crit_lightning_icon(surf.get_height())
                if c_icon is not None:
                    c_icon.set_alpha(dmg['alpha'])
                    ix = text_x - c_icon.get_width() - 2
                    iy = text_y + (surf.get_height() - c_icon.get_height()) // 2
                    surface.blit(c_icon, (ix, iy))
            surface.blit(surf, (text_x, text_y))


# ─────────────────────────────────────────────────────────────────────────────
#  CONCRETE ENEMY: CRYSTAL MAULER
# ─────────────────────────────────────────────────────────────────────────────
class CrystalMauler(Enemy):
    """Heavy crystalline brute: tanky, slow, hard-hitting."""

    NAME = "Crystal Mauler"
    HITBOX_W = 70
    HITBOX_H = 75
    FEET_OFFSET = 2
    SPRITE_SCALE = 2.05

    MAX_HEALTH = 40.0
    HEALTH_REGEN = 0.6
    ATTACK_DAMAGE = 5.0
    SPEED_MULT = 0.55
    ATTACK_RANGE = 75
    ATTACK_COOLDOWN = 1400
    ATTACK_HIT_FRAME = 4
    ANIMATION_SPEED = 110

    ASSET_ROOT = os.path.join('assets', 'characters', 'others', 'crystal',
                              'Elementals_Crystal_Mauler_Free_v1.0', 'animations', 'PNG')
    ANIMATIONS = {
        'idle':   ('idle', 'idle_', 8),
        'run':    ('run', 'run_', 8),
        'attack': ('1_atk', '1_atk_', 7),
        'hurt':   ('take_hit', 'take_hit_', 6),
        'death':  ('death', 'death_', 15),
    }


# ─────────────────────────────────────────────────────────────────────────────
#  CONCRETE ENEMY: GROUND MONK
# ─────────────────────────────────────────────────────────────────────────────
class GroundMonk(Enemy):
    """Agile earth monk: fragile, fast, quick attack cadence."""

    NAME = "Ground Monk"
    HITBOX_W = 55
    HITBOX_H = 78
    FEET_OFFSET = 16
    SPRITE_SCALE = 2.35

    MAX_HEALTH = 30.0
    HEALTH_REGEN = 0.4
    ATTACK_DAMAGE = 6.0
    SPEED_MULT = 0.70
    ATTACK_RANGE = 70
    ATTACK_COOLDOWN = 1100
    ATTACK_HIT_FRAME = 3
    ANIMATION_SPEED = 100

    ASSET_ROOT = os.path.join('assets', 'characters', 'others', 'ground',
                              'Elementals_ground_monk_FREE_v1.3', 'png')
    ANIMATIONS = {
        'idle':   ('idle', 'idle_', 6),
        'run':    ('run', 'run_', 8),
        'attack': ('1_atk', '1_atk_', 6),
        'hurt':   ('take_hit', 'take_hit_', 6),
        'death':  ('death', 'death_', 18),
    }


class ForestRangerEnemy(Enemy):
    """Ranged woodland archer: fragile, kites at mid-range, fires arrow projectiles."""

    NAME = "Forest Ranger"
    HITBOX_W = 48
    HITBOX_H = 82
    FEET_OFFSET = 2
    SPRITE_SCALE = 2.0

    MAX_HEALTH = 26.0
    HEALTH_REGEN = 0.3
    ATTACK_DAMAGE = 4.5
    SPEED_MULT = 0.65
    ATTACK_RANGE = 360
    PREFERRED_MIN_RANGE = 160
    ATTACK_COOLDOWN = 1750
    ATTACK_HIT_FRAME = 6
    ANIMATION_SPEED = 95
    PROJECTILE_SPEED = 11

    ASSET_ROOT = os.path.join('assets', 'characters', 'Forest Ranger', 'PNG')
    ANIMATIONS = {
        'idle':   ('idle', 'idle_', 12),
        'run':    ('run', 'run_', 10),
        'attack': ('1_atk', '1_atk_', 10),
        'hurt':   ('take_hit', 'take_hit_', 6),
        'death':  ('death', 'death_', 19),
    }

    def _spawn_melee_attack(self):
        """Fire a moving arrow projectile toward the target."""
        self._attack_hit_pending = False
        target = self._get_target()
        if target is None:
            return
        try:
            from heroes import Attack_Display
        except ImportError:
            return

        targets = [t for t in self.enemy if t is not None and hasattr(t, 'is_dead') and not t.is_dead()]
        if not targets:
            return

        # Face target at release moment so arrows never fire backwards after kiting
        dx = target.x_pos - self.x_pos
        if abs(dx) > 4:
            self.facing_right = dx > 0

        arrow_norm, arrow_flip = _load_arrow_frames()
        frames = arrow_norm if self.facing_right else arrow_flip
        if not frames:
            if abs(target.x_pos - self.x_pos) <= self.attack_range:
                target.take_damage(self.basic_attack_damage, enemy=self, is_basic_attack=True)
            return

        spawn_x = self.x_pos + (24 if self.facing_right else -24)
        spawn_y = self.hitbox_rect.centery - 6
        speed = self.PROJECTILE_SPEED if self.facing_right else -self.PROJECTILE_SPEED

        global_vars.attack_display.add(Attack_Display(
            x=spawn_x,
            y=spawn_y,
            frames=list(frames),
            frame_duration=50,
            repeat_animation=24,
            speed=speed,
            dmg=self.basic_attack_damage,
            final_dmg=0,
            who_attacks=self,
            who_attacked=targets,
            moving=True,
            kill_collide=True,
            is_basic_attack=True,
        ))


ENEMY_TYPES = (CrystalMauler, GroundMonk, ForestRangerEnemy)


def preload_enemy_assets():
    """Load every campaign enemy animation + VFX into RAM once (avoids spawn hitches)."""
    for cls in ENEMY_TYPES:
        cls.preload()
    _load_slash_frames()
    _load_arrow_frames()
