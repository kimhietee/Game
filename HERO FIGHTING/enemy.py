"""
enemy.py - Data-driven Campaign Enemy entities for HERO FIGHTING.

DESIGN
------
* Does NOT inherit from Player. Implements the duck-typed combat interface that
  Attack_Display (heroes.py) and hero skills expect from a target.
* Supports both per-frame folder sequences AND spritesheet slicing (rows x cols),
  horizontal sprite facing normalization (`SPRITE_FACES_LEFT`), color tinting,
  per-spawn scaling/stat overrides, AI profiles, fixed abilities (`enemy_abilities.py`),
  and multi-phase Boss HP bars.
* All enemy definitions are loaded dynamically from `campaign_enemies.json` via
  `campaign_level_data.ENEMY_CATALOG`, with `CrystalMauler`, `GroundMonk`, and
  `ForestRangerEnemy` preserved as module-level baseline classes.
"""

import os
import random

import pygame

import campaign_level_data as cld
from enemy_abilities import EnemyAbilityRunner, _get_orb_frames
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
#  AI STATES & PROFILES
# ─────────────────────────────────────────────
IDLE = "idle"
CHASE = "chase"
ATTACK = "attack"
HURT = "hurt"
DEAD = "dead"

ANIM_KEYS = ("idle", "run", "attack", "hurt", "death")


# ─────────────────────────────────────────────
#  GLOBAL ASSET CACHES (load once, reuse forever)
# ─────────────────────────────────────────────
_FRAME_CACHE = {}        # cache key -> [Surface]
_SHEET_CACHE = {}        # abs_path -> raw Surface
_TINT_CACHE = {}         # (id(surface), rgb) -> Surface
_SLASH_VFX_CACHE = {}    # 'slash' | 'arrow' -> (frames, flipped_frames)

ELITE_TINT = (70, 0, 0)       # added to RGB of elite sprites (red glow)
HIT_FLASH_TINT = (140, 140, 140)
HIT_FLASH_MS = 90


def _load_frames(folder: str, prefix: str, count: int, scale: float = 1.0, flip: bool = False,
                 start: int = 1, pad: int = 0, ext: str = ".png") -> list:
    """Load numbered frame PNGs from folder (cached)."""
    abs_folder = resource_path(folder)
    key = ("folder", abs_folder, prefix, count, round(float(scale), 4), bool(flip), int(start), int(pad), ext)
    cached = _FRAME_CACHE.get(key)
    if cached is not None:
        return cached

    frames = []
    for i in range(int(start), int(start) + int(count)):
        num_str = f"{i:0{pad}d}" if pad > 0 else str(i)
        path = os.path.join(abs_folder, f"{prefix}{num_str}{ext}")
        try:
            img = pygame.image.load(path).convert_alpha()
        except (FileNotFoundError, pygame.error):
            print(f"[Enemy] Missing frame: {path}")
            break
        if scale != 1.0:
            img = pygame.transform.scale(
                img,
                (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale))),
            )
        if flip:
            img = pygame.transform.flip(img, True, False)
        frames.append(img)

    _FRAME_CACHE[key] = frames
    return frames


