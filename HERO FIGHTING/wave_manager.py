"""
wave_manager.py — Campaign wave spawning, reward delivery, and win detection.

USAGE (inside campaign_game):
    wm = WaveManager(level=level, hero=hero1, screen_width=width, ground_y=DEFAULT_Y_POS)

    # In game loop (not-paused block):
    wm.update()
    wm.draw(screen)
    wm.draw_hud(screen)

    # Win check:
    if wm.is_complete():
        ... show level complete screen ...

    # Wave label for banner:
    wm.wave_label()   → e.g. "Wave 1 / 3"
"""

import pygame
import global_vars
from global_vars import (
    width, height, screen,
    DEFAULT_Y_POS, TEXT_ANTI_ALIASING,
    white, gold, green, red,
)


# ──────────────────────────────────────────────────────────────────────────────
#  REWARD DEFINITIONS
#  Each reward is (id, display_name, description)
#  Applied in order: wave1→reward0, wave2→reward1, etc. (cycles if needed)
# ──────────────────────────────────────────────────────────────────────────────
_REWARDS = [
    ('hp',     'HP Restored',   '+25% Max HP recovered'),
    ('mana',   'Mana Surge',    'Mana filled to 75%'),
    ('shield', 'Crystal Shield', '+15% Max HP as Temp HP'),
    ('damage', 'Power Shard',   '+10% damage for next wave'),
    ('special','Special Charge','Special bar fully charged'),
]

# How long (ms) the reward notification stays on screen
_REWARD_DISPLAY_MS = 2200

# How long (ms) between last enemy death and wave-complete trigger (let death anim breathe)
_WAVE_CLEAR_DELAY_MS = 900


