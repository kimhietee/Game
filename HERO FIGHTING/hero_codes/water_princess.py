from path_helper import resource_path
import pygame
from player import Player
from heroes import Attacks, Attack_Display, load_attack, load_attack_flipped
import global_vars
from global_vars import (
    DEFAULT_CHAR_SIZE_2, DEFAULT_GRAVITY, X_POS_SPACING, START_OFFSET_X,
    SPACING_X, SKILL_Y_OFFSET, DEFAULT_X_POS, ICON_WIDTH, ICON_HEIGHT,
    DEFAULT_BASIC_ATK_DMG_BONUS, SPECIAL_DURATION, MAX_SPECIAL,
    DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN, DEFAULT_HEALTH_REGENERATION,
    DEFAULT_MANA_REGENERATION, RUNNING_ANIMATION_SPEED, RUNNING_SPEED,
    attack_display
)

# Animation Counts
WATER_PRINCESS_JUMP_COUNT = 6
WATER_PRINCESS_RUN_COUNT = 10
WATER_PRINCESS_IDLE_COUNT = 8
WATER_PRINCESS_ATK1_COUNT = 7
WATER_PRINCESS_ATK2_COUNT = 27
WATER_PRINCESS_ATK3_COUNT = 12
WATER_PRINCESS_SP_COUNT = 32
WATER_PRINCESS_DEATH_COUNT = 16
WATER_PRINCESS_SURF_COUNT = 8

# Attack Sizes
WATER_PRINCESS_ATK1_SIZE = 2
WATER_PRINCESS_ATK2_SIZE = 2
WATER_PRINCESS_ATK3_SIZE = 1
WATER_PRINCESS_SP_SIZE = 4