def _load_frames_sheet(filepath: str, cols: int, rows: int, scale: float = 1.0,
                       flip: bool = False, count: int = None,
                       frame_rects=None, frame_size=None) -> list:
    """Slice a grid or variable-height spritesheet into normalized uniform frames (cached)."""
    abs_path = resource_path(filepath)
    cols = max(1, int(cols))
    rows = max(1, int(rows))
    rects_key = (
        tuple(tuple(int(v) for v in r[:4]) for r in frame_rects if isinstance(r, (list, tuple)) and len(r) >= 4)
        if frame_rects else None
    )
    size_key = (
        (max(1, int(frame_size[0])), max(1, int(frame_size[1])))
        if isinstance(frame_size, (list, tuple)) and len(frame_size) >= 2 else None
    )
    max_frames = int(count) if count is not None else (len(rects_key) if rects_key else (cols * rows))
    key = ("sheet", abs_path, cols, rows, max_frames, round(float(scale), 4), bool(flip), rects_key, size_key)
    cached = _FRAME_CACHE.get(key)
    if cached is not None:
        return cached

    sheet = _SHEET_CACHE.get(abs_path)
    if sheet is None:
        try:
            sheet = pygame.image.load(abs_path).convert_alpha()
            _SHEET_CACHE[abs_path] = sheet
        except (FileNotFoundError, pygame.error) as exc:
            print(f"[Enemy] Missing spritesheet '{abs_path}': {exc}")
            _FRAME_CACHE[key] = []
            return []

    frames = []
    if rects_key:
        cw, ch = size_key if size_key else (max(r[2] for r in rects_key), max(r[3] for r in rects_key))
        sheet_rect = sheet.get_rect()
        for rx, ry, rw, rh in rects_key[:max_frames]:
            rect = pygame.Rect(rx, ry, rw, rh).clip(sheet_rect)
            if rect.width <= 0 or rect.height <= 0:
                continue
            sub = sheet.subsurface(rect).copy()
            if (rect.width, rect.height) != (cw, ch):
                canvas = pygame.Surface((cw, ch), pygame.SRCALPHA)
                canvas.blit(sub, ((cw - rect.width) // 2, ch - rect.height))
                sub = canvas
            if scale != 1.0:
                sub = pygame.transform.scale(
                    sub,
                    (max(1, int(cw * scale)), max(1, int(ch * scale))),
                )
            if flip:
                sub = pygame.transform.flip(sub, True, False)
            frames.append(sub)
    else:
        fw = max(1, sheet.get_width() // cols)
        fh = max(1, sheet.get_height() // rows)
        for r in range(rows):
            for c in range(cols):
                if len(frames) >= max_frames:
                    break
                rect = pygame.Rect(c * fw, r * fh, fw, fh)
                sub = sheet.subsurface(rect).copy()
                if scale != 1.0:
                    sub = pygame.transform.scale(
                        sub,
                        (max(1, int(fw * scale)), max(1, int(fh * scale))),
                    )
                if flip:
                    sub = pygame.transform.flip(sub, True, False)
                frames.append(sub)
            if len(frames) >= max_frames:
                break

    _FRAME_CACHE[key] = frames
    return frames


def _tinted(img: pygame.Surface, rgb: tuple) -> pygame.Surface:
    """Return a cached copy of img with rgb added to every pixel (alpha preserved)."""
    key = (id(img), tuple(rgb[:3]))
    out = _TINT_CACHE.get(key)
    if out is None:
        out = img.copy()
        out.fill((*rgb[:3], 0), special_flags=pygame.BLEND_RGBA_ADD)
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
    Base campaign enemy. Subclasses / JSON entries define stats, hitboxes,
    AI profile, fixed abilities, and folder/spritesheet animations.
    """

    # ── Identity ──
    NAME = "Enemy"

    # ── Hitbox / rendering ──
    HITBOX_W = 50
    HITBOX_H = 90
    FEET_OFFSET = 0          # px to push the sprite down so its feet touch the ground
    SPRITE_SCALE = 1.0
    SPRITE_FACES_LEFT = False
    TINT_RGB = None

    # ── Stats ──
    MAX_HEALTH = 100.0
    HEALTH_REGEN = 0.4       # HP per second (small passive regen; reduced by Grievous Wounds)
    ATTACK_DAMAGE = 5.0
    ARMOR_PER = 0.0          # Basic-attack physical reduction (0..0.5)
    MAGIC_RESIST_PER = 0.0   # Skill/spell reduction (0..0.5)
    DAMAGE_REDUCE = 0.0      # General innate DR (0..0.5)
    SPEED_MULT = 0.6         # multiplier of RUNNING_SPEED
    ATTACK_RANGE = 60        # px between centres needed to start an attack
    PREFERRED_MIN_RANGE = 0  # ranged enemies kite back if target gets closer while on CD
    ATTACK_COOLDOWN = 1200   # ms between attack starts
    ATTACK_HIT_FRAME = 3     # attack animation frame on which the hit is spawned
    ANIMATION_SPEED = 120    # ms per frame

    # ── AI & Combat Style ──
    AI_PROFILE = "chase_melee"
    ATTACK_STYLE = "melee"   # "melee" | "arrow" | "projectile"
    PROJECTILE_SPEED = 10.0
    PROJECTILE_COLOR = (255, 160, 75)
    IS_BOSS_DEFAULT = False
    DEFAULT_ABILITIES = ()

    # ── Hurt / stagger ──
    STAGGER_MIN_DAMAGE = 2.0   # hits smaller than this never stagger (DoT ticks)
    STAGGER_COOLDOWN = 900     # ms of "poise" after a stagger
    HURT_FRAME_MS = 55

    # ── Assets ──
    ASSET_ROOT = ""
    ANIMATIONS = {}
    ANIMATION_SPECS = {}

    # Minimum vertical hurtbox height so grounded basic attacks & horizontal
    # projectiles across all 9 heroes reliably connect even on short/scaled enemies.
    MIN_HITBOX_H = 72

    def __init__(self, x: float, y: float, targets: list, spawn_callback=None, allies_ref=None, scale_mult: float = 1.0, arena_width: float = None):
        super().__init__()

        # ── Scale / dimensions ──
        self.scale_mult = max(0.4, min(3.0, float(scale_mult)))
        self.effective_sprite_scale = float(self.SPRITE_SCALE) * self.scale_mult
        self.hitbox_w = max(16, int(round(self.HITBOX_W * self.scale_mult)))
        self.hitbox_h = max(self.MIN_HITBOX_H, int(round(self.HITBOX_H * self.scale_mult)))
        self.feet_offset = int(round(self.FEET_OFFSET * self.scale_mult))

        # ── Position / physics ──
        self.x_pos = float(x)
        self.y_pos = float(y)
        self.y_velocity = 0.0
        self.facing_right = True
        self.jumping = False
        self.running = False
        self.on_platform = None
        self._prev_y_pos = self.y_pos
        self.arena_width = float(arena_width if arena_width is not None else width)

        self.name = self.NAME
        self.is_enemy = True
        self.is_elite = False
        self.is_boss = bool(self.IS_BOSS_DEFAULT)
        self.ai_profile = str(self.AI_PROFILE or "chase_melee")
        self.attack_style = str(self.ATTACK_STYLE or "melee")
        self.projectile_speed = float(self.PROJECTILE_SPEED)
        self.projectile_color = tuple(self.PROJECTILE_COLOR[:3])
        self.phase_2_active = False
        self._hp_mult_applied = 1.0
        self._dmg_mult_applied = 1.0
        self._nameplate_y_offset = 0

        # ── Stats ──
        self.max_health = float(self.MAX_HEALTH)
        self.health = self.max_health
        self.health_regen = float(self.HEALTH_REGEN) / global_vars.FPS
        self.basic_attack_damage = float(self.ATTACK_DAMAGE)
        self.speed = RUNNING_SPEED * self.SPEED_MULT
        self.default_speed = self.speed
        self.attack_range = self.ATTACK_RANGE
        self.preferred_min_range = self.PREFERRED_MIN_RANGE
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
        self.damage_reduce = float(getattr(self, 'DAMAGE_REDUCE', 0.0) or 0.0)
        self.shield_until = 0
        self._shield_dr = 0.0
        self.armor_per = float(getattr(self, 'ARMOR_PER', 0.0) or 0.0)
        self.magic_resist_per = float(getattr(self, 'MAGIC_RESIST_PER', 0.0) or 0.0)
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
        self._slow_burn_stacks = []
        self._slow_burn_vfx = None
        self._slow_burn_icon = None
        self.slow_speed = 0.0

        # ── Targets & Allies ──
        self.enemy = targets if isinstance(targets, list) else [targets]
        self.spawn_callback = spawn_callback
        self.allies_ref = allies_ref

        # ── Abilities ──
        self.ability_runner = EnemyAbilityRunner(self, list(self.DEFAULT_ABILITIES))

        # ── AI ──
        now = pygame.time.get_ticks()
        self._ai_state = IDLE
        self._last_attack_time = now - random.randint(0, max(1, self.attack_cooldown // 2))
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
        self.hitbox_rect = pygame.Rect(0, 0, self.hitbox_w, self.hitbox_h)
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
    def _anim_frames(cls, key: str, flip_facing_left: bool, scale_override: float = None) -> list:
        scale = float(scale_override) if scale_override is not None else float(cls.SPRITE_SCALE)
        # Normalize sprite facing: if raw art faces left, mirror when facing right and vice versa
        do_flip = (not flip_facing_left) if cls.SPRITE_FACES_LEFT else bool(flip_facing_left)

        spec_dict = cls.ANIMATION_SPECS.get(key)
        if isinstance(spec_dict, dict):
            mode = spec_dict.get("mode", "folder")
            if mode == "sheet":
                return _load_frames_sheet(
                    spec_dict["file"],
                    cols=spec_dict.get("cols", 1),
                    rows=spec_dict.get("rows", 1),
                    scale=scale,
                    flip=do_flip,
                    count=spec_dict.get("count"),
                    frame_rects=spec_dict.get("frame_rects"),
                    frame_size=spec_dict.get("frame_size"),
                )
            folder = spec_dict.get("folder") or os.path.join(cls.ASSET_ROOT, spec_dict.get("sub", ""))
            return _load_frames(
                folder,
                spec_dict.get("prefix", ""),
                spec_dict.get("count", 1),
                scale=scale,
                flip=do_flip,
                start=spec_dict.get("start", 1),
                pad=spec_dict.get("pad", 0),
                ext=spec_dict.get("ext", ".png"),
            )

        spec = cls.ANIMATIONS.get(key)
        if not spec:
            return []
        sub, prefix, count = spec
        return _load_frames(os.path.join(cls.ASSET_ROOT, sub), prefix, count, scale=scale, flip=do_flip)

    def load_animations(self):
        """Populate self.frames[key] = (right_frames, left_frames)."""
        sc = self.effective_sprite_scale
        for key in ANIM_KEYS:
            self.frames[key] = (
                self._anim_frames(key, False, scale_override=sc),
                self._anim_frames(key, True, scale_override=sc),
            )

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
        surf = pygame.Surface((self.hitbox_w, self.hitbox_h), pygame.SRCALPHA)
        surf.fill((180, 80, 80, 200))
        return surf

    # ─────────────────────────────────────────────
    #  COMBAT INTERFACE (Attack_Display / heroes call these)
    # ─────────────────────────────────────────────
    def is_invulnerable(self) -> bool:
        return bool(getattr(self, 'immortality_activated', False))

    def take_damage(self, damage, add_mana_to_self=False, enemy=None,
                    add_mana_to_enemy=False, mana_multiplier=1,
                    is_basic_attack=False, damage_source='other'):
        is_crit = bool(getattr(self, '_pending_crit_popup', False))
        self._pending_crit_popup = False
        if self.is_dead() or self.is_invulnerable() or damage is None:
            return 0.0
        if damage <= 0:
            return 0.0

        now_ms = pygame.time.get_ticks()
        eff_dr = self.damage_reduce
        if now_ms < getattr(self, 'shield_until', 0):
            eff_dr = max(eff_dr, getattr(self, '_shield_dr', 0.0))
        if eff_dr > 0:
            damage -= damage * min(0.85, eff_dr)

        if is_basic_attack and getattr(self, 'armor_per', 0.0) > 0:
            damage *= max(0.0, 1.0 - self.armor_per)
        elif (not is_basic_attack) and getattr(self, 'magic_resist_per', 0.0) > 0:
            damage *= max(0.0, 1.0 - self.magic_resist_per)
        if self.damage_increase > 0:
            damage += damage * self.damage_increase

        dealt_damage = max(0.0, float(damage))
        if dealt_damage <= 0.0:
            return 0.0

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

        # Hero gains mana for striking this enemy
        if add_mana_to_self and enemy is not None and hasattr(enemy, 'add_mana'):
            enemy.add_mana(damage, mana_mult=mana_multiplier)

        self.health = max(0.0, self.health - damage)
        self._display_damage_number(damage, is_crit=is_crit)
        self._hit_flash_until = now_ms + HIT_FLASH_MS

        if self.is_dead():
            self._enter_death()
        else:
            self._try_stagger(damage)
        return dealt_damage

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
            self.max_temp_hp = max(self.max_temp_hp, self.temp_hp)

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
        """Apply status. type: 1=freeze 2=root 3=slow 4=silence."""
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

    def clear_dot_effects(self):
        """Remove active Slow Burn & Grievous Wounds DoT stacks and kill their attached VFX sprites."""
        self._slow_burn_stacks = []
        sb_vfx = getattr(self, '_slow_burn_vfx', None)
        if sb_vfx is not None and sb_vfx.alive():
            if hasattr(sb_vfx, 'kill_self'):
                sb_vfx.kill_self()
            else:
                sb_vfx.kill()
        self._slow_burn_vfx = None

        self.grievous_wounds_until = 0
        self.grievous_wounds_dps = 0.0
        gw_vfx = getattr(self, '_grievous_vfx', None)
        if gw_vfx is not None and gw_vfx.alive():
            if hasattr(gw_vfx, 'kill_self'):
                gw_vfx.kill_self()
            else:
                gw_vfx.kill()
        self._grievous_vfx = None

    def clear_statuses(self):
        for status in self._STATUS_TABLE:
            self.remove_movement_status(status, source=None)
        self.stunned = False
        self._stun_source = None
        self.clear_dot_effects()

    def add_slow_burn_stack(self, total_dmg, attacker, now_ms=None, duration_ms=None, tick_interval_ms=None):
        """Queue an independent non-refreshing Slow Burn stack."""
        from player import add_slow_burn_stack_effect
        add_slow_burn_stack_effect(self, total_dmg, attacker, now_ms=now_ms, duration_ms=duration_ms, tick_interval_ms=tick_interval_ms)

    def stun(self, stunned, x_pos=None, y_pos=None, adjust_y_pos=0, *args, source=None, **kwargs):
        """Knock-up stun until landing again."""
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
    #  DIFFICULTY & SPAWN OVERRIDES
    # ─────────────────────────────────────────────
    def apply_difficulty(self, hp_mult=1.0, dmg_mult=1.0, speed_mult=1.0, is_elite=False):
        """Scale stats before the enemy enters the field."""
        hp_m = float(hp_mult)
        dmg_m = float(dmg_mult)
        self.max_health *= hp_m
        self.health = self.max_health
        self._hp_mult_applied *= hp_m
        self.health_regen *= max(1.0, min(6.0, hp_m * 0.65 + 0.35))
        self.basic_attack_damage *= dmg_m
        self._dmg_mult_applied *= dmg_m
        self.speed *= float(speed_mult)
        self.default_speed = self.speed
        self.is_elite = bool(is_elite)
        if self.is_elite:
            if not self.name.startswith("Elite "):
                self.name = f"Elite {self.name}"
            self.health_regen *= 1.25

    def apply_spawn_overrides(self, scale=1.0, custom_name=None, is_boss=None,
                              ai_profile=None, abilities=None, stat_overrides=None):
        """Apply per-spawn customizations configured in wave JSON or the Level Editor."""
        new_scale = max(0.4, min(3.0, float(scale if scale is not None else 1.0)))
        if abs(new_scale - self.scale_mult) > 1e-4:
            self.scale_mult = new_scale
            self.effective_sprite_scale = float(self.SPRITE_SCALE) * self.scale_mult
            self.hitbox_w = max(16, int(round(self.HITBOX_W * self.scale_mult)))
            self.hitbox_h = max(self.MIN_HITBOX_H, int(round(self.HITBOX_H * self.scale_mult)))
            self.feet_offset = int(round(self.FEET_OFFSET * self.scale_mult))
            self.load_animations()
            first = self._frames_for("idle")
            if first:
                self.image = first[0]
            self._update_rects()

        if custom_name:
            self.name = str(custom_name)
        if is_boss is not None:
            self.is_boss = bool(is_boss)
        if ai_profile:
            self.ai_profile = str(ai_profile)
        if abilities is not None:
            self.ability_runner.set_abilities(abilities)

        if isinstance(stat_overrides, dict):
            if "max_health" in stat_overrides:
                self.max_health = max(1.0, float(stat_overrides["max_health"]))
                self.health = self.max_health
            if "health_regen" in stat_overrides:
                self.health_regen = float(stat_overrides["health_regen"]) / global_vars.FPS
            if "attack_damage" in stat_overrides:
                self.basic_attack_damage = float(stat_overrides["attack_damage"])
            if "speed_mult" in stat_overrides:
                self.speed = RUNNING_SPEED * float(stat_overrides["speed_mult"])
                self.default_speed = self.speed
            if "attack_range" in stat_overrides:
                self.attack_range = int(stat_overrides["attack_range"])
            if "preferred_min_range" in stat_overrides:
                self.preferred_min_range = int(stat_overrides["preferred_min_range"])
            if "attack_cooldown" in stat_overrides:
                self.attack_cooldown = max(250, int(stat_overrides["attack_cooldown"]))
            if "animation_speed" in stat_overrides:
                self.animation_speed = max(25, int(stat_overrides["animation_speed"]))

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

        # Boss Phase 2 Enrage at <= 50% HP (includes one-time Phase 2 barrier burst)
        if self.ai_profile == "boss_multiphase" and not self.phase_2_active and self.health <= self.max_health * 0.50:
            self.phase_2_active = True
            self.default_speed *= 1.18
            self.speed = self.default_speed
            self.attack_cooldown = max(650, int(self.attack_cooldown * 0.80))
            self.basic_attack_damage *= 1.15
            self._dmg_mult_applied *= 1.15
            self.take_temp_hp(round(self.max_health * 0.12, 1))

        # Try modular fixed abilities (ground zones, projectiles, heals, dash, shield, summon)
        if self.ability_runner is not None:
            self.ability_runner.try_cast(now, target, allies=self.allies_ref)

        dx = target.x_pos - self.x_pos
        dy_up = self.y_pos - target.y_pos  # positive when target is above enemy
        if abs(dx) > 4:
            self.facing_right = dx > 0

        # Jump up to pursue a hero standing on a higher platform
        is_grounded = (self.y_pos >= DEFAULT_Y_POS - 1) or (self.on_platform is not None)
        jump_cd = 1200 if self.ai_profile == "flank_dash" else 1600
        jump_reach_x = self.attack_range * (2.6 if self.ai_profile == "flank_dash" else 2.2)
        if (dy_up > 45 and abs(dx) <= jump_reach_x
                and is_grounded and not self.jumping and self.can_move()
                and now - self._last_jump_time >= jump_cd):
            self.y_velocity = DEFAULT_JUMP_FORCE * 0.98
            self.jumping = True
            self.on_platform = None
            self._last_jump_time = now

        # Healer support prefers backing slightly away from melee danger while keeping allies near
        min_keep = self.preferred_min_range
        if self.ai_profile == "healer_support" and min_keep <= 0:
            min_keep = 140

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

        # Ranged / Support kiting: step back if target gets inside min_keep while attack is on CD
        if (min_keep > 0
                and abs(dx) < min_keep
                and now - self._last_attack_time < self.attack_cooldown
                and self.can_move()):
            speed = self.slow_speed if self.slowed and self.slow_speed > 0 else self.speed
            retreat_dir = -1 if dx >= 0 else 1
            new_x = self.x_pos + retreat_dir * speed
            half = self.hitbox_w / 2.0
            if half < new_x < (float(self.arena_width) - half):
                self.x_pos = new_x
                self.facing_right = (retreat_dir > 0)
                self.running = True
                self._set_state(CHASE)
                return

        # In horizontal range — only strike if vertically close enough to hit
        self.running = False
        vert_gap = abs(target.hitbox_rect.centery - self.hitbox_rect.centery)
        max_vert = 120 if self.attack_range >= 200 else 92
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
        """Brief take_hit reaction; elites and bosses have super-armor."""
        if self.is_elite or self.is_boss or damage < self.STAGGER_MIN_DAMAGE:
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
        """Spawn the melee slash, arrow, or orb projectile attack."""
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

        dx = target.x_pos - self.x_pos
        if abs(dx) > 4:
            self.facing_right = dx > 0

        if self.attack_style == "arrow":
            arrow_norm, arrow_flip = _load_arrow_frames()
            frames = arrow_norm if self.facing_right else arrow_flip
            if not frames:
                if abs(target.x_pos - self.x_pos) <= self.attack_range:
                    target.take_damage(self.basic_attack_damage, enemy=self, is_basic_attack=True)
                return
            spawn_x = self.x_pos + (24 if self.facing_right else -24)
            spawn_y = self.hitbox_rect.centery - 6
            spd = self.projectile_speed if self.facing_right else -self.projectile_speed
            global_vars.attack_display.add(Attack_Display(
                x=spawn_x,
                y=spawn_y,
                frames=list(frames),
                frame_duration=50,
                repeat_animation=24,
                speed=spd,
                dmg=self.basic_attack_damage,
                final_dmg=0,
                who_attacks=self,
                who_attacked=targets,
                moving=True,
                kill_collide=True,
                is_basic_attack=True,
            ))
            return

        if self.attack_style == "projectile":
            orb_norm, orb_flip = _get_orb_frames(self.projectile_color, radius=13)
            frames = orb_norm if self.facing_right else orb_flip
            spawn_x = self.x_pos + (24 if self.facing_right else -24)
            spawn_y = self.hitbox_rect.centery - 6
            spd = self.projectile_speed if self.facing_right else -self.projectile_speed
            global_vars.attack_display.add(Attack_Display(
                x=spawn_x,
                y=spawn_y,
                frames=list(frames),
                frame_duration=65,
                repeat_animation=24,
                speed=spd,
                dmg=self.basic_attack_damage,
                final_dmg=0,
                who_attacks=self,
                who_attacked=targets,
                moving=True,
                kill_collide=True,
                is_basic_attack=False,
            ))
            return

        frames = self._slash_frames if self.facing_right else self._slash_frames_flipped
        reach = int(self.hitbox_w * 0.5 + 25)
        x = self.x_pos + (reach if self.facing_right else -reach)
        if not frames:
            if abs(target.x_pos - x) <= self.attack_range:
                target.take_damage(self.basic_attack_damage, enemy=self)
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
            moving=True,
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

    def kill(self):
        self.clear_dot_effects()
        super().kill()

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

    def _apply_ally_separation(self):
        """Soft horizontal push-apart so packs fan out instead of stacking onto 1 pixel."""
        if not self.can_move() or self.allies_ref is None or self._ai_state in (DEAD, HURT):
            return
        min_gap = max(34.0, self.hitbox_w * 0.68)
        nudge = 0.0
        for ally in self.allies_ref:
            if ally is self or ally is None or (hasattr(ally, 'is_dead') and ally.is_dead()):
                continue
            if abs(ally.y_pos - self.y_pos) > 42.0:
                continue
            dx = self.x_pos - ally.x_pos
            if abs(dx) < min_gap:
                if abs(dx) < 0.5:
                    dir_s = -1.0 if id(self) < id(ally) else 1.0
                else:
                    dir_s = 1.0 if dx > 0 else -1.0
                strength = (min_gap - abs(dx)) / min_gap
                nudge += dir_s * (0.45 + 0.75 * strength)
        if nudge != 0.0:
            self.x_pos += max(-1.6, min(1.6, nudge))

    def _keep_in_bounds(self):
        half = self.hitbox_w / 2.0
        self.x_pos = max(half, min(float(self.arena_width) - half, self.x_pos))

    def _update_rects(self):
        if self._ai_state == DEAD:
            self.hitbox_rect.size = (0, 0)
            self.hitbox_rect.center = (int(self.x_pos), int(self.y_pos))
        else:
            self.hitbox_rect.size = (self.hitbox_w, self.hitbox_h)
            self.hitbox_rect.midbottom = (int(self.x_pos), int(self.y_pos))
        self.rect = self.image.get_rect(midbottom=(int(self.x_pos), int(self.y_pos) + self.feet_offset))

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
        if self.shield_until > 0:
            self.shield_until += dt
        if self._death_finish_time is not None:
            self._death_finish_time += dt
        if self.ability_runner is not None:
            self.ability_runner.shift_timers(dt)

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
            self._apply_ally_separation()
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
            if self.TINT_RGB:
                img = _tinted(img, tuple(self.TINT_RGB))
            if now < self._hit_flash_until:
                img = _tinted(img, HIT_FLASH_TINT)
            elif self.is_elite or self.phase_2_active:
                img = _tinted(img, ELITE_TINT)
        surface.blit(img, self.rect)

        if self._ai_state != DEAD:
            self._draw_status_overlay(surface)
            if now < getattr(self, 'shield_until', 0):
                pygame.draw.rect(surface, (255, 215, 95), self.hitbox_rect, 2)
            self.draw_health_bar(surface)
            self.draw_name(surface)
        self._draw_damage_numbers(surface)

        if global_vars.SHOW_HITBOX:
            pygame.draw.rect(surface, (255, 0, 0), self.hitbox_rect, 2)
            pygame.draw.rect(surface, (0, 200, 255), self.rect, 1)

    def draw_elite_glow(self, surface):
        """Backwards-compatible no-op."""
        pass

    def _draw_status_overlay(self, surface):
        if not (self.frozen or self.rooted or self.stunned):
            return
        hb = self.hitbox_rect
        if hb.width <= 0 or hb.height <= 0:
            return
        if self.frozen:
            rect, color = hb, (0, 100, 255, 70)
        elif self.rooted:
            h = max(4, hb.height // 4)
            rect, color = pygame.Rect(hb.x, hb.bottom - h, hb.width, h), (139, 69, 19, 90)
        else:
            rect, color = hb, (255, 255, 120, 40)
        overlay = pygame.Surface(rect.size, pygame.SRCALPHA)
        overlay.fill(color)
        surface.blit(overlay, rect.topleft)

    def draw_health_bar(self, surface):
        bar_w = 80 if self.is_boss else (70 if self.is_elite else 50)
        bar_h = 8 if self.is_boss else (7 if self.is_elite else 6)
        ratio = max(0.0, min(1.0, self.health / max(1.0, self.max_health)))
        bx = self.hitbox_rect.centerx - bar_w // 2
        by = self.hitbox_rect.top - 18
        pygame.draw.rect(surface, black, (bx - 1, by - 1, bar_w + 2, bar_h + 2))
        pygame.draw.rect(surface, (90, 20, 20), (bx, by, bar_w, bar_h))
        bar_col = red if (self.is_elite or self.is_boss) else green
        pygame.draw.rect(surface, bar_col, (bx, by, int(bar_w * ratio), bar_h))
        if self.temp_hp > 0:
            ext = int(min(1.0, self.temp_hp / max(1.0, self.max_health)) * bar_w)
            pygame.draw.rect(surface, gold, (bx, by + bar_h - 2, ext, 2))

    def draw_name(self, surface):
        font = global_vars.get_font(12 if not self.is_boss else 14)
        col = (255, 115, 95) if self.is_boss else (gold if self.is_elite else white)
        name_surf = font.render(self.name, TEXT_ANTI_ALIASING, col)
        y_off = int(getattr(self, "_nameplate_y_offset", 0) or 0)
        ny = self.hitbox_rect.top - 32 - y_off
        nx = self.hitbox_rect.centerx - name_surf.get_width() // 2
        # Subtle dark backdrop behind name for crisp readability over bright backgrounds
        bg_r = pygame.Rect(nx - 3, ny - 1, name_surf.get_width() + 6, name_surf.get_height() + 2)
        bg_s = pygame.Surface(bg_r.size, pygame.SRCALPHA)
        bg_s.fill((10, 10, 14, 140))
        surface.blit(bg_s, bg_r.topleft)
        surface.blit(name_surf, (nx, ny))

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
#  CONCRETE BASELINE ENEMIES (Kept as explicit classes for imports & tests)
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
    AI_PROFILE = "ranged_kite"
    ATTACK_STYLE = "arrow"
    PROJECTILE_SPEED = 11.0

    ASSET_ROOT = os.path.join('assets', 'characters', 'Forest Ranger', 'PNG')
    ANIMATIONS = {
        'idle':   ('idle', 'idle_', 12),
        'run':    ('run', 'run_', 10),
        'attack': ('1_atk', '1_atk_', 10),
        'hurt':   ('take_hit', 'take_hit_', 6),
        'death':  ('death', 'death_', 19),
    }


# ─────────────────────────────────────────────────────────────────────────────
#  DYNAMIC ENEMY REGISTRY (Driven from campaign_enemies.json)
# ─────────────────────────────────────────────────────────────────────────────
_BUILTIN_ENEMY_CLASSES = {
    "CrystalMauler": CrystalMauler,
    "GroundMonk": GroundMonk,
    "ForestRangerEnemy": ForestRangerEnemy,
}

ENEMY_REGISTRY = {}
ENEMY_TYPES = ()


def _apply_config_to_enemy_cls(cls, cfg: dict):
    cls.NAME = str(cfg.get("name", cls.NAME))
    cls.HITBOX_W = int(cfg.get("hitbox_w", cls.HITBOX_W))
    cls.HITBOX_H = int(cfg.get("hitbox_h", cls.HITBOX_H))
    cls.FEET_OFFSET = int(cfg.get("feet_offset", cls.FEET_OFFSET))
    cls.SPRITE_SCALE = float(cfg.get("sprite_scale", cls.SPRITE_SCALE))
    cls.SPRITE_FACES_LEFT = bool(cfg.get("faces_left", False))
    tint = cfg.get("tint_rgb")
    cls.TINT_RGB = tuple(int(c) for c in tint[:3]) if isinstance(tint, (list, tuple)) and len(tint) >= 3 else None

    cls.MAX_HEALTH = float(cfg.get("max_health", cls.MAX_HEALTH))
    cls.HEALTH_REGEN = float(cfg.get("health_regen", cls.HEALTH_REGEN))
    cls.ATTACK_DAMAGE = float(cfg.get("attack_damage", cls.ATTACK_DAMAGE))
    cls.ARMOR_PER = float(cfg.get("armor_per", 0.0) or 0.0)
    cls.MAGIC_RESIST_PER = float(cfg.get("magic_resist_per", 0.0) or 0.0)
    cls.DAMAGE_REDUCE = float(cfg.get("damage_reduce", 0.0) or 0.0)
    cls.SPEED_MULT = float(cfg.get("speed_mult", cls.SPEED_MULT))
    cls.ATTACK_RANGE = int(cfg.get("attack_range", cls.ATTACK_RANGE))
    cls.PREFERRED_MIN_RANGE = int(cfg.get("preferred_min_range", cls.PREFERRED_MIN_RANGE))
    cls.ATTACK_COOLDOWN = int(cfg.get("attack_cooldown", cls.ATTACK_COOLDOWN))
    cls.ATTACK_HIT_FRAME = int(cfg.get("attack_hit_frame", cls.ATTACK_HIT_FRAME))
    cls.ANIMATION_SPEED = int(cfg.get("animation_speed", cls.ANIMATION_SPEED))

    cls.AI_PROFILE = str(cfg.get("ai_profile", "chase_melee"))
    cls.ATTACK_STYLE = str(cfg.get("attack_style", "melee"))
    cls.PROJECTILE_SPEED = float(cfg.get("projectile_speed", 10.0))
    pcol = cfg.get("projectile_color", [255, 160, 75])
    cls.PROJECTILE_COLOR = tuple(int(c) for c in pcol[:3]) if isinstance(pcol, (list, tuple)) and len(pcol) >= 3 else (255, 160, 75)
    cls.IS_BOSS_DEFAULT = bool(cfg.get("is_boss_default", False))
    cls.DEFAULT_ABILITIES = tuple(cfg.get("default_abilities") or ())
    cls.ANIMATION_SPECS = dict(cfg.get("animations") or {})


def build_enemy_class_from_config(enemy_id: str, cfg: dict) -> type:
    """Create or update an Enemy subclass from a campaign_enemies.json definition."""
    if enemy_id in _BUILTIN_ENEMY_CLASSES:
        cls = _BUILTIN_ENEMY_CLASSES[enemy_id]
        _apply_config_to_enemy_cls(cls, cfg)
        return cls

    cls = type(str(enemy_id), (Enemy,), {"__doc__": f"Dynamic campaign enemy '{enemy_id}'."})
    _apply_config_to_enemy_cls(cls, cfg)
    return cls


def reload_enemy_registry() -> dict:
    """Reload ENEMY_CATALOG from JSON and rebuild ENEMY_REGISTRY / ENEMY_TYPES."""
    global ENEMY_TYPES
    cld.reload_registries()
    new_reg = {}
    for enemy_id, cfg in cld.ENEMY_CATALOG.items():
        cls = build_enemy_class_from_config(enemy_id, cfg)
        new_reg[enemy_id] = cls
        if enemy_id not in globals():
            globals()[enemy_id] = cls

    ENEMY_REGISTRY.clear()
    ENEMY_REGISTRY.update(new_reg)
    ENEMY_TYPES = tuple(ENEMY_REGISTRY.values())
    return dict(ENEMY_REGISTRY)


reload_enemy_registry()


def preload_enemy_types(cls_list=None):
    """Preload animations for the given Enemy subclasses + shared VFX."""
    targets = cls_list if cls_list is not None else ENEMY_TYPES
    for cls in targets:
        if cls is not None and hasattr(cls, "preload"):
            cls.preload()
    _load_slash_frames()
    _load_arrow_frames()


def preload_enemy_assets():
    """Load every registered campaign enemy animation + VFX into RAM once."""
    preload_enemy_types(ENEMY_TYPES)


# ─────────────────────────────────────────────────────────────────────────────
#  BOSS HUD RENDERING
# ─────────────────────────────────────────────────────────────────────────────
def draw_boss_hp_bars(surface: pygame.Surface, enemies):
    """Render top-center Boss HP bar(s) for any living boss enemy in the wave."""
    bosses = [e for e in (enemies or []) if getattr(e, "is_boss", False) and not e.is_dead()]
    if not bosses:
        return

    name_font = global_vars.get_font(16)
    hp_font = global_vars.get_font(12)
    bar_w = 480
    bar_h = 16
    start_x = (surface.get_width() - bar_w) // 2
    start_y = 114

    from campaign_upgrades import get_nine_slice_panel
    for idx, boss in enumerate(bosses[:2]):
        y = start_y + idx * 42
        ratio = max(0.0, min(1.0, boss.health / max(1.0, boss.max_health)))

        panel = get_nine_slice_panel("assets/UI/buttons/Button BG.png", (bar_w + 20, 38), border=6)
        surface.blit(panel, (start_x - 10, y - 5))

        title = f"BOSS: {boss.name}"
        if getattr(boss, "phase_2_active", False):
            title += " [PHASE 2]"
        t_surf = name_font.render(title, TEXT_ANTI_ALIASING, (255, 215, 110))
        surface.blit(t_surf, (start_x, y - 1))

        hp_txt = f"{int(round(boss.health))} / {int(round(boss.max_health))}"
        if getattr(boss, "temp_hp", 0.0) > 0.5:
            hp_txt += f" (+{int(round(boss.temp_hp))})"
        hp_surf = hp_font.render(hp_txt, TEXT_ANTI_ALIASING, white)
        surface.blit(hp_surf, (start_x + bar_w - hp_surf.get_width(), y + 1))

        by = y + 17
        pygame.draw.rect(surface, (42, 16, 20), (start_x, by, bar_w, bar_h))
        pygame.draw.rect(surface, (205, 48, 52), (start_x, by, int(bar_w * ratio), bar_h))
        if getattr(boss, "temp_hp", 0.0) > 0.5:
            sh_w = int(min(1.0, boss.temp_hp / max(1.0, boss.max_health)) * bar_w)
            pygame.draw.rect(surface, gold, (start_x, by + bar_h - 4, sh_w, 4))
        if boss.temp_hp > 0:
            ext = int(min(1.0, boss.temp_hp / max(1.0, boss.max_health)) * bar_w)
            pygame.draw.rect(surface, gold, (start_x, by + bar_h - 3, ext, 3))
        pygame.draw.rect(surface, (245, 205, 95), (start_x, by, bar_w, bar_h), 1)
