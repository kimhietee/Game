from path_helper import resource_path
import pygame
from player import Player
from heroes import Attacks, Attack_Display
from sprite_loader import load_attack, load_attack_flipped
import global_vars
from global_vars import (
    DEFAULT_CHAR_SIZE, DEFAULT_GRAVITY, X_POS_SPACING, START_OFFSET_X,
    SPACING_X, SKILL_Y_OFFSET, DEFAULT_X_POS, ICON_WIDTH, ICON_HEIGHT,
    BASIC_FRAME_DURATION, DEFAULT_ANIMATION_SPEED, DEFAULT_BASIC_ATK_DMG_BONUS,
    SPECIAL_DURATION, MAX_SPECIAL, DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    RUNNING_ANIMATION_SPEED, RUNNING_SPEED, DEFAULT_HEALTH_REGENERATION,
    DEFAULT_MANA_REGENERATION, attack_display
)


class _YureiCloneDisplay(Attack_Display):
    """Hunting phantom apparition with lower jumpable hitbox, 1.0s turnaround, and 7.0s expiry explosion."""

    def __init__(self, frames_right, frames_left, direction, burst_frames, burst_dmg, burst_final_dmg, burst_sound, **kwargs):
        init_frames = frames_right if direction >= 0 else frames_left
        super().__init__(frames=init_frames, **kwargs)
        self._frames_right = frames_right
        self._frames_left = frames_left
        self._dir = 1 if direction >= 0 else -1
        self._burst_frames = burst_frames
        self._burst_dmg = burst_dmg
        self._burst_final_dmg = burst_final_dmg
        self._burst_sound = burst_sound
        self._burst_targets = list(self.who_attacked)
        self._lifetime_ms = 7000
        self._spawn_adj_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        self._behind_since_ms = None
        self._exploded = False

    def shift_timers(self, dt: int):
        self._spawn_adj_ms += dt
        if self._behind_since_ms is not None:
            self._behind_since_ms += dt
        super().shift_timers(dt)

    def _pick_homing_target(self):
        alive = [
            e for e in self.who_attacked
            if e is not None and not (hasattr(e, 'is_dead') and e.is_dead())
        ]
        if not alive:
            return None
        pref = getattr(self.who_attacks, 'target', None)
        if pref in alive:
            return pref
        cx = self.rect.centerx
        heroes = [e for e in alive if hasattr(e, 'player_type') or getattr(e, 'is_boss', False) or getattr(e, 'is_elite', False)]
        pool = heroes if heroes else alive
        return min(pool, key=lambda e: abs((e.hitbox_rect.centerx if hasattr(e, 'hitbox_rect') else e.rect.centerx) - cx))

    def _flip_direction(self, now_adj):
        self._dir *= -1
        self.frames = self._frames_right if self._dir > 0 else self._frames_left
        if self.frames:
            self.frame_index %= len(self.frames)
        self._behind_since_ms = None

    def update(self):
        now_adj = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        if not self._exploded and (now_adj - self._spawn_adj_ms >= self._lifetime_ms):
            self._exploded = True
            burst = Attack_Display(
                x=self.rect.centerx,
                y=self.rect.centery,
                frames=self._burst_frames,
                frame_duration=100,  # 15 frames * 100ms = 1.5s freeze
                repeat_animation=1,
                speed=0,
                dmg=self._burst_dmg,
                final_dmg=self._burst_final_dmg,
                who_attacks=self.who_attacks,
                who_attacked=list(self.who_attacked),
                moving=False,
                sound=(True, self._burst_sound, None, None),
                delay=(False, 0),
                stop_movement=(True, 1, 2),
            )
            for attr in ('_source_skill_icon', '_source_skill_name', '_source_hero_name', '_source_is_special', '_source_skill_idx'):
                if hasattr(self, attr):
                    setattr(burst, attr, getattr(self, attr))
            attack_display.add(burst)
            self.kill()
            return

        live_spd = max(0.5, float(getattr(self.who_attacks, 'speed', 2.31)))
        self.speed = live_spd if self._dir > 0 else -live_spd

        left_b = getattr(self.who_attacks, 'limit_movement_left', 0) + 15
        right_b = getattr(self.who_attacks, 'limit_movement_right', 1280) - 15
        if (self._dir < 0 and self.rect.centerx <= left_b) or (self._dir > 0 and self.rect.centerx >= right_b):
            self._flip_direction(now_adj)
        else:
            target = self._pick_homing_target()
            if target is not None:
                tx = target.hitbox_rect.centerx if hasattr(target, 'hitbox_rect') else target.rect.centerx
                behind = (tx < self.rect.centerx and self._dir > 0) or (tx > self.rect.centerx and self._dir < 0)
                if behind:
                    if self._behind_since_ms is None:
                        self._behind_since_ms = now_adj
                    elif now_adj - self._behind_since_ms >= 1000:
                        self._flip_direction(now_adj)
                else:
                    self._behind_since_ms = None
            else:
                self._behind_since_ms = None

        super().update()


