from path_helper import resource_path
import pygame
import random
from player import Player
from heroes import Attacks, Attack_Display, load_attack, load_attack_flipped
import global_vars
from global_vars import (
    ICON_WIDTH, ICON_HEIGHT,
    X_POS_SPACING, START_OFFSET_X, SKILL_Y_OFFSET, SPACING_X,
    DEFAULT_X_POS,
    DEFAULT_CHAR_SIZE, DEFAULT_ANIMATION_SPEED,
    DEFAULT_HEALTH_REGENERATION, DEFAULT_MANA_REGENERATION,
    RUNNING_ANIMATION_SPEED, RUNNING_SPEED, DEFAULT_GRAVITY,
    DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    SPECIAL_DURATION, DEFAULT_BASIC_ATK_DMG_BONUS, MAX_SPECIAL,
    attack_display,
)

WANDERER_MAGICIAN_JUMP_COUNT = 6
WANDERER_MAGICIAN_RUN_COUNT = 8
WANDERER_MAGICIAN_IDLE_COUNT = 8
WANDERER_MAGICIAN_ATK1_COUNT = 7
WANDERER_MAGICIAN_SP_COUNT = 16
WANDERER_MAGICIAN_DEATH_COUNT = 4

WANDERER_MAGICIAN_BASIC = 6
WANDERER_MAGICIAN_ATK1 = 4
WANDERER_MAGICIAN_ATK2 = 40
WANDERER_MAGICIAN_ATK3 = 10
WANDERER_MAGICIAN_SP = 3
WANDERER_MAGICIAN_SPECIAL_ATK3 = 10

WANDERER_MAGICIAN_BASIC_SIZE = 1.5
WANDERER_MAGICIAN_ATK1_SIZE = 2
WANDERER_MAGICIAN_ATK2_SIZE = 1
WANDERER_MAGICIAN_ATK3_SIZE = 1.5
WANDERER_MAGICIAN_SP_SIZE = 1.3
WANDERER_MAGICIAN_SPECIAL_ATK3_SIZE = 2
WANDERER_MAGICIAN_SPECIAL_BASICATK1_SIZE = 2


