from path_helper import resource_path
import pygame
import random
from player import Player
from heroes import Attacks, Attack_Display, load_attack
import global_vars
from global_vars import (
    ICON_WIDTH, ICON_HEIGHT,
    X_POS_SPACING, START_OFFSET_X, SKILL_Y_OFFSET, SPACING_X,
    DEFAULT_X_POS, DEFAULT_Y_POS, DEFAULT_JUMP_FORCE,
    DEFAULT_CHAR_SIZE_2,
    DEFAULT_HEALTH_REGENERATION, DEFAULT_MANA_REGENERATION,
    RUNNING_ANIMATION_SPEED, RUNNING_SPEED, DEFAULT_GRAVITY,
    DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    SPECIAL_DURATION, DEFAULT_BASIC_ATK_DMG_BONUS, MAX_SPECIAL,
    attack_display,
)


class Forest_Ranger(Player):
    # =========================================================================
    #  HERO CONFIG — Edit ANY stat, trait, cost, cooldown, damage, Haste, or
    #  CC setting here! Gameplay, Hero Select, and tooltips auto-sync.
    # =========================================================================
    HERO_CONFIG = {
        # --- Base Attributes & Chassis ---
        "str": 34,
        "int": 52,
        "agi": 30,
        "base_armor": 0.00,
        "base_magic_resist": 0.02,
        "base_hp_regen": 0.0,
        "base_mana_regen": 5.2,
        "base_atk": 0.5,
        "base_atk_speed": 120,           # Trait: +20% base AS (120 vs 100)
        "base_atk_time_ms": 1700,
        "base_anim_speed": 100,
        "min_anim_speed": 10,
        "atk_speed_mod": 1.1,
        "move_speed_mult": 1.15,         # multiplied by RUNNING_SPEED (2.2 -> 2.53)
        "special_speed_bonus": 0.15,     # +15% move speed while Special mode is active
        # --- Trait: Lifesteal & Mana as Damage ---
        "lifesteal_trait": 0.10,         # 10% Lifesteal
        "mana_refund_mult": 2,           # 200% Mana gained from skill damage vs heroes
        "basic_atk_mana_refund_ratio": 0.5,  # 50% reduction on basic attacks (100% mana as dmg)
        "non_hero_mana_refund_scale": 0.25,  # 25% effectiveness vs non-hero units
        # --- Mana Costs (Basic / Special) ---
        "atk1_mana_cost": 125,
        "atk2_mana_cost": 100,
        "atk3_mana_cost": 170,
        "sp_mana_cost": 220,
        "sp_atk3_mana_cost": 200,
        "sp_atk4_mana_cost": 250,
        # --- Cooldowns (ms, Basic / Special) ---
        "atk1_cooldown": 22000,
        "atk2_cooldown": 7500,
        "atk3_cooldown": 13000,
        "sp_cooldown": 34000,
        "sp_atk3_cooldown": 20000,
        "sp_atk4_cooldown": 52000,
        # --- Skill Damages ---
        "atk2_dmg": 10,                  # + atk2_final_dmg (2) = 12.0 Magic Arrow
        "atk2_final_dmg": 2,
        "atk3_dmg": 15,                  # + atk3_final_dmg (5) = 20.0 Arrow Volley
        "atk3_final_dmg": 5,
        "atk4_dmg": 36,                  # Powershot (+ 36/5 final = 43.2 total)
        "sp_atk2_dmg": 10,               # Special S2 arrow damage (+ 5 poison = 15.0)
        "sp_atk2_poison_dmg": 5,
        "sp_atk3_dmg": 25,               # Special S3 Raining Arrow
        "sp_atk4_dmg": 70,               # Special S4 Death Beam
        # --- Haste, Arrows & CC Durations ---
        "arrow_stuck_duration_ms": 5000,
        "haste_duration_ms": 8000,
        "haste_attack_speed": 150,       # Basic S1 Haste AS bonus
        "sp_haste_attack_speed": 180,    # Special S1 Haste AS bonus
        "haste_move_speed_mult": 1.4,    # Basic S1 Haste MS multiplier (+40%)
        "sp_haste_move_speed_mult": 1.5, # Special S1 Haste MS multiplier (+50%)
        "arrow_volley_offsets": [100, 250, 400],
        "root_duration_atk2_ms": 1500,
        "root_duration_atk3_ms": 2000,
        "root_duration_sp_atk3_ms": 2000,
        "poison_duration_1_ms": 1000,
        "poison_duration_2_ms": 2000,
        "poison_slow_1": 0.2,            # 0.2 = 20% speed remaining (80% slow)
        "poison_slow_2": 0.5,            # 0.5 = 50% speed remaining (50% slow)
        # --- Skill I-Frames ---
        "iframes": {
            "attacking1": True,
            "attacking2": False,
            "attacking3": False,
            "sp_attacking": True,
        },
    }

    # Auto-synced for Hero Select hover tooltip (edit HERO_CONFIG above!)
    HERO_DISPLAY_DATA = {
        "str": HERO_CONFIG["str"],
        "int": HERO_CONFIG["int"],
        "agi": HERO_CONFIG["agi"],
        "base_atk": HERO_CONFIG["base_atk"],
        "atk_time": HERO_CONFIG["base_atk_time_ms"],
        "atk_spd_mod": HERO_CONFIG["atk_speed_mod"],
        "atk_spd": HERO_CONFIG["base_atk_speed"],
        "hp_regen": HERO_CONFIG["base_hp_regen"],
        "mana_regen": HERO_CONFIG["base_mana_regen"],
        "move_speed": round(RUNNING_SPEED * HERO_CONFIG["move_speed_mult"], 2),
        "base_armor": HERO_CONFIG["base_armor"],
        "base_magic_resist": HERO_CONFIG["base_magic_resist"],
    }

    def __init__(self, player_type, enemy):
        super().__init__(player_type, enemy)
        cfg = self.HERO_CONFIG
        # ----- Core -----
        self.player_type = player_type
        self.name = "Forest Ranger"
        self.hitbox_rect = pygame.Rect(0, 0, 45, 90)
        self.x = 50
        self.y = 50
        self.width = 200
        self.height = 20
        self.char_size = DEFAULT_CHAR_SIZE_2

        # ----- Hero Specifications (populated from HERO_CONFIG) -----
        self.strength = cfg["str"]
        self.intelligence = cfg["int"]
        self.agility = cfg["agi"]

        self.base_health_regen = cfg["base_hp_regen"]
        self.base_mana_regen = cfg["base_mana_regen"]
        self.base_attack_damage = cfg["base_atk"]

        self.base_attack_speed = cfg["base_atk_speed"]
        self.base_attack_time = cfg["base_atk_time_ms"]

        self.base_animation_speed = cfg["base_anim_speed"]
        self.min_animation_speed = cfg["min_anim_speed"]
        self.attack_speed_modifier = cfg["atk_speed_mod"]

        # Costs & Cooldowns
        self.atk1_mana_cost = cfg["atk1_mana_cost"]
        self.atk2_mana_cost = cfg["atk2_mana_cost"]
        self.atk3_mana_cost = cfg["atk3_mana_cost"]
        self.sp_mana_cost = cfg["sp_mana_cost"]
        self.atk3_mana_cost_for_special = cfg["sp_atk3_mana_cost"]
        self.sp_mana_cost_for_special = cfg["sp_atk4_mana_cost"]

        self.sp_atk1_mana_cost = self.atk1_mana_cost
        self.sp_atk2_mana_cost = self.atk2_mana_cost
        self.sp_atk3_mana_cost = self.atk3_mana_cost_for_special
        self.sp_atk4_mana_cost = self.sp_mana_cost_for_special

        self.atk1_cooldown = cfg["atk1_cooldown"]
        self.atk2_cooldown = cfg["atk2_cooldown"]
        self.atk3_cooldown = cfg["atk3_cooldown"]
        self.sp_cooldown = cfg["sp_cooldown"]
        self.sp_cooldown_for_special = cfg["sp_atk4_cooldown"]
        self.atk3_cooldown_for_special = cfg["sp_atk3_cooldown"]

        self.special_atk1_cooldown = self.atk1_cooldown
        self.special_atk2_cooldown = self.atk2_cooldown
        self.special_atk3_cooldown = self.atk3_cooldown_for_special
        self.special_atk4_cooldown = self.sp_cooldown_for_special

        # Projectile & Skill Settings
        self.arrow_stuck_duration = cfg["arrow_stuck_duration_ms"]

        self.haste_duration = cfg["haste_duration_ms"]
        self.haste_attack_speed = cfg["haste_attack_speed"]
        self.special_haste_attack_speed = cfg["sp_haste_attack_speed"]
        self.frame_duration_divider = 2
        self.haste_move_speed = cfg["haste_move_speed_mult"]
        self.special_haste_move_speed = cfg["sp_haste_move_speed_mult"]

        self.arrow_volley_offset = list(cfg["arrow_volley_offsets"])
        self.root_duration_atk2 = cfg["root_duration_atk2_ms"]
        self.root_duration_atk3 = cfg["root_duration_atk3_ms"]
        self.poison_duration_1 = cfg["poison_duration_1_ms"]
        self.poison_duration_2 = cfg["poison_duration_2_ms"]
        self.poison_slow_1 = cfg["poison_slow_1"]
        self.poison_slow_2 = cfg["poison_slow_2"]
        self.root_duration_sp_atk3 = cfg["root_duration_sp_atk3_ms"]

        self.mana_refund_multiplier = cfg["mana_refund_mult"]
        self.attack_mana_refund_reduction = cfg["basic_atk_mana_refund_ratio"]
        self.non_hero_mana_refund_scale = cfg["non_hero_mana_refund_scale"]

        # Damage Setup
        self.raw_atk1_dmg = 0
        self.raw_atk2_dmg = cfg["atk2_dmg"]
        self.raw_atk3_dmg = cfg["atk3_dmg"]
        self.raw_atk4_dmg = cfg["atk4_dmg"]

        self.atk1_ani_count = 45
        self.atk2_ani_count = 8
        self.atk3_ani_count = 8
        self.atk4_ani_count = 5

        self.raw_sp_atk1_dmg = 0
        self.raw_sp_atk2_dmg = cfg["sp_atk2_dmg"]
        self.raw_sp_atk2_dmg_2nd = cfg["sp_atk2_poison_dmg"]
        self.raw_sp_atk3_dmg = cfg["sp_atk3_dmg"]
        self.raw_sp_atk4_dmg = cfg["sp_atk4_dmg"]

        self.sp_atk1_ani_count = 45
        self.sp_atk2_ani_count = 8
        self.sp_atk2_ani_count_2nd = 45
        self.sp_atk3_ani_count = 18
        self.sp_atk4_ani_count = 30

        self.atk1_damage = (self.raw_atk1_dmg, 0)
        self.atk2_damage = (self.raw_atk2_dmg / self.atk2_ani_count, cfg["atk2_final_dmg"])
        self.atk3_damage = (self.raw_atk3_dmg / self.atk3_ani_count, cfg["atk3_final_dmg"])
        self.sp_damage = (self.raw_atk4_dmg / self.atk4_ani_count, self.raw_atk4_dmg / self.atk4_ani_count)

        self.sp_atk2_damage_2nd = (self.raw_sp_atk2_dmg_2nd / self.sp_atk2_ani_count, 0)
        self.atk2_damage_2nd = (self.raw_sp_atk2_dmg / self.sp_atk2_ani_count_2nd, 0)
        self.sp_atk3_damage = (self.raw_sp_atk3_dmg / self.sp_atk3_ani_count, 0)
        self.sp_damage_2nd = (self.raw_sp_atk4_dmg / self.sp_atk4_ani_count, 0)

        # ----- Assets -----
        # Sound Effects
        sound1 = [resource_path(r'assets\sound effects\forest_ranger\1st\storegraphic-soft-wind-477404.mp3'), 0.9]
        sound2 = [resource_path(r'assets\sound effects\forest_ranger\roots\1.mp3'), 0.8]
        sound3 = [resource_path(r'assets\sound effects\wanderer_magician\elemental-magic-spell-impact-outgoing-228342 3.mp3'), 0.8]
        sound4 = [resource_path(r'assets\sound effects\wanderer_magician\Rasengan Sound Effect 4.mp3'), 0.7]
        sound5 = [resource_path(r'assets\sound effects\forest_ranger\poison\kuzu420-angry-hissing-cockroach-252656.mp3'), 0.70]
        sound6 = [resource_path(r'assets\sound effects\forest_ranger\poison\poison_bubble.wav'), 0.9]
        

        self.atk1_sound = self.load_sound(sound1[0], sound1[1]) # wind
        self.atk2_sound = self.load_sound(sound2[0], sound2[1]) # root
        self.special_atk2_sound = self.load_sound(sound5[0], sound5[1]) # poison
        self.special_atk2_sound2 = self.load_sound(sound6[0], sound6[1]) # poison
        self.atk3_sound = self.load_sound(sound3[0], sound3[1]) # hard root
        self.sp_sound = self.load_sound(sound4[0], sound4[1])   # laser
        self.special_sp_sound = self.load_sound(sound4[0], sound4[1])   # special laser

        # Character Frame Source
        atk3_sp_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\3_atk\3_atk_'), 12, 0]
        jump_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\jump_full\jump_'), 22, 0]
        run_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\run\run_'), 10, 0]
        idle_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\idle\idle_'), 12, 0]
        atk1_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\roll\roll_'), 8, 0]
        atk2_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\2_atk\2_atk_'), 15, 0]
        atk3_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\air_atk\air_atk_'), 10, 0]
        sp_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\sp_atk\sp_atk_'), 17, 0]
        death_ani = [resource_path(r'assets\characters\Forest Ranger\PNG\death\death_'), 19, 0]

        # Attack Frame Source
        atk2 = [resource_path(r'assets\attacks\forest ranger\atk2\arrow_hit_entangle_'), 8, 0]
        sp_atk2 = [resource_path(r'assets\attacks\forest ranger\atk2_sp\arrow_hit_poison_'), 8, 0]
        atk3 = [resource_path(r'assets\attacks\forest ranger\atk3\diagonal_arrow_hit_thorns_'), 8, 0]
        sp_atk3 = [resource_path(r'assets\attacks\forest ranger\atk3_sp\arrow_shower_effect_'), 18, 0]
        sp = [resource_path(r'assets\attacks\forest ranger\atk4\beam_extension_effect_'), 5, 0]

        # Load Attack Frames
        arrow_size = 2
        self.atk2 = self.load_img_frames(atk2[0], atk2[1], atk2[2], size=arrow_size)
        self.atk2_flipped = self.load_img_frames_flipped(atk2[0], atk2[1], atk2[2], size=arrow_size)
        self.atk3 = self.load_img_frames(atk3[0], atk3[1], atk3[2], size=arrow_size)
        self.atk3_flipped = self.load_img_frames_flipped(atk3[0], atk3[1], atk3[2], size=arrow_size)
        self.sp = self.load_img_frames(sp[0], sp[1], sp[2], size=5)

        self.sp_atk2 = self.load_img_frames(sp_atk2[0], sp_atk2[1], sp_atk2[2], size=arrow_size)
        self.sp_atk2_flipped = self.load_img_frames_flipped(sp_atk2[0], sp_atk2[1], sp_atk2[2], size=arrow_size)
        self.sp_atk3 = self.load_img_frames(sp_atk3[0], sp_atk3[1], sp_atk3[2], size=arrow_size)

        base_arrow_img = pygame.transform.rotozoom(
            pygame.image.load(resource_path(r'assets\attacks\forest ranger\arrow.png')).convert_alpha(),
            angle=0, scale=2.0
        )
        self.base_arrow = [base_arrow_img]
        self.base_arrow_flipped = [pygame.transform.flip(base_arrow_img, True, False)]
        self.blank_frame = [
            pygame.transform.rotozoom(
                pygame.image.load(resource_path(r'assets\attacks\forest ranger\atk4\blank frame\beam_extension_effect_10.png')).convert_alpha(),
                angle=0, scale=2.0
            )
        ]

        self.atk1 = load_attack(
            filepath=resource_path(r'assets\attacks\forest ranger\atk1\1.PNG'),
            frame_width=10,
            frame_height=10,
            rows=9,
            columns=5,
            scale=1,
            rotation=0,
        )
        self.atk2_sp_poison = load_attack(
            filepath=resource_path(r'assets\attacks\forest ranger\atk2_sp_poison_circle\077.PNG'),
            frame_width=10,
            frame_height=10,
            rows=10,
            columns=5,
            scale=1,
            rotation=0,
        )
        self.sp_special = load_attack(
            filepath=resource_path(r'assets\attacks\forest ranger\atk4_sp\XY02.PNG'),
            frame_width=10,
            frame_height=10,
            rows=6,
            columns=5,
            scale=8,
            rotation=-90,
        )
        self.sp_special_flipped = load_attack(
            filepath=resource_path(r'assets\attacks\forest ranger\atk4_sp\XY02.PNG'),
            frame_width=10,
            frame_height=10,
            rows=6,
            columns=5,
            scale=8,
            rotation=90,
        )

        # Load Character Frames
        self.player_atk3_sp = self.load_img_frames(atk3_sp_ani[0], atk3_sp_ani[1], atk3_sp_ani[2], self.char_size)
        self.player_atk3_sp_flipped = self.load_img_frames_flipped(atk3_sp_ani[0], atk3_sp_ani[1], atk3_sp_ani[2], self.char_size)

        self.player_jump = self.load_img_frames(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_jump_flipped = self.load_img_frames_flipped(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_idle = self.load_img_frames(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_idle_flipped = self.load_img_frames_flipped(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_run = self.load_img_frames(run_ani[0], run_ani[1], run_ani[2], self.char_size)
        self.player_run_flipped = self.load_img_frames_flipped(run_ani[0], run_ani[1], run_ani[2], self.char_size)
        self.player_atk1 = self.load_img_frames(atk1_ani[0], atk1_ani[1], atk1_ani[2], self.char_size)
        self.player_atk1_flipped = self.load_img_frames_flipped(atk1_ani[0], atk1_ani[1], atk1_ani[2], self.char_size)
        self.player_atk2 = self.load_img_frames(atk2_ani[0], atk2_ani[1], atk2_ani[2], self.char_size)
        self.player_atk2_flipped = self.load_img_frames_flipped(atk2_ani[0], atk2_ani[1], atk2_ani[2], self.char_size)
        self.player_atk3 = self.load_img_frames(atk3_ani[0], atk3_ani[1], atk3_ani[2], self.char_size)
        self.player_atk3_flipped = self.load_img_frames_flipped(atk3_ani[0], atk3_ani[1], atk3_ani[2], self.char_size)
        self.player_sp = self.load_img_frames(sp_ani[0], sp_ani[1], sp_ani[2], self.char_size)
        self.player_sp_flipped = self.load_img_frames_flipped(sp_ani[0], sp_ani[1], sp_ani[2], self.char_size)
        self.player_death = self.load_img_frames(death_ani[0], death_ani[1], death_ani[2], self.char_size)
        self.player_death_flipped = self.load_img_frames_flipped(death_ani[0], death_ani[1], death_ani[2], self.char_size)

        # Player Image and Rect
        self.image = self.player_idle[self.player_idle_index]
        self.rect = self.image.get_rect(midbottom=(self.x_pos, self.y_pos))

        # Skill Icons Load
        icon_size = (ICON_WIDTH, ICON_HEIGHT)
        skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\kkkk.jpg'), icon_size)
        skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\icon1.jpg'), icon_size)
        skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\icon2.jpg'), icon_size)
        skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\depositphotos_362566930-stock-illustration-vector-green-sun-rays.jpg'), icon_size)
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\special_icon.jpg'), icon_size)

        special_skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\poison.png'), icon_size)
        special_skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\icon3.jpeg'), icon_size)
        special_skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\forest_ranger\hq720.jpg'), icon_size)

        self.setup_skill_icon_rects(
            skill_icons=[skill_1_icon, skill_2_icon, skill_3_icon, skill_4_icon],
            special_icon=special_icon,
            special_skill_icons=[skill_1_icon, special_skill_2_icon, special_skill_3_icon, special_skill_4_icon],
            x_pos_spacing=X_POS_SPACING,
            start_offset_x=START_OFFSET_X,
            spacing_x=SPACING_X,
            skill_y_offset=SKILL_Y_OFFSET,
            default_x_pos=DEFAULT_X_POS,
        )

        # ----- Application -----
        self.max_health = self.strength * self.str_mult
        self.max_mana = self.intelligence * self.int_mult
        self.health = self.max_health
        self.mana = self.max_mana

        self.health_regen = self.calculate_regen(self.base_health_regen, self.hp_regen_per_str, self.strength)
        self.last_health_regen = self.health_regen
        self.mana_regen = self.calculate_regen(self.base_mana_regen, self.mana_regen_per_int, self.intelligence)
        self.basic_attack_damage = self.calculate_regen(self.base_attack_damage, self.agi_mult, self.agility, basic_attack=True)
        self.arrow_stuck_damage = (self.basic_attack_damage * 0.3) - 0.05 

        self.attack_speed = self.calculate_effective_as()
        self.recalculate_resistances()
        self.basic_attack_cooldown = self.calculate_basic_attack_interval()
        self.basic_attack_animation_speed = self.calculate_attack_animation_speed()

        # Trait: +20% base attack speed, +10% lifesteal
        self.lifesteal = cfg["lifesteal_trait"]

        self.speed = RUNNING_SPEED * cfg["move_speed_mult"]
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
        self.lowest_mana_cost = self.mana_cost_list[1]

        # Distances
        self.arrow_distance = self.calculate_attack_range(0, self.calculate_hitbox_size(self.base_arrow), 30, 1, 25 * 80)
        self.arrow_volley_cast_range = self.arrow_volley_offset[-1]

        # Haste & Jump-attack state
        self.atk_hasted = False
        self.was_hasted = False
        self.atk_haste_duration = 0
        self.haste_value = self.base_animation_speed
        self.default_atk_speed = self.basic_attack_animation_speed

        self.jump_attack_pending = False
        self.jump_attack_time = 0
        self.get_jump_pos = 0
        self.jump_done = False
        self.jump_time = 0

        self.distance_covered = 0
        self.max_distance = 200
        self.dash_speed = 5

        self.get_current_atk_speed = self.basic_attack_animation_speed

        # ----- Basic Skills -----
        self.attacks = [
            Attacks(
                skill_rect=self.skill_1_rect, skill_img=skill_1_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[0], cooldown=self.atk1_cooldown,
                skill_name='Haste',
                skill_stats={'Lv': [1, 'blueviolet'], 'Type': ['Buff', 'white'], 'Invulnerability': ['True', 'green']},
                skill_desc=f'Rolls forward and grants a buff that increases attack@and move speed. Dodges most spells when casting.@Has no effect if buff is already active.@- Attack Speed: + {self.haste_attack_speed}@- Move Speed: + {(self.haste_move_speed - 1) * 100:.0f}%@- Buff duration: {self.haste_duration / 1000:.1f}s'
            ),
            Attacks(
                skill_rect=self.skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[self.raw_atk2_dmg, self.atk2_damage[1]],
                mana_refund=self.mana_refund_multiplier,
                skill_name='Magic Arrow',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.arrow_distance} units', 'green'],
                    'Mana as Damage': [0, 'maize'],
                },
                skill_desc=f'Roots the enemy hit with a single arrow.@Counts as basic attack.@- Root duration: {self.root_duration_atk2 / 1000:.1f}s'
            ),
            Attacks(
                skill_rect=self.skill_3_rect, skill_img=skill_3_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[self.raw_atk3_dmg, self.atk3_damage[1]],
                mana_refund=self.mana_refund_multiplier,
                skill_name='Arrow Volley',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Mana as Damage': [0, 'maize'],
                },
                skill_desc=f'Leaps and fires 3 spiky arrows that root enemies@hit in the area.@- Max range: {self.arrow_volley_cast_range} units@- Root duration: {self.root_duration_atk3 / 1000:.1f}s'
            ),
            Attacks(
                skill_rect=self.skill_4_rect, skill_img=skill_4_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[3], cooldown=self.sp_cooldown,
                damage=[self.raw_atk4_dmg, self.sp_damage[1]],
                mana_refund=self.mana_refund_multiplier,
                skill_name='Powershot',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Invulnerability': ['True', 'green'],
                    'Damage': [0, 'red'],
                    'Mana as Damage': [0, 'maize'],
                },
                skill_desc='Rapidly draws and releases a piercing@laser beam on a 34s cooldown.'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon3, hero=self,
                skill_name='Basic Attack',
                skill_stats={
                    'Type': ['Ranged', 'white'],
                    'Damage': [0, 'red'],
                    'Ability': ['Splinter', 'green'],
                    'Distance': [f'{self.arrow_distance} units', 'green'],
                    'Mana as Damage': [f'{(self.mana_refund_multiplier * self.attack_mana_refund_reduction) * 100:.0f}%', 'maize'],
                },
                skill_desc=f'Fires arrows that lodge into hit enemies.@- Splinter Damage (Special): 30% basic attack@- Mana as Damage Reduction: {self.attack_mana_refund_reduction * 100:.0f}%'
            ),
            Attacks(
                skill_rect=self.special_rect, skill_img=special_icon, mana=0, mana_cost=0, special_skill=True, cooldown=0,
                skill_name='Activate Special',
                skill_stats={
                    'Type': ['Special', 'white'],
                    'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS - 1) * 100, 1)}%', 'green'],
                    'Move Speed': ['+ 15%', 'green'],
                    'Duration': ['20s', 'white'],
                },
                skill_desc='Provides unique buffs and abilities to hero.'
            ),
        ]

        # ----- Special Skills -----
        self.attacks_special = [
            Attacks(
                skill_rect=self.special_skill_1_rect, skill_img=skill_1_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[0], cooldown=self.special_atk1_cooldown,
                skill_name='Haste',
                skill_stats={'Lv': [2, 'magenta'], 'Type': ['Buff', 'white'], 'Invulnerability': ['True', 'green']},
                skill_desc=f'Rolls forward and grants a buff that increases@attack and move speed. Dodges most spells when casting.@Has no effect if buff is already active.@- Attack Speed: + {self.special_haste_attack_speed}@- Move Speed: + {(self.special_haste_move_speed - 1) * 100:.0f}%@- Buff duration: {self.haste_duration / 1000:.1f}s'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect, skill_img=special_skill_2_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[1], cooldown=self.special_atk2_cooldown,
                damage=[self.raw_sp_atk2_dmg + self.raw_sp_atk2_dmg_2nd, self.atk2_damage_2nd[1] + self.sp_atk2_damage_2nd[1]],
                mana_refund=self.mana_refund_multiplier,
                skill_name='Magic Arrow',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.arrow_distance} units', 'green'],
                    'Mana as Damage': [0, 'maize'],
                },
                skill_desc=f'Poisons the enemy hit with a single arrow and@applies a stacking slow. Counts as basic attack.@- Poison Slow: {round((1 - self.poison_slow_1) * 100)}%/{round((1 - self.poison_slow_2) * 100)}%@- Poison duration: {self.poison_duration_1 / 1000:.1f}s/{self.poison_duration_2 / 1000:.1f}s'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect, skill_img=special_skill_3_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[2], cooldown=self.special_atk3_cooldown,
                damage=[self.raw_sp_atk3_dmg, self.sp_atk3_damage[1]],
                mana_refund=self.mana_refund_multiplier,
                skill_name='Raining Arrow',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Type': ['Single Target', 'white'],
                    'Mana as Damage': [0, 'maize'],
                },
                skill_desc=f'Shoots a barrage of arrows at the closest enemy,@rooting enemies hit in place.@- Root duration: {self.root_duration_sp_atk3 / 1000:.1f}s'
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect, skill_img=special_skill_4_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[3], cooldown=self.special_atk4_cooldown,
                damage=[self.raw_sp_atk4_dmg, self.sp_damage_2nd[1]],
                mana_refund=self.mana_refund_multiplier,
                skill_name='Death Beam',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Invulnerability': ['True', 'green'],
                    'Damage': [0, 'red'],
                    'Mana as Damage': [0, 'maize'],
                },
                skill_desc='Releases a deadly laser beam that deals heavy@sustained damage across a large area.'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon3, hero=self,
                skill_name='Basic Attack',
                skill_stats={
                    'Type': ['Ranged', 'white'],
                    'Damage': [0, 'red'],
                    'Ability': ['Splinter', 'green'],
                    'Distance': [f'{self.arrow_distance} units', 'green'],
                    'Mana as Damage': [f'{(self.mana_refund_multiplier * self.attack_mana_refund_reduction) * 100:.0f}%', 'maize'],
                },
                skill_desc=f'Fires empowered arrows that stick into enemies,@dealing splinter damage.@- Splinter Damage: 30% basic attack@- Mana as Damage Reduction: {self.attack_mana_refund_reduction * 100:.0f}%'
            ),
        ]

        self.skill_iframes_config = dict(cfg["iframes"])

    def atk2_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_atk2_index, anim_active = self.animate(self.player_atk2, self.player_atk2_index, loop=False, basic_atk=False)
        else:
            self.player_atk2_index_flipped, anim_active = self.animate(self.player_atk2_flipped, self.player_atk2_index_flipped, loop=False, basic_atk=False)

        self.last_atk_time -= animation_speed

        if not anim_active:
            keep_atk2 = self._reconcile_p2_attack_flag(False, '_host_attacking2')
            keep_basic = self._reconcile_p2_attack_flag(False, '_host_basic_attacking')
            self.attacking2 = keep_atk2
            self.basic_attacking = keep_basic  # Only matters if this was a basic attack
            if not (keep_atk2 or keep_basic):
                self.player_atk2_index = 0
                self.player_atk2_index_flipped = 0

    def atk3_animation(self, animation_speed=0):
        if not self.special_active:
            if self.facing_right:
                self.player_atk3_index, self.attacking3 = self.animate(self.player_atk3, self.player_atk3_index, loop=False)
            else:
                self.player_atk3_index_flipped, self.attacking3 = self.animate(self.player_atk3_flipped, self.player_atk3_index_flipped, loop=False)
        else:
            if self.facing_right:
                self.player_atk3_index, self.attacking3 = self.animate(self.player_atk3_sp, self.player_atk3_index, loop=False)
            else:
                self.player_atk3_index_flipped, self.attacking3 = self.animate(self.player_atk3_sp_flipped, self.player_atk3_index_flipped, loop=False)

        self.attacking3 = self._reconcile_p2_attack_flag(self.attacking3, '_host_attacking3')
        self.last_atk_time -= animation_speed

    def basic_animation(self, animation_speed=0):
        if self.facing_right:
            self.player_basic_index, self.basic_attacking = self.animate(self.player_basic, self.player_basic_index, loop=False, basic_atk=True)
        else:
            self.player_basic_index_flipped, self.basic_attacking = self.animate(self.player_basic_flipped, self.player_basic_index_flipped, loop=False, basic_atk=True)

        self.basic_attacking = self._reconcile_p2_attack_flag(self.basic_attacking, '_host_basic_attacking')
        self.last_atk_time -= animation_speed

    def haste_atk(self, current_atk_speed, bonus_value=500):
        # Deprecated: haste now handled through attack_speed bonuses
        return current_atk_speed

    def _activate_haste(self, is_special, haste_as):
        """Start or refresh Haste buff using pause-adjusted game clock."""
        now_adj = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        new_ms = self.special_haste_move_speed if is_special else self.haste_move_speed
        self._active_haste_ms = new_ms
        if self.atk_hasted and getattr(self, 'was_hasted', False):
            old_val = getattr(self, 'haste_value', haste_as)
            if old_val != haste_as:
                self.bonus_attack_speed_flat += (haste_as - old_val)
                self.attack_speed = self.calculate_effective_as()
                self.basic_attack_cooldown = self.calculate_basic_attack_interval()
                self.basic_attack_animation_speed = self.calculate_attack_animation_speed()
            self.speed = self.default_speed * self._active_haste_ms
        self.atk_hasted = True
        self._haste_is_special = bool(is_special)
        self._haste_max_s = (self.haste_duration + 611.11) / 1000.0
        self.haste_value = haste_as
        self.atk_haste_duration = (now_adj + 611.11) + self.haste_duration
        self.default_atk_speed = self.basic_attack_animation_speed

    def sp_animation(self, animation_speed=0):
        prev = self.default_animation_speed
        self.default_animation_speed = 75 if not self.special_active else 120
        try:
            super().sp_animation(animation_speed)
        finally:
            self.default_animation_speed = prev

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
                special_active_speed=self.HERO_CONFIG["special_speed_bonus"],
                jump_force=self.jump_force,
                jump_force_modifier=0.05,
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
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.atk1),
                        frame_duration=(self.haste_duration / len(self.atk1)) / self.frame_duration_divider,
                        repeat_animation=self.frame_duration_divider,
                        speed=self.directional_speed(7),
                        who_attacks=self,
                        who_attacked=self.enemy,
                        follow=(False, True),
                        follow_offset=(0, -10),
                        disable_collide=True,
                        follow_self=True,
                        sound=(True, self.atk1_sound, None, None),
                        delay=(True, 500),
                    ))

                    # self.atk1_sound.play()
                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self._activate_haste(False, self.haste_attack_speed)

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.atk1),
                        frame_duration=(self.haste_duration / len(self.atk1)) / self.frame_duration_divider,
                        repeat_animation=self.frame_duration_divider,
                        speed=self.directional_speed(7),
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        follow=(False, True),
                        follow_offset=(0, -10),
                        disable_collide=True,
                        follow_self=True,
                        sound=(True, self.atk1_sound, None, None),
                        delay=(True, 500),
                    ))

                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self._activate_haste(True, self.special_haste_attack_speed)

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    self.single_target()

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 60, False),
                        frames=self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                        frame_duration=5,
                        repeat_animation=1000,
                        speed=self.directional_speed(30),
                        dmg=self.basic_attack_damage,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        sound=(True, self.atk1_sound, None, None),
                        kill_collide=True,
                        delay=(True, self.basic_attack_animation_speed * (1100 / self.base_animation_speed)),
                        hitbox_scale_x=0.1,
                        hitbox_scale_y=0.1,
                        add_mana=True,
                        mana_mult=self.mana_refund_multiplier,
                        is_basic_attack=True,
                        spawn_attack={
                            'use_attack_onhit_pos': True,
                            'attack_kwargs': {
                                'frames': self.attack_frame_count(self.atk2, self.atk2_flipped),
                                'frame_duration': self.root_duration_atk2 / len(self.atk2),
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': self.atk2_damage[0],
                                'final_dmg': self.atk2_damage[1],
                                'who_attacks': self,
                                'who_attacked': self.target,
                                'moving': False,
                                'sound': (True, self.atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (True, 2, 1),
                                'follow': (True, False),
                                'follow_offset': (-30 if self.facing_right else 30, random.randint(-18, 12)),
                                'add_mana': True,
                                'mana_mult': self.mana_refund_multiplier,
                                'hitbox_scale_x': 0.3,
                                'hitbox_scale_y': 0.3,
                                'spawn_attack': {
                                    'attack_kwargs': {
                                        'x': self.target.x_pos if self.target is not None else (self.rect.centerx + (300 if self.facing_right else -300)),
                                        'y': (self.target.y_pos + random.randint(-40, 3)) if self.target is not None else self.rect.centery,
                                        'frames': self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                                        'frame_duration': self.arrow_stuck_duration,
                                        'repeat_animation': 1,
                                        'speed': 0,
                                        'dmg': 0,
                                        'final_dmg': self.arrow_stuck_damage,
                                        'who_attacks': self,
                                        'who_attacked': self.target,
                                        'moving': False,
                                        'sound': (False, None, None, None),
                                        'delay': (False, 0),
                                        'stop_movement': (False, 3, 2, 0.2),
                                        'follow': (False, True),
                                        'follow_offset': (random.randint(-30, 30), random.randint(-18, 12)),
                                        'add_mana': True,
                                        'mana_mult': self.mana_refund_multiplier,
                                        'hitbox_scale_x': 0.1,
                                        'hitbox_scale_y': 0.1,
                                        'status_effect': 'enemy_stick',
                                    }
                                },
                            },
                        },
                    ))

                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")
                    self.modify_attack_state(current_time, 'simple')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    self.single_target()

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 60, False),
                        frames=self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                        frame_duration=5,
                        repeat_animation=1000,
                        speed=self.directional_speed(30),
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        sound=(True, self.atk1_sound, None, None),
                        kill_collide=True,
                        delay=(True, self.basic_attack_animation_speed * (1100 / self.base_animation_speed)),
                        hitbox_scale_x=0.1,
                        hitbox_scale_y=0.1,
                        add_mana=True,
                        mana_mult=self.mana_refund_multiplier,
                        is_basic_attack=True,
                        spawn_attack={
                            'use_attack_onhit_pos': True,
                            'attack_kwargs': {
                                'frames': self.attack_frame_count(self.sp_atk2, self.sp_atk2_flipped),
                                'frame_duration': self.poison_duration_1 / len(self.sp_atk2),
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': self.sp_atk2_damage_2nd[0],
                                'final_dmg': self.sp_atk2_damage_2nd[1],
                                'who_attacks': self,
                                # Do NOT preassign who_attacked here; let the spawned attack resolve the actual collided enemy.
                                'moving': False,
                                'sound': (True, self.special_atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (True, 3, 2, self.poison_slow_1),
                                'follow': (True, False),
                                'follow_offset': (-30 if self.facing_right else 30, random.randint(-18, 12)),
                                'add_mana': True,
                                'mana_mult': self.mana_refund_multiplier,
                                'hitbox_scale_x': 0.3,
                                'hitbox_scale_y': 0.3,
                                'spawn_attack': {
                                    'use_attack_onhit_pos': True,
                                    'attack_kwargs': {
                                        'frames': self.atk2_sp_poison,
                                        'frame_duration': self.poison_duration_2 / len(self.atk2_sp_poison),
                                        'repeat_animation': 1,
                                        'speed': 0,
                                        'dmg': self.atk2_damage_2nd[0],
                                        'final_dmg': self.atk2_damage_2nd[1],
                                        'who_attacks': self,
                                        # Defer who_attacked resolution to collision time
                                        'sound': (True, self.special_atk2_sound2, None, None),
                                        'delay': (True, 1100),
                                        'stop_movement': (True, 3, 2, self.poison_slow_2),
                                        'follow': (False, True),
                                        'follow_offset': (0, random.randint(-18, 12)),
                                        'add_mana': True,
                                        'mana_mult': self.mana_refund_multiplier,
                                        'hitbox_scale_x': 0.3,
                                        'hitbox_scale_y': 0.3,
                                        'spawn_attack': {
                                            'attack_kwargs': {
                                                'frames': self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                                                'frame_duration': self.arrow_stuck_duration,
                                                'repeat_animation': 1,
                                                'speed': 0,
                                                'dmg': 0,
                                                'final_dmg': self.arrow_stuck_damage,
                                                'who_attacks': self,
                                                # who_attacked deliberately omitted so Attack_Display will assign collided enemy
                                                'moving': False,
                                                'sound': (False, self.atk2_sound, None, None),
                                                'delay': (False, 0),
                                                'stop_movement': (False, 3, 2, 0.2),
                                                'follow': (False, True),
                                                'follow_offset': (random.randint(-30, 30), random.randint(-30, 20)),
                                                'add_mana': True,
                                                'mana_mult': self.mana_refund_multiplier * self.attack_mana_refund_reduction,
                                                'hitbox_scale_x': 0.1,
                                                'hitbox_scale_y': 0.1,
                                                'status_effect': 'enemy_stick',
                                            }
                                        },
                                    },
                                },
                            },
                        },
                    ))

                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")
                    self.modify_attack_state(current_time, 'simple')

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    self.jumping = True
                    self.jump_done = False
                    self.y_velocity = DEFAULT_JUMP_FORCE
                    self.jump_attack_pending = True
                    self.jump_attack_time = pygame.time.get_ticks() + 400
                    self.jump_time = pygame.time.get_ticks() + 1700

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    self.single_target()
                    target, target_detected = self.face_selective_target()
                    if not target_detected:
                        target = self.attack_position(self.rect, 'x', 200, True)

                    attack_display.add(Attack_Display(
                        x=target,
                        y=self.y_pos - 100,
                        frames=self.attack_frame_count(self.sp_atk3),
                        frame_duration=self.root_duration_sp_atk3 / len(self.sp_atk3),
                        repeat_animation=1,
                        dmg=self.sp_atk3_damage[0],
                        final_dmg=self.sp_atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk3_sound, None, None),
                        delay=(True, 1750),
                        follow=(False, target_detected),
                        follow_offset=(0, -110),
                        stop_movement=(True, 2, 2),
                        hitbox_scale_x=0.35,
                        hitbox_scale_y=1,
                        add_mana=True,
                        mana_mult=self.mana_refund_multiplier,
                        spawn_attack={
                            'attack_kwargs': {
                                'x': self.target.x_pos if self.target is not None else (self.rect.centerx + (300 if self.facing_right else -300)),
                                'y': (self.target.y_pos + random.randint(-40, 3)) if self.target is not None else self.rect.centery,
                                'frames': self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                                'frame_duration': self.arrow_stuck_duration,
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': 0,
                                'final_dmg': self.arrow_stuck_damage,
                                'who_attacks': self,
                                'who_attacked': self.enemy,
                                'moving': False,
                                'sound': (False, self.atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (False, 3, 2, 0.2),
                                'follow': (False, True),
                                'follow_offset': (random.randint(-30, 30), random.randint(-18, 12)),
                                'add_mana': True,
                                'mana_mult': self.mana_refund_multiplier * self.attack_mana_refund_reduction,
                                'hitbox_scale_x': 0.1,
                                'hitbox_scale_y': 0.1,
                                'status_effect': 'enemy_stick',
                            }
                        },
                    ))

                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 650, True),
                        y=self.y_pos - 50,
                        frames=self.attack_frame_count(self.sp),
                        frame_duration=100,
                        repeat_animation=1,
                        dmg=self.sp_damage[0],
                        final_dmg=self.sp_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.sp_sound, None, None),
                        delay=(True, 750),
                        hitbox_scale_x=1,
                        hitbox_scale_y=0.10,
                        add_mana=True,
                        mana_mult=self.mana_refund_multiplier,
                        status_effect='enemy_zone',
                    ))

                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 540, True),
                        y=self.y_pos - 50,
                        frames=self.attack_frame_count(self.sp_special, self.sp_special_flipped),
                        frame_duration=66.6666667,
                        repeat_animation=1,
                        dmg=self.sp_damage_2nd[0],
                        final_dmg=self.sp_damage_2nd[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.sp_sound, None, None),
                        delay=(True, 1200),
                        hitbox_scale_x=0.8,
                        hitbox_scale_y=1,
                        add_mana=True,
                        mana_mult=self.mana_refund_multiplier,
                        status_effect='enemy_zone',
                    ))

                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    self.single_target()

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 60, False),
                        frames=self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                        frame_duration=25,
                        repeat_animation=80,
                        speed=self.directional_speed(30),
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        sound=(True, self.atk1_sound, None, None),
                        kill_collide=True,
                        delay=(True, self.basic_attack_animation_speed * (1100 / self.base_animation_speed)),
                        hitbox_scale_x=0.1,
                        hitbox_scale_y=0.1,
                        add_mana=True,
                        mana_mult=self.mana_refund_multiplier * self.attack_mana_refund_reduction,
                        spawn_attack={
                            'attack_kwargs': {
                                'x': self.target.x_pos if self.target is not None else (self.rect.centerx + (300 if self.facing_right else -300)),
                                'y': (self.target.y_pos + random.randint(-40, 3)) if self.target is not None else self.rect.centery,
                                'frames': self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                                'frame_duration': self.arrow_stuck_duration,
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': 0,
                                'final_dmg': 0,
                                'who_attacks': self,
                                'who_attacked': self.target,
                                'moving': False,
                                'sound': (False, self.atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (False, 3, 2, 0.2),
                                'follow': (False, True),
                                'follow_offset': (random.randint(-30, 30), random.randint(-18, 12)),
                                'hitbox_scale_x': 0.1,
                                'hitbox_scale_y': 0.1,
                            }
                        },
                        is_basic_attack=True,
                    ))

                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")
                    self.modify_attack_state(current_time, 'basic')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    self.single_target()

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 60, False),
                        frames=self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                        frame_duration=2,
                        repeat_animation=2500,
                        speed=self.directional_speed(40),
                        dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        sound=(True, self.atk1_sound, None, None),
                        kill_collide=True,
                        delay=(True, self.basic_attack_animation_speed * (1100 / self.base_animation_speed)),
                        hitbox_scale_x=0.1,
                        hitbox_scale_y=0.1,
                        add_mana=True,
                        mana_mult=self.mana_refund_multiplier * self.attack_mana_refund_reduction,
                        spawn_attack={
                            'attack_kwargs': {
                                'x': self.target.x_pos if self.target is not None else (self.rect.centerx + (300 if self.facing_right else -300)),
                                'y': (self.target.y_pos + random.randint(-40, 3)) if self.target is not None else self.rect.centery,
                                'frames': self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                                'frame_duration': self.arrow_stuck_duration,
                                'repeat_animation': 1,
                                'speed': 0,
                                'dmg': 0,
                                'final_dmg': self.arrow_stuck_damage,
                                'who_attacks': self,
                                'who_attacked': self.target,
                                'moving': False,
                                'sound': (False, self.atk2_sound, None, None),
                                'delay': (False, 0),
                                'stop_movement': (False, 3, 2, 0.2),
                                'follow': (False, True),
                                'follow_offset': (random.randint(-30, 30), random.randint(-18, 12)),
                                'add_mana': True,
                                'mana_mult': self.mana_refund_multiplier * self.attack_mana_refund_reduction,
                                'hitbox_scale_x': 0.1,
                                'hitbox_scale_y': 0.1,
                                'status_effect': 'enemy_stick',
                            }
                        },
                        is_basic_attack=True,
                    ))

                    self.consume_mana(self.attacks_special, 4)
                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")
                    self.modify_attack_state(current_time, 'basic')

        elif self.is_pressing(special_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.special >= MAX_SPECIAL:
                    self.special_active = True
                    self.basic_sound.play()

    def update(self):
        current_time_ticks = pygame.time.get_ticks() - global_vars.PAUSED_TOTAL_DURATION

        if not self.is_dead() and not getattr(self, 'reviving', False):
            self.player_death_index = 0
            self.player_death_index_flipped = 0

        if self.is_dead():
            self.play_death_animation()
        elif getattr(self, 'reviving', False):
            self.update_revive()
        elif self.attacking1:
            self.trigger_dash('attacking1', speed=6, max_distance=300, delay=100)
            self.atk1_animation()
        elif self.jumping:
            self.jump_animation()
        elif self.running and not self.jumping:
            self.run_animation(self.running_animation_speed)
        elif self.attacking2:
            self.atk2_animation()
        elif self.attacking3:
            self.atk3_animation()
        elif self.sp_attacking:
            self.sp_animation()
        elif self.basic_attacking:
            pass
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

        # Haste attack speed & move speed buff lifecycle
        if self.atk_hasted and not self.was_hasted:
            self.bonus_attack_speed_flat += self.haste_value
            self.speed = self.default_speed * getattr(self, '_active_haste_ms', self.haste_move_speed)
            self.attack_speed = self.calculate_effective_as()
            self.basic_attack_cooldown = self.calculate_basic_attack_interval()
            self.basic_attack_animation_speed = self.calculate_attack_animation_speed()
            self.attacks[4].cooldown = self.basic_attack_cooldown
            self.attacks_special[4].cooldown = self.basic_attack_cooldown
            self.was_hasted = True
        elif not self.atk_hasted and self.was_hasted:
            self.bonus_attack_speed_flat -= self.haste_value
            self.speed = self.default_speed
            self.attack_speed = self.calculate_effective_as()
            self.basic_attack_cooldown = self.calculate_basic_attack_interval()
            self.basic_attack_animation_speed = self.calculate_attack_animation_speed()
            self.attacks[4].cooldown = self.basic_attack_cooldown
            self.attacks_special[4].cooldown = self.basic_attack_cooldown
            self.was_hasted = False
        if (not getattr(self, 'reviving', False)) and self.atk_hasted and current_time_ticks >= self.atk_haste_duration:
            self.atk_hasted = False

        # Skill 3 (Arrow Volley) delayed airborne cast
        if not self.jump_attack_pending and not self.jump_done:
            if not self.get_jump_pos <= 0:
                self.y_pos = self.get_jump_pos
        if not self.jump_done and pygame.time.get_ticks() >= self.jump_time:
            self.jump_done = True
            self.jumping = True
            self.y_velocity = 0
        if self.jump_attack_pending and pygame.time.get_ticks() >= self.jump_attack_time:
            self.get_jump_pos = self.y_pos
            self.jump_attack_pending = False
            self.jumping = False
            for i in self.arrow_volley_offset:
                self.single_target()
                _ra_atk = Attack_Display(
                    x=self.attack_position(self.rect, 'x', i, True),
                    y=DEFAULT_Y_POS - 20,
                    frames=self.attack_frame_count(self.atk3, self.atk3_flipped),
                    frame_duration=self.root_duration_atk3 / len(self.atk3),
                    repeat_animation=1,
                    speed=self.directional_speed(5),
                    dmg=self.atk3_damage[0],
                    final_dmg=self.atk3_damage[1],
                    who_attacks=self,
                    who_attacked=self.enemy,
                    sound=(True, self.atk3_sound, None, None),
                    delay=(True, 600 + i),
                    hitbox_scale_x=0.15,
                    hitbox_scale_y=0.5,
                    hitbox_offset_x=20,
                    stop_movement=(True, 2, 1),
                    add_mana=True,
                    mana_mult=self.mana_refund_multiplier,
                    spawn_attack={
                        'attack_kwargs': {
                            'x': self.target.x_pos if self.target is not None else (self.rect.centerx + (300 if self.facing_right else -300)),
                            'y': (self.target.y_pos + random.randint(-40, 3)) if self.target is not None else self.rect.centery,
                            'frames': self.attack_frame_count(self.base_arrow, self.base_arrow_flipped),
                            'frame_duration': self.arrow_stuck_duration,
                            'repeat_animation': 1,
                            'speed': 0,
                            'dmg': 0,
                            'final_dmg': self.arrow_stuck_damage,
                            'who_attacks': self,
                            'who_attacked': self.target,
                            'moving': False,
                            'sound': (False, self.atk2_sound, None, None),
                            'delay': (False, 0),
                            'stop_movement': (False, 3, 2, 0.2),
                            'follow': (False, True),
                            'follow_offset': (random.randint(-30, 30), random.randint(-18, 12)),
                            'add_mana': True,
                            'hitbox_scale_x': 0.1,
                            'hitbox_scale_y': 0.1,
                            'status_effect': 'enemy_stick',
                        }
                    },
                )
                if len(getattr(self, 'attacks', [])) > 2:
                    _ra_atk._source_skill_icon = getattr(self.attacks[2], 'skill_img', None)
                    _ra_atk._source_skill_name = getattr(self.attacks[2], 'skill_name', 'Arrow Volley')
                    _ra_atk._source_hero_name = 'Forest Ranger'
                    _ra_atk._source_is_special = False
                    _ra_atk._source_skill_idx = 2
                attack_display.add(_ra_atk)
            self.consume_mana(self.attacks, 2)
            self.reset_skill_cooldown(self.attacks, 2, pygame.time.get_ticks())
            self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        super().update()
