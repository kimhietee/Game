from path_helper import resource_path
import pygame
from player import Player
from heroes import Attacks, Attack_Display, load_attack, load_attack_flipped
import global_vars
from global_vars import (
    DEFAULT_CHAR_SIZE_2, DEFAULT_GRAVITY, X_POS_SPACING, START_OFFSET_X,
    SPACING_X, SKILL_Y_OFFSET, DEFAULT_X_POS, ICON_WIDTH, ICON_HEIGHT,
    BASIC_FRAME_DURATION, DEFAULT_ANIMATION_SPEED, DEFAULT_BASIC_ATK_DMG_BONUS,
    SPECIAL_DURATION, MAX_SPECIAL, DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    RUNNING_ANIMATION_SPEED, RUNNING_SPEED, attack_display
)

# Animation Counts
FIRE_KNIGHT_JUMP_COUNT = 20
FIRE_KNIGHT_RUN_COUNT = 8
FIRE_KNIGHT_IDLE_COUNT = 8
FIRE_KNIGHT_ATK1_COUNT = 11
FIRE_KNIGHT_ATK2_COUNT = 19
FIRE_KNIGHT_ATK3_COUNT = 28
FIRE_KNIGHT_SP_COUNT = 18
FIRE_KNIGHT_DEATH_COUNT = 13

# Attack Sprite Scales
FIRE_KNIGHT_ATK1_SIZE = 5
FIRE_KNIGHT_ATK2_SIZE = 1.5
FIRE_KNIGHT_ATK3_SIZE = 2
FIRE_KNIGHT_SP_SIZE = 2.5