class Wanderer_Magician(Player):
    # Class-level attribute for hero display data (used by player_selector hover tooltip)
    HERO_DISPLAY_DATA = {
        "str": 37,
        "int": 36,
        "agi": 35,
        "base_atk": 0.6,
        "atk_time": 1600,
        "atk_spd_mod": 0.5,
        "atk_spd": 100,
        "hp_regen": 0.0,
        "mana_regen": 5.80,
        "move_speed": 2.2,
    }

    def __init__(self, player_type, enemy):
        super().__init__(player_type, enemy)
        # ----- Core -----
        self.player_type = player_type
        self.name = "Wanderer Magician"
        self.hitbox_rect = pygame.Rect(0, 0, 50, 90)
        self.x = 50
        self.y = 50
        self.width = 200
        self.height = 20
        self.char_size = DEFAULT_CHAR_SIZE

        # ----- Hero Specifications -----
        # Stats
        self.strength = 37
        self.intelligence = 36
        self.agility = 35

        self.base_health_regen = 0.0
        self.base_mana_regen = 5.80
        self.base_attack_damage = 0.6

        self.base_attack_speed = 100
        self.base_attack_time = 1600

        self.base_animation_speed = 120
        self.min_animation_speed = 60
        self.attack_speed_modifier = 0.5

        # Costs & Cooldowns
        self.atk1_mana_cost = 55
        self.atk2_mana_cost = 125
        self.atk3_mana_cost = 110
        self.sp_mana_cost = 155

        self.sp_atk1_mana_cost = self.atk1_mana_cost
        self.sp_atk2_mana_cost = self.atk2_mana_cost
        self.sp_atk3_mana_cost = self.atk3_mana_cost
        self.sp_atk4_mana_cost = self.sp_mana_cost

        self.atk1_cooldown = 6000
        self.atk2_cooldown = 20000
        self.atk3_cooldown = 13000
        self.sp_cooldown = 44000

        self.special_atk1_cooldown = self.atk1_cooldown
        self.special_atk2_cooldown = self.atk2_cooldown
        self.special_atk3_cooldown = self.atk3_cooldown
        self.special_atk4_cooldown = self.sp_cooldown

        # Projectile & Skill Settings
        self.starlight_chance = [1.4, 1.6, 1.8, 2.0, 2.0, 2.0, 2.0, 2.2, 2.4, 2.6]
        self.starlight_mult = 3
        self.starlight_frame_duration = 100
        self.starlight_repeat = 5
        self.starlight_speed = 7
        self.special_starlight_count = [(0, 30), (40, 60), (40, 0)]
        self.special_starlight_damage_mult = 0.5

        self.energy_blast_delay = 800
        self.energy_blast_slow = 0.2
        self.special_energy_blast_slow = 0.4

        self.arcane_orb_speed = 5
        self.arcane_orb_frame_duration = 40
        self.arcane_orb_repeat = 30
        self.arcane_orb_delay = 2700
        self.arcane_orb_radius_damage_mult = 0.03

        self.magic_bullets_damage = 0.3333
        self.curse_of_affliction_duration = 14000
        self.curse_of_affliction_repeat = 30
        self.curse_of_affliction_slow = 0.2
        self.curse_of_affliction_total_damage = 74
        self.curse_of_affliction_damage_per_repeat = self.curse_of_affliction_total_damage / self.curse_of_affliction_repeat

        self.basic_attack_frame_duration = 100
        self.basic_attack_repeat = 5
        self.basic_attack_speed = 7
        self.special_basic_attack_speed = 8
        self.basic_attack_count = WANDERER_MAGICIAN_BASIC
        self.special_basic_attack_count = 4

        # Damage Setup
        self.raw_atk1_dmg = 9.5
        self.raw_atk2_dmg = 28
        self.raw_atk3_dmg = 29
        self.raw_atk4_dmg = 46

        self.atk1_ani_count = WANDERER_MAGICIAN_ATK1
        self.atk2_ani_count = WANDERER_MAGICIAN_ATK2
        self.atk3_ani_count = WANDERER_MAGICIAN_ATK3
        self.atk4_ani_count = WANDERER_MAGICIAN_SP

        self.raw_sp_atk2_dmg = 35
        self.raw_sp_atk3_dmg = 37
        self.raw_sp_atk4_dmg = self.curse_of_affliction_damage_per_repeat * 0.2

        self.sp_atk3_ani_count = WANDERER_MAGICIAN_SPECIAL_ATK3
        self.sp_atk4_ani_count = 8

        self.atk1_damage = (self.raw_atk1_dmg, 0)
        self.atk2_damage = (self.raw_atk2_dmg / self.atk2_ani_count, 0)
        self.atk2_damage_2nd = (self.raw_sp_atk2_dmg / self.atk2_ani_count, 0)
        self.atk3_damage = (self.raw_atk3_dmg / self.atk3_ani_count, 8)
        self.sp_atk3_damage = (self.raw_sp_atk3_dmg / self.sp_atk3_ani_count, 8)
        self.sp_damage = (self.raw_atk4_dmg, 0)
        self.sp_damage_3rd = (self.raw_atk4_dmg * self.arcane_orb_radius_damage_mult / self.atk4_ani_count, 0)
        self.sp_damage_2nd = (self.raw_sp_atk4_dmg / self.sp_atk4_ani_count, self.curse_of_affliction_damage_per_repeat * 0.8)

        # ----- Assets -----
        # Sound Effects
        sound1 = [resource_path(r'assets\sound effects\wanderer_magician\shine-8-268901 1.mp3'), 0.8]
        sound2 = [resource_path(r'assets\sound effects\wanderer_magician\wind-chimes-2-199848 2.mp3'), 0.8]
        sound3 = [resource_path(r'assets\sound effects\wanderer_magician\elemental-magic-spell-impact-outgoing-228342 3.mp3'), 0.8]
        sound4 = [resource_path(r'assets\sound effects\wanderer_magician\Rasengan Sound Effect 4.mp3'), 0.5]

        self.atk1_sound = self.load_sound(sound1[0], sound1[1])
        self.atk2_sound = self.load_sound(sound2[0], sound2[1])
        self.atk3_sound = self.load_sound(sound3[0], sound3[1])
        self.sp_sound = self.load_sound(sound4[0], sound4[1])

        # Character Frame Source
        jump_ani = [resource_path(r'assets\characters\Wanderer Magican\jump pngs\Jump_'), WANDERER_MAGICIAN_JUMP_COUNT, 1]
        run_ani = [resource_path(r'assets\characters\Wanderer Magican\run pngs\Run_'), WANDERER_MAGICIAN_RUN_COUNT, 1]
        idle_ani = [resource_path(r'assets\characters\Wanderer Magican\idle pngs\image_0-'), WANDERER_MAGICIAN_IDLE_COUNT, 1]
        atk1_ani = [resource_path(r'assets\characters\Wanderer Magican\attack 1 pngs\image_0-'), WANDERER_MAGICIAN_ATK1_COUNT, 1]
        atk3_ani = [resource_path(r'assets\characters\Wanderer Magican\attack 2 pngs\image_0-'), WANDERER_MAGICIAN_ATK1_COUNT, 1]
        sp_ani = [resource_path(r'assets\characters\Wanderer Magican\charge pngs'), WANDERER_MAGICIAN_SP_COUNT, 1]
        death_ani = [resource_path(r'assets\characters\Wanderer Magican\dead'), WANDERER_MAGICIAN_DEATH_COUNT, 1]

        # Attack Frame Source
        basic = [resource_path(r'assets\attacks\Basic Attack\wanderer magician\Charge_1_'), WANDERER_MAGICIAN_BASIC, 1]
        atk1 = [resource_path(r'assets\attacks\wanderer magician\atk1\image_'), WANDERER_MAGICIAN_ATK1, 1]
        atk2 = [resource_path(r'assets\attacks\wanderer magician\atk2'), WANDERER_MAGICIAN_ATK2, 1]
        atk3 = [resource_path(r'assets\attacks\wanderer magician\atk3\Explosion_blue_circle'), WANDERER_MAGICIAN_ATK3, 0]
        sp = [resource_path(r'assets\attacks\wanderer magician\sp atk\vv'), WANDERER_MAGICIAN_SP, 0]
        special_atk3 = [resource_path(r'assets\attacks\wanderer magician\special1\Explosion_blue_oval'), WANDERER_MAGICIAN_SPECIAL_ATK3, 0]

        # Load Attack Frames
        self.basic = self.load_img_frames(basic[0], basic[1], basic[2], WANDERER_MAGICIAN_BASIC_SIZE)
        self.basic_flipped = self.load_img_frames_flipped(basic[0], basic[1], basic[2], WANDERER_MAGICIAN_BASIC_SIZE)

        self.atk1 = self.load_img_frames_rotate(atk1[0], atk1[1], atk1[2], WANDERER_MAGICIAN_ATK1_SIZE, 90)
        self.atk1_flipped = self.load_img_frames_flipped_rotate(atk1[0], atk1[1], atk1[2], WANDERER_MAGICIAN_ATK1_SIZE, -90)
        self.atk2 = self.load_img_frames_tile_method(atk2[0], atk2[1], atk2[2], WANDERER_MAGICIAN_ATK2_SIZE)
        self.atk3 = self.load_img_frames(atk3[0], atk3[1], atk3[2], WANDERER_MAGICIAN_ATK3_SIZE)
        self.sp = self.load_img_frames(sp[0], sp[1], sp[2], WANDERER_MAGICIAN_SP_SIZE)
        self.sp_flipped = self.load_img_frames_flipped(sp[0], sp[1], sp[2], WANDERER_MAGICIAN_SP_SIZE)
        self.special_atk3 = self.load_img_frames(special_atk3[0], special_atk3[1], special_atk3[2], WANDERER_MAGICIAN_SPECIAL_ATK3_SIZE)

        self.blank_frame = [
            pygame.transform.rotozoom(
                pygame.image.load(resource_path(r'assets\attacks\forest ranger\atk4\blank frame\beam_extension_effect_10.png')).convert_alpha(),
                angle=0, scale=5.0
            )
        ]

        self.special_basic = load_attack(
            filepath=resource_path(r'assets\attacks\Basic Attack\wanderer magician\basic atk special\4.png'),
            frame_width=10,
            frame_height=10,
            rows=1,
            columns=4,
            scale=WANDERER_MAGICIAN_SPECIAL_BASICATK1_SIZE,
            rotation=0,
            frame_duration=100,
        )
        self.special_basic_flipped = load_attack_flipped(
            filepath=resource_path(r'assets\attacks\Basic Attack\wanderer magician\basic atk special\4.png'),
            frame_width=10,
            frame_height=10,
            rows=1,
            columns=4,
            scale=WANDERER_MAGICIAN_SPECIAL_BASICATK1_SIZE,
            rotation=0,
            frame_duration=100,
        )
        self.sp_special = load_attack(
            filepath=resource_path(r'assets\attacks\wanderer magician\sp atk special\2.png'),
            frame_width=100,
            frame_height=100,
            rows=1,
            columns=8,
            scale=3,
            rotation=0,
            frame_duration=100,
        )

        # Load Character Frames
        self.player_jump = self.load_img_frames(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_jump_flipped = self.load_img_frames_flipped(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_idle = self.load_img_frames(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_idle_flipped = self.load_img_frames_flipped(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_run = self.load_img_frames(run_ani[0], run_ani[1], run_ani[2], self.char_size)
        self.player_run_flipped = self.load_img_frames_flipped(run_ani[0], run_ani[1], run_ani[2], self.char_size)
        self.player_atk1 = self.load_img_frames(atk1_ani[0], atk1_ani[1], atk1_ani[2], self.char_size)
        self.player_atk1_flipped = self.load_img_frames_flipped(atk1_ani[0], atk1_ani[1], atk1_ani[2], self.char_size)
        self.player_atk2 = self.player_idle[:9]
        self.player_atk2_flipped = self.player_idle_flipped[:2]
        self.player_atk3 = self.load_img_frames(atk3_ani[0], atk3_ani[1], atk3_ani[2], self.char_size)
        self.player_atk3_flipped = self.load_img_frames_flipped(atk3_ani[0], atk3_ani[1], atk3_ani[2], self.char_size)
        self.player_sp = self.load_img_frames_tile_method(sp_ani[0], sp_ani[1], sp_ani[2], self.char_size)
        self.player_sp_flipped = self.load_img_frames_flipped_tile_method(sp_ani[0], sp_ani[1], sp_ani[2], self.char_size)
        self.player_death = self.load_img_frames_tile_method(death_ani[0], death_ani[1], death_ani[2], self.char_size)
        self.player_death_flipped = self.load_img_frames_flipped_tile_method(death_ani[0], death_ani[1], death_ani[2], self.char_size)

        # Player Image and Rect
        self.image = self.player_idle[self.player_idle_index]
        self.rect = self.image.get_rect(midbottom=(self.x_pos, self.y_pos))

        # Skill Icons Load
        icon_size = (ICON_WIDTH, ICON_HEIGHT)
        skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\Icon_06.png'), icon_size)
        skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\Icon_08.png'), icon_size)
        skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\Icon9.png'), icon_size)
        skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\Massive_Rasen.webp'), icon_size)
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\special.webp'), icon_size)

        special_skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\ChatGPT Image Apr 18, 2025, 07_46_01 AM.png'), icon_size)
        special_skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\HealingWindIcon.webp'), icon_size)
        special_skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\Icon4.png'), icon_size)
        special_skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wanderer_magician\Icon_02.png'), icon_size)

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

        # ----- Application -----
        self.base_max_mana = self.intelligence * self.int_mult
        self.max_health = self.strength * self.str_mult
        self.max_mana = self.base_max_mana
        self.special_bonus_mana = 240
        self.health = self.max_health
        self.mana = self.max_mana

        self.health_regen = self.calculate_regen(self.base_health_regen, self.hp_regen_per_str, self.strength)
        self.last_health_regen = self.health_regen
        self.mana_regen = self.calculate_regen(self.base_mana_regen, self.mana_regen_per_int, self.intelligence)
        self.basic_attack_damage = self.calculate_regen(self.base_attack_damage, self.agi_mult, self.agility, basic_attack=True)

        self.attack_speed = self.calculate_effective_as()
        self.basic_attack_cooldown = self.calculate_basic_attack_interval()
        self.basic_attack_animation_speed = self.calculate_attack_animation_speed()

        self.speed = RUNNING_SPEED * 1.0  # speed_modifier: 0 (no change)
        self.default_speed = self.speed

        self.hp_regen_rate = DEFAULT_HEALTH_REGENERATION
        self.mana_regen_rate = DEFAULT_MANA_REGENERATION

        self.white_health_p1 = self.health
        self.white_mana_p1 = self.mana
        self.white_health_p2 = self.health
        self.white_mana_p2 = self.mana

        self.mana_cost_list = [
            self.atk1_mana_cost,
            self.atk2_mana_cost,
            self.atk3_mana_cost,
            self.sp_mana_cost,
        ]
        self.special_mana_cost_list = [
            self.sp_atk1_mana_cost,
            self.sp_atk2_mana_cost,
            self.sp_atk3_mana_cost,
            self.sp_atk4_mana_cost,
        ]
        self.lowest_mana_cost = self.mana_cost_list[0]

        # Distances
        self.starlight_hitbox_size = self.calculate_hitbox_size(self.atk1)
        self.starlight_distance = self.calculate_attack_range(0, self.starlight_hitbox_size, self.starlight_speed, self.atk1_ani_count, self.starlight_frame_duration, repeat=self.starlight_repeat)
        self.fireball_distance = 0
        self.arcane_orb_hitbox_size = self.calculate_hitbox_size(self.sp)
        self.arcane_orb_distance = self.calculate_attack_range(0, self.arcane_orb_hitbox_size, self.arcane_orb_speed, self.atk4_ani_count, self.arcane_orb_frame_duration, repeat=self.arcane_orb_repeat)
        self.basic_attack_size = self.calculate_hitbox_size(self.basic)
        self.special_basic_attack_size = self.calculate_hitbox_size(self.special_basic)
        self.basic_attack_distance = self.calculate_attack_range(0, self.basic_attack_size, self.basic_attack_speed, self.basic_attack_count, self.basic_attack_frame_duration, repeat=self.basic_attack_repeat)
        self.special_basic_attack_distance = self.calculate_attack_range(0, self.special_basic_attack_size, self.special_basic_attack_speed, self.special_basic_attack_count, self.basic_attack_frame_duration, repeat=self.basic_attack_repeat)

        self.jump_attack_pending = False
        self.jump_attack_time = 0

        # ----- Basic Skills -----
        self.attacks = [
            Attacks(
                skill_rect=self.skill_1_rect, skill_img=skill_1_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[0], cooldown=self.atk1_cooldown,
                damage=[self.raw_atk1_dmg, self.atk1_damage[1]],
                skill_name='Starlight',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.starlight_distance} units', 'green'],
                },
                skill_desc='Shoots a star in a straight direction. Damage@is multiplied at random when landed.@- Multiplier: 1.4x-2.6x (avg 2.0x)'
            ),
            Attacks(
                skill_rect=self.skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[self.raw_atk2_dmg, self.atk2_damage[1]],
                skill_name='Healing Wind',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Heal': [0, 'green'],
                },
                skill_desc='Casts a healing aura around the hero. Heals@the hero and allies over time within its radius.'
            ),
            Attacks(
                skill_rect=self.skill_3_rect, skill_img=skill_3_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[self.raw_atk3_dmg, self.atk3_damage[1]],
                skill_name='Energy Blast',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                },
                skill_desc=f'Creates an explosion at the enemy position@after {self.energy_blast_delay / 1000:.1f}s. Enemies hit are damaged@and slowed.@- Slow: {int(self.energy_blast_slow * 100)}%'
            ),
            Attacks(
                skill_rect=self.skill_4_rect, skill_img=skill_4_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[3], cooldown=self.sp_cooldown,
                damage=[self.raw_atk4_dmg, self.sp_damage[1]],
                skill_name='Arcane Orb',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.arcane_orb_distance} units', 'green'],
                },
                skill_desc=f'Channels powerful energies into a single@orb that travels through enemies, dealing@radius damage while moving.@- Radius damage: {self.arcane_orb_radius_damage_mult * 100:.0f}%@- Channel time: {self.arcane_orb_delay / 1000:.1f}s (3.0s cast)'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon2, hero=self,
                skill_name='Basic Attack',
                skill_stats={
                    'Type': ['Ranged', 'white'],
                    'Damage': [0, 'red'],
                    'Ability': ['Magic Bullets', 'green'],
                    'Distance': [f'{self.basic_attack_distance} units', 'green'],
                },
                skill_desc=f'Fires ranged arcane bolts. Special mode@fires 3 magic bullets in quick succession.@- Special Bullets: 3 ({self.magic_bullets_damage * 100:.1f}% dmg each)'
            ),
            Attacks(
                skill_rect=self.special_rect, skill_img=special_icon, mana=0, mana_cost=0, special_skill=True, cooldown=0,
                skill_name='Activate Special',
                skill_stats={
                    'Type': ['Special', 'white'],
                    'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS - 1) * 100, 1)}%', 'green'],
                    'Move Speed': ['+ 10%', 'green'],
                    'Mana Increase': ['+ 60', 'maize'],
                    'Duration': ['20s', 'white'],
                },
                skill_desc='Provides unique buffs and abilities to hero.'
            ),
        ]

        # ----- Special Skills -----
        self.attacks_special = [
            Attacks(
                skill_rect=self.special_skill_1_rect, skill_img=special_skill_1_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[0], cooldown=self.special_atk1_cooldown,
                damage=[self.raw_atk1_dmg, self.atk1_damage[1]],
                skill_name='Starlight',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.starlight_distance} units', 'green'],
                },
                skill_desc=f'Shoots multiple stars in a straight direction.@Damage is multiplied at random when landed.@- Projectile count: {len(self.special_starlight_count)}@- Multiplier: 1.4x-2.6x (avg 2.0x)'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect, skill_img=special_skill_2_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[1], cooldown=self.special_atk2_cooldown,
                damage=[self.raw_sp_atk2_dmg, self.atk2_damage_2nd[1]],
                skill_name='Healing Wind',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Heal': [0, 'green'],
                },
                skill_desc='Casts a healing aura around the hero. Heals@the hero and allies over time within its radius.@Heal rate is increased.'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect, skill_img=special_skill_3_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[2], cooldown=self.special_atk3_cooldown,
                damage=[self.raw_sp_atk3_dmg, self.sp_atk3_damage[1]],
                skill_name='Energy Blast',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Damage': [0, 'red'],
                },
                skill_desc=f'Creates an explosion at the enemy position@after {self.energy_blast_delay / 1000:.1f}s. Enemies hit are damaged@and slowed.@- Slow: {int(self.special_energy_blast_slow * 100)}%'
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect, skill_img=special_skill_4_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[3], cooldown=self.special_atk4_cooldown,
                damage=[self.curse_of_affliction_total_damage, 0],
                skill_name='Curse of Affliction',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Type': ['Debuff', 'white'],
                    'Damage': [0, 'red'],
                },
                skill_desc=f'Curses the enemy with affliction, slowing@and dealing damage over time.@- Slow: {int(self.curse_of_affliction_slow * 100)}%@- Duration: {self.curse_of_affliction_duration / 1000:.0f} seconds'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon2, hero=self,
                skill_name='Basic Attack',
                skill_stats={
                    'Type': ['Ranged', 'white'],
                    'Damage': [0, 'red'],
                    'Ability': ['Magic Bullets', 'green'],
                    'Distance': [f'{self.special_basic_attack_distance} units', 'green'],
                },
                skill_desc=f'Shoots magic bullets in quick succession.@- Bullet count: 3@- Damage per bullet: {self.magic_bullets_damage * 100:.1f}%'
            ),
        ]

        self.skill_iframes_config = {
            'attacking1': False,
            'attacking2': False,
            'attacking3': False,
            'sp_attacking': True,
        }

    def get_trait_mana_regen_mult(self) -> float:
        return 1.20 if not getattr(self, 'special_active', False) else 1.30

    def sp_animation(self, animation_speed=0):
        # Pace 16 charge frames evenly across 3.0s (187.5ms/frame) independent of FPS
        prev = self.default_animation_speed
        self.default_animation_speed = 187.5
        try:
            super().sp_animation(animation_speed)
        finally:
            self.default_animation_speed = prev

    def atk1_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_atk1_index, anim_active = self.animate(self.player_atk1, self.player_atk1_index, loop=False, basic_atk=True)
        else:
            self.player_atk1_index_flipped, anim_active = self.animate(self.player_atk1_flipped, self.player_atk1_index_flipped, loop=False, basic_atk=True)

        self.last_atk_time -= animation_speed

        if not anim_active:
            keep_atk1 = self._reconcile_p2_attack_flag(False, '_host_attacking1')
            keep_basic = self._reconcile_p2_attack_flag(False, '_host_basic_attacking')
            self.attacking1 = keep_atk1
            self.basic_attacking = keep_basic  # Only matters if this was a basic attack
            if not (keep_atk1 or keep_basic):
                self.player_atk1_index = 0
                self.player_atk1_index_flipped = 0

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
                special_active_speed=0.1,
                jump_force=self.jump_force,
                jump_force_modifier=0,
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
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                        frame_duration=self.starlight_frame_duration,
                        repeat_animation=self.starlight_repeat,
                        speed=self.directional_speed(self.starlight_speed),
                        dmg=self.atk1_damage[0] * random.choice(self.starlight_chance),
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        kill_collide=True,
                        sound=(True, self.atk1_sound, None, None),
                        delay=(True, self.basic_attack_animation_speed * (500 / DEFAULT_ANIMATION_SPEED)),
                    ))

                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    for i in self.special_starlight_count:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', -i[0], True),
                            y=self.attack_position(self.rect, 'y', i[1], False),
                            frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                            frame_duration=100,
                            repeat_animation=5,
                            speed=self.directional_speed(7),
                            dmg=(self.atk1_damage[0] * random.choice(self.starlight_chance)) * self.special_starlight_damage_mult,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            kill_collide=True,
                            sound=(True, self.atk1_sound, None, None),
                            delay=(True, self.basic_attack_animation_speed * (500 / DEFAULT_ANIMATION_SPEED)),
                        ))

                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 20, False),
                        frames=self.attack_frame_count(self.atk2),
                        frame_duration=100,
                        repeat_animation=1,
                        dmg=self.atk2_damage[0],
                        final_dmg=self.atk2_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        heal=True,
                        heal_allies=True,
                        sound=(True, self.atk2_sound, None, None),
                        status_effect='self_zone',
                    ))

                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 20, False),
                        frames=self.attack_frame_count(self.atk2),
                        frame_duration=40,
                        repeat_animation=1,
                        dmg=self.atk2_damage_2nd[0],
                        final_dmg=self.atk2_damage_2nd[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        heal=True,
                        heal_allies=True,
                        sound=(True, self.atk2_sound, None, None),
                        status_effect='self_zone',
                    ))

                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.target.x_pos if self.target is not None else self.attack_position(self.rect, 'x', 300, True),
                        y=(self.target.y_pos - 30) if self.target is not None else self.rect.centery,
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=100,
                        repeat_animation=1,
                        dmg=self.atk3_damage[0],
                        final_dmg=self.atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk3_sound, None, None),
                        stop_movement=(True, 3, 1, 1 - self.energy_blast_slow),
                        delay=(True, self.energy_blast_delay),
                    ))

                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.target.x_pos if self.target is not None else self.attack_position(self.rect, 'x', 300, True),
                        y=(self.target.y_pos - 30) if self.target is not None else self.rect.centery,
                        frames=self.attack_frame_count(self.special_atk3),
                        frame_duration=100,
                        repeat_animation=1,
                        dmg=self.sp_atk3_damage[0],
                        final_dmg=self.sp_atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        stop_movement=(True, 3, 1, 1 - self.special_energy_blast_slow),
                        sound=(True, self.atk3_sound, None, None),
                        delay=(True, 800),
                    ))

                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.sp, self.sp_flipped),
                        frame_duration=self.arcane_orb_frame_duration,
                        repeat_animation=self.arcane_orb_repeat,
                        speed=self.directional_speed(self.arcane_orb_speed),
                        dmg=self.sp_damage[0],
                        final_dmg=self.sp_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        sound=(True, self.sp_sound, None, None),
                        delay=(True, self.arcane_orb_delay),
                    ))

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.blank_frame),
                        frame_duration=global_vars.FPS,
                        repeat_animation=self.arcane_orb_repeat * len(self.sp),
                        speed=self.directional_speed(self.arcane_orb_speed),
                        dmg=self.sp_damage_3rd[0],
                        final_dmg=self.sp_damage_3rd[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        continuous_dmg=True,
                        sound=(True, self.sp_sound, None, None),
                        delay=(True, self.arcane_orb_delay),
                        status_effect='enemy_zone',
                    ))

                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.target.x_pos if self.target is not None else self.attack_position(self.rect, 'x', 300, True),
                        y=(self.target.y_pos + 40) if self.target is not None else self.rect.centery,
                        frames=self.attack_frame_count(self.sp_special),
                        frame_duration=(self.curse_of_affliction_duration / len(self.sp_special)) / self.curse_of_affliction_repeat,
                        repeat_animation=self.curse_of_affliction_repeat,
                        speed=self.directional_speed(5),
                        dmg=self.sp_damage_2nd[0],
                        final_dmg=self.sp_damage_2nd[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        stop_movement=(True, 3, 1, 1 - self.curse_of_affliction_slow),
                        moving=False,
                        follow=(False, True),
                        follow_offset=(0, 0),
                        kill_collide=False,
                        sound=(True, self.sp_sound, self.atk3_sound, None),
                        delay=(True, 800),
                        status_effect='enemy_stick',
                    ))

                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', random.randint(0, 40), False),
                        frames=self.attack_frame_count(self.basic, self.basic_flipped),
                        frame_duration=self.basic_attack_frame_duration,
                        repeat_animation=self.basic_attack_repeat,
                        speed=self.directional_speed(self.basic_attack_speed),
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        sound=(True, self.atk1_sound, None, None),
                        kill_collide=True,
                        delay=(True, self.calculate_attack_delay(500)),
                        is_basic_attack=True,
                    ))

                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.modify_attack_state(current_time, 'basic')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    for i in [(500, random.randint(0, 30)), (700, random.randint(0, 30)), (900, random.randint(0, 30))]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 0, True),
                            y=self.attack_position(self.rect, 'y', i[1], False),
                            frames=self.attack_frame_count(self.special_basic, self.special_basic_flipped),
                            frame_duration=self.basic_attack_frame_duration,
                            repeat_animation=self.basic_attack_repeat,
                            speed=self.directional_speed(self.special_basic_attack_speed),
                            dmg=(self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS) * self.magic_bullets_damage,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            sound=(True, self.basic_sound, self.atk1_sound, None),
                            kill_collide=True,
                            delay=(True, self.calculate_attack_delay(i[0])),
                            hitbox_scale_x=0.2,
                            hitbox_scale_y=0.2,
                            is_basic_attack=True,
                        ))

                    self.consume_mana(self.attacks_special, 4)
                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.modify_attack_state(current_time, 'basic')

        elif self.is_pressing(special_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.special >= MAX_SPECIAL:
                    self.special_active = True
                    self.basic_sound.play()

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
            self.atk3_animation()
        elif self.jumping:
            self.jump_animation()
        elif self.running and not self.jumping:
            self.run_animation(self.running_animation_speed)
        elif self.attacking2:
            self.atk2_animation()
        elif self.sp_attacking:
            self.sp_animation()
        else:
            self.simple_idle_animation(RUNNING_ANIMATION_SPEED)

        # Apply gravity
        self.y_velocity += DEFAULT_GRAVITY
        self.y_pos += self.y_velocity

        # Update the player's position
        self.rect.midbottom = (self.x_pos, self.y_pos)

        # Update the health and mana bars (paused while reviving)
        if not getattr(self, 'reviving', False):
            if self.health != 0:
                if not global_vars.DISABLE_MANA_REGEN:
                    self.mana += self.mana_regen * (1.20 if not self.special_active else 1.30)
                if not global_vars.DISABLE_HEAL_REGEN:
                    self.health += self.get_effective_health_regen()
            else:
                self.health = 0

            if not global_vars.DISABLE_SPECIAL_REDUCE:
                if self.special_active:
                    self.special -= self.get_special_drain()
                    self.max_mana = min(self.special_bonus_mana, self.max_mana + 10)
                    if self.special <= 0:
                        self.special_active = False
                        self.max_mana = min(self.base_max_mana, self.max_mana + 10)

        super().update()