class WaveManager:
    """
    Manages enemy waves for a single campaign level run.

    States:
        'spawning'  – queuing enemies onto the field (staggered)
        'fighting'  – enemies alive, waiting for all to die
        'reward'    – brief pause, showing reward notification
        'complete'  – all waves done
    """

    # Stagger delay between each enemy entry in a wave (ms)
    SPAWN_STAGGER_MS = 500

    def __init__(self, level: int, hero, screen_width: float, ground_y: float):
        self.level      = level
        self.hero       = hero
        self.screen_w   = screen_width
        self.ground_y   = ground_y

        self.waves       = self._build_waves()
        self.total_waves = len(self.waves)
        self.wave_index  = 0          # which wave we're on (0-based)

        self.enemy_group = pygame.sprite.Group()
        self._state      = 'spawning'

        # Staggered spawn queue: list of [trigger_time_ms, Enemy instance]
        self._spawn_queue     = []
        self._wave_clear_time = 0      # when the last enemy died

        # Reward state
        self._reward_id       = None   # e.g. 'hp'
        self._reward_label    = ''
        self._reward_desc     = ''
        self._reward_end_time = 0
        self._damage_boost_active = False  # track temporary +dmg buff

        # Fonts (cached once)
        self._wave_font   = global_vars.get_font(22)
        self._reward_font = global_vars.get_font(34)
        self._desc_font   = global_vars.get_font(18)

        # Pre-cache all enemy animations and VFX into RAM before waves start
        from enemy import preload_enemy_assets
        preload_enemy_assets()

        # Kick off wave 0
        self._begin_wave()

    # ──────────────────────────────────────────────────────────────────────────
    #  WAVE DEFINITIONS
    # ──────────────────────────────────────────────────────────────────────────
    def _build_waves(self) -> list:
        """
        Returns a list of waves. Each wave is a list of enemy dicts:
            { 'cls': EnemyClass, 'x': float, 'hp': float, 'dmg': float,
              'speed': float, 'elite': bool, 'delay': int (optional ms) }
        """
        from enemy import CrystalMauler, GroundMonk
        W = self.screen_w

        if self.level == 1:
            # ── Level 1: Waterfall Plains (5 → 8 → 12 enemies) ────────────────
            return [
                # Wave 1 — Scout Swarm (5 enemies: 3 Maulers, 2 Monks)
                [
                    {'cls': CrystalMauler, 'x': W * 0.70, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 0},
                    {'cls': GroundMonk,    'x': W * 0.85, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 400},
                    {'cls': CrystalMauler, 'x': W * 0.75, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 900},
                    {'cls': GroundMonk,    'x': W * 0.90, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 1400},
                    {'cls': CrystalMauler, 'x': W * 0.80, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 2000},
                ],
                # Wave 2 — Pincer Ambush (8 enemies: 4 Maulers, 4 Monks; both flanks)
                [
                    {'cls': CrystalMauler, 'x': W * 0.70, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 0},
                    {'cls': GroundMonk,    'x': W * 0.80, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 300},
                    {'cls': GroundMonk,    'x': W * 0.08, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 700},   # Left flank
                    {'cls': CrystalMauler, 'x': W * 0.88, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 1100},
                    {'cls': GroundMonk,    'x': W * 0.75, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 1500},
                    {'cls': CrystalMauler, 'x': W * 0.12, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 1900},  # Left flank
                    {'cls': CrystalMauler, 'x': W * 0.92, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 2300},
                    {'cls': GroundMonk,    'x': W * 0.82, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 2700},
                ],
                # Wave 3 — Overwhelming Horde (12 enemies: 6 Maulers, 5 Monks + 1 Elite Mauler)
                [
                    {'cls': CrystalMauler, 'x': W * 0.65, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 0},
                    {'cls': GroundMonk,    'x': W * 0.78, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.05, 'elite': False, 'delay': 300},
                    {'cls': GroundMonk,    'x': W * 0.06, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.05, 'elite': False, 'delay': 600},
                    {'cls': CrystalMauler, 'x': W * 0.85, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 900},
                    {'cls': CrystalMauler, 'x': W * 0.15, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 1300},
                    {'cls': GroundMonk,    'x': W * 0.90, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 1600},
                    {'cls': CrystalMauler, 'x': W * 0.72, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 2000},
                    {'cls': GroundMonk,    'x': W * 0.08, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 2400},
                    {'cls': CrystalMauler, 'x': W * 0.82, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 2800},
                    {'cls': GroundMonk,    'x': W * 0.95, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 3200},
                    {'cls': CrystalMauler, 'x': W * 0.76, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 3600},
                    # Elite Crystal Mauler mini-boss (70 HP, glowing red)
                    {'cls': CrystalMauler, 'x': W * 0.88, 'hp': 1.75, 'dmg': 1.25, 'speed': 1.15, 'elite': True,  'delay': 4200},
                ],
            ]

        elif self.level == 2:
            # ── Level 2: Dark Forest (7 → 11 → 15 enemies) ────────────────────
            return [
                # Wave 1 — Forest Ambush (7 enemies: 4 Monks, 3 Maulers)
                [
                    {'cls': GroundMonk,    'x': W * 0.70, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 0},
                    {'cls': CrystalMauler, 'x': W * 0.82, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 350},
                    {'cls': GroundMonk,    'x': W * 0.10, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.05, 'elite': False, 'delay': 700},
                    {'cls': GroundMonk,    'x': W * 0.88, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 1100},
                    {'cls': CrystalMauler, 'x': W * 0.75, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 1500},
                    {'cls': GroundMonk,    'x': W * 0.05, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 1900},
                    {'cls': CrystalMauler, 'x': W * 0.92, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 2300},
                ],
                # Wave 2 — Relentless Swarm (11 enemies: 6 Monks, 5 Maulers)
                [
                    {'cls': GroundMonk,    'x': W * 0.68, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 0},
                    {'cls': CrystalMauler, 'x': W * 0.80, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 300},
                    {'cls': GroundMonk,    'x': W * 0.08, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 600},
                    {'cls': CrystalMauler, 'x': W * 0.90, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 950},
                    {'cls': GroundMonk,    'x': W * 0.74, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.10, 'elite': False, 'delay': 1300},
                    {'cls': CrystalMauler, 'x': W * 0.14, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 1650},
                    {'cls': GroundMonk,    'x': W * 0.85, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.15, 'elite': False, 'delay': 2000},
                    {'cls': CrystalMauler, 'x': W * 0.94, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 2350},
                    {'cls': GroundMonk,    'x': W * 0.06, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.15, 'elite': False, 'delay': 2700},
                    {'cls': CrystalMauler, 'x': W * 0.78, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.0,  'elite': False, 'delay': 3050},
                    {'cls': GroundMonk,    'x': W * 0.88, 'hp': 1.0, 'dmg': 1.0, 'speed': 1.15, 'elite': False, 'delay': 3400},
                ],
                # Wave 3 — Nightmare Assault (15 enemies: 7 Monks, 6 Maulers + 2 Elites!)
                [
                    {'cls': GroundMonk,    'x': W * 0.65, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 0},
                    {'cls': CrystalMauler, 'x': W * 0.78, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 250},
                    {'cls': GroundMonk,    'x': W * 0.08, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.10, 'elite': False, 'delay': 500},
                    {'cls': CrystalMauler, 'x': W * 0.88, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 750},
                    {'cls': GroundMonk,    'x': W * 0.16, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.15, 'elite': False, 'delay': 1000},
                    {'cls': CrystalMauler, 'x': W * 0.72, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 1250},
                    {'cls': GroundMonk,    'x': W * 0.92, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.15, 'elite': False, 'delay': 1500},
                    {'cls': CrystalMauler, 'x': W * 0.05, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 1800},
                    {'cls': GroundMonk,    'x': W * 0.82, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.15, 'elite': False, 'delay': 2100},
                    {'cls': CrystalMauler, 'x': W * 0.95, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 2400},
                    {'cls': GroundMonk,    'x': W * 0.12, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.20, 'elite': False, 'delay': 2700},
                    {'cls': CrystalMauler, 'x': W * 0.75, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.0,  'elite': False, 'delay': 3000},
                    {'cls': GroundMonk,    'x': W * 0.86, 'hp': 1.0,  'dmg': 1.0,  'speed': 1.20, 'elite': False, 'delay': 3300},
                    # Dual Bosses (Elite Monk + Elite Mauler)
                    {'cls': GroundMonk,    'x': W * 0.08, 'hp': 1.80, 'dmg': 1.30, 'speed': 1.25, 'elite': True,  'delay': 3800},
                    {'cls': CrystalMauler, 'x': W * 0.90, 'hp': 2.00, 'dmg': 1.40, 'speed': 1.15, 'elite': True,  'delay': 4200},
                ],
            ]

        return []  # fallback – empty (no waves)

    # ──────────────────────────────────────────────────────────────────────────
    #  WAVE LIFECYCLE
    # ──────────────────────────────────────────────────────────────────────────
    def _begin_wave(self):
        """Set up the spawn queue for the current wave."""
        if self.wave_index >= self.total_waves:
            self._state = 'complete'
            return

        wave_def  = self.waves[self.wave_index]
        now       = pygame.time.get_ticks()
        self._spawn_queue = []

        for i, edef in enumerate(wave_def):
            e = edef['cls'](x=edef['x'], y=self.ground_y, targets=[self.hero])
            e.apply_difficulty(
                hp_mult    = edef.get('hp', 1.0),
                dmg_mult   = edef.get('dmg', 1.0),
                speed_mult = edef.get('speed', 1.0),
                is_elite   = edef.get('elite', False),
            )
            trigger = now + edef.get('delay', i * self.SPAWN_STAGGER_MS)
            self._spawn_queue.append([trigger, e])

        self._state = 'spawning'

    def _all_enemies_dead(self) -> bool:
        """True when every enemy in the wave is dead or removed (and spawn queue is empty)."""
        if self._spawn_queue:
            return False
        alive = [e for e in self.enemy_group if not e.is_dead()]
        return len(alive) == 0

    def _apply_reward(self, reward_id: str):
        """Apply the mechanical effect of the chosen reward to the hero."""
        h = self.hero
        # Clear any previous temporary damage boost
        if self._damage_boost_active:
            h.damage_increase = max(0.0, getattr(h, 'damage_increase', 0.0) - 0.10)
            self._damage_boost_active = False

        if reward_id == 'hp':
            h.health = min(h.max_health, h.health + h.max_health * 0.25)
        elif reward_id == 'mana':
            h.mana = min(h.max_mana, h.max_mana * 0.75)
        elif reward_id == 'shield':
            h.temp_hp = getattr(h, 'temp_hp', 0.0) + h.max_health * 0.15
        elif reward_id == 'damage':
            h.damage_increase = getattr(h, 'damage_increase', 0.0) + 0.10
            self._damage_boost_active = True
        elif reward_id == 'special':
            if hasattr(h, 'special') and hasattr(h, 'max_special'):
                h.special = h.max_special

    def _trigger_reward(self):
        """Pick the reward for the just-cleared wave and display it."""
        idx = self.wave_index % len(_REWARDS)
        rid, label, desc  = _REWARDS[idx]
        self._reward_id    = rid
        self._reward_label = label
        self._reward_desc  = desc
        self._apply_reward(rid)
        self._reward_end_time = pygame.time.get_ticks() + _REWARD_DISPLAY_MS
        self._state = 'reward'

    # ──────────────────────────────────────────────────────────────────────────
    #  UPDATE  (call once per frame)
    # ──────────────────────────────────────────────────────────────────────────
    def update(self):
        now = pygame.time.get_ticks()

        # ── Drip-feed spawn queue ──────────────────────────────────────────
        if self._spawn_queue:
            ready = [entry for entry in self._spawn_queue if now >= entry[0]]
            for entry in ready:
                _, e = entry
                self.enemy_group.add(e)
                self._spawn_queue.remove(entry)
            # Update hero's enemy list whenever a new enemy enters
            self.hero.enemy = [e for e in self.enemy_group if not e.is_dead()]

        # ── Update living enemies ──────────────────────────────────────────
        self.enemy_group.update()

        # Also keep hero's target list fresh each frame
        self.hero.enemy = [e for e in self.enemy_group if not e.is_dead()]

        # ── State machine ──────────────────────────────────────────────────
        if self._state in ('spawning', 'fighting'):
            # Transition from spawning → fighting once first enemy is on field
            if self._state == 'spawning' and len(self.enemy_group) > 0:
                self._state = 'fighting'

            # Check wave clear (with short delay to let death animations breathe)
            if self._state == 'fighting' and self._all_enemies_dead():
                if self._wave_clear_time == 0:
                    self._wave_clear_time = now   # record time of last death
                elif now - self._wave_clear_time >= _WAVE_CLEAR_DELAY_MS:
                    self._wave_clear_time = 0
                    # Last wave? → complete; otherwise → reward
                    if self.wave_index >= self.total_waves - 1:
                        self._state = 'complete'
                    else:
                        self._trigger_reward()

        elif self._state == 'reward':
            # After reward display time, advance to next wave
            if now >= self._reward_end_time:
                self.wave_index += 1
                self._begin_wave()

    # ──────────────────────────────────────────────────────────────────────────
    #  DRAW
    # ──────────────────────────────────────────────────────────────────────────
    def draw(self, surface):
        """Draw all enemy sprites and their elite glow (if applicable)."""
        self.enemy_group.draw(surface)
        for e in self.enemy_group:
            e.draw_elite_glow(surface)

    def draw_hud(self, surface):
        """Draw wave label and any active reward notification."""
        self._draw_wave_label(surface)
        if self._state == 'reward':
            self._draw_reward_popup(surface)
        if self._state == 'complete':
            self._draw_level_complete(surface)

    def _draw_wave_label(self, surface):
        """Top-center wave counter below the level name."""
        if self._state == 'complete':
            label = "ALL WAVES CLEARED!"
            color = (100, 255, 100)
        elif self._state == 'reward':
            label = f"Wave {self.wave_index + 1} / {self.total_waves}  —  CLEARED!"
            color = gold
        else:
            label = f"Wave {self.wave_index + 1} / {self.total_waves}"
            color = white

        surf = self._wave_font.render(label, TEXT_ANTI_ALIASING, color)
        surface.blit(surf, (width // 2 - surf.get_width() // 2, 82))

    def _draw_reward_popup(self, surface):
        """
        Centred reward notification that fades out naturally by timeout.
        Shows a semi-transparent dark panel + reward name + description.
        """
        now       = pygame.time.get_ticks()
        remaining = self._reward_end_time - now
        progress  = remaining / _REWARD_DISPLAY_MS          # 1.0 → 0.0
        alpha     = int(min(255, progress * 255 * 1.8))     # fade out near end

        # Panel
        panel_w, panel_h = 420, 100
        panel = pygame.Surface((panel_w, panel_h), pygame.SRCALPHA)
        panel.fill((20, 20, 20, int(200 * progress)))
        px = width  // 2 - panel_w // 2
        py = height // 2 - panel_h // 2 - 40
        surface.blit(panel, (px, py))

        # "WAVE CLEARED!" header
        cleared_surf = self._wave_font.render("WAVE CLEARED!", TEXT_ANTI_ALIASING, (100, 255, 120))
        cleared_surf.set_alpha(alpha)
        surface.blit(cleared_surf, (width // 2 - cleared_surf.get_width() // 2, py + 6))

        # Reward name
        r_surf = self._reward_font.render(
            f"+ {self._reward_label}", TEXT_ANTI_ALIASING, gold
        )
        r_surf.set_alpha(alpha)
        surface.blit(r_surf, (width // 2 - r_surf.get_width() // 2, py + 34))

        # Reward description
        d_surf = self._desc_font.render(self._reward_desc, TEXT_ANTI_ALIASING, (200, 200, 200))
        d_surf.set_alpha(alpha)
        surface.blit(d_surf, (width // 2 - d_surf.get_width() // 2, py + 76))

    def _draw_level_complete(self, surface):
        """Large centred LEVEL COMPLETE banner."""
        win_font = global_vars.get_font(58)
        sub_font = global_vars.get_font(22)

        win_surf = win_font.render("LEVEL COMPLETE!", TEXT_ANTI_ALIASING, (100, 255, 100))
        sub_surf = sub_font.render("Press ESC to exit", TEXT_ANTI_ALIASING, (200, 200, 200))

        cx = width  // 2
        cy = height // 2

        # Drop-shadow
        shadow = win_font.render("LEVEL COMPLETE!", TEXT_ANTI_ALIASING, (0, 0, 0))
        surface.blit(shadow, (cx - shadow.get_width() // 2 + 3, cy - shadow.get_height() // 2 + 3))

        surface.blit(win_surf, (cx - win_surf.get_width() // 2, cy - win_surf.get_height() // 2))
        surface.blit(sub_surf, (cx - sub_surf.get_width() // 2, cy + 50))

    # ──────────────────────────────────────────────────────────────────────────
    #  PUBLIC HELPERS
    # ──────────────────────────────────────────────────────────────────────────
    def is_complete(self) -> bool:
        """True when all waves have been cleared."""
        return self._state == 'complete'

    def wave_label(self) -> str:
        """Short label suitable for a HUD banner."""
        if self._state == 'complete':
            return "ALL WAVES CLEARED!"
        return f"Wave {self.wave_index + 1} / {self.total_waves}"