class Fire_Knight(Player):
    # =========================================================================
    #  HERO CONFIG — Edit ANY stat, bonus HP, cost, cooldown, damage, burn, or
    #  airborne setting here! Gameplay, Hero Select, and tooltips auto-sync.
    # =========================================================================
    HERO_CONFIG = {
        # --- Base Attributes & Chassis ---
        "str": 35,
        "int": 36,
        "agi": 33,
        "base_armor": 0.07,
        "base_magic_resist": 0.03,
        "bonus_hp": 5,                   # Flat bonus Max HP added on top of STR * 5
        "base_hp_regen": 0.15,           # Trait: +15% base HP regen
        "base_mana_regen": 5.05,
        "base_atk": 1.6,
        "base_atk_speed": 60,
        "base_atk_time_ms": 1800,
        "base_anim_speed": 120,
        "min_anim_speed": 80,
        "atk_speed_mod": 0.5,
        "move_speed_mult": 0.88,         # multiplied by RUNNING_SPEED (2.2 -> 1.94)
        "special_speed_bonus": 0.1,      # +10% move speed while Special mode is active
        # --- Mana Costs (Basic / Special) ---
        "atk1_mana_cost": 30,
        "sp_atk1_mana_discount": 0.30,   # Special S1 costs 30% less (30 -> 21)
        "atk2_mana_cost": 80,
        "atk3_mana_cost": 150,
        "sp_mana_cost": 180,
        # --- Cooldowns (ms, Basic / Special) ---
        "atk1_cooldown": 6500,
        "sp_atk1_cooldown": 3500,
        "atk2_cooldown": 17000,
        "atk3_cooldown": 22000,
        "sp_cooldown": 50000,
        # --- Skill Damages (DoT + final burst) ---
        "atk1_dmg": 10,                  # + atk1_final_dmg (2) = 12
        "atk1_final_dmg": 2,
        "atk2_dmg": 22,                  # + atk2_final_dmg (2) = 24
        "atk2_final_dmg": 2,
        "atk3_dmg": 25,                  # + atk3_final_dmg (5) = 30
        "atk3_final_dmg": 5,
        "atk4_dmg": 40,                  # + atk4_final_dmg (10) = 50
        "atk4_final_dmg": 10,
        "sp_atk1_dmg": 12,               # + sp_atk1_final_dmg (2) = 14
        "sp_atk1_final_dmg": 2,
        "sp_atk2_dmg_mult": 0.4,         # Each pillar = atk2_dmg * 0.4 + 2 = 10.8 (x3 = 32.4)
        "sp_atk2_final_dmg": 2,
        "sp_atk3_dmg": 30,               # + sp_atk3_final_dmg (10) = 40 Scorching Tornado
        "sp_atk3_final_dmg": 10,
        "sp_atk4_wave_dmg": 18,          # Hellfire Blast wave
        "sp_atk4_blast_dmg": 46,         # Hellfire Blast explosion (total 64)
        # --- Airborne, Cascading Pillars & Special Mode Burn ---
        "eruption_airborne_ms": 1600,
        "eruption_airborne_height": 50,
        "sp_eruption_pillars": [(120, 700), (220, 1300), (320, 1900)],  # (x_offset, delay_ms)
        "sp_eruption_frame_duration": 50,
        "sp_eruption_speed": 0,
        "scorching_tornado_airborne_ms": 2000,
        "scorching_tornado_airborne_height": 50,
        "burn_damage": 5,                # Base burn per repeat (x2 repeats = 10 total on S3/S4)
        "burn_duration_ms": 5000,        # Per repeat (x2 repeats = 10.0s total)
        "burn_repeat": 2,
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
        "bonus_hp": HERO_CONFIG["bonus_hp"],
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
        self.name = "Fire Knight"
        self.hitbox_rect = pygame.Rect(0, 0, 50, 90)
        self.x = 50
        self.y = 50
        self.width = 200
        self.char_size = DEFAULT_CHAR_SIZE_2

        # ----- Hero Specifications (populated from HERO_CONFIG) -----
        self.strength = cfg["str"]
        self.intelligence = cfg["int"]
        self.agility = cfg["agi"]
        self.bonus_hp = cfg["bonus_hp"]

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

        self.sp_atk1_mana_cost = int(self.atk1_mana_cost - (self.atk1_mana_cost * cfg["sp_atk1_mana_discount"]))
        self.sp_atk2_mana_cost = self.atk2_mana_cost
        self.sp_atk3_mana_cost = self.atk3_mana_cost
        self.sp_atk4_mana_cost = self.sp_mana_cost

        self.atk1_cooldown = cfg["atk1_cooldown"]
        self.atk2_cooldown = cfg["atk2_cooldown"]
        self.atk3_cooldown = cfg["atk3_cooldown"]
        self.sp_cooldown = cfg["sp_cooldown"]

        self.special_atk1_cooldown = cfg["sp_atk1_cooldown"]
        self.special_atk2_cooldown = self.atk2_cooldown
        self.special_atk3_cooldown = self.atk3_cooldown
        self.special_atk4_cooldown = self.sp_cooldown

        # Skill Settings
        self.eruption_airborne_duration = cfg["eruption_airborne_ms"]
        self.eruption_airborne_distance = cfg["eruption_airborne_height"]
        self.special_eruption_count = list(cfg["sp_eruption_pillars"])
        self.special_eruption_damage_mult = cfg["sp_atk2_dmg_mult"]
        self.special_eruption_cast_range = self.special_eruption_count[-1][0]
        self.special_eruption_frame_duration = cfg["sp_eruption_frame_duration"]
        self.special_eruption_speed = cfg["sp_eruption_speed"]
        self.scorching_tornado_airborne_duration = cfg["scorching_tornado_airborne_ms"]
        self.scorching_tornado_airborne_distance = cfg["scorching_tornado_airborne_height"]

        self.burn_damage = cfg["burn_damage"]
        self.burn_duration = cfg["burn_duration_ms"]
        self.burn_repeat = cfg["burn_repeat"]
        self.basic_attack_burn_damage = self.burn_damage * 0.1
        self.atk1_burn_damage = self.burn_damage * 0.2
        self.atk2_burn_damage = self.burn_damage * 0.4
        self.atk3_burn_damage = self.atk4_burn_damage = self.burn_damage

        # Damage Setup
        self.raw_atk1_dmg = cfg["atk1_dmg"]
        self.raw_atk2_dmg = cfg["atk2_dmg"]
        self.raw_atk3_dmg = cfg["atk3_dmg"]
        self.raw_atk4_dmg = cfg["atk4_dmg"]

        self.atk1_ani_count = 49
        self.atk2_ani_count = 20
        self.atk3_ani_count = 60
        self.atk4_ani_count = 65

        self.raw_sp_atk1_dmg = cfg["sp_atk1_dmg"]
        self.raw_sp_atk2_dmg = cfg["atk2_dmg"] * self.special_eruption_damage_mult
        self.raw_sp_atk3_dmg = cfg["sp_atk3_dmg"]
        self.raw_sp_atk4_dmg = cfg["sp_atk4_wave_dmg"]
        self.raw_sp_atk4_dmg_2nd = cfg["sp_atk4_blast_dmg"]

        self.sp_atk3_ani_count = 20
        self.sp_atk4_ani_count = 10
        self.sp_atk4_ani_count_2nd = 10

        self.base_damage = {
            'atk1dmg': (self.raw_atk1_dmg, cfg["atk1_final_dmg"]),
            'atk2dmg': (self.raw_atk2_dmg, cfg["atk2_final_dmg"]),
            'atk3dmg': (self.raw_atk3_dmg, cfg["atk3_final_dmg"]),
            'atk4dmg': (self.raw_atk4_dmg, cfg["atk4_final_dmg"]),

            'sp_atk1dmg': (self.raw_sp_atk1_dmg, cfg["sp_atk1_final_dmg"]),
            'sp_atk2dmg': (self.raw_sp_atk2_dmg, cfg["sp_atk2_final_dmg"]),
            'sp_atk3dmg': (self.raw_sp_atk3_dmg, cfg["sp_atk3_final_dmg"]),
            'sp_atk4dmg': (self.raw_sp_atk4_dmg, 0),
            'sp_atk4dmg_2nd': (self.raw_sp_atk4_dmg_2nd, 0),
        }

        # ----- Assets -----
        # Sound Effects
        sound1 = [resource_path(r'assets\sound effects\fire_wizard\short-fire-whoosh_1-317280-[AudioTrimmer.com].mp3'), 0.8]
        sound2 = [resource_path(r'assets\sound effects\fire knight\2nd.mp3'), 0.8]
        sound3 = [resource_path(r'assets\sound effects\fire knight\3rrd.mp3'), 0.8]
        sound4 = [resource_path(r'assets\sound effects\fire knight\ult.mp3'), 0.8]
        burn_sfx = [resource_path(r'assets\sound effects\fire_wizard\fire-sound-310285-[AudioTrimmer.com].mp3'), 0.8]

        self.atk1_sound = self.load_sound(sound1[0], sound1[1])
        self.atk2_sound = self.load_sound(sound2[0], sound2[1])
        self.atk3_sound = self.load_sound(sound3[0], sound3[1])
        self.sp_sound = self.load_sound(sound4[0], sound4[1])
        self.burn_sound = self.load_sound(burn_sfx[0], burn_sfx[1])

        # Character Frame Source
        jump_ani = [resource_path(r'assets\characters\fire knight\03_jump\jump_'), FIRE_KNIGHT_JUMP_COUNT, 0]
        run_ani = [resource_path(r'assets\characters\fire knight\02_run\run_'), FIRE_KNIGHT_RUN_COUNT, 0]
        idle_ani = [resource_path(r'assets\characters\fire knight\01_idle\idle_'), FIRE_KNIGHT_IDLE_COUNT, 0]
        atk1_ani = [resource_path(r'assets\characters\fire knight\05_1_atk\1_atk_'), FIRE_KNIGHT_ATK1_COUNT, 0]
        atk2_ani = [resource_path(r'assets\characters\fire knight\06_2_atk\2_atk_'), FIRE_KNIGHT_ATK2_COUNT, 0]
        atk3_ani = [resource_path(r'assets\characters\fire knight\07_3_atk\3_atk_'), FIRE_KNIGHT_ATK3_COUNT, 0]
        sp_ani = [resource_path(r'assets\characters\fire knight\08_sp_atk\sp_atk_'), FIRE_KNIGHT_SP_COUNT, 0]
        death_ani = [resource_path(r'assets\characters\fire knight\11_death\death_'), FIRE_KNIGHT_DEATH_COUNT, 0]

        # Load Character Frames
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

        # Load Attack Frames
        self.atk1 = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\atk1\6_flamelash_spritesheet.png"),
            frame_width=100,
            frame_height=100,
            rows=7,
            columns=7,
            scale=FIRE_KNIGHT_ATK1_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.atk1_flipped = load_attack_flipped(
            filepath=resource_path(r"assets\attacks\fire knight\atk1\6_flamelash_spritesheet.png"),
            frame_width=100,
            frame_height=100,
            rows=7,
            columns=7,
            scale=FIRE_KNIGHT_ATK1_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.atk2 = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\atk2\414.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=FIRE_KNIGHT_ATK2_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.atk3 = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\atk3\D65.PNG"),
            frame_width=100,
            frame_height=100,
            rows=12,
            columns=5,
            scale=FIRE_KNIGHT_ATK3_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.sp = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\sp\D30.PNG"),
            frame_width=100,
            frame_height=100,
            rows=13,
            columns=5,
            scale=FIRE_KNIGHT_SP_SIZE,
            rotation=0,
            frame_duration=100
        )
        # 10 frames initial explosion
        self.sp_special1 = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\021.PNG"),
            frame_width=100,
            frame_height=100,
            rows=2,
            columns=5,
            scale=3,
            rotation=0,
            frame_duration=100
        )
        # 10 frames explosion
        self.sp_special2 = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\038.PNG"),
            frame_width=100,
            frame_height=100,
            rows=2,
            columns=5,
            scale=3,
            rotation=0,
            frame_duration=100
        )
        self.burn = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\D65 cropped.PNG"),
            frame_width=100,
            frame_height=100,
            rows=8,
            columns=5,
            scale=1,
            rotation=0,
            frame_duration=100
        )
        self.atk3_special = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\083.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=FIRE_KNIGHT_ATK2_SIZE,
            rotation=0,
            frame_duration=100
        )

        # Player Image and Rect
        self.image = self.player_idle[self.player_idle_index]
        self.rect = self.image.get_rect(midbottom=(self.x_pos, self.y_pos))

        # Skill Icons Load
        skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\3.png'), (ICON_WIDTH, ICON_HEIGHT))
        skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\4.png'), (ICON_WIDTH, ICON_HEIGHT))
        skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\5.png'), (ICON_WIDTH, ICON_HEIGHT))
        skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\6.png'), (ICON_WIDTH, ICON_HEIGHT))
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\special icon.jpeg'), (ICON_WIDTH, ICON_HEIGHT))

        special_skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\FirebrandIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\ForgeStrikeIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\InfernalLegacyIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire knight\FireShieldIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))

        # ----- Application -----
        self.max_health = (self.strength * self.str_mult) + self.bonus_hp
        self.max_mana = (self.intelligence * self.int_mult)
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

        # Set to new hp/mana
        self.white_health_p1 = self.health
        self.white_mana_p1 = self.mana
        self.white_health_p2 = self.health
        self.white_mana_p2 = self.mana

        # Inherited Attack Damages
        self.atk1_damage = (self.dmg_per_frame(self.base_damage['atk1dmg'][0], self.atk1), self.base_damage['atk1dmg'][1])
        self.atk2_damage = (self.dmg_per_frame(self.base_damage['atk2dmg'][0], self.atk2), self.base_damage['atk2dmg'][1])
        self.atk3_damage = (self.dmg_per_frame(self.base_damage['atk3dmg'][0], self.atk3), self.base_damage['atk3dmg'][1])
        self.sp_damage = (self.dmg_per_frame(self.base_damage['atk4dmg'][0], self.sp), self.base_damage['atk4dmg'][1])

        self.sp_atk1_damage = (self.dmg_per_frame(self.base_damage['sp_atk1dmg'][0], self.atk1), self.base_damage['sp_atk1dmg'][1])
        self.sp_atk2_damage = (self.dmg_per_frame(self.base_damage['sp_atk2dmg'][0], self.atk2), self.base_damage['sp_atk2dmg'][1])
        self.sp_atk3_damage = (self.dmg_per_frame(self.base_damage['sp_atk3dmg'][0], self.atk3_special), self.base_damage['sp_atk3dmg'][1])

        self.special_sp_damage1 = (self.dmg_per_frame(self.base_damage['sp_atk4dmg'][0], self.sp_special1), self.base_damage['sp_atk4dmg'][1])
        self.special_sp_damage2 = (self.dmg_per_frame(self.base_damage['sp_atk4dmg_2nd'][0], self.sp_special2), self.base_damage['sp_atk4dmg_2nd'][1])

        # Distances
        self.eruption_hitbox_size = self.calculate_hitbox_size(self.atk2)
        self.eruption_distance = self.calculate_attack_range(
            self.special_eruption_cast_range,
            self.eruption_hitbox_size,
            self.special_eruption_speed,
            self.atk2_ani_count,
            self.special_eruption_frame_duration,
            repeat=1
        )

        # Skill Icon Rects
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

        # Mana Values
        self.mana_cost_list = [self.atk1_mana_cost, self.atk2_mana_cost, self.atk3_mana_cost, self.sp_mana_cost]
        self.special_mana_cost_list = [self.sp_atk1_mana_cost, self.sp_atk2_mana_cost, self.sp_atk3_mana_cost, self.sp_atk4_mana_cost]
        self.lowest_mana_cost = self.mana_cost_list[0]

        # ----- Basic Skills -----
        self.attacks = [
            Attacks(
                skill_rect=self.skill_1_rect,
                skill_img=skill_1_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[0],
                cooldown=self.atk1_cooldown,
                damage=[self.base_damage['atk1dmg'][0], self.base_damage['atk1dmg'][1]],
                skill_name='Scorching Slash',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red']},
                skill_desc='Imbues attack with flames.@Counts as basic attack.'
            ),
            Attacks(
                skill_rect=self.skill_2_rect,
                skill_img=skill_2_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[1],
                cooldown=self.atk2_cooldown,
                damage=[self.base_damage['atk2dmg'][0], self.base_damage['atk2dmg'][1]],
                skill_name='Eruption',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red']},
                skill_desc=f'Strikes the ground, causing an eruption of fire@that damages enemies in the area. Enemies@caught are airborne for a short duration.@- Airborne duration: {self.eruption_airborne_duration/1000} seconds'
            ),
            Attacks(
                skill_rect=self.skill_3_rect,
                skill_img=skill_3_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[2],
                cooldown=self.atk3_cooldown,
                damage=[self.base_damage['atk3dmg'][0], self.base_damage['atk3dmg'][1]],
                skill_name='Incendiary',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red']},
                skill_desc='Ignites the area with burning fire,@dealing explosion damage after a short delay.'
            ),
            Attacks(
                skill_rect=self.skill_4_rect,
                skill_img=skill_4_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[3],
                cooldown=self.sp_cooldown,
                damage=[self.base_damage['atk4dmg'][0], self.base_damage['atk4dmg'][1]],
                skill_name='Fire of Destruction',
                skill_stats={'Lv': [1, 'blueviolet'], 'Invulnerability': ['True', 'green'], 'Damage': [0, 'red']},
                skill_desc='Unleashes a powerful stream of fire on an area,@dealing large amount of damage to enemies in@its wake. Deals explosion damage at the@end of the attack.'
            ),
            Attacks(
                mana_cost=0,
                cooldown=self.basic_attack_cooldown,
                mana=self.mana,
                skill_rect=self.basic_icon_rect,
                skill_img=self.basic_icon,
                hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red'], 'Ability': ['Burning Blade', 'green']},
                skill_desc=f'Performs a heavy melee strike.@Special mode: Burning Blade deals burn over time.@- Burn damage: {(self.basic_attack_burn_damage) * self.burn_repeat} ({(self.burn_duration/1000) * self.burn_repeat:.0f}s)'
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
                    'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS-1)*100,1)}%', 'green'],
                    'Move Speed': ['+ 10%', 'green'],
                    'Duration': ['20s', 'white']
                },
                skill_desc='Provides unique buffs and abilities to hero.'
            ),
        ]

        for n, atk in enumerate(self.attacks):
            atk.skill_count = n

        # ----- Special Skills -----
        self.attacks_special = [
            Attacks(
                skill_rect=self.special_skill_1_rect,
                skill_img=special_skill_1_icon,
                mana=self.mana,
                mana_cost=self.special_mana_cost_list[0],
                cooldown=self.special_atk1_cooldown,
                damage=[self.base_damage['sp_atk1dmg'][0], self.base_damage['sp_atk1dmg'][1]],
                skill_name='Scorching Slash',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red']},
                skill_desc=f'Imbues attack with flames at faster@rate. Counts as basic attack.@- Burn damage: {(self.atk1_burn_damage) * self.burn_repeat}@- Burn duration: {(self.burn_duration/1000) * self.burn_repeat} seconds'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect,
                skill_img=special_skill_2_icon,
                mana=self.mana,
                mana_cost=self.special_mana_cost_list[1],
                cooldown=self.special_atk2_cooldown,
                damage=[self.base_damage['sp_atk2dmg'][0], self.base_damage['sp_atk2dmg'][1]],
                skill_name='Eruption',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.eruption_distance}' + ' units', 'green'],
                },
                skill_desc=f'Strikes the ground, triggering {len(self.special_eruption_count)} stationary cascading@eruptions that juggle caught enemies forward.@- Pillar count: {len(self.special_eruption_count)} (damage per eruption)@- Interval: 0.6s | Max chained stun: 2.2s@- Burn damage: {(self.atk2_burn_damage) * self.burn_repeat} ({(self.burn_duration/1000) * self.burn_repeat:.0f}s)'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect,
                skill_img=special_skill_3_icon,
                mana=self.mana,
                mana_cost=self.special_mana_cost_list[2],
                cooldown=self.special_atk3_cooldown,
                damage=[self.base_damage['sp_atk3dmg'][0], self.base_damage['sp_atk3dmg'][1]],
                skill_name='Scorching Tornado',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red']},
                skill_desc=f'Strikes the ground with might, bursting scorching@tornado that sets caught enemies to airborne.@- Airborne duration: {(self.scorching_tornado_airborne_duration)/1000:.1f}s@- Burn damage: {(self.atk3_burn_damage) * self.burn_repeat} ({(self.burn_duration/1000) * self.burn_repeat:.0f}s)'
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect,
                skill_img=special_skill_4_icon,
                mana=self.mana,
                mana_cost=self.special_mana_cost_list[3],
                cooldown=self.special_atk4_cooldown,
                damage=[
                    self.base_damage['sp_atk4dmg'][0] + self.base_damage['sp_atk4dmg_2nd'][0],
                    self.base_damage['sp_atk4dmg'][1] + self.base_damage['sp_atk4dmg_2nd'][1]
                ],
                skill_name='Hellfire Blast',
                skill_stats={'Lv': [1, 'blueviolet'], 'Invulnerability': ['True', 'green'], 'Damage': [0, 'red']},
                skill_desc=f'Sets out a wave of fire, dealing damage over time,@then it will explode on an area that deals@massive amount of damage to enemies in its wake.@- Burn damage: {(self.atk4_burn_damage) * self.burn_repeat}@- Burn duration: {(self.burn_duration/1000) * self.burn_repeat} seconds'
            ),
            Attacks(
                mana_cost=0,
                cooldown=self.basic_attack_cooldown,
                mana=self.mana,
                skill_rect=self.basic_icon_rect,
                skill_img=self.basic_icon,
                hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red'], 'Ability': ['Burning Blade', 'green']},
                skill_desc=f'Imbues attacks and spells with fire, dealing@additional burn damage over time.@- Burn damage: {(self.basic_attack_burn_damage) * self.burn_repeat}@- Burn duration: {(self.burn_duration/1000) * self.burn_repeat} seconds'
            ),
        ]

        self.skill_iframes_config = dict(cfg["iframes"])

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
        """The most crucial part of collecting user input.
        - Processes player input each frame, handling movement and skill casting based on state."""
        # ---------- Core ----------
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
                jump_force_modifier=-0.05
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
                        x=self.attack_position(self.rect, 'x', 80, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                        frame_duration=20,
                        repeat_animation=1,
                        speed=self.directional_speed(3.5),
                        dmg=self.atk1_damage[0],
                        final_dmg=self.atk1_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk1_sound, None, None),
                        delay=(True, self.basic_attack_animation_speed * (700 / DEFAULT_ANIMATION_SPEED)),
                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4,
                        status_effect='enemy_zone'
                    ))
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 70, True),
                        y=self.attack_position(self.rect, 'y', 90, False),
                        frames=self.attack_frame_count(self.basic_slash_big, self.basic_slash_flipped_big),
                        frame_duration=BASIC_FRAME_DURATION + 50,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.basic_sound, None, None),
                        delay=(True, self.calculate_attack_delay(700)),
                        moving=True,
                        is_basic_attack=True
                    ))

                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.modify_attack_state(current_time, 'simple')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 80, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                        frame_duration=5,
                        repeat_animation=1,
                        speed=self.directional_speed(3.5),
                        dmg=self.sp_atk1_damage[0],
                        final_dmg=self.sp_atk1_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk1_sound, None, None),
                        delay=(True, self.basic_attack_animation_speed * (700 / DEFAULT_ANIMATION_SPEED)),
                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4,
                        status_effect='enemy_zone'
                    ))

                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 80, True),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.burn,
                        frame_duration=self.burn_duration / len(self.burn),
                        repeat_animation=self.burn_repeat,
                        speed=self.directional_speed(0.5),
                        dmg=0,
                        final_dmg=self.atk1_burn_damage,
                        who_attacks=self,
                        who_attacked=self.target,
                        sound=(True, self.burn_sound, None, None),
                        delay=(True, self.basic_attack_animation_speed * (700 / DEFAULT_ANIMATION_SPEED)),
                        follow=(True, False),
                        follow_offset=(0, 0),
                        status_effect='enemy_stick'
                    ))
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 70, True),
                        y=self.attack_position(self.rect, 'y', 90, False),
                        frames=self.attack_frame_count(self.basic_slash_big, self.basic_slash_flipped_big),
                        frame_duration=BASIC_FRAME_DURATION + 50,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, self.calculate_attack_delay(700)),
                        sound=(True, self.basic_sound, None, None),
                        moving=True,
                        is_basic_attack=True
                    ))

                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.modify_attack_state(current_time, 'simple')

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 130, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk2),
                        frame_duration=self.eruption_airborne_duration / len(self.atk2),
                        repeat_animation=1,
                        speed=self.directional_speed(5),
                        dmg=self.atk2_damage[0],
                        final_dmg=self.atk2_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        stun=(True, self.eruption_airborne_distance),
                        sound=(True, self.atk2_sound, None, None),
                        delay=(True, 700)
                    ))

                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    _fk_trp_group = f"fk_trp_{id(self)}_{current_time}"
                    for idx, i in enumerate(self.special_eruption_count):
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[0], True),
                            y=self.attack_position(self.rect, 'y', 30, False),
                            frames=self.attack_frame_count(self.atk2),
                            frame_duration=self.special_eruption_frame_duration,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.sp_atk2_damage[0],
                            final_dmg=self.sp_atk2_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            stun=(True, 15),
                            stun_chain_group=_fk_trp_group,
                            stun_chain_order=idx,
                            sound=(True, self.atk2_sound, None, None),
                            delay=(True, i[1]),
                            moving=True,
                            continuous_dmg=True
                        ))

                        self.single_target()
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[0], True),
                            y=self.attack_position(self.rect, 'y', 100, False),
                            frames=self.burn,
                            frame_duration=self.burn_duration / len(self.burn),
                            repeat_animation=self.burn_repeat,
                            speed=self.directional_speed(0.5),
                            dmg=0,
                            final_dmg=self.atk2_burn_damage,
                            who_attacks=self,
                            who_attacked=self.target,
                            sound=(True, self.burn_sound, None, None),
                            delay=(True, i[1]),
                            follow=(True, False),
                            follow_offset=(0, 0),
                            status_effect='enemy_stick'
                        ))

                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 180, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=20,
                        repeat_animation=1,
                        speed=self.directional_speed(0.5),
                        dmg=self.atk3_damage[0],
                        final_dmg=self.atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk3_sound, None, None),
                        delay=(True, 700),
                        status_effect='enemy_zone'
                    ))

                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 130, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk3_special),
                        frame_duration=self.scorching_tornado_airborne_duration / len(self.atk3_special),
                        repeat_animation=1,
                        speed=self.directional_speed(5),
                        dmg=self.sp_atk3_damage[0],
                        final_dmg=self.sp_atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        stun=(True, self.scorching_tornado_airborne_distance),
                        sound=(True, self.atk2_sound, None, None),
                        delay=(True, 700)
                    ))

                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 130, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.burn,
                        frame_duration=self.burn_duration / len(self.burn),
                        repeat_animation=self.burn_repeat,
                        speed=self.directional_speed(0.5),
                        dmg=0,
                        final_dmg=self.atk3_burn_damage,
                        who_attacks=self,
                        who_attacked=self.target,
                        sound=(True, self.burn_sound, None, None),
                        delay=(True, 700),
                        follow=(True, False),
                        follow_offset=(0, 0),
                        status_effect='enemy_stick'
                    ))

                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 200, True),
                        y=self.attack_position(self.rect, 'y', -50, False),
                        frames=self.attack_frame_count(self.sp),
                        frame_duration=20,
                        repeat_animation=1,
                        speed=self.directional_speed(5),
                        dmg=self.sp_damage[0],
                        final_dmg=self.sp_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.sp_sound, None, None),
                        hitbox_scale_x=0.7,
                        status_effect='enemy_zone'
                    ))

                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    for i in [
                        (self.sp_special1, False, 100, 230, self.special_sp_damage1[0], self.special_sp_damage1[1]),
                        (self.sp_special2, True, 90, 200, self.special_sp_damage2[0], self.special_sp_damage2[1]),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 250, True),
                            y=self.attack_position(self.rect, 'y', i[2], False),
                            frames=i[0],
                            frame_duration=i[3],
                            repeat_animation=1,
                            speed=self.directional_speed(5),
                            dmg=i[4],
                            final_dmg=i[5],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True, self.sp_sound, None, None),
                            delay=(i[1], 1200),
                            follow=(False, False),
                            status_effect='enemy_zone'
                        ))

                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 220, True),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.burn,
                        frame_duration=self.burn_duration / len(self.burn),
                        repeat_animation=self.burn_repeat,
                        speed=self.directional_speed(0.5),
                        dmg=0,
                        final_dmg=self.atk4_burn_damage,
                        who_attacks=self,
                        who_attacked=self.target,
                        sound=(True, self.burn_sound, None, None),
                        delay=(True, 1200),
                        follow=(True, False),
                        follow_offset=(0, 0),
                        status_effect='enemy_stick'
                    ))

                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 70, True),
                        y=self.attack_position(self.rect, 'y', 90, False),
                        frames=self.attack_frame_count(self.basic_slash_big, self.basic_slash_flipped_big),
                        frame_duration=BASIC_FRAME_DURATION + 50,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.basic_sound, None, None),
                        delay=(True, self.calculate_attack_delay(700)),
                        moving=True,
                        is_basic_attack=True
                    ))

                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.modify_attack_state(current_time, 'basic')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 70, True),
                        y=self.attack_position(self.rect, 'y', 90, False),
                        frames=self.attack_frame_count(self.basic_slash_big, self.basic_slash_flipped_big),
                        frame_duration=BASIC_FRAME_DURATION + 50,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, self.calculate_attack_delay(700)),
                        sound=(True, self.basic_sound, None, None),
                        moving=True,
                        is_basic_attack=True
                    ))

                    self.single_target()
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 70, True),
                        y=self.attack_position(self.rect, 'y', 100, False),
                        frames=self.burn,
                        frame_duration=self.burn_duration / len(self.burn),
                        repeat_animation=self.burn_repeat,
                        speed=self.directional_speed(0.5),
                        dmg=0,
                        final_dmg=self.basic_attack_burn_damage,
                        who_attacks=self,
                        who_attacked=self.target,
                        sound=(True, self.burn_sound, None, None),
                        delay=(True, self.basic_attack_animation_speed * (700 / DEFAULT_ANIMATION_SPEED)),
                        follow=(True, False),
                        follow_offset=(0, 0),
                        status_effect='enemy_stick'
                    ))

                    self.consume_mana(self.attacks_special, 4)
                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")
                    self.basic_sound.play()
                    self.modify_attack_state(current_time, 'basic')

        elif self.is_pressing(special_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and self.special >= MAX_SPECIAL:
                self.special_active = True
                self.special_sound.play()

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
            self.run_animation(self.running_animation_speed - 2)
        elif self.attacking1:
            self.atk1_animation()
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

        # Apply heavy gravity
        self.y_velocity += (DEFAULT_GRAVITY + (DEFAULT_GRAVITY * 0.03))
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

        super().update()