class _YureiSpiritLine(pygame.sprite.Sprite):
    """Fast expanding/retracting line beam that freezes first Hero/Boss or falls back to nearest hit minion."""

    def __init__(self, who_attacks, who_attacked, facing_right, atk3_frames, frame_duration, dmg, final_dmg, sound, skill_icon=None, skill_name="Banshee's Wail", is_special=False):
        super().__init__()
        self.who_attacks = who_attacks
        if isinstance(who_attacked, list):
            self.who_attacked = who_attacked.copy()
        else:
            self.who_attacked = [who_attacked] if who_attacked is not None else []
        self.delay = (False, 0)
        self.status_effect = None
        self._source_skill_icon = skill_icon
        self._source_skill_name = skill_name
        self._source_hero_name = 'Yurei'
        self._source_is_special = bool(is_special)
        self._source_skill_idx = 2

        self.dir_sign = 1 if facing_right else -1
        self.origin_x = float(who_attacks.rect.centerx)
        self.origin_y = float(who_attacks.rect.centery)
        self.border_x = float(getattr(who_attacks, 'limit_movement_right', 1280) - 20) if facing_right else float(getattr(who_attacks, 'limit_movement_left', 0) + 20)
        self.tip_x = self.origin_x
        self._phase = 'expand'
        self._startup_ms = 180
        self._cast_adj_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        self._hit_non_heroes = []

        self.atk3_frames = atk3_frames
        self.frame_duration = frame_duration
        self.dmg = dmg
        self.final_dmg = final_dmg
        self.sound = sound

        self.image = pygame.Surface((1, 1), pygame.SRCALPHA)
        self.rect = self.image.get_rect(center=(int(self.origin_x), int(self.origin_y)))

    def add_target(self, target):
        if target is not None and target not in self.who_attacked:
            self.who_attacked.append(target)

    def kill_self(self):
        self.kill()

    def shift_timers(self, dt: int):
        self._cast_adj_ms += dt

    def _spawn_eye(self, target):
        eye = Attack_Display(
            x=target.rect.centerx,
            y=target.rect.centery + 40,
            frames=self.atk3_frames,
            frame_duration=self.frame_duration,
            repeat_animation=1,
            dmg=self.dmg,
            final_dmg=self.final_dmg,
            who_attacks=self.who_attacks,
            who_attacked=list(self.who_attacked),
            sound=(True, self.sound, None, None),
            stop_movement=(True, 1, 2),
        )
        eye._source_skill_icon = self._source_skill_icon
        eye._source_skill_name = self._source_skill_name
        eye._source_hero_name = self._source_hero_name
        eye._source_is_special = self._source_is_special
        eye._source_skill_idx = self._source_skill_idx
        attack_display.add(eye)

    def _redraw_beam(self):
        min_x = min(self.origin_x, self.tip_x)
        max_x = max(self.origin_x, self.tip_x)
        w = max(8, int(max_x - min_x) + 24)
        h = 24
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        start_px = int(self.origin_x - min_x + 12)
        tip_px = int(self.tip_x - min_x + 12)
        cy = h // 2
        pygame.draw.line(surf, (175, 40, 195, 175), (start_px, cy), (tip_px, cy), 8)
        pygame.draw.line(surf, (255, 115, 155, 240), (start_px, cy), (tip_px, cy), 3)
        pygame.draw.circle(surf, (255, 185, 210, 250), (tip_px, cy), 6)
        self.image = surf
        self.rect = surf.get_rect(center=(int((min_x + max_x) / 2), int(self.origin_y)))

    def update(self):
        now_adj = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        if now_adj - self._cast_adj_ms < self._startup_ms:
            return

        prev_x = self.tip_x
        if self._phase == 'expand':
            self.tip_x += self.dir_sign * 38.0
            if (self.dir_sign > 0 and self.tip_x >= self.border_x) or (self.dir_sign < 0 and self.tip_x <= self.border_x):
                self.tip_x = self.border_x
                self._phase = 'retract'
        else:
            self.tip_x -= self.dir_sign * 55.0

        sx1 = int(min(prev_x, self.tip_x) - 14)
        sx2 = int(max(prev_x, self.tip_x) + 14)
        sweep_rect = pygame.Rect(sx1, int(self.origin_y - 14), max(28, sx2 - sx1), 28)

        for e in list(self.who_attacked):
            if e is None or (hasattr(e, 'is_dead') and e.is_dead()):
                continue
            if hasattr(e, 'is_cc_immune') and e.is_cc_immune():
                continue
            hb = e.hitbox_rect if hasattr(e, 'hitbox_rect') else e.rect
            if not sweep_rect.colliderect(hb):
                continue
            is_priority = hasattr(e, 'player_type') or getattr(e, 'is_boss', False) or getattr(e, 'is_elite', False)
            if is_priority:
                self._spawn_eye(e)
                self.kill()
                return
            if e not in self._hit_non_heroes:
                self._hit_non_heroes.append(e)

        if self._phase == 'retract':
            done = (self.dir_sign > 0 and self.tip_x <= self.origin_x) or (self.dir_sign < 0 and self.tip_x >= self.origin_x)
            if done:
                alive_non_heroes = [e for e in self._hit_non_heroes if e is not None and not (hasattr(e, 'is_dead') and e.is_dead())]
                if alive_non_heroes:
                    nearest = min(alive_non_heroes, key=lambda e: abs(e.rect.centerx - self.origin_x))
                    self._spawn_eye(nearest)
                self.kill()
                return

        self._redraw_beam()


