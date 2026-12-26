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


class Yurei(Player):
    # Class-level attribute for hero display data (used by player_selector hover tooltip)
    HERO_DISPLAY_DATA = {
        "str": 36,
        "int": 40,
        "agi": 37,
        "base_atk": 0.5,
        "atk_time": 1500,
        "atk_spd_mod": 0.55,
        "atk_spd": 100,
        "hp_regen": 0.75,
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
        self.strength = 36
        self.intelligence = 40
        self.agility = 37

        self.base_health_regen = 0.75
        self.base_mana_regen = 5.7
        self.base_attack_damage = 0.5

        self.base_attack_speed = 100
        self.base_attack_time = 1500

        self.base_animation_speed = 120
        self.min_animation_speed = 70
        self.attack_speed_modifier = 0.55

        self.special_bonus_mana = 240

        # Costs & Cooldowns (Trait: 15% cooldown reduction on base skills)
        self.atk1_mana_cost = 50
        self.atk2_mana_cost = 70
        self.atk3_mana_cost = 110
        self.sp_mana_cost = 80
        self.sp_atk1_mana_cost = 80

        cooldown_reduction = 1 - 0.15
        self.atk1_cooldown = int((9000 + 2000) * cooldown_reduction)
        self.atk2_cooldown = int((12000 + 2000) * cooldown_reduction)
        self.atk3_cooldown = int((20000 + 3000) * cooldown_reduction)
        self.sp_cooldown = int((20000 + 5000) * cooldown_reduction)
        self.sp_atk1_cooldown = int((15000 + 2000) * cooldown_reduction)

        # Skill Durations & State Flags
        self.invisible = False
        self.invisible_duration = 0
        self.casting_invisible = False

        # Damage Setup
        self.atk1_damage = (12 / 20, 0)
        self.atk2_damage = (10 / 15, 5)
        self.atk3_damage = (20 / 30, 0)
        self.sp_damage = (0, 0)
        self.sp_atk2_damage_2nd = (20 / 20, 0)  # For Skill 1 special mode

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
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_jump_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Flight.png"),
            frame_width=100,
            frame_height=100,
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
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_run = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Run.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_run_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Run.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk1 = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Attack_2.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=4,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk1_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Attack_2.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=4,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk3 = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Scream.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_atk3_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Scream.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=7,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_sp = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_sp_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_sp.append(blank_frame)
        self.player_sp_flipped.append(blank_frame)

        self.player_death = load_attack(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=6,
            scale=DEFAULT_CHAR_SIZE,
            rotation=0,
        )
        self.player_death_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\characters\Onre\Dead.png"),
            frame_width=100,
            frame_height=100,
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
                damage=[12, 0],
                skill_name='Cursed Seal',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': ['2.0s', 'white']},
                skill_desc='Summons a cursed seal beneath Yurei,@dealing damage and rooting enemies.@- Root duration: 2.0s'
            ),
            Attacks(
                skill_rect=self.skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[10, 5],
                skill_name='Phantom Apparition',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': ['1.0s', 'white']},
                skill_desc='Sends a ghostly decoy forward that bursts@on contact, damaging and freezing enemies.@- Freeze duration: 1.0s'
            ),
            Attacks(
                skill_rect=self.skill_3_rect, skill_img=skill_3_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[20, 0],
                skill_name="Banshee's Wail",
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': ['3.0s', 'white']},
                skill_desc="Targets the nearest enemy with a haunting@scream, dealing damage and freezing them.@- Freeze duration: 3.0s"
            ),
            Attacks(
                skill_rect=self.skill_4_rect, skill_img=skill_4_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[3], cooldown=self.sp_cooldown,
                skill_name='Spectral Veil',
                skill_stats={'Lv': [1, 'blueviolet'], 'Type': ['Stealth', 'white'], 'Invulnerability': ['True', 'green'], 'Duration': ['5.0s', 'white']},
                skill_desc='Vanishes into invisibility for 5.0 seconds,@becoming untargetable and immune to damage@while able to move and cast skills.'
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
                damage=[20, 0],
                skill_name='Abyssal Seal',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': ['2.5s', 'white']},
                skill_desc='Summons an enlarged cursed seal dealing@higher damage and rooting nearby enemies.@- Root duration: 2.5s'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect, skill_img=special_skill_2_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[10, 5],
                skill_name='Twin Apparitions',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': ['2.0s', 'white']},
                skill_desc='Sends apparitions forward and backward that@burst on contact, damaging and freezing enemies.@- Apparition count: 2@- Freeze duration: 2.0s'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect, skill_img=special_skill_3_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[20 * 1.5, 0],
                skill_name='Soul Shatter',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': ['4.0s', 'white']},
                skill_desc='Amplifies Banshee\'s Wail on the nearest enemy,@dealing 1.5x damage and freezing them.@- Freeze duration: 4.0s'
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect, skill_img=special_skill_4_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[3], cooldown=self.sp_cooldown,
                damage=[10 * 1.25, 5],
                skill_name='Haunting Vanish',
                skill_stats={'Lv': [2, 'magenta'], 'Invulnerability': ['True', 'green'], 'Damage': [0, 'red'], 'Duration': ['5.0s', 'white']},
                skill_desc='Vanishes into invisibility for 5.0 seconds@while releasing a phantom apparition that@bursts on contact and freezes enemies.@- Freeze duration: 2.0s'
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

    def animate_invi(self, frames, index, loop=True, invisible=False):
        current_time = pygame.time.get_ticks()
        frame_duration = self.default_animation_speed if not self.basic_attacking else self.basic_attack_animation_speed
        if current_time - self.last_atk_time > frame_duration:
            self.last_atk_time = current_time
            if invisible:
                if index < len(frames):  # only increase index if not in last frame
                    self.image = frames[int(index)]
                    index += 1
            else:
                self.image = frames[int(index)]
                index += 1
            if index >= len(frames):
                self.casting_invisible = False if invisible else None  # now invisible!
                if loop:
                    index = 0  # Restart the animation
                else:
                    if invisible:
                        self.image = frames[-1]  # stay in last frame
                        if pygame.time.get_ticks() >= self.invisible_duration:
                            self.invisible = False
                            index = len(frames) - 1  # Stay on the last frame
                            return index, index, False  # set index for normal and flipped frames
                    else:
                        index = len(frames) - 1  # Stay on the last frame
                        return index, False  # Animation finished

        if invisible:
            return index, index, True  # animation still active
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
        
        if self.invisible:
            return
        super().take_damage(damage, add_mana_to_self, enemy, add_mana_to_enemy, mana_multiplier)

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
                    attack_display.add(Attack_Display(
                        x=self.rect.centerx,
                        y=self.rect.centery,
                        frames=self.attack_frame_count(self.player_run, self.player_run_flipped),
                        frame_duration=DEFAULT_ANIMATION_SPEED,
                        repeat_animation=10,
                        speed=self.directional_speed(self.speed),
                        moving=True,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk2_sound, None, None),
                        kill_collide=True,
                        hitbox_scale_x=0.3,
                        hitbox_offset_y=150,
                        spawn_attack={
                            'use_attack_onhit_pos': True,
                            'attack_kwargs': {
                                'frames': self.atk2,
                                'frame_duration': 66.667,  # freeze for 1s (15 frames)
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
                    for go_right in [True, False]:
                        attack_display.add(Attack_Display(
                            x=self.rect.centerx,
                            y=self.rect.centery,
                            frames=self.player_run if go_right else self.player_run_flipped,
                            frame_duration=DEFAULT_ANIMATION_SPEED,
                            repeat_animation=10,
                            speed=self.speed if go_right else -self.speed,
                            moving=True,
                            dmg=0,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True, self.atk2_sound, None, None),
                            kill_collide=True,
                            hitbox_scale_x=0.3,
                            hitbox_offset_y=150,
                            spawn_attack={
                                'use_attack_onhit_pos': True,
                                'attack_kwargs': {
                                    'frames': self.atk2,
                                    'frame_duration': 133.33,  # freeze for 2s (15 frames)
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
                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.target.rect.centerx if self.target is not None else self.attack_position(self.rect, 'x', 250, True),
                        y=(self.target.rect.centery + 40) if self.target is not None else self.attack_position(self.rect, 'y', 40, False),
                        frames=self.atk3,
                        frame_duration=100,  # 30 frames, 3 seconds
                        repeat_animation=1,
                        dmg=self.atk3_damage[0],
                        final_dmg=self.atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk3_sound, None, None),
                        stop_movement=(True, 1, 2),
                    ))
                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.target.rect.centerx if self.target is not None else self.attack_position(self.rect, 'x', 250, True),
                        y=(self.target.rect.centery + 40) if self.target is not None else self.attack_position(self.rect, 'y', 40, False),
                        frames=self.atk3,
                        frame_duration=133.33,  # 30 frames, 4 seconds
                        repeat_animation=1,
                        dmg=self.atk3_damage[0] * 1.5,
                        final_dmg=self.atk3_damage[1] * 1.5,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk3_sound, None, None),
                        stop_movement=(True, 1, 2),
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

                    self.invisible = True
                    self.invisible_duration = (current_time + 820) + 5000
                    self.casting_invisible = True
                    self._invisible_is_special = False
                    self._invisible_max_s = 5.82

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    attack_display.add(Attack_Display(
                        x=self.rect.centerx,
                        y=self.rect.centery,
                        frames=self.attack_frame_count(self.player_run, self.player_run_flipped),
                        frame_duration=DEFAULT_ANIMATION_SPEED,
                        repeat_animation=10,
                        speed=self.directional_speed(self.speed),
                        moving=True,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk2_sound, None, None),
                        kill_collide=True,
                        hitbox_scale_x=0.3,
                        hitbox_offset_y=150,
                        spawn_attack={
                            'use_attack_onhit_pos': True,
                            'attack_kwargs': {
                                'frames': self.atk2,
                                'frame_duration': 133.33,  # freeze for 2s (15 frames)
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': self.atk2_damage[0] * 1.25,
                                'final_dmg': self.atk2_damage[1],
                                'who_attacks': self,
                                'moving': False,
                                'sound': (True, self.atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (True, 1, 2),
                            }
                        }
                    ))
                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

                    self.invisible = True
                    self.invisible_duration = (current_time + 820) + 5000
                    self.casting_invisible = True
                    self._invisible_is_special = True
                    self._invisible_max_s = 5.82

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
            if not self.invisible:
                self.atk1_animation()
            else:
                self.attacking1 = False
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

        # Apply floaty gravity
        self.y_velocity += DEFAULT_GRAVITY / 2
        self.y_pos += self.y_velocity / 2

        # Update the player's position
        self.rect.midbottom = (self.x_pos, self.y_pos)

        # Update the health and mana bars (paused while reviving)
        if not getattr(self, 'reviving', False):
            if self.health != 0:
                if not DISABLE_MANA_REGEN:
                    self.mana += self.mana_regen
                if not DISABLE_HEAL_REGEN:
                    self.health += self.get_effective_health_regen()
            else:
                self.health = 0

            if not global_vars.DISABLE_SPECIAL_REDUCE:
                if self.special_active:
                    self.special -= self.get_special_drain()
                    if self.special <= 0:
                        self.special_active = False

        super().update()