class Water_Princess(Player):
    # =========================================================================
    #  HERO CONFIG — Edit ANY stat, trait, cost, cooldown, damage, heal, or
    #  skill setting here! Gameplay, Hero Select, and tooltips auto-sync.
    # =========================================================================
    HERO_CONFIG = {
        # --- Base Attributes & Chassis ---
        "str": 37,
        "int": 48,
        "agi": 20,
        "base_armor": 0.00,
        "base_magic_resist": 0.06,
        "base_hp_regen": 0.0,
        "base_mana_regen": 6.35,
        "base_atk": 0.0,
        "base_atk_speed": 90,
        "base_atk_time_ms": 2700,
        "base_anim_speed": 120,
        "min_anim_speed": 65,
        "atk_speed_mod": 0.55,
        "move_speed_mult": 0.925,        # multiplied by RUNNING_SPEED (2.2 -> 2.035)
        "special_speed_bonus": 0.325,    # +32.5% move speed while surfing in Special mode
        "basic_combo_mults": [0.9, 0.8, 1.9],  # 3-hit combo damage multipliers (sum = 3.6x)
        # --- Trait: Delayed Mana Drain & Cost Discount ---
        "mana_discount_basic": 0.20,     # 20% Mana Cost Reduction in Basic mode
        "mana_discount_special": 0.25,   # 25% Mana Cost Reduction in Special mode
        # --- Displayed Mana Costs (real cost = displayed * (1 - discount)) ---
        "atk1_mana_cost": 80,            # Real: 64 Basic / 60 Special
        "atk2_mana_cost": 160,           # Real: 128 Basic / 120 Special
        "atk3_mana_cost": 200,           # Real: 160 Basic / 150 Special
        "sp_mana_cost": 240,             # Real: 192 Basic / 180 Special
        # --- Cooldowns (ms, Basic = Special) ---
        "atk1_cooldown": 8500,
        "atk2_cooldown": 20000,
        "atk3_cooldown": 26000,
        "sp_cooldown": 52000,
        # --- S1 Aqua Mend / Glacial Surge ---
        "atk1_burst_dmg": 16,            # Basic S1 burst damage (also Special S1 burst part)
        "atk1_rain_duration_ms": 3000,   # Rain aura duration (3.0s)
        "atk1_heal_restore_bonus": 0.20, # +20% Healing Restoration while standing still in rain
        "atk1_hp_regen_bonus": 0.20,     # +20% Health Regeneration while standing still in rain
        "sp_atk1_surge_tick_dmg": 0.2,   # Special S1 surge DoT per frame (x 25 frames = 5.0 + 16 = 21.0)
        # --- S2 Monsoon Torrent / Abyssal Deluge (non-stacking waves) ---
        "atk2_rain_dmg": 24.0,           # Basic S2 rainstorm damage
        "atk2_vortex_dot": 5.0,          # Basic S2 vortex DoT (+5 final = 10; total 34)
        "atk2_vortex_final": 5,
        "sp_atk2_rain_dmg": 28.0,        # Special S2 rainstorm damage
        "sp_atk2_vortex_dot": 5.0,       # Special S2 vortex DoT (+4 final = 9)
        "sp_atk2_vortex_final": 4,
        "sp_atk2_shot_dot": 6.0,         # Special S2 water shot DoT (+5 final = 11; total 48)
        "sp_atk2_shot_final": 5,
        "sp_atk2_slow_speed_mult": 0.5,  # 0.5 = 50% speed remaining (50% Slow)
        # --- S3 Tidal Blessing / Oceanic Renewal (Self-Only Heals) ---
        "atk3_instant_heal": 14,         # Basic S3 instant heal (Special S3 uses half = 7)
        "atk3_hot_heal": 12,             # Basic S3 HoT over 2.5s (total 26)
        "sp_atk3_tide_heal": 11.5,       # Special S3 per tide (x 2 tides = 23 + 7 instant = 30)
        # --- S4 Leviathan's Vortex / Maelstrom Surge ---
        "sp_bubble_dmg": 20,             # Freezing bubble DoT (35 frames)
        "sp_spiral_dot": 10,             # Spiraling surge DoT (+20 final = 30)
        "sp_spiral_final": 20,
        "sp_splash_dmg": 10,             # Delayed tidal splash (total Basic S4 ~60.7 / Sp S4 ~70.7)
        # --- Skill I-Frames ---
        "iframes": {
            "attacking1": False,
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
        "move_speed": round(RUNNING_SPEED * HERO_CONFIG["move_speed_mult"], 3),
        "base_armor": HERO_CONFIG["base_armor"],
        "base_magic_resist": HERO_CONFIG["base_magic_resist"],
    }

    def __init__(self, player_type, enemy):
        super().__init__(player_type, enemy)
        cfg = self.HERO_CONFIG
        # ----- Core -----
        self.player_type = player_type
        self.name = "Water Princess"
        self.hitbox_rect = pygame.Rect(0, 0, 50, 80)
        self.x = 50
        self.y = 50
        self.width = 200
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

        # Basic & Special Attack Multipliers
        self.atk_instance = list(cfg["basic_combo_mults"])
        sp_mult_atk = DEFAULT_BASIC_ATK_DMG_BONUS
        self.special_instance = [round(m * sp_mult_atk, 2) for m in self.atk_instance]

        # Costs & Cooldowns (Trait: Delayed mana drain with discount)
        self.atk1_mana_cost = cfg["atk1_mana_cost"]
        self.atk2_mana_cost = cfg["atk2_mana_cost"]
        self.atk3_mana_cost = cfg["atk3_mana_cost"]
        self.sp_mana_cost = cfg["sp_mana_cost"]

        self.atk1_cooldown = cfg["atk1_cooldown"]
        self.atk2_cooldown = cfg["atk2_cooldown"]
        self.atk3_cooldown = cfg["atk3_cooldown"]
        self.sp_cooldown = cfg["sp_cooldown"]

        # Skill 1 (Aqua Mend) rain zone config
        self.atk1_rain_duration_ms = cfg["atk1_rain_duration_ms"]
        self.atk1_heal_restore_bonus = cfg["atk1_heal_restore_bonus"]
        self.atk1_hp_regen_bonus = cfg["atk1_hp_regen_bonus"]
        self._aqua_mend_zones = []
        self._aqua_mend_prev_x = None
        self._aqua_mend_moved = False

        # Raw Damage & Frame Count Setup
        self.raw_atk1_dmg = 0
        self.raw_atk1_dmg_2nd = cfg["atk1_burst_dmg"]
        self.raw_atk2_dmg = cfg["atk2_rain_dmg"]
        self.raw_atk2_dmg_2nd = cfg["atk2_vortex_dot"] + cfg["atk2_vortex_final"]
        self.raw_atk3_dmg = 10
        self.raw_atk3_dmg_2nd = 13
        self.raw_atk4_dmg = 15

        self.atk1_ani_count = 40
        self.atk2_ani_count = 45
        self.atk2_ani_count_2nd = 15
        self.atk3_ani_count = 20
        self.atk3_ani_count_2nd = self.atk2_ani_count_2nd
        self.atk4_ani_count = None

        self.raw_sp_atk1_dmg = 12
        self.raw_sp_atk2_dmg = cfg["sp_atk2_rain_dmg"]
        self.raw_sp_atk3_dmg = 50
        self.raw_sp_atk4_dmg = 10
        self.raw_sp_atk4_dmg_2nd = 3

        self.sp_atk3_ani_count = 20
        self.sp_atk4_ani_count = 10
        self.sp_atk4_ani_count_2nd = 10

        # Inherited Attack Damages
        self.atk1_damage = (self.raw_atk1_dmg / self.atk1_ani_count, 0)
        self.atk1_damage_2nd = self.raw_atk1_dmg_2nd
        self.atk2_damage = (cfg["atk2_rain_dmg"] / 40, 0)
        self.atk2_damage_2nd = (cfg["atk2_vortex_dot"] / 40, cfg["atk2_vortex_final"])
        self.atk3_damage = (cfg["atk3_hot_heal"] / 25, 0)
        self.atk3_damage_2nd = cfg["atk3_instant_heal"]

        self.sp_damage = (cfg["sp_bubble_dmg"] / 35, 0)
        self.sp_damage_2nd = (cfg["sp_spiral_dot"] / 42, cfg["sp_spiral_final"])
        self.sp_damage_3rd = (cfg["sp_splash_dmg"] / 15, 0)

        self.sp_atk1_damage = cfg["sp_atk1_surge_tick_dmg"]
        self.sp_atk2_damage = cfg["sp_atk2_rain_dmg"] / 40
        self.sp_atk2_damage_2nd = (cfg["sp_atk2_vortex_dot"] / 30, cfg["sp_atk2_vortex_final"])
        self.sp_atk2_damage_3rd = (cfg["sp_atk2_shot_dot"] / 15, cfg["sp_atk2_shot_final"])
        self.sp_atk3_damage = (cfg["sp_atk3_tide_heal"] / 20, 0)

        # Custom Animation & Delayed Mana States
        self.player_surf_index = 0
        self.player_surf_index_flipped = 0
        self.player_atk1_2nd_index = 0
        self.player_atk1_2nd_index_flipped = 0

        self.mana_mult = 0
        self.atk1_mana_consume = 0
        self.atk2_mana_consume = 0
        self.atk3_mana_consume = 0
        self.atk4_mana_consume = 0
        self.atk1_special_mana_consume = 0
        self.atk2_special_mana_consume = 0
        self.atk3_special_mana_consume = 0
        self.atk4_special_mana_consume = 0

        # ----- Assets -----
        # Sound Effects
        sound1 = [resource_path('assets/sound effects/water princess/water-splash-short.mp3'), 0.8]
        sound2 = [resource_path('assets/sound effects/water princess/water-flowing-sound-.mp3'), 0.8]
        sound3 = [resource_path('assets/sound effects/water princess/drop splash water.mp3'), 0.8]
        sound4 = [resource_path('assets/sound effects/water princess/ice-freezing-sequences-02-116786.mp3'), 0.9]
        sound_1 = [resource_path('assets/sound effects/water princess/water-splash-deep.mp3'), 0.8]
        sound_2 = [resource_path('assets/sound effects/water princess/water-stream.mp3'), 0.8]
        sound_3 = [resource_path('assets/sound effects/water princess/water-splash-02-352021.mp3'), 0.8]

        self.atk1_sound = self.load_sound(sound1[0], sound1[1])
        self.atk2_sound = self.load_sound(sound2[0], sound2[1])
        self.atk3_sound = self.load_sound(sound3[0], sound3[1])
        self.sp_sound = self.load_sound(sound4[0], sound4[1])
        self.sound_1 = self.load_sound(sound_1[0], sound_1[1])
        self.sound_2 = self.load_sound(sound_2[0], sound_2[1])
        self.sound_3 = self.load_sound(sound_3[0], sound_3[1])

        # Skill Icons
        skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\water_princess\472234276_8613137162147060_446401069957588690_n.jpeg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\water_princess\tumblr_8ca04de6143efee03f34ea8c32aca437_a117ed18_1280.png'), (ICON_WIDTH, ICON_HEIGHT))
        skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\water_princess\Screenshot 2025-01-26 221227.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\water_princess\Untitled (1 x 1 in).png'), (ICON_WIDTH, ICON_HEIGHT))
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\water_princess\placeholder.png'), (ICON_WIDTH, ICON_HEIGHT))

        special_skill_1_icon = skill_1_icon
        special_skill_2_icon = skill_2_icon
        special_skill_3_icon = skill_3_icon
        special_skill_4_icon = skill_4_icon

        # Character Frame Source
        basic_ani = [resource_path(r'assets\characters\Water princess\png\08_2_atk\2_atk_'), 21, 0]
        atk1_ani_2nd = [resource_path(r'assets\characters\Water princess\png\12_defend\defend_'), 12, 0]
        jump_ani = [resource_path(r'assets\characters\Water princess\png\04_j_up\j_up_'), WATER_PRINCESS_JUMP_COUNT, 0]
        run_ani = [resource_path(r'assets\characters\Water princess\png\02_walk\walk_'), WATER_PRINCESS_RUN_COUNT, 0]
        surf_ani = [resource_path(r'assets\characters\Water princess\png\03_surf\surf_'), WATER_PRINCESS_SURF_COUNT, 0]
        idle_ani = [resource_path(r'assets\characters\Water princess\png\01_idle\idle_'), WATER_PRINCESS_IDLE_COUNT, 0]
        atk1_ani = [resource_path(r'assets\characters\Water princess\png\07_1_atk\1_atk_'), WATER_PRINCESS_ATK1_COUNT, 0]
        atk2_ani = [resource_path(r'assets\characters\Water princess\png\09_3_atk\3_atk_'), WATER_PRINCESS_ATK2_COUNT, 0]
        atk3_ani = [resource_path(r'assets\characters\Water princess\png\11_heal\heal_'), WATER_PRINCESS_ATK3_COUNT, 0]
        sp_ani = [resource_path(r'assets\characters\Water princess\png\10_sp_atk\sp_atk_'), WATER_PRINCESS_SP_COUNT, 0]
        death_ani = [resource_path(r'assets\characters\Water princess\png\14_death\death_'), WATER_PRINCESS_DEATH_COUNT, 0]

        # Load Attack Frames
        self.atk1 = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\1.PNG"),
            frame_width=100,
            frame_height=100,
            rows=8,
            columns=5,
            scale=WATER_PRINCESS_ATK1_SIZE,
            rotation=0,
        )
        self.atk2 = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\2.PNG"),
            frame_width=100,
            frame_height=100,
            rows=8,
            columns=5,
            scale=WATER_PRINCESS_ATK2_SIZE,
            rotation=0,
        )
        self.atk2_rain = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\1.PNG"),
            frame_width=100,
            frame_height=100,
            rows=8,
            columns=5,
            scale=6,
            rotation=-45,
        )
        self.atk2_rain_flipped = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\1.PNG"),
            frame_width=100,
            frame_height=100,
            rows=8,
            columns=5,
            scale=6,
            rotation=45,
        )
        self.atk3 = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\3.PNG"),
            frame_width=100,
            frame_height=100,
            rows=5,
            columns=5,
            scale=WATER_PRINCESS_ATK3_SIZE,
            rotation=0,
        )
        self.sp = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\4.PNG"),
            frame_width=100,
            frame_height=100,
            rows=7,
            columns=5,
            scale=WATER_PRINCESS_SP_SIZE,
            rotation=0,
        )
        self.watershot = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\watershot.PNG"),
            frame_width=100,
            frame_height=100,
            rows=3,
            columns=5,
            scale=1,
            rotation=0,
        )
        self.watershot_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\attacks\water princess\watershot.PNG"),
            frame_width=100,
            frame_height=100,
            rows=3,
            columns=5,
            scale=1,
            rotation=0,
        )

        self.sp_atk1 = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\sp_atk1.PNG"),
            frame_width=100,
            frame_height=100,
            rows=5,
            columns=5,
            scale=1.5,
            rotation=0,
        )
        self.sp_atk2 = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\sp_atk2.PNG"),
            frame_width=100,
            frame_height=100,
            rows=6,
            columns=5,
            scale=2,
            rotation=0,
        )
        self.sp_atk3 = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\sp_atk3.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=1.2,
            rotation=0,
        )
        self.sp_atk4 = load_attack(
            filepath=resource_path(r"assets\attacks\water princess\sp_atk4.PNG"),
            frame_width=100,
            frame_height=100,
            rows=7,
            columns=5,
            scale=4,
            rotation=0,
        )

        self.sp1 = self.load_img_frames_numbering_method_simple(
            resource_path(r"assets\attacks\water princess\atk4\spiral\water900"), 42, starts_at_zero=True, size=0.2
        )
        self.sp2 = self.load_img_frames_numbering_method_simple(
            resource_path(r"assets\attacks\water princess\atk4\splash big\water400"), 16, starts_at_zero=True, size=0.3
        )
        self.basic_atk1 = self.load_img_frames_numbering_method_simple(
            resource_path(r"assets\attacks\water princess\basic_atk1\water600"), 12, starts_at_zero=True, rotate=90, size=0.15
        )
        self.basic_atk1_flipped = self.load_img_frames_numbering_method_simple(
            resource_path(r"assets\attacks\water princess\basic_atk1\water600"), 12, starts_at_zero=True, rotate=-90, flip=True, size=0.15
        )
        self.basic_atk2 = self.load_img_frames_numbering_method_simple(
            resource_path(r"assets\attacks\water princess\basic_atk2\water5_"), 31, starts_at_zero=True, size=0.5, flip=True
        )
        self.basic_atk2_flipped = self.load_img_frames_numbering_method_simple(
            resource_path(r"assets\attacks\water princess\basic_atk2\water5_"), 31, starts_at_zero=True, size=0.6
        )

        # Load Character Frames
        self.player_basic = self.load_img_frames(basic_ani[0], basic_ani[1], basic_ani[2], self.char_size)
        self.player_basic_flipped = self.load_img_frames_flipped(basic_ani[0], basic_ani[1], basic_ani[2], self.char_size)

        self.player_jump = self.load_img_frames(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_jump_flipped = self.load_img_frames_flipped(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_idle = self.load_img_frames(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_idle_flipped = self.load_img_frames_flipped(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_run = self.load_img_frames(run_ani[0], run_ani[1], run_ani[2], self.char_size)
        self.player_run_flipped = self.load_img_frames_flipped(run_ani[0], run_ani[1], run_ani[2], self.char_size)

        self.player_surf = self.load_img_frames(surf_ani[0], surf_ani[1], surf_ani[2], self.char_size)
        self.player_surf_flipped = self.load_img_frames_flipped(surf_ani[0], surf_ani[1], surf_ani[2], self.char_size)

        self.player_atk1_2nd = self.load_img_frames(atk1_ani_2nd[0], atk1_ani_2nd[1], atk1_ani_2nd[2], self.char_size)
        self.player_atk1_2nd_flipped = self.load_img_frames_flipped(atk1_ani_2nd[0], atk1_ani_2nd[1], atk1_ani_2nd[2], self.char_size)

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
        self.recalculate_resistances()
        self.basic_attack_cooldown = self.calculate_basic_attack_interval()
        self.basic_attack_animation_speed = self.calculate_attack_animation_speed()

        self.speed = RUNNING_SPEED * cfg["move_speed_mult"]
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
        self.lowest_mana_cost = self.mana_cost_list[0]

        # ----- Basic Skills -----
        self.attacks = [
            Attacks(
                skill_rect=self.skill_1_rect,
                skill_img=skill_1_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[0],
                cooldown=self.atk1_cooldown,
                damage=[self.atk1_damage_2nd, 0],
                skill_name='Aqua Mend',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Duration': [f'{self.atk1_rain_duration_ms / 1000:.1f}s', 'white'],
                    'Type': ['Burst / Aura', 'white'],
                },
                skill_desc=(
                    f'Unleashes a water burst and conjures a {self.atk1_rain_duration_ms / 1000:.1f}s rain zone.@'
                    f'Standing still inside the rain boosts Healing Restoration@'
                    f'by +{int(round(self.atk1_heal_restore_bonus * 100))}% and Health Regen by +{int(round(self.atk1_hp_regen_bonus * 100))}%.@'
                    f'Drains mana over time (20% reduced cost).'
                ),
            ),
            Attacks(
                skill_rect=self.skill_2_rect,
                skill_img=skill_2_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[1],
                cooldown=self.atk2_cooldown,
                damage=[
                    (self.atk2_damage[0] * len(self.atk2_rain))
                    + (self.atk2_damage_2nd[0] * len(self.atk2)),
                    self.atk2_damage_2nd[1],
                ],
                skill_name='Monsoon Torrent',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Type': ['AoE', 'white'],
                },
                skill_desc=(
                    'Summons 2 heavy rainstorms and 5 circling water@'
                    'vortices across the arena (waves do not stack).@'
                    '- Rainstorms: 24 | Vortices: 10 (Total: 34)@'
                    '- Drains mana over time (20% reduced cost)'
                ),
            ),
            Attacks(
                skill_rect=self.skill_3_rect,
                skill_img=skill_3_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[2],
                cooldown=self.atk3_cooldown,
                damage=[
                    self.atk3_damage_2nd + (self.atk3_damage[0] * len(self.atk3)),
                    self.atk3_damage[1],
                ],
                skill_name='Tidal Blessing',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Heal': [0, 'green'],
                    'Duration': [f'{len(self.atk3) * 0.1:.1f}s', 'white'],
                },
                skill_desc=(
                    f'Surrounds herself with a soothing water aura,@'
                    f'instantly restoring health and healing over time.@'
                    f'Drains mana over time (20% reduced cost).@'
                    f'- Instant Heal: {int(self.atk3_damage_2nd)}@'
                    f'- Heal Over Time: {int(self.atk3_damage[0] * len(self.atk3))} over {len(self.atk3) * 0.1:.1f}s'
                ),
            ),
            Attacks(
                skill_rect=self.skill_4_rect,
                skill_img=skill_4_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[3],
                cooldown=self.sp_cooldown,
                damage=[
                    (self.sp_damage[0] * len(self.sp))
                    + (self.sp_damage_2nd[0] * len(self.sp1))
                    + (self.sp_damage_3rd[0] * len(self.sp2)),
                    self.sp_damage_2nd[1],
                ],
                skill_name="Leviathan's Vortex",
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Invulnerability': ['True', 'green'],
                    'Damage': [0, 'red'],
                    'Type': ['Freeze / Stun', 'white'],
                },
                skill_desc=(
                    'Unleashes a freezing bubble, spiraling surge,@'
                    'and delayed tidal splash in front of her.@'
                    'Freezes and stuns enemies caught in the vortex.@'
                    '- Grants invulnerability during cast@'
                    '- Drains mana over time (20% reduced cost)'
                ),
            ),
            Attacks(
                mana_cost=0,
                cooldown=self.basic_attack_cooldown,
                mana=self.mana,
                skill_rect=self.basic_icon_rect,
                skill_img=self.basic_icon,
                hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc=(
                    f'Performs a 3-hit water combo strike.@'
                    f'- Hit multipliers: {self.atk_instance[0]:g}x / {self.atk_instance[1]:g}x / {self.atk_instance[2]:g}x'
                ),
            ),
            Attacks(
                skill_rect=self.special_rect,
                skill_img=special_icon,
                mana=0,
                mana_cost=0,
                special_skill=True,
                cooldown=0,
                skill_name='Activate Special',
                skill_stats={
                    'Type': ['Special', 'white'],
                    'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS - 1) * 100, 1)}%', 'green'],
                    'Move Speed': ['+ 32.5%', 'green'],
                    'Duration': ['20s', 'white'],
                },
                skill_desc=(
                    'Surfs on water waves, unlocking empowered@'
                    'skills and +32.5% move speed.@'
                    'Trait: Delayed mana drain cost reduction@'
                    'increases from 20% to 25%.'
                ),
            ),
        ]

        # ----- Special Skills -----
        self.attacks_special = [
            Attacks(
                skill_rect=self.special_skill_1_rect,
                skill_img=special_skill_1_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[0],
                cooldown=self.atk1_cooldown,
                damage=[(self.sp_atk1_damage * len(self.sp_atk1)) + self.atk1_damage_2nd, 0],
                skill_name='Glacial Surge',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Damage': [0, 'red'],
                    'Type': ['Freeze / Stun', 'white'],
                    'Duration': ['2.5s', 'white'],
                },
                skill_desc=(
                    f'Launches a freezing water surge and burst@'
                    f'slash in front, stunning and freezing enemies.@'
                    f'Drains mana over time (25% reduced cost).@'
                    f'- Surge DoT: {self.sp_atk1_damage * len(self.sp_atk1):.0f} | Burst: {int(self.atk1_damage_2nd)} | Freeze: 2.5s'
                ),
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect,
                skill_img=special_skill_2_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[1],
                cooldown=self.atk2_cooldown,
                damage=[
                    (self.sp_atk2_damage * len(self.atk2_rain))
                    + (self.sp_atk2_damage_2nd[0] * len(self.sp_atk2))
                    + (self.sp_atk2_damage_3rd[0] * len(self.watershot)),
                    self.sp_atk2_damage_2nd[1] + self.sp_atk2_damage_3rd[1],
                ],
                skill_name='Abyssal Deluge',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Damage': [0, 'red'],
                    'Type': ['AoE / Slow', 'white'],
                },
                skill_desc=(
                    'Calls down amplified rainstorms, 5 water@'
                    'vortices, and 10 rapid water shots (waves do@'
                    'not stack). Slows enemies by 50% on contact.@'
                    '- Rains: 28 | Vortex: 9 | Shot: 11 (Total: 48)'
                ),
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect,
                skill_img=special_skill_3_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[2],
                cooldown=self.atk3_cooldown,
                damage=[
                    (self.atk3_damage_2nd / 2) + (self.sp_atk3_damage[0] * len(self.sp_atk3) * 2),
                    self.sp_atk3_damage[1],
                ],
                skill_name='Oceanic Renewal',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Heal': [0, 'green'],
                    'Duration': [f'{len(self.sp_atk3) * 0.12 * 2:.1f}s', 'white'],
                },
                skill_desc=(
                    f'Channels twin healing tides around herself,@'
                    f'granting an instant heal plus extended@'
                    f'healing over time. Drains mana (25% reduced).@'
                    f'- Instant Heal: {int(self.atk3_damage_2nd / 2)}@'
                    f'- Twin Tides Heal: {int(self.sp_atk3_damage[0] * len(self.sp_atk3) * 2)} over {len(self.sp_atk3) * 0.12 * 2:.1f}s'
                ),
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect,
                skill_img=special_skill_4_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[3],
                cooldown=self.sp_cooldown,
                damage=[
                    (self.sp_damage[0] * len(self.sp))
                    + (self.sp_damage_2nd[0] * len(self.sp1))
                    + (self.sp_damage_3rd[0] * len(self.sp2))
                    + 2 * self.sp_atk2_damage_3rd[1],
                    self.sp_damage_2nd[1],
                ],
                skill_name='Maelstrom Surge',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Invulnerability': ['True', 'green'],
                    'Damage': [0, 'red'],
                    'Type': ['Freeze / Stun', 'white'],
                },
                skill_desc=(
                    'Unleashes twin freezing surges, an advancing@'
                    'spiral, a distant crash, and 5 water-shot volleys@'
                    'that freeze and stun enemies across the lane.@'
                    '- Grants invulnerability during cast@'
                    '- Drains mana over time (25% reduced cost)'
                ),
            ),
            Attacks(
                mana_cost=0,
                cooldown=self.basic_attack_cooldown,
                mana=self.mana,
                skill_rect=self.basic_icon_rect,
                skill_img=self.basic_icon,
                hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc=(
                    f'Performs an empowered 3-hit water combo.@'
                    f'- Deals {DEFAULT_BASIC_ATK_DMG_BONUS:g}x damage '
                    f'({self.special_instance[0]:g}x / {self.special_instance[1]:g}x / {self.special_instance[2]:g}x)@'
                    f'- Final strike freezes enemy on hit'
                ),
            ),
        ]

        self.bind_skill_hero_refs()

        self.skill_iframes_config = dict(cfg["iframes"])

    def draw_movement_status(self, screen, display=True):
        super().draw_movement_status(screen, display)

    def update_mana_values(self):
        self.mana_mult = self.HERO_CONFIG["mana_discount_basic"] if not self.special_active else self.HERO_CONFIG["mana_discount_special"]
        self.atk1_mana_consume = (self.attacks[0].mana_cost / 40) - ((self.attacks[0].mana_cost / 40) * self.mana_mult)
        self.atk2_mana_consume = (self.attacks[1].mana_cost / 40) - ((self.attacks[1].mana_cost / 40) * self.mana_mult)
        self.atk3_mana_consume = (self.attacks[2].mana_cost / 25) - ((self.attacks[2].mana_cost / 25) * self.mana_mult)
        self.atk4_mana_consume = (self.attacks[3].mana_cost / 35) - ((self.attacks[3].mana_cost / 35) * self.mana_mult)

        self.atk1_special_mana_consume = (self.attacks_special[0].mana_cost / 25) - ((self.attacks_special[0].mana_cost / 25) * self.mana_mult)
        self.atk2_special_mana_consume = (self.attacks_special[1].mana_cost / 40) - ((self.attacks_special[1].mana_cost / 40) * self.mana_mult)
        self.atk3_special_mana_consume = (self.attacks_special[2].mana_cost / 25) - ((self.attacks_special[2].mana_cost / 25) * self.mana_mult)
        self.atk4_special_mana_consume = (self.attacks_special[3].mana_cost / 35) - ((self.attacks_special[3].mana_cost / 35) * self.mana_mult)

    def _is_standing_in_aqua_mend(self) -> bool:
        """Return True while standing still (not running/jumping/moving) inside an active S1 Aqua Mend rain zone."""
        zones = getattr(self, '_aqua_mend_zones', None)
        if not zones:
            return False
        alive_zones = [z for z in zones if z is not None and z.alive()]
        if len(alive_zones) != len(zones):
            self._aqua_mend_zones = alive_zones
        if not alive_zones:
            return False
        if (
            getattr(self, 'running', False)
            or getattr(self, 'jumping', False)
            or getattr(self, 'stunned', False)
            or getattr(self, '_aqua_mend_moved', False)
        ):
            return False
        hb = getattr(self, 'hitbox_rect', None)
        has_hb = hb is not None and hb.width > 0 and hb.height > 0
        cx, cy = self.get_body_center() if hasattr(self, 'get_body_center') else (int(self.x_pos), int(self.y_pos - 40))
        for z in alive_zones:
            if not getattr(z, 'delay_triggered', False):
                continue
            zhb = getattr(z, 'hitbox_rect', None)
            if zhb is None:
                continue
            if (has_hb and zhb.colliderect(hb)) or zhb.collidepoint(cx, cy):
                return True
        return False

    def get_heal_multiplier(self) -> float:
        """Boost active Healing Restoration by +atk1_heal_restore_bonus (+20%) while standing still in S1 rain."""
        now_ms = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
        grievous = (1.0 - self.grievous_wounds_reduction) if now_ms < getattr(self, 'grievous_wounds_until', 0) else 1.0
        rain_bonus = float(getattr(self, 'atk1_heal_restore_bonus', 0.20)) if self._is_standing_in_aqua_mend() else 0.0
        return max(0.0, 1.0 + getattr(self, 'heal_received_per', 0.0) + rain_bonus) * max(0.0, grievous)

    def get_effective_health_regen(self) -> float:
        """Boost per-frame Health Regeneration by +atk1_hp_regen_bonus (+20%) while standing still in S1 rain."""
        base_eff = super().get_effective_health_regen()
        if base_eff > 0.0 and self._is_standing_in_aqua_mend():
            return base_eff * (1.0 + float(getattr(self, 'atk1_hp_regen_bonus', 0.20)))
        return base_eff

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
                jump_force_modifier=-0.05,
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
                    rain_fd = float(self.atk1_rain_duration_ms) / max(1, len(self.atk1))
                    rain_zone = Attack_Display(
                        x=self.attack_position(self.rect, 'x', 80, True),
                        y=self.attack_position(self.rect, 'y', 40, False),
                        frames=self.attack_frame_count(self.atk1, self.atk1),
                        frame_duration=rain_fd,
                        repeat_animation=1,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, self.calculate_attack_delay(300)),
                        sound=(True, self.atk1_sound, None, None),
                        moving=False,
                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4,
                        heal=False,
                        heal_enemy=False,
                        heal_allies=False,
                        continuous_dmg=False,
                        disable_collide=True,
                        consume_mana=[True, self.atk1_mana_consume],
                        status_effect='self_zone',
                    )
                    rain_zone._require_standing_still = True
                    rain_zone._source_skill_icon = getattr(self.attacks[0], 'skill_img', None)
                    rain_zone._source_skill_name = getattr(self.attacks[0], 'skill_name', 'Aqua Mend')
                    rain_zone._source_hero_name = 'Water Princess'
                    rain_zone._source_is_special = False
                    rain_zone._source_skill_idx = 0
                    self._aqua_mend_zones.append(rain_zone)
                    attack_display.add(rain_zone)

                    burst_atk = Attack_Display(
                        x=self.attack_position(self.rect, 'x', 70, True),
                        y=self.attack_position(self.rect, 'y', 80, False),
                        frames=self.attack_frame_count(self.basic_slash, self.basic_slash_flipped),
                        frame_duration=100,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.atk1_damage_2nd,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, self.calculate_attack_delay(300)),
                        sound=(True, self.atk2_sound, None, None),
                        moving=True,
                        hitbox_scale_x=0.7,
                        hitbox_scale_y=0.6,
                        heal=False,
                        heal_enemy=False,
                        heal_allies=False,
                        continuous_dmg=False,
                        consume_mana=[False, self.atk1_mana_consume],
                    )
                    attack_display.add(burst_atk)

                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    for i in [
                        (80, 40, 100, self.sp_atk1_damage, 0, self.atk1_sound, False, 0.2, 0.4, False, False, True, True, (self.sp_atk1, self.sp_atk1)),
                        (70, 80, 100, self.atk1_damage_2nd, 0, self.sp_sound, True, 0.7, 1.2, False, False, False, False, (self.basic_slash, self.basic_slash_flipped)),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[0], True),
                            y=self.attack_position(self.rect, 'y', i[1], False),
                            frames=self.attack_frame_count(i[13][0], i[13][1]),
                            frame_duration=i[2],
                            repeat_animation=1,
                            speed=0,
                            dmg=i[3],
                            final_dmg=i[4],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            delay=(True, 300),
                            sound=(True, i[5], None, None),
                            moving=i[6],
                            hitbox_scale_x=i[7],
                            hitbox_scale_y=i[8],
                            heal=i[9],
                            heal_enemy=i[10],
                            continuous_dmg=i[11],
                            stun=(i[11], 0),
                            consume_mana=[i[12], self.atk1_special_mana_consume],
                            stop_movement=(True, 1, 2),
                            status_effect='enemy_zone' if i[11] else None,
                        ))

                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1_2nd", ani_index_flipped="player_atk1_2nd")

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    s2_rain_dg = f"wp_s2_rain_{id(self)}_{current_time}"
                    s2_vortex_dg = f"wp_s2_vortex_{id(self)}_{current_time}"
                    for i in [(300, True), (1000, False)]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 350, True),
                            y=self.attack_position(self.rect, 'y', 0, False),
                            frames=self.attack_frame_count(self.atk2_rain, self.atk2_rain_flipped),
                            frame_duration=80,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.atk2_damage[0],
                            final_dmg=self.atk2_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=False,
                            delay=(True, i[0]),
                            sound=(i[1], self.atk2_sound, self.sound_2, None),
                            hitbox_scale_x=0.4,
                            hitbox_scale_y=0.4,
                            consume_mana=[i[1], self.atk2_mana_consume],
                            damage_group_id=s2_rain_dg,
                            damage_group_mode='first_sprite',
                            status_effect='enemy_zone',
                        ))

                    for i in [(300, 170), (800, 340), (1300, 0), (1800, 680), (2300, 510)]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[1], True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=self.attack_frame_count(self.atk2),
                            frame_duration=80,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.atk2_damage_2nd[0],
                            final_dmg=self.atk2_damage_2nd[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=False,
                            delay=(True, i[0]),
                            sound=(True, self.atk1_sound, None, None),
                            hitbox_scale_x=0.4,
                            hitbox_scale_y=0.4,
                            damage_group_id=s2_vortex_dg,
                            damage_group_mode='first_sprite',
                            status_effect='enemy_zone',
                        ))

                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    sp_s2_rain_dg = f"wp_sp_s2_rain_{id(self)}_{current_time}"
                    sp_s2_vortex_dg = f"wp_sp_s2_vortex_{id(self)}_{current_time}"
                    sp_s2_shot_dg = f"wp_sp_s2_shot_{id(self)}_{current_time}"
                    sp_s2_slow_grp = f"wp_sp_s2_slow_{id(self)}_{current_time}"
                    for i in [(300, True), (1000, False)]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 350, True),
                            y=self.attack_position(self.rect, 'y', 0, False),
                            frames=self.attack_frame_count(self.atk2_rain, self.atk2_rain_flipped),
                            frame_duration=80,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.sp_atk2_damage,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=False,
                            delay=(True, i[0]),
                            sound=(True, self.atk2_sound, self.sound_2, self.atk3_sound),
                            hitbox_scale_x=0.4,
                            hitbox_scale_y=0.4,
                            consume_mana=[i[1], self.atk2_special_mana_consume],
                            damage_group_id=sp_s2_rain_dg,
                            damage_group_mode='first_sprite',
                            status_effect='enemy_zone',
                        ))

                    for i in [(300, 170), (800, 340), (1300, 0), (1800, 680), (2300, 510)]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[1], True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=self.attack_frame_count(self.sp_atk2),
                            frame_duration=80,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.sp_atk2_damage_2nd[0],
                            final_dmg=self.sp_atk2_damage_2nd[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=False,
                            delay=(True, i[0]),
                            sound=(True, self.atk1_sound, None, None),
                            hitbox_scale_x=0.4,
                            hitbox_scale_y=0.4,
                            stop_movement=(True, 3, 1, self.HERO_CONFIG["sp_atk2_slow_speed_mult"]),
                            damage_group_id=sp_s2_vortex_dg,
                            damage_group_mode='first_sprite',
                            slow_group_id=sp_s2_slow_grp,
                            status_effect='enemy_zone',
                        ))

                    for i in [(300, 510), (1300, 680), (1800, 0), (2300, 340), (2800, 170)]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[1], True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=self.attack_frame_count(self.watershot_flipped, self.watershot),
                            frame_duration=50,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.sp_atk2_damage_3rd[0],
                            final_dmg=self.sp_atk2_damage_3rd[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=False,
                            delay=(True, i[0]),
                            sound=(True, self.atk1_sound, None, None),
                            hitbox_scale_x=0.7,
                            hitbox_scale_y=0.7,
                            stop_movement=(True, 3, 1, self.HERO_CONFIG["sp_atk2_slow_speed_mult"]),
                            damage_group_id=sp_s2_shot_dg,
                            damage_group_mode='first_sprite',
                            slow_group_id=sp_s2_slow_grp,
                            status_effect='enemy_zone',
                        ))

                    for i in [(600, 680), (1600, 510), (1900, 0), (2200, 170), (2500, 340)]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[1], True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=self.attack_frame_count(self.watershot_flipped, self.watershot),
                            frame_duration=50,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.sp_atk2_damage_3rd[0],
                            final_dmg=self.sp_atk2_damage_3rd[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=False,
                            delay=(True, i[0]),
                            sound=(False, None, None, None),
                            hitbox_scale_x=0.7,
                            hitbox_scale_y=0.7,
                            stop_movement=(True, 3, 1, self.HERO_CONFIG["sp_atk2_slow_speed_mult"]),
                            damage_group_id=sp_s2_shot_dg,
                            damage_group_mode='first_sprite',
                            slow_group_id=sp_s2_slow_grp,
                            status_effect='enemy_zone',
                        ))

                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, False),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=100,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.atk3_damage_2nd,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 400),
                        sound=(True, self.sound_3, None, None),
                        follow_self=True,
                        follow=(False, True),
                        heal=True,
                        self_moving=True,
                        self_kill_collide=True,
                        follow_offset=(0, 0),
                    ))

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, False),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=100,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.atk3_damage[0],
                        final_dmg=self.atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 400),
                        sound=(True, self.atk2_sound, None, None),
                        follow_self=True,
                        follow=(False, True),
                        heal=True,
                        self_moving=False,
                        self_kill_collide=False,
                        follow_offset=(0, 0),
                        consume_mana=[True, self.atk3_mana_consume],
                        status_effect='self_aura',
                    ))

                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, False),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=100,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.atk3_damage_2nd / 2,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 400),
                        sound=(True, self.atk2_sound, None, None),
                        follow_self=True,
                        follow=(False, True),
                        heal=True,
                        self_moving=True,
                        self_kill_collide=True,
                        follow_offset=(0, 0),
                    ))

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, False),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=100,
                        repeat_animation=1,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 400),
                        sound=(True, self.sound_3, None, None),
                        follow_self=True,
                        follow=(False, True),
                        heal=True,
                        self_moving=False,
                        self_kill_collide=False,
                        follow_offset=(0, 0),
                        consume_mana=[True, self.atk3_special_mana_consume],
                    ))

                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, False),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.attack_frame_count(self.sp_atk3),
                        frame_duration=120,
                        repeat_animation=2,
                        speed=0,
                        dmg=self.sp_atk3_damage[0],
                        final_dmg=self.sp_atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 400),
                        sound=(True, self.sp_sound, None, None),
                        follow_self=True,
                        follow=(False, True),
                        heal=True,
                        self_moving=False,
                        self_kill_collide=False,
                        follow_offset=(0, 0),
                        consume_mana=[False, self.atk3_mana_consume],
                        status_effect='self_aura',
                    ))

                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    for i in [
                        (self.sp, 100, (130, -100), (False, 0), (True, 200), (0.55, 0.5), True, self.sp_damage),
                        (self.sp1, 40, (120, 60), (True, 25), (True, 50), (0.3, 0.5), False, self.sp_damage_2nd),
                        (self.sp2, 80, (120, 60), (True, 5), (True, 1500), (0.3, 0.5), False, self.sp_damage_3rd),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[2][0], True),
                            y=self.attack_position(self.rect, 'y', i[2][1], False),
                            frames=self.attack_frame_count(i[0]),
                            frame_duration=i[1],
                            repeat_animation=1,
                            speed=self.directional_speed(5),
                            dmg=i[7][0],
                            final_dmg=i[7][1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True if i[4][1] <= 50 else False, self.sound_2, self.sound_1, self.sound_3),
                            stun=(i[3][0], i[3][1]),
                            delay=(i[4][0], i[4][1]),
                            hitbox_scale_x=i[5][0],
                            hitbox_scale_y=i[5][1],
                            consume_mana=[i[6], self.atk4_mana_consume],
                            stop_movement=(True, 1, 2),
                        ))

                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    for i in [
                        (self.sp, 100, (130, -100), (False, 0), (True, 200), (0.55, 0.5), True, self.sp_damage, (False, 0)),
                        (self.sp_atk4, 50, (130, -100), (False, 0), (True, 200), (0.55, 0.5), True, self.sp_damage, (False, 0)),
                        (self.sp_atk4, 50, (550, -100), (False, 0), (True, 1600), (0.55, 0.5), False, self.sp_damage, (False, 0)),
                        (self.sp1, 40, (120, 60), (True, 25), (True, 50), (0.3, 0.5), False, self.sp_damage_2nd, (True, 4.5)),
                        (self.sp2, 80, (550, 60), (True, 5), (True, 1500), (0.3, 0.5), False, self.sp_damage_3rd, (False, 0)),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[2][0], True),
                            y=self.attack_position(self.rect, 'y', i[2][1], False),
                            frames=self.attack_frame_count(i[0]),
                            frame_duration=i[1],
                            repeat_animation=1,
                            speed=self.directional_speed(i[8][1]),
                            dmg=i[7][0],
                            final_dmg=i[7][1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True if i[4][1] <= 50 else False, self.atk3_sound, self.atk2_sound, self.sound_2),
                            stun=(i[3][0], i[3][1]),
                            delay=(i[4][0], i[4][1]),
                            hitbox_scale_x=i[5][0],
                            hitbox_scale_y=i[5][1],
                            consume_mana=[i[6], self.atk4_special_mana_consume / 2],
                            moving=i[8][0],
                            stop_movement=(True, 1, 2),
                        ))

                    for i in [(100, 130 * 1.23), (300, 191.1 * 1.23), (700, 275 * 1.23), (1100, 369.5 * 1.23), (1500, 550 * 1.23)]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[1], True),
                            y=self.attack_position(self.rect, 'y', 30, False),
                            frames=self.attack_frame_count(self.watershot_flipped, self.watershot),
                            frame_duration=40,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.sp_atk2_damage_3rd[1],
                            final_dmg=self.sp_atk2_damage_3rd[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            delay=(True, i[0]),
                            sound=(True if i[0] <= 100 else False, self.sound_2, self.sound_1, self.sound_3),
                            hitbox_scale_x=0.7,
                            hitbox_scale_y=0.7,
                        ))

                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    for i in [
                        (200, self.basic_atk2, self.basic_atk2_flipped, 30, (50, 60, 0.4, 0.2), self.basic_attack_damage * self.atk_instance[0]),
                        (1000, self.basic_slash, self.basic_slash_flipped, 100, (70, 80, 0.8, 0.6), self.basic_attack_damage * self.atk_instance[1]),
                        (2200, self.basic_atk1, self.basic_atk1_flipped, 80, (60, 75, 0.75, 0.2), self.basic_attack_damage * self.atk_instance[2]),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[4][0], True),
                            y=self.attack_position(self.rect, 'y', i[4][1], False),
                            frames=self.attack_frame_count(i[1], i[2]),
                            frame_duration=i[3],
                            repeat_animation=1,
                            speed=0,
                            dmg=i[5],
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True, self.basic_sound, None, None),
                            delay=(True, self.calculate_attack_delay(i[0])),
                            moving=True,
                            hitbox_scale_x=i[4][2],
                            hitbox_scale_y=i[4][3],
                            is_basic_attack=True,
                        ))

                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="basic_attacking", ani_index="player_basic", ani_index_flipped="player_basic")
                    self.basic_sound.play()
                    self.modify_attack_state(current_time, 'basic')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    for i in [
                        (200, self.basic_atk2, self.basic_atk2_flipped, 30, (50, 60, 0.4, 0.2), self.basic_attack_damage * self.special_instance[0], (False, 1, 1)),
                        (1000, self.basic_slash, self.basic_slash_flipped, 100, (70, 80, 0.8, 0.6), self.basic_attack_damage * self.special_instance[1], (False, 1, 1)),
                        (2200, self.basic_atk1, self.basic_atk1_flipped, 80, (60, 75, 0.75, 0.2), self.basic_attack_damage * self.special_instance[2], (True, 1, 1)),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[4][0], True),
                            y=self.attack_position(self.rect, 'y', i[4][1], False),
                            frames=self.attack_frame_count(i[1], i[2]),
                            frame_duration=i[3],
                            repeat_animation=1,
                            speed=0,
                            dmg=i[5],
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True, self.basic_sound, None, None),
                            delay=(True, self.calculate_attack_delay(i[0])),
                            moving=True,
                            hitbox_scale_x=i[4][2],
                            hitbox_scale_y=i[4][3],
                            stop_movement=i[6],
                            is_basic_attack=True,
                        ))

                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(running=False, animation="basic_attacking", ani_index="player_basic", ani_index_flipped="player_basic")
                    self.basic_sound.play()
                    self.modify_attack_state(current_time, 'basic')

        elif self.is_pressing(special_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.special >= MAX_SPECIAL:
                    self.special_active = True
                    self.special_sound.play()

    def run_animation(self, animation_speed=0):
        if not self.special_active:
            if self.facing_right:
                self.player_run_index, _ = self.animate(self.player_run, self.player_run_index, loop=True)
            else:
                self.player_run_index_flipped, _ = self.animate(self.player_run_flipped, self.player_run_index_flipped, loop=True)
        else:
            if self.facing_right:
                self.player_surf_index, _ = self.animate(self.player_surf, self.player_surf_index, loop=True)
            else:
                self.player_surf_index_flipped, _ = self.animate(self.player_surf_flipped, self.player_surf_index_flipped, loop=True)

        self.last_atk_time -= animation_speed

    def simple_idle_animation(self, animation_speed=0):
        if not self.special_active:
            if self.facing_right:
                self.player_idle_index, _ = self.animate(self.player_idle, self.player_idle_index, loop=True)
            else:
                self.player_idle_index_flipped, _ = self.animate(self.player_idle_flipped, self.player_idle_index_flipped, loop=True)
        else:
            if self.facing_right:
                self.player_surf_index, _ = self.animate(self.player_surf, self.player_surf_index, loop=True)
            else:
                self.player_surf_index_flipped, _ = self.animate(self.player_surf_flipped, self.player_surf_index_flipped, loop=True)

        self.last_atk_time -= animation_speed

    def atk1_animation(self, animation_speed=0):
        if not self.special_active:
            if self.facing_right:
                self.player_atk1_index, self.attacking1 = self.animate(self.player_atk1, self.player_atk1_index, loop=False)
            else:
                self.player_atk1_index_flipped, self.attacking1 = self.animate(self.player_atk1_flipped, self.player_atk1_index_flipped, loop=False)
        else:
            if self.facing_right:
                self.player_atk1_2nd_index, self.attacking1 = self.animate(self.player_atk1_2nd, self.player_atk1_2nd_index, loop=False)
            else:
                self.player_atk1_2nd_index_flipped, self.attacking1 = self.animate(self.player_atk1_2nd_flipped, self.player_atk1_2nd_index_flipped, loop=False)

        self.attacking1 = self._reconcile_p2_attack_flag(self.attacking1, '_host_attacking1')
        self.last_atk_time -= animation_speed

    def update(self):
        if not self.is_dead() and not getattr(self, 'reviving', False):
            self.player_death_index = 0
            self.player_death_index_flipped = 0

        if self.is_dead():
            self.play_death_animation()
        elif getattr(self, 'reviving', False):
            self.update_revive()
        elif self.jumping:
            self.jump_animation()
        elif self.running and not self.jumping:
            self.run_animation(animation_speed=self.running_animation_speed)
        elif self.attacking1:
            self.atk1_animation()
        elif self.attacking2:
            self.atk2_animation(-4)
        elif self.attacking3:
            self.atk3_animation()
        elif self.sp_attacking:
            self.sp_animation()
        elif self.basic_attacking:
            self.basic_animation()
        else:
            self.simple_idle_animation(RUNNING_ANIMATION_SPEED)

        # Apply gravity
        self.y_velocity += DEFAULT_GRAVITY
        self.y_pos += self.y_velocity

        # Update the player's position
        self.rect.midbottom = (self.x_pos, self.y_pos)

        # Track whether Water Princess stayed still this frame (for S1 Aqua Mend rain aura)
        if self._aqua_mend_prev_x is None:
            self._aqua_mend_moved = False
        else:
            self._aqua_mend_moved = abs(float(self.x_pos) - float(self._aqua_mend_prev_x)) > 0.5
        self._aqua_mend_prev_x = float(self.x_pos)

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

        self.update_mana_values()

        super().update()