class Yurei(Player):
    # Class-level attribute for hero display data (used by player_selector hover tooltip)
    HERO_DISPLAY_DATA = {
        "str": 37,
        "int": 40,
        "agi": 33,
        "base_atk": 1.8,
        "atk_time": 1500,
        "atk_spd_mod": 0.55,
        "atk_spd": 100,
        "hp_regen": 0.0,
        "mana_regen": 5.7,
        "move_speed": 2.31,
    }

    def __init__(self, player_type, enemy):
        super().__init__(player_type, enemy)
        # ----- Core -----
        self.player_type = player_type  # 1 for player 1, 2 for player 2
        self.name = "Yurei"
        self.hitbox_rect = pygame.Rect(0, 0, 45, 90)
        self.x = 50
        self.y = 50
        self.width = 200
        self.height = 20

        # ----- Hero Specifications -----
        # Stats
        self.strength = 37
        self.intelligence = 40
        self.agility = 33

        self.base_health_regen = 0.0
        self.base_mana_regen = 5.7
        self.base_attack_damage = 1.8

        self.base_attack_speed = 100
        self.base_attack_time = 1500

        self.base_animation_speed = 120
        self.min_animation_speed = 70
        self.attack_speed_modifier = 0.55

        # Costs & Cooldowns (Trait: 15% cooldown reduction on base skills)
        self.atk1_mana_cost = 50
        self.atk2_mana_cost = 70
        self.atk3_mana_cost = 110
        self.sp_mana_cost = 120
        self.sp_atk1_mana_cost = 80

        cooldown_reduction = 1 - 0.15
        self.atk1_cooldown = int((9000 + 2000) * cooldown_reduction)
        self.atk2_cooldown = int((12000 + 2000) * cooldown_reduction)
        self.atk3_cooldown = int((20000 + 3000) * cooldown_reduction)
        self.sp_cooldown = int(24000 * cooldown_reduction)
        self.sp_atk1_cooldown = int((15000 + 2000) * cooldown_reduction)

        # Skill Durations & State Flags
        self.invisible = False
        self.invisible_duration = 0
        self.casting_invisible = False
        self._invi_pause_aware = True
        self._invi_vulnerable_until = 0
        self._invisible_is_special = False
        self._invisible_max_s = 5.0

        # Damage Setup
        self.atk1_damage = (19 / 20, 0)
        self.atk2_damage = (14 / 15, 6)
        self.atk3_damage = (30 / 30, 0)
        self.sp_damage = (0, 0)
        self.sp_atk2_damage_2nd = (29 / 20, 0)  # For Skill 1 special mode

        # ----- Assets -----
        # Sound Effects
        self.atk1_sound = self.load_sound(resource_path('assets/sound effects/wanderer_magician/shine-8-268901 1.mp3'), 0.8)
        self.atk2_sound = self.load_sound(resource_path('assets/sound effects/wanderer_magician/wind-chimes-2-199848 2.mp3'), 0.8)
        self.atk3_sound = self.load_sound(resource_path('assets/sound effects/wanderer_magician/elemental-magic-spell-impact-outgoing-228342 3.mp3'), 0.8)
        self.sp_sound = self.load_sound(resource_path('assets/sound effects/wanderer_magician/Rasengan Sound Effect 4.mp3'), 0.7)

        # Skill Icons
        skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\magic-summon-circle-purple-magic-footage-162703660_iconl.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\person-fade-away-green-fog-260nw-2585215663.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\a.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\dark-silhouette-woman-windblown-hair-her-form-dissolving-chaotic-cloud-black-dust-dissolves-violently-particles-393542673.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\aa.jpg'), (ICON_WIDTH, ICON_HEIGHT))

        special_skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\magic-summon-circle-purple-magic-footage-162703660_iconl.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\person-fade-away-green-fog-260nw-2585215663.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\a.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\onre\dark-silhouette-woman-windblown-hair-her-form-dissolving-chaotic-cloud-black-dust-dissolves-violently-particles-393542673.jpg'), (ICON_WIDTH, ICON_HEIGHT))

        # Attack Frames
        self.atk1 = load_attack(
            filepath=resource_path(r"assets\attacks\Onre\atk1\322.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=1.4,
            rotation=0,
        )
        self.atk1_sp = load_attack(
            filepath=resource_path(r"assets\attacks\Onre\atk1\322.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=2.4,
            rotation=0,
        )
        self.atk2 = load_attack(
            filepath=resource_path(r"assets\attacks\Onre\atk2\326.PNG"),
            frame_width=100,
            frame_height=100,
            rows=3,
            columns=5,
            scale=1.2,
            rotation=0,
        )
        self.atk3 = load_attack(
            filepath=resource_path(r"assets\attacks\Onre\atk3\093.PNG"),
            frame_width=100,
            frame_height=100,
            rows=6,
            columns=5,
            scale=0.5,
            rotation=0,
        )

        # Character Frames
        blank_frame = pygame.image.load(resource_path(r'assets\characters\empty_frame.png')).convert_alpha()

        self.player_jump = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Flight.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_jump_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Flight.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_idle = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Idle.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_idle_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Idle.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_run = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Run.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_run_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Run.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk1 = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Attack_2.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=4,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk1_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Attack_2.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=4,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk3 = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Scream.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk3_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Scream.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_sp = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_sp_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_sp.append(blank_frame)
        self.player_sp_flipped.append(blank_frame)

        self.player_death = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_death_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=128,
            frame_height=128,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_death.append(blank_frame)
        self.player_death_flipped.append(blank_frame)

        # Player Image and Rect
        self.image = self.player_idle[self.player_idle_index]
        self.rect = self.image.get_rect(midbottom=(self.x_pos, self.y_pos))

        # ----- Application -----
        self.max_health = self.strength * self.str_mult
        self.max_mana = self.intelligence * self.int_mult
        self.health = self.max_health
        self.mana = self.max_mana

        self.health_regen = self.calculate_regen(self.base_health_regen, self.hp_regen_per_str, self.strength)
        self.last_health_regen = self.health_regen
        self.mana_regen = self.calculate_regen(self.base_mana_regen, self.mana_regen_per_int, self.intelligence)
        self.basic_attack_damage = self.calculate_regen(self.base_attack_damage, self.agi_mult, self.agility, basic_attack=True)

        self.attack_speed = self.calculate_effective_as()
        self.basic_attack_cooldown = self.calculate_basic_attack_interval()
        self.basic_attack_animation_speed = self.calculate_attack_animation_speed()

        self.speed = RUNNING_SPEED * 1.05  # speed_modifier: 0.05
        self.default_speed = self.speed

        self.hp_regen_rate = DEFAULT_HEALTH_REGENERATION
        self.mana_regen_rate = DEFAULT_MANA_REGENERATION

        self.white_health_p1 = self.health
        self.white_mana_p1 = self.mana
        self.white_health_p2 = self.health
        self.white_mana_p2 = self.mana

        self.setup_skill_icon_rects(
            skill_icons=[skill_1_icon, skill_2_icon, skill_3_icon, skill_4_icon],
            special_icon=special_icon,
            special_skill_icons=[special_skill_1_icon, special_skill_2_icon, special_skill_3_icon, special_skill_4_icon],
            x_pos_spacing=X_POS_SPACING,
            start_offset_x=START_OFFSET_X,
            spacing_x=SPACING_X,
            skill_y_offset=SKILL_Y_OFFSET,
            default_x_pos=DEFAULT_X_POS,
        )

        self.mana_cost_list = [
            self.atk1_mana_cost,
            self.atk2_mana_cost,
            self.atk3_mana_cost,
            self.sp_mana_cost,
        ]
        self.special_mana_cost_list = [
            self.sp_atk1_mana_cost,
            self.atk2_mana_cost,
            self.atk3_mana_cost,
            self.sp_mana_cost,
        ]
        self.lowest_mana_cost = self.mana_cost_list[0]

        # ----- Basic Skills -----
        self.attacks = [
            Attacks(
                skill_rect=self.skill_1_rect, skill_img=skill_1_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[0], cooldown=self.atk1_cooldown,
                damage=[19, 0],
                skill_name='Cursed Seal',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': ['2.0s', 'white']},
                skill_desc='Summons a cursed seal beneath Yurei,@dealing damage and rooting enemies.@- Root duration: 2.0s'
            ),
            Attacks(
                skill_rect=self.skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[14, 6],
                skill_name='Phantom Apparition',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': ['1.5s', 'white']},
                skill_desc='Sends a ghostly decoy that hunts for 7.0s,@reverses 1.0s if passed, and explodes in a@1.5s freeze burst on contact or expiry.'
            ),
            Attacks(
                skill_rect=self.skill_3_rect, skill_img=skill_3_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[30, 0],
                skill_name="Banshee's Wail",
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': ['2.0s', 'white']},
                skill_desc="Fires a sweeping spirit line across the lane@that pierces to strike a hero (or nearest hit@non-hero on retract), freezing for 2.0s."
            ),
            Attacks(
                skill_rect=self.skill_4_rect, skill_img=skill_4_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[3], cooldown=self.sp_cooldown,
                skill_name='Spectral Veil',
                skill_stats={'Lv': [1, 'blueviolet'], 'Type': ['Stealth', 'white'], 'Invulnerability': ['True', 'green'], 'Duration': ['5.0s', 'white']},
                skill_desc='Vanishes for 5.0s while immune to damage.@Basic attacks keep stealth but expose you@briefly; casting a skill or taking damage breaks it.'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon2, hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs a spectral melee strike.'
            ),
            Attacks(
                skill_rect=self.special_rect, skill_img=special_icon, mana=0, mana_cost=0, special_skill=True, cooldown=0,
                skill_name='Activate Special',
                skill_stats={'Type': ['Special', 'white'], 'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS - 1) * 100, 1)}%', 'green'], 'Move Speed': ['+ 15%', 'green'], 'Duration': ['20s', 'white']},
                skill_desc='Empowers spectral abilities and grants@bonus attack damage and movement speed.@Trait: 15% cooldown reduction on base skills.@Invisibility persists while moving and casting.'
            ),
        ]

        # ----- Special Skills -----
        self.attacks_special = [
            Attacks(
                skill_rect=self.special_skill_1_rect, skill_img=special_skill_1_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[0], cooldown=self.sp_atk1_cooldown,
                damage=[29, 0],
                skill_name='Abyssal Seal',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': ['2.5s', 'white']},
                skill_desc='Summons an enlarged cursed seal dealing@higher damage and rooting nearby enemies.@- Root duration: 2.5s'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect, skill_img=special_skill_2_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[14, 6],
                skill_name='Twin Apparitions',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': ['1.5s', 'white']},
                skill_desc='Sends decoys forward and backward for 7.0s@that reverse 1.0s if passed, exploding in@1.5s freeze bursts on contact or expiry.'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect, skill_img=special_skill_3_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[30 * 1.4, 0],
                skill_name='Soul Shatter',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': ['2.4s', 'white']},
                skill_desc="Sweeps an amplified spirit line across the@lane dealing 1.4x damage and freezing for 2.4s.@Targets heroes first, or nearest hit unit."
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect, skill_img=special_skill_4_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[3], cooldown=self.sp_cooldown,
                damage=[14 * 1.35, 6],
                skill_name='Haunting Vanish',
                skill_stats={'Lv': [2, 'magenta'], 'Invulnerability': ['True', 'green'], 'Damage': [0, 'red'], 'Duration': ['5.0s', 'white']},
                skill_desc='Vanishes for 5.0s and releases a haunting@apparition (7.0s hunt, 1.5s freeze on hit/expiry).@Skills or damage while attacking break stealth.'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon2, hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs an empowered spectral melee strike.'
            ),
        ]

        # Define which skills have i-frames (invulnerability)
        self.skill_iframes_config = {
            'attacking1': False,
            'attacking2': False,
            'attacking3': False,
            'sp_attacking': False,
        }

    def atk1_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_atk1_index, anim_active = self.animate(self.player_atk1, self.player_atk1_index, loop=False)
        else:
            self.player_atk1_index_flipped, anim_active = self.animate(self.player_atk1_flipped, self.player_atk1_index_flipped, loop=False)

        self.last_atk_time -= animation_speed

        if not anim_active:
            keep_atk1 = self._reconcile_p2_attack_flag(False, '_host_attacking1')
            keep_basic = self._reconcile_p2_attack_flag(False, '_host_basic_attacking')
            self.attacking1 = keep_atk1
            self.basic_attacking = keep_basic  # Only matters if this was a basic attack
            if not (keep_atk1 or keep_basic):
                self.player_atk1_index = 0
                self.player_atk1_index_flipped = 0

    def _now_ms(self):
        return pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)

    def _break_invisibility(self):
        if not self.invisible and not self.sp_attacking:
            return
        self.invisible = False
        self.casting_invisible = False
        self.invisible_duration = 0
        self._invi_vulnerable_until = 0
        self.sp_attacking = False
        self.player_sp_index = 0
        self.player_sp_index_flipped = 0

    def is_invulnerable(self) -> bool:
        if super().is_invulnerable():
            return True
        if self.invisible and self._now_ms() >= getattr(self, '_invi_vulnerable_until', 0):
            return True
        return False

    def is_cc_immune(self) -> bool:
        if super().is_cc_immune():
            return True
        if self.invisible and self._now_ms() >= getattr(self, '_invi_vulnerable_until', 0):
            return True
        return False

    def animate_invi(self, frames, index, loop=True, invisible=False):
        current_time = pygame.time.get_ticks()
        now_adj = self._now_ms()
        if invisible and index >= len(frames):
            self.casting_invisible = False
            self.image = frames[-1]
            if now_adj >= self.invisible_duration:
                self.invisible = False
                self._invi_vulnerable_until = 0
                return len(frames) - 1, len(frames) - 1, False
            return index, index, True

        frame_duration = self.default_animation_speed if not self.basic_attacking else self.basic_attack_animation_speed
        if current_time - self.last_atk_time > frame_duration:
            self.last_atk_time = current_time
            if invisible:
                if index < len(frames):
                    self.image = frames[int(index)]
                    index += 1
            else:
                self.image = frames[int(index)]
                index += 1
            if index >= len(frames):
                self.casting_invisible = False if invisible else None
                if loop:
                    index = 0
                else:
                    if invisible:
                        self.image = frames[-1]
                        if now_adj >= self.invisible_duration:
                            self.invisible = False
                            self._invi_vulnerable_until = 0
                            index = len(frames) - 1
                            return index, index, False
                    else:
                        index = len(frames) - 1
                        return index, False

        if invisible:
            return index, index, True
        return index, True

    def sp_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_sp_index, self.player_sp_index_flipped, self.sp_attacking = self.animate_invi(
                self.player_sp, self.player_sp_index, loop=False, invisible=True
            )
        else:
            self.player_sp_index_flipped, self.player_sp_index, self.sp_attacking = self.animate_invi(
                self.player_sp_flipped, self.player_sp_index_flipped, loop=False, invisible=True
            )

        self.last_atk_time -= animation_speed

    def take_damage(self, damage, add_mana_to_self=False, enemy:object=None, add_mana_to_enemy=False, mana_multiplier=1, is_basic_attack=False, damage_source='other'):
        now_adj = self._now_ms()
        if self.invisible and now_adj >= getattr(self, '_invi_vulnerable_until', 0):
            return 0.0
        if super().is_invulnerable():
            return 0.0
        if self.invisible and damage is not None and damage > 0:
            self._break_invisibility()
        return super().take_damage(
            damage,
            add_mana_to_self=add_mana_to_self,
            enemy=enemy,
            add_mana_to_enemy=add_mana_to_enemy,
            mana_multiplier=mana_multiplier,
            is_basic_attack=is_basic_attack,
            damage_source=damage_source,
        )

    def is_busy_attacking(self):
        """Override to allow movement when invisible, even if sp_attacking.

        Cannot move while casting invisible, if done, can move.
        """
        return (self.attacking1 or self.attacking2 or self.attacking3 or self.basic_attacking) or (self.sp_attacking and self.casting_invisible)

    def input(self, hotkey1, hotkey2, hotkey3, hotkey4, right_hotkey, left_hotkey, jump_hotkey, basic_hotkey, special_hotkey):
        """Processes player input each frame, handling movement and skill casting based on state."""
        self.keys = pygame.key.get_pressed()
        current_time = pygame.time.get_ticks()

        if self.is_dead() or self.stunned or getattr(self, 'reviving', False):
            self.running = False
            return

        # ---------- Moving ----------
        if self.can_move():
            self.player_movement(
                right_hotkey, left_hotkey, jump_hotkey, current_time,
                speed_modifier=0,
                special_active_speed=0.15,
                jump_force=self.jump_force,
                jump_force_modifier=0
            )

        # ---------- Casting ----------
        if self.is_frozen():
            return

        if self.is_silenced():
            hotkey1 = hotkey2 = hotkey3 = hotkey4 = special_hotkey = False
            if not basic_hotkey:
                return

        if self.is_pressing(hotkey1) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 0):
                    self._break_invisibility()
                    attack_display.add(Attack_Display(
                        x=self.rect.centerx,
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.atk1,
                        frame_duration=100,  # 2 seconds, 20 frames
                        repeat_animation=1,
                        speed=0,
                        dmg=self.atk1_damage[0],
                        final_dmg=self.atk1_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk1_sound, None, None),
                        stop_movement=(True, 2, 2),
                        delay=(True, 100),
                    ))
                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    self._break_invisibility()
                    attack_display.add(Attack_Display(
                        x=self.rect.centerx,
                        y=self.attack_position(self.rect, 'y', -30, False),
                        frames=self.atk1_sp,
                        frame_duration=125,  # 2.5 seconds, 20 frames
                        repeat_animation=1,
                        speed=0,
                        dmg=self.sp_atk2_damage_2nd[0],
                        final_dmg=self.sp_atk2_damage_2nd[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk1_sound, None, None),
                        stop_movement=(True, 2, 2),
                        delay=(True, 100),
                    ))
                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    self._break_invisibility()
                    attack_display.add(_YureiCloneDisplay(
                        frames_right=self.player_run,
                        frames_left=self.player_run_flipped,
                        direction=1 if self.facing_right else -1,
                        burst_frames=self.atk2,
                        burst_dmg=self.atk2_damage[0],
                        burst_final_dmg=self.atk2_damage[1],
                        burst_sound=self.atk2_sound,
                        x=self.rect.centerx,
                        y=self.rect.centery,
                        frame_duration=DEFAULT_ANIMATION_SPEED,
                        repeat_animation=999,
                        speed=self.directional_speed(self.speed),
                        moving=True,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk2_sound, None, None),
                        kill_collide=True,
                        hitbox_scale_x=0.3,
                        hitbox_scale_y=0.45,
                        hitbox_offset_y=150,
                        spawn_attack={
                            'use_attack_onhit_pos': True,
                            'attack_kwargs': {
                                'frames': self.atk2,
                                'frame_duration': 100,  # freeze for 1.5s (15 frames)
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': self.atk2_damage[0],
                                'final_dmg': self.atk2_damage[1],
                                'who_attacks': self,
                                'moving': False,
                                'sound': (True, self.atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (True, 1, 2),
                            }
                        }
                    ))
                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.running = False

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    self._break_invisibility()
                    for go_right in [self.facing_right, not self.facing_right]:
                        attack_display.add(_YureiCloneDisplay(
                            frames_right=self.player_run,
                            frames_left=self.player_run_flipped,
                            direction=1 if go_right else -1,
                            burst_frames=self.atk2,
                            burst_dmg=self.atk2_damage[0],
                            burst_final_dmg=self.atk2_damage[1],
                            burst_sound=self.atk2_sound,
                            x=self.rect.centerx,
                            y=self.rect.centery,
                            frame_duration=DEFAULT_ANIMATION_SPEED,
                            repeat_animation=999,
                            speed=self.speed if go_right else -self.speed,
                            moving=True,
                            dmg=0,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True, self.atk2_sound, None, None),
                            kill_collide=True,
                            hitbox_scale_x=0.3,
                            hitbox_scale_y=0.45,
                            hitbox_offset_y=150,
                            spawn_attack={
                                'use_attack_onhit_pos': True,
                                'attack_kwargs': {
                                    'frames': self.atk2,
                                    'frame_duration': 100,  # freeze for 1.5s (15 frames)
                                    'repeat_animation': 1,
                                    'speed': 0,
                                    'dmg': self.atk2_damage[0],
                                    'final_dmg': self.atk2_damage[1],
                                    'who_attacks': self,
                                    'moving': False,
                                    'sound': (True, self.atk2_sound, None, None),
                                    'delay': (False, 0),
                                    'stop_movement': (True, 1, 2),
                                }
                            }
                        ))
                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.running = False

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    self._break_invisibility()
                    sk3 = self.attacks[2]
                    attack_display.add(_YureiSpiritLine(
                        who_attacks=self,
                        who_attacked=self.enemy,
                        facing_right=self.facing_right,
                        atk3_frames=self.atk3,
                        frame_duration=2000.0 / 30.0,  # 2.0s freeze
                        dmg=self.atk3_damage[0],
                        final_dmg=self.atk3_damage[1],
                        sound=self.atk3_sound,
                        skill_icon=getattr(sk3, 'skill_img', None),
                        skill_name=getattr(sk3, 'skill_name', "Banshee's Wail"),
                        is_special=False,
                    ))
                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    self._break_invisibility()
                    sk3 = self.attacks_special[2]
                    attack_display.add(_YureiSpiritLine(
                        who_attacks=self,
                        who_attacked=self.enemy,
                        facing_right=self.facing_right,
                        atk3_frames=self.atk3,
                        frame_duration=2400.0 / 30.0,  # 2.4s freeze
                        dmg=self.atk3_damage[0] * 1.4,
                        final_dmg=self.atk3_damage[1] * 1.4,
                        sound=self.atk3_sound,
                        skill_icon=getattr(sk3, 'skill_img', None),
                        skill_name=getattr(sk3, 'skill_name', 'Soul Shatter'),
                        is_special=True,
                    ))
                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking() and not self.sp_attacking:
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    self.sp_sound.play()
                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

                    vanish_ms = max(0, (len(self.player_sp) - 1) * int(self.default_animation_speed))
                    self.invisible = True
                    self.invisible_duration = self._now_ms() + vanish_ms + 5000
                    self.casting_invisible = True
                    self._invi_vulnerable_until = 0
                    self._invisible_is_special = False
                    self._invisible_max_s = (vanish_ms + 5000) / 1000.0

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    attack_display.add(_YureiCloneDisplay(
                        frames_right=self.player_run,
                        frames_left=self.player_run_flipped,
                        direction=1 if self.facing_right else -1,
                        burst_frames=self.atk2,
                        burst_dmg=self.atk2_damage[0] * 1.35,
                        burst_final_dmg=self.atk2_damage[1],
                        burst_sound=self.atk2_sound,
                        x=self.rect.centerx,
                        y=self.rect.centery,
                        frame_duration=DEFAULT_ANIMATION_SPEED,
                        repeat_animation=999,
                        speed=self.directional_speed(self.speed),
                        moving=True,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk2_sound, None, None),
                        kill_collide=True,
                        hitbox_scale_x=0.3,
                        hitbox_scale_y=0.45,
                        hitbox_offset_y=150,
                        spawn_attack={
                            'use_attack_onhit_pos': True,
                            'attack_kwargs': {
                                'frames': self.atk2,
                                'frame_duration': 100,  # freeze for 1.5s (15 frames)
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': self.atk2_damage[0] * 1.35,
                                'final_dmg': self.atk2_damage[1],
                                'who_attacks': self,
                                'moving': False,
                                'sound': (True, self.atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (True, 1, 2),
                            }
                        }
                    ))
                    self.sp_sound.play()
                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

                    vanish_ms = max(0, (len(self.player_sp) - 1) * int(self.default_animation_speed))
                    self.invisible = True
                    self.invisible_duration = self._now_ms() + vanish_ms + 5000
                    self.casting_invisible = True
                    self._invi_vulnerable_until = 0
                    self._invisible_is_special = True
                    self._invisible_max_s = (vanish_ms + 5000) / 1000.0

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 30, True),
                        y=self.attack_position(self.rect, 'y', 20, False),
                        frames=self.attack_frame_count(self.basic_slash3, self.basic_slash3_flipped),
                        frame_duration=BASIC_FRAME_DURATION + 150,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.basic_sound, None, None),
                        delay=(True, self.calculate_attack_delay(200)),
                        moving=True,
                        is_basic_attack=True,
                    ))
                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.last_basic_attack_time = current_time
                    if self.invisible:
                        self._invi_vulnerable_until = self._now_ms() + max(500, int(4 * self.basic_attack_animation_speed))

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 30, True),
                        y=self.attack_position(self.rect, 'y', 20, False),
                        frames=self.attack_frame_count(self.basic_slash3, self.basic_slash3_flipped),
                        frame_duration=BASIC_FRAME_DURATION + 150,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.basic_sound, None, None),
                        delay=(True, self.calculate_attack_delay(200)),
                        moving=True,
                        is_basic_attack=True,
                    ))
                    self.consume_mana(self.attacks_special, 4)
                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.last_basic_attack_time = current_time
                    if self.invisible:
                        self._invi_vulnerable_until = self._now_ms() + max(500, int(4 * self.basic_attack_animation_speed))

        elif self.is_pressing(special_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping() and self.special >= MAX_SPECIAL:
                self.special_active = True
                self.basic_sound.play()

    def draw_health_bar(self, screen):
        if not self.invisible:
            super().draw_health_bar(screen)

    def draw_mana_bar(self, screen):
        if not self.invisible:
            super().draw_mana_bar(screen)

    def draw_special_bar(self, screen):
        if not self.invisible:
            super().draw_special_bar(screen)

    def update(self):
        if not self.is_dead() and not getattr(self, 'reviving', False):
            self.player_death_index = 0
            self.player_death_index_flipped = 0

        if self.is_dead():
            self.play_death_animation()
        elif getattr(self, 'reviving', False):
            self.update_revive()
        elif self.attacking1:
            self.atk1_animation()
        elif self.attacking3:
            if not self.invisible:
                self.atk3_animation()
            else:
                self.attacking3 = False
        elif self.jumping:
            if not self.invisible:
                self.jump_animation()
            else:
                self.jumping = False
        elif self.running and not self.jumping:
            if not self.invisible:
                self.run_animation()
            else:
                self.running = False

        if not getattr(self, 'reviving', False):
            if self.sp_attacking:
                self.sp_animation()
            else:
                if not self.is_dead():
                    self.simple_idle_animation(RUNNING_ANIMATION_SPEED)

        if self.invisible and not self.casting_invisible and not self.is_dead() and not getattr(self, 'reviving', False):
            now_adj = self._now_ms()
            if now_adj < getattr(self, '_invi_vulnerable_until', 0):
                if self.attacking1:
                    src_frames = self.player_atk1 if self.facing_right else self.player_atk1_flipped
                    idx = self.player_atk1_index if self.facing_right else self.player_atk1_index_flipped
                else:
                    src_frames = self.player_idle if self.facing_right else self.player_idle_flipped
                    idx = 0
                if src_frames:
                    sil = src_frames[min(max(0, int(idx)), len(src_frames) - 1)].copy()
                    sil.set_alpha(95)
                    self.image = sil
            elif self.player_sp:
                self.image = self.player_sp[-1]

        # Apply floaty gravity
        self.y_velocity += DEFAULT_GRAVITY / 2
        self.y_pos += self.y_velocity / 2

        # Update the player's position
        self.rect.midbottom = (self.x_pos, self.y_pos)

        # Update the health and mana bars (paused while reviving)
        if not getattr(self, 'reviving', False):
            if self.health != 0:
                if not global_vars.DISABLE_MANA_REGEN:
                    self.mana += self.mana_regen
                if not global_vars.DISABLE_HEAL_REGEN:
                    self.health += self.get_effective_health_regen()
            else:
                self.health = 0

            if not global_vars.DISABLE_SPECIAL_REDUCE:
                if self.special_active:
                    self.special -= self.get_special_drain()
                    if self.special <= 0:
                        self.special_active = False

        super().update()
