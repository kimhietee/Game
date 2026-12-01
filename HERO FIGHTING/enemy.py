"""
enemy.py - Dedicated, lightweight Enemy base class for campaign mode.

DESIGN PRINCIPLES
-----------------
* Does NOT inherit from Player. Completely standalone.
* Fully compatible with Attack_Display (hitbox_rect, x_pos, y_pos, take_damage, is_dead, etc.)
* Status effects (frozen, rooted, slowed, stunned, silenced) work with hero CC skills.
* Mini health bar floats above the sprite (uses Player.draw_health_bar logic verbatim).
* Floating damage numbers mirrored from Player.
* load_img_frames / load_img_frames_flipped compatible with existing hero naming convention.
* Subclass this and override load_animations() to create any campaign enemy.
"""

import pygame
import os
import random
import global_vars
from global_vars import (
    width, height, screen,
    DEFAULT_GRAVITY, DEFAULT_Y_POS, RUNNING_SPEED,
    LITERAL_HEALTH_DEAD, TEXT_ANTI_ALIASING,
    white, red, black, green, cyan2, gold,
    BASIC_FRAME_DURATION, SHOW_HITBOX,
)
from path_helper import resource_path


# ─────────────────────────────────────────────
#  AI STATES
# ─────────────────────────────────────────────
IDLE  = "idle"
CHASE = "chase"
ATTACK = "attack"
HURT  = "hurt"
DEAD  = "dead"

# ─────────────────────────────────────────────
#  GLOBAL ASSET CACHES (Preload once, reuse infinitely)
# ─────────────────────────────────────────────
_FRAME_CACHE = {}
_SLASH_VFX_CACHE = {}


class Enemy(pygame.sprite.Sprite):
    """
    Standalone, lightweight enemy entity.

    Subclass this and implement load_animations() to set:
        self.idle_frames, self.run_frames, self.attack_frames,
        self.hurt_frames, self.death_frames
        (+ their _flipped counterparts)

    Key attributes heroes / Attack_Display expect:
        hitbox_rect, rect, x_pos, y_pos, facing_right
        health, max_health, mana, max_mana, special, max_special
        stunned, frozen, rooted, slowed, silenced
        damage_reduce, damage_increase, damage_return
        immortality_activated, temp_hp, mana_burn_per, mana_burn_flat
        items, enemy (list of targets this enemy wants to hit – populated by campaign)
        take_damage(), is_dead(), take_heal(), take_mana_burn()
    """

    # ── default hitbox size – override in subclass ──
    HITBOX_W = 50
    HITBOX_H = 90

    # ── display size multiplier for animation frames ──
    SPRITE_SCALE = 1.0

    def __init__(self, x: float, y: float, targets: list):
        """
        x, y   – spawn position (midbottom)
        targets – list of Player / hero objects this enemy attacks
        """
        super().__init__()

        # ── Combat interface (required by Attack_Display) ──
        self.x_pos = float(x)
        self.y_pos = float(y)
        self.y_velocity = 0.0
        self.facing_right = True  # face right by default; flipped when chasing

        self.name = "Enemy"

        # ── Stats (set in subclass) ──
        self.max_health = 100.0
        self.health     = self.max_health
        self.max_mana   = 0.0
        self.mana       = 0.0
        self.max_special = 0.0
        self.special    = 0.0
        self.special_active = False

        self.temp_hp    = 0.0
        self.max_temp_hp = 0.0

        # ── Damage modifiers (Attack_Display reads these) ──
        self.damage_reduce   = 0.0
        self.damage_increase = 0.0
        self.damage_return   = 0.0
        self.health_cost     = 0.0
        self.lifesteal       = 0.0
        self.spell_lifesteal = 0.0
        self.spell_damage    = 1.0
        self.crit_chance     = 0.0
        self.crit_damage     = 0.0

        # ── Status effects ──
        self.stunned  = False
        self.frozen   = False
        self.rooted   = False
        self.slowed   = False
        self.silenced = False

        # Internal sets for multi-source CC (mirrors Player approach)
        self._freeze_sources = []
        self._root_sources   = []
        self._slow_sources   = []
        self._silence_sources = []

        self.slow_speed = 0.0

        # ── Immortality (stub so Attack_Display.take_damage path works) ──
        self.immortality_activated = False

        # ── Mana burn stubs ──
        self.mana_burn_per  = [0, 0]
        self.mana_burn_flat = [0, 0]

        # ── Items (empty – enemies don't equip items) ──
        self.items = []

        # ── Targets: who this enemy tries to hit ──
        self.enemy = targets  # list of heroes

        # ── AI ──
        self.speed       = RUNNING_SPEED * 0.6
        self.attack_range = 60
        self.attack_cooldown = 1200  # ms
        self._last_attack_time = 0
        self._ai_state = IDLE

        # ── Physics ──
        self.jumping = False
        self.running = False

        # ── Hitbox and rendering rect ──
        self.hitbox_rect = pygame.Rect(0, 0, self.HITBOX_W, self.HITBOX_H)
        self.rect = pygame.Rect(0, 0, self.HITBOX_W, self.HITBOX_H)
        self.rect.midbottom  = (int(self.x_pos), int(self.y_pos))
        self.hitbox_rect.midbottom = self.rect.midbottom

        # ── Animation frames (populated by subclass) ──
        self.idle_frames          = []
        self.idle_frames_flipped  = []
        self.run_frames           = []
        self.run_frames_flipped   = []
        self.attack_frames        = []
        self.attack_frames_flipped = []
        self.hurt_frames          = []
        self.hurt_frames_flipped  = []
        self.death_frames         = []
        self.death_frames_flipped = []

        # Animation indices
        self._idle_idx   = 0
        self._run_idx    = 0
        self._atk_idx    = 0
        self._hurt_idx   = 0
        self._death_idx  = 0

        # Frame timing
        self._last_frame_time = pygame.time.get_ticks()
        self.animation_speed  = 120  # ms per frame
        self._hurt_timer      = 0    # how long to stay in hurt state
        self._hurt_duration   = 100  # ms

        # Death
        self._death_done = False

        # Floating damage numbers (same structure as Player)
        self.damage_numbers = []
        self.damage_font    = global_vars.get_font(28)
        self._spawn_time    = pygame.time.get_ticks()
        self._last_health   = self.max_health

        # Placeholder image so sprite group never crashes before load_animations()
        self.image = pygame.Surface((self.HITBOX_W, self.HITBOX_H), pygame.SRCALPHA)
        self.image.fill((180, 80, 80, 200))

        # Subclass hook: load sprite frames
        self.load_animations()

        # Set initial image once frames exist
        if self.idle_frames:
            self.image = self.idle_frames[0]

        # Feet-padding offset for ground alignment (subclass overrides)
        self._feet_offset = 0

        # Pre-load slash VFX frames for melee Attack_Display
        self._slash_frames = []
        self._slash_frames_flipped = []
        self._load_slash_frames()
        self._slash_frames = []
        self._slash_frames_flipped = []
        self._load_slash_frames()

    # ─────────────────────────────────────────────
    #  SUBCLASS HOOK
    # ─────────────────────────────────────────────
    def load_animations(self):
        """Override in subclass. Populate frame lists using load_frames() helpers."""
        pass

    # ─────────────────────────────────────────────
    #  FRAME LOADERS  (cached to eliminate spawn freezing)
    # ─────────────────────────────────────────────
    @classmethod
    def load_cached_frames(cls, folder: str, prefix: str, count: int,
                           scale: float = 1.0, flip: bool = False) -> list:
        """Load numbered PNGs from folder once, then serve from RAM cache."""
        cache_key = (folder, prefix, count, scale, flip)
        if cache_key in _FRAME_CACHE:
            return _FRAME_CACHE[cache_key]

        frames = []
        for i in range(1, count + 1):
            path = os.path.join(folder, f"{prefix}{i}.png")
            try:
                img = pygame.image.load(path).convert_alpha()
                if scale != 1.0:
                    w = int(img.get_width()  * scale)
                    h = int(img.get_height() * scale)
                    img = pygame.transform.scale(img, (w, h))
                if flip:
                    img = pygame.transform.flip(img, True, False)
                frames.append(img)
            except FileNotFoundError:
                print(f"[Enemy] Missing frame: {path}")
                break

        _FRAME_CACHE[cache_key] = frames
        return frames

    def load_frames(self, folder: str, prefix: str, count: int,
                    scale: float = 1.0, flip: bool = False) -> list:
        return self.load_cached_frames(folder, prefix, count, scale=scale, flip=flip)

    @classmethod
    def load_cached_frames_path(cls, path_template: str, count: int,
                                scale: float = 1.0, flip: bool = False) -> list:
        """Load frames using a full path template once, then serve from RAM cache."""
        cache_key = (path_template, count, scale, flip)
        if cache_key in _FRAME_CACHE:
            return _FRAME_CACHE[cache_key]

        frames = []
        for i in range(1, count + 1):
            path = path_template.format(i)
            try:
                img = pygame.image.load(path).convert_alpha()
                if scale != 1.0:
                    w = int(img.get_width()  * scale)
                    h = int(img.get_height() * scale)
                    img = pygame.transform.scale(img, (w, h))
                if flip:
                    img = pygame.transform.flip(img, True, False)
                frames.append(img)
            except FileNotFoundError:
                print(f"[Enemy] Missing frame: {path}")
                break

        _FRAME_CACHE[cache_key] = frames
        return frames

    def load_frames_path(self, path_template: str, count: int,
                         scale: float = 1.0, flip: bool = False) -> list:
        return self.load_cached_frames_path(path_template, count, scale=scale, flip=flip)

    def _load_slash_frames(self):
        """Load basic slash VFX frames once, then reuse cached surfaces."""
        global _SLASH_VFX_CACHE
        if 'slash' not in _SLASH_VFX_CACHE:
            slash_folder = os.path.join('assets', 'attacks', 'Basic Attack', '1')
            SLASH_COUNT = 5
            SLASH_SCALE = 2.0
            normal_frames = []
            flipped_frames = []
            for i in range(SLASH_COUNT):
                path = os.path.join(slash_folder, f'tile{i:03d}.png')
                try:
                    img = pygame.image.load(path).convert_alpha()
                    img = pygame.transform.rotozoom(img, 0, SLASH_SCALE)
                    normal_frames.append(img)
                    flipped_frames.append(
                        pygame.transform.flip(img, True, False)
                    )
                except FileNotFoundError:
                    print(f"[Enemy] Slash frame missing: {path}")
            _SLASH_VFX_CACHE['slash'] = (normal_frames, flipped_frames)

        self._slash_frames, self._slash_frames_flipped = _SLASH_VFX_CACHE['slash']

    # ─────────────────────────────────────────────
    #  COMBAT INTERFACE  (Attack_Display calls these)
    # ─────────────────────────────────────────────
    def take_damage(self, damage, add_mana_to_self=False, enemy=None,
                    add_mana_to_enemy=False, mana_multiplier=1):
        if self.is_dead() or self.immortality_activated:
            return

        # Damage modifiers
        if self.damage_reduce > 0:
            damage -= damage * self.damage_reduce
        if self.damage_increase > 0:
            damage += damage * self.damage_increase

        # Damage return (reflect)
        if self.damage_return > 0 and enemy is not None and hasattr(enemy, 'take_damage'):
            enemy.take_damage(damage * self.damage_return)

        # Temp HP absorb first
        if self.temp_hp > 0:
            absorb = min(damage, self.temp_hp)
            self.temp_hp -= absorb
            damage -= absorb

        # Add mana to attacker (e.g. hero gaining mana when striking this enemy)
        if add_mana_to_self and enemy is not None and hasattr(enemy, 'add_mana'):
            enemy.add_mana(damage, mana_mult=mana_multiplier)

        self.health = max(0.0, self.health - damage)
        self._display_damage_number(damage)

        if self.health <= LITERAL_HEALTH_DEAD:
            self._ai_state = DEAD

    def take_heal(self, heal):
        if self.is_dead():
            return
        self.health = min(self.max_health, self.health + heal)

    def take_mana(self, amount, mana_burn=False):
        """Stub – enemies have no mana."""
        pass

    def take_mana_burn(self, enemy, amount, burn_per: int = 0):
        """Stub – enemies have no mana, so we just absorb the call silently."""
        pass

    def take_special(self, amount):
        """Stub – enemies don't use specials."""
        pass

    def add_mana(self, mana, enemy=None, mana_mult=1):
        """Stub."""
        pass

    def is_dead(self) -> bool:
        return self.health <= LITERAL_HEALTH_DEAD

    def can_move(self) -> bool:
        return not (self.is_dead() or self.frozen or self.rooted or self.stunned)

    # ─────────────────────────────────────────────
    #  STATUS EFFECTS
    # ─────────────────────────────────────────────
    def add_movement_status(self, status, source=None, **kwargs):
        """Mirror of Player.add_movement_status – called by Attack_Display CC logic."""
        if status in (1, 'freeze'):
            self.frozen = True
            if source and source not in self._freeze_sources:
                self._freeze_sources.append(source)
        elif status in (2, 'root'):
            self.rooted = True
            if source and source not in self._root_sources:
                self._root_sources.append(source)
        elif status in (3, 'slow'):
            self.slowed = True
            rate = kwargs.get('rate', kwargs.get('slow_rate', 0.5))
            self.slow_speed = self.speed * (1 - rate)
            if source and source not in self._slow_sources:
                self._slow_sources.append(source)
        elif status in (4, 'silence'):
            self.silenced = True
            if source and source not in self._silence_sources:
                self._silence_sources.append(source)

    def movement_status(self, type, source=None, slow_rate=0.5, **kwargs):
        """Compatibility alias for Player.movement_status(type, source, slow_rate)."""
        rate = kwargs.get('rate', slow_rate)
        self.add_movement_status(type, source=source, rate=rate)

    def remove_movement_status(self, status, source=None, **kwargs):
        """Mirror of Player.remove_movement_status."""
        if status in (1, 'freeze'):
            if source in self._freeze_sources:
                self._freeze_sources.remove(source)
            if not self._freeze_sources or source is None:
                self.frozen = False
                if source is None:
                    self._freeze_sources.clear()
        elif status in (2, 'root'):
            if source in self._root_sources:
                self._root_sources.remove(source)
            if not self._root_sources or source is None:
                self.rooted = False
                if source is None:
                    self._root_sources.clear()
        elif status in (3, 'slow'):
            if source in self._slow_sources:
                self._slow_sources.remove(source)
            if not self._slow_sources or source is None:
                self.slowed = False
                self.slow_speed = 0.0
                if source is None:
                    self._slow_sources.clear()
        elif status in (4, 'silence'):
            if source in self._silence_sources:
                self._silence_sources.remove(source)
            if not self._silence_sources or source is None:
                self.silenced = False
                if source is None:
                    self._silence_sources.clear()

    def stun(self, stunned, *args, **kwargs):
        """Called when an attack stuns this enemy."""
        if stunned:
            self.stunned = True
            self.running = False

    # ─────────────────────────────────────────────
    #  AI LOGIC
    # ─────────────────────────────────────────────
    def _get_target(self):
        """Return nearest living target, or None."""
        alive = [t for t in self.enemy if t is not None
                 and hasattr(t, 'is_dead') and not t.is_dead()]
        if not alive:
            return None
        return min(alive, key=lambda t: abs(self.x_pos - t.x_pos))

    def _ai_tick(self):
        """Simple chase-attack AI state machine."""
        if self._ai_state in (DEAD, HURT, ATTACK):
            return

        target = self._get_target()
        if target is None:
            self._ai_state = IDLE
            self.running = False
            return

        dx = target.x_pos - self.x_pos
        dist = abs(dx)
        self.facing_right = dx > 0

        if dist > self.attack_range:
            # Chase
            self._ai_state = CHASE
            self.running = True
            speed = self.slow_speed if self.slowed and self.slow_speed > 0 else self.speed
            if self.can_move():
                self.x_pos += speed if dx > 0 else -speed
        else:
            # Attack
            self.running = False
            now = pygame.time.get_ticks()
            if now - self._last_attack_time >= self.attack_cooldown:
                self._ai_state = ATTACK
                self._atk_idx = 0
                self._last_frame_time = now
                self._last_attack_time = now
                self._spawn_melee_attack(target)
            else:
                self._ai_state = IDLE

    def _spawn_melee_attack(self, target):
        """Spawn a slash Attack_Display for the enemy's melee hit."""
        try:
            from heroes import Attack_Display, attack_display as ad_group
        except ImportError:
            return

        frames = self._slash_frames if self.facing_right else self._slash_frames_flipped
        if not frames:
            # Fallback: deal damage directly if slash frames failed to load
            target.take_damage(self.basic_attack_damage)
            return

        offset_x = int(self.HITBOX_W * 0.9)
        ad_group.add(Attack_Display(
            x=self.rect.centerx + (offset_x if self.facing_right else -offset_x),
            y=self.hitbox_rect.centery,
            frames=frames[:],
            frame_duration=BASIC_FRAME_DURATION,
            repeat_animation=1,
            speed=0,
            dmg=self.basic_attack_damage,
            final_dmg=0,
            who_attacks=self,
            who_attacked=[target],
            moving=True,
            is_basic_attack=True,
        ))

    # ─────────────────────────────────────────────
    #  ANIMATION
    # ─────────────────────────────────────────────
    def _tick_frame(self, frames, idx, loop=True):
        """Advance frame index by animation_speed timing. Returns new index."""
        now = pygame.time.get_ticks()
        if now - self._last_frame_time >= self.animation_speed:
            self._last_frame_time = now
            idx += 1
            if idx >= len(frames):
                idx = 0 if loop else len(frames) - 1
        return idx

    def _set_image(self, frames, idx):
        if frames:
            img = frames[idx]
            # Scale if needed
            if self.SPRITE_SCALE != 1.0:
                w = int(img.get_width()  * self.SPRITE_SCALE)
                h = int(img.get_height() * self.SPRITE_SCALE)
                img = pygame.transform.scale(img, (w, h))
            self.image = img
            # Keep rect centered on sprite (midbottom anchor)
            self.rect = self.image.get_rect(
                midbottom=(int(self.x_pos), int(self.y_pos) + getattr(self, '_feet_offset', 0))
            )

    def _animate(self):
        """Choose animation based on AI state."""
        right = self.facing_right

        if self._ai_state == DEAD:
            frames = self.death_frames if right else self.death_frames_flipped
            if not frames:
                self.kill()
                return
            self._death_idx = self._tick_frame(frames, self._death_idx, loop=False)
            self._set_image(frames, self._death_idx)
            # Once last frame is reached, linger briefly and remove sprite
            if self._death_idx >= len(frames) - 1:
                if not hasattr(self, '_death_finish_time'):
                    self._death_finish_time = pygame.time.get_ticks()
                elif pygame.time.get_ticks() - self._death_finish_time >= 500:
                    self.kill()
            return

        if self._ai_state == HURT:
            frames = self.hurt_frames if right else self.hurt_frames_flipped
            if frames:
                self._hurt_idx = self._tick_frame(frames, self._hurt_idx, loop=False)
                self._set_image(frames, self._hurt_idx)
            # Exit hurt state after duration
            if pygame.time.get_ticks() - self._hurt_timer >= self._hurt_duration:
                self._ai_state = IDLE
            return

        if self._ai_state == ATTACK:
            frames = self.attack_frames if right else self.attack_frames_flipped
            if frames:
                self._atk_idx = self._tick_frame(frames, self._atk_idx, loop=False)
                self._set_image(frames, self._atk_idx)
                if self._atk_idx >= len(frames) - 1:
                    self._ai_state = IDLE
            else:
                self._ai_state = IDLE
            return

        if self.running and (self._ai_state == CHASE):
            frames = self.run_frames if right else self.run_frames_flipped
            if frames:
                self._run_idx = self._tick_frame(frames, self._run_idx)
                self._set_image(frames, self._run_idx)
                return

        # Default: idle
        frames = self.idle_frames if right else self.idle_frames_flipped
        if frames:
            self._idle_idx = self._tick_frame(frames, self._idle_idx)
            self._set_image(frames, self._idle_idx)

    # ─────────────────────────────────────────────
    #  PHYSICS
    # ─────────────────────────────────────────────
    def _physics(self):
        self.y_velocity += DEFAULT_GRAVITY
        self.y_pos += self.y_velocity
        if self.y_pos >= DEFAULT_Y_POS:
            self.y_pos = DEFAULT_Y_POS
            self.y_velocity = 0.0
            self.jumping = False

    def _update_rects(self):
        self.rect.midbottom = (int(self.x_pos), int(self.y_pos))
        self.hitbox_rect.center = (self.rect.centerx,
                                   self.rect.bottom - self.HITBOX_H // 2)

    def _keep_in_bounds(self):
        if self.x_pos < 0:
            self.x_pos = 0.0
        elif self.x_pos > width:
            self.x_pos = float(width)

    # ─────────────────────────────────────────────
    #  HUD ELEMENTS
    # ─────────────────────────────────────────────
    def draw_health_bar(self, surface):
        """Floating mini health bar – same look as heroes."""
        bar_w, bar_h = 50, 6
        ratio = max(0.0, min(1.0, self.health / max(1, self.max_health)))
        bx = self.hitbox_rect.centerx - bar_w // 2
        by = self.hitbox_rect.top - 18
        pygame.draw.rect(surface, black,  (bx, by, bar_w, bar_h))
        pygame.draw.rect(surface, green,  (bx, by, int(bar_w * ratio), bar_h))
        if self.temp_hp > 0:
            ext = int((self.temp_hp / max(1, self.max_health)) * bar_w)
            pygame.draw.rect(surface, gold, (bx + int(bar_w * ratio), by, ext, bar_h))

    def draw_name(self, surface):
        font = global_vars.get_font(14)
        name_surf = font.render(self.name, TEXT_ANTI_ALIASING, white)
        bx = self.hitbox_rect.centerx - name_surf.get_width() // 2
        by = self.hitbox_rect.top - 32
        surface.blit(name_surf, (bx, by))

    def _display_damage_number(self, damage):
        if pygame.time.get_ticks() - self._spawn_time < 50:
            return
        if damage <= 0:
            return
        offset_x = random.randint(-20, 20)
        offset_y = random.randint(40, 80)
        size = max(20, min(50, int(20 + damage * 1.5)))
        font = global_vars.get_font(size)
        self.damage_numbers.append({
            'text': f"{damage:.1f}".rstrip('0').rstrip('.'),
            'x': self.hitbox_rect.centerx + offset_x,
            'y': self.hitbox_rect.top - offset_y,
            'alpha': 255,
            'interval': 30,
            'color': red,
            'font': font,
        })

    def _update_damage_numbers(self, surface):
        for dmg in self.damage_numbers[:]:
            dmg['y'] -= 1
            dmg['alpha'] = max(0, dmg['alpha'] - int(255 / dmg['interval']))
            if dmg['alpha'] <= 0:
                self.damage_numbers.remove(dmg)
                continue
            surf = dmg['font'].render(dmg['text'], TEXT_ANTI_ALIASING, dmg['color'])
            surf.set_alpha(dmg['alpha'])
            surface.blit(surf, (dmg['x'] - surf.get_width() // 2, dmg['y']))

    def draw_hitbox_debug(self, surface):
        pygame.draw.rect(surface, (255, 0, 0), self.hitbox_rect, 2)
        pygame.draw.rect(surface, (0, 200, 255), self.rect, 1)

    # ─────────────────────────────────────────────
    #  MAIN UPDATE (called by pygame sprite group)
    # ─────────────────────────────────────────────
    def update(self):
        # Dead animation (no further logic)
        if self.is_dead() and self._ai_state != DEAD:
            self._ai_state = DEAD
            self._death_idx = 0

        if self._ai_state == DEAD:
            self._animate()
            self._update_rects()
            self._update_damage_numbers(screen)
            return

        # Physics
        self._physics()
        self._keep_in_bounds()

        # AI
        self._ai_tick()

        # Rects
        self._update_rects()

        # Animation
        self._animate()

        # HUD
        self.draw_health_bar(screen)
        self.draw_name(screen)
        self._update_damage_numbers(screen)

        if global_vars.SHOW_HITBOX:
            self.draw_hitbox_debug(screen)

    # ─────────────────────────────────────────────
    #  CONVENIENCE PROPERTY
    # ─────────────────────────────────────────────
    @property
    def basic_attack_damage(self):
        return getattr(self, '_basic_attack_damage', 5.0)

    @basic_attack_damage.setter
    def basic_attack_damage(self, v):
        self._basic_attack_damage = v

    # ─────────────────────────────────────────────
    #  DIFFICULTY SCALING
    # ─────────────────────────────────────────────
    def apply_difficulty(self, hp_mult=1.0, dmg_mult=1.0, speed_mult=1.0, is_elite=False):
        """
        Scale this enemy's stats before it enters the field.
        Call immediately after construction, before adding to a sprite group.

        hp_mult    – multiply max_health (and heal to full)
        dmg_mult   – multiply basic_attack_damage
        speed_mult – multiply movement speed
        is_elite   – if True, draw a coloured tint overlay to distinguish the enemy visually
        """
        self.max_health *= hp_mult
        self.health      = self.max_health
        self._basic_attack_damage *= dmg_mult
        self.speed       *= speed_mult
        self.is_elite    = is_elite
        # Store tint colour for draw_elite_glow(); plain enemies get None
        self._elite_color = (255, 80, 80, 90) if is_elite else None  # red-ish glow

    def draw_elite_glow(self, surface):
        """Draw a coloured overlay on the sprite rect to mark elite enemies."""
        if not getattr(self, '_elite_color', None):
            return
        glow = pygame.Surface(self.rect.size, pygame.SRCALPHA)
        glow.fill(self._elite_color)
        surface.blit(glow, self.hitbox_rect)
        


# ─────────────────────────────────────────────────────────────────────────────
#  CONCRETE ENEMY: CRYSTAL MAULER  (Level 1 – Waterfall Plains)
# ─────────────────────────────────────────────────────────────────────────────
class CrystalMauler(Enemy):
    """
    Heavy crystalline elemental enemy for Level 1.
    Moderate HP, medium speed, slow but hard-hitting melee attacks.

    Assets: assets/characters/others/crystal/
            Elementals_Crystal_Mauler_Free_v1.0/animations/PNG/
    Frame counts: idle=8, run=8, attack=7 (1_atk), death=15
    """

    HITBOX_W = 70
    HITBOX_H = 75

    def __init__(self, x: float, y: float, targets: list):
        super().__init__(x, y, targets)
        self._feet_offset = 2    # ~1px raw padding * 2.05 scale
        self.name = "Crystal Mauler"
        self.max_health        = 40.0
        self.health            = self.max_health
        self.basic_attack_damage = 5.0
        self.speed             = RUNNING_SPEED * 0.55
        self.attack_cooldown   = 1400   # ms
        self.attack_range      = 75
        self.animation_speed   = 110    # ms per frame

    def load_animations(self):
        BASE = os.path.join(
            'assets', 'characters', 'others', 'crystal',
            'Elementals_Crystal_Mauler_Free_v1.0', 'animations', 'PNG'
        )
        SCALE = 2.05  # Correct size to match player scale on screen

        idle_dir   = os.path.join(BASE, 'idle')
        run_dir    = os.path.join(BASE, 'run')
        atk_dir    = os.path.join(BASE, '1_atk')
        death_dir  = os.path.join(BASE, 'death')

        self.idle_frames           = self.load_frames(idle_dir,  'idle_',   8, scale=SCALE)
        self.idle_frames_flipped   = self.load_frames(idle_dir,  'idle_',   8, scale=SCALE, flip=True)
        self.run_frames            = self.load_frames(run_dir,   'run_',    8, scale=SCALE)
        self.run_frames_flipped    = self.load_frames(run_dir,   'run_',    8, scale=SCALE, flip=True)
        self.attack_frames         = self.load_frames(atk_dir,   '1_atk_', 7, scale=SCALE)
        self.attack_frames_flipped = self.load_frames(atk_dir,   '1_atk_', 7, scale=SCALE, flip=True)
        self.death_frames          = self.load_frames(death_dir, 'death_', 15, scale=SCALE)
        self.death_frames_flipped  = self.load_frames(death_dir, 'death_', 15, scale=SCALE, flip=True)

        # No hurt folder exists for this asset – hurt frames stay empty (base class handles it)

        if self.idle_frames:
            self.image = self.idle_frames[0]

    @classmethod
    def preload_frames(cls):
        """Pre-populate the frame cache for this enemy type."""
        dummy = cls.__new__(cls)
        dummy.load_animations()


# ─────────────────────────────────────────────────────────────────────────────
#  CONCRETE ENEMY: GROUND MONK  (Level 2 – Dark Forest)
# ─────────────────────────────────────────────────────────────────────────────
class GroundMonk(Enemy):
    """
    Agile earth-elemental monk for Level 2.
    Lower HP than Crystal Mauler, faster, quicker attack cadence.

    Assets: assets/characters/others/ground/
            Elementals_ground_monk_FREE_v1.3/png/
    Frame counts: idle=6, run=8, attack=6 (1_atk), death=18
    """

    HITBOX_W = 55
    HITBOX_H = 78

    def __init__(self, x: float, y: float, targets: list):
        super().__init__(x, y, targets)
        self._feet_offset = 16   # ~7px raw padding * 2.35 scale
        self.name = "Ground Monk"
        self.max_health        = 30.0
        self.health            = self.max_health
        self.basic_attack_damage = 6.0
        self.speed             = RUNNING_SPEED * 0.70
        self.attack_cooldown   = 1100   # ms
        self.attack_range      = 70
        self.animation_speed   = 100    # ms per frame

    def load_animations(self):
        BASE = os.path.join(
            'assets', 'characters', 'others', 'ground',
            'Elementals_ground_monk_FREE_v1.3', 'png'
        )
        SCALE = 2.35  # Correct size to match player scale on screen

        idle_dir   = os.path.join(BASE, 'idle')
        run_dir    = os.path.join(BASE, 'run')
        atk_dir    = os.path.join(BASE, '1_atk')
        death_dir  = os.path.join(BASE, 'death')

        self.idle_frames           = self.load_frames(idle_dir,  'idle_',   6, scale=SCALE)
        self.idle_frames_flipped   = self.load_frames(idle_dir,  'idle_',   6, scale=SCALE, flip=True)
        self.run_frames            = self.load_frames(run_dir,   'run_',    8, scale=SCALE)
        self.run_frames_flipped    = self.load_frames(run_dir,   'run_',    8, scale=SCALE, flip=True)
        self.attack_frames         = self.load_frames(atk_dir,   '1_atk_', 6, scale=SCALE)
        self.attack_frames_flipped = self.load_frames(atk_dir,   '1_atk_', 6, scale=SCALE, flip=True)
        self.death_frames          = self.load_frames(death_dir, 'death_', 18, scale=SCALE)
        self.death_frames_flipped  = self.load_frames(death_dir, 'death_', 18, scale=SCALE, flip=True)

        # No hurt folder exists for this asset – hurt frames stay empty

        if self.idle_frames:
            self.image = self.idle_frames[0]

    @classmethod
    def preload_frames(cls):
        """Pre-populate the frame cache for this enemy type."""
        dummy = cls.__new__(cls)
        dummy.load_animations()


def preload_enemy_assets():
    """
    Preload all campaign enemy animations and VFX into RAM.
    Call once at the start of campaign mode to eliminate mid-game spawn freezes.
    """
    CrystalMauler.preload_frames()
    GroundMonk.preload_frames()
    dummy = Enemy.__new__(Enemy)
    dummy._load_slash_frames()

