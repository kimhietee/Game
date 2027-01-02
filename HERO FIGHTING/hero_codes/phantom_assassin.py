from path_helper import resource_path
import pygame
from player import Player
from heroes import Attacks, Attack_Display, load_attack, load_attack_flipped

import global_vars
from global_vars import (
    # icon
    ICON_WIDTH, ICON_HEIGHT, 
    # positioning
    X_POS_SPACING, START_OFFSET_X, SKILL_Y_OFFSET, SPACING_X, JUMP_DELAY,
    DEFAULT_X_POS, DEFAULT_Y_POS, DEFAULT_JUMP_FORCE,
    TOTAL_WIDTH, ZERO_WIDTH,
    # .
    DEFAULT_CHAR_SIZE, DEFAULT_CHAR_SIZE_2,
    # .
    DEFAULT_SPECIAL_SKILL_COOLDOWN,
    DEFAULT_HEALTH_REGENERATION, DEFAULT_MANA_REGENERATION,

    RUNNING_ANIMATION_SPEED, RUNNING_SPEED, DEFAULT_GRAVITY,
    DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    SPECIAL_DURATION, BASIC_FRAME_DURATION,

    BASIC_SLASH_ANIMATION, BASIC_SLASH_SIZE, DEFAULT_BASIC_ATK_DMG_BONUS,

    MAX_SPECIAL,

    screen,

    attack_display
)
class Phantom_Assassin(Player):
    # =========================================================================
    #  HERO CONFIG — Edit ANY stat, trait, cost, cooldown, damage, dash, or
    #  CC setting here! Gameplay, Hero Select, and tooltips auto-sync.
    # =========================================================================
    HERO_CONFIG = {
        # --- Base Attributes & Chassis ---
        "str": 37,
        "int": 40,
        "agi": 34,
        "base_armor": 0.00,
        "base_magic_resist": 0.01,
        "base_hp_regen": 0.0,
        "base_mana_regen": 5.7,
        "base_atk": 1.8,
        "base_atk_speed": 110,
        "base_atk_time_ms": 1450,
        "base_anim_speed": 120,
        "min_anim_speed": 50,
        "atk_speed_mod": 1.2,
        "move_speed_mult": 1.1,          # multiplied by RUNNING_SPEED (2.2 -> 2.42)
        "special_speed_bonus": 0.1,      # +10% move speed while Special mode is active
        # --- Trait: Innate Critical Strike (stacks with Machete) ---
        "crit_chance": 0.18,             # 18% Crit Chance
        "crit_damage": 0.85,             # +85% Crit Damage (185% total crits)
        # --- Mana Costs (Basic / Special) ---
        "atk1_mana_cost": 40,
        "atk2_mana_cost": 70,
        "atk3_mana_cost": 90,
        "sp_mana_cost": 150,
        "sp_atk1_mana_cost": 40,
        "sp_atk2_mana_cost": 70,
        "sp_atk3_mana_cost": 90,
        "sp_atk4_mana_cost": 150,
        # --- Cooldowns (ms, Basic / Special) ---
        "atk1_cooldown": 5500,
        "atk2_cooldown": 12000,
        "atk3_cooldown": 16000,
        "atk4_cooldown": 35000,
        "sp_atk1_cooldown": 5500,
        "sp_atk2_cooldown": 10000,
        "sp_atk3_cooldown": 14000,
        "sp_atk4_cooldown": 35000,
        # --- Skill Damages ---
        "atk1_dmg": 18,                  # Void Slash (Special S1 adds secondary_mult * atk1_dmg)
        "sp_atk1_secondary_dmg_mult": 0.7,  # +70% second slash (18 + 12.6 = 30.6)
        "atk2_dmg": 14,                  # Step Back DoT (+ atk2_final_dmg 5 = 19)
        "atk2_final_dmg": 5,
        "sp_atk2_dmg": 15,               # Special Step Back DoT (+ sp_atk2_final_dmg 10 = 25)
        "sp_atk2_final_dmg": 10,
        "atk3_dmg": 20,                  # Iaido Casualty DoT (+ atk3_final_dmg 5 = 25)
        "atk3_final_dmg": 5,
        "sp_atk3_dmg": 25,               # Special Iaijutsu DoT (+ sp_atk3_final_dmg 5 = 30)
        "sp_atk3_final_dmg": 5,
        "atk4_dmg": 56,                  # Basic S4 Thousand Cuts
        "sp_atk4_dmg": 64,               # Special S4 Thousand Cuts
        # --- Dashes, Projectiles & CC Durations ---
        "void_slash_hitbox_mod": 0.4,
        "void_slash_cast_range": 30,
        "void_slash_speed": 10,
        "sp_void_slash_speed_mult": 0.5,
        "void_slash_delay_ms": 500,
        "sp_void_slash_extra_delay_ms": 500,
        "iaido_delay_ms": 500,
        "step_back_max_distance": 200,
        "iaido_max_distance": 400,
        "thousand_cuts_max_distance": 500,
        "step_back_speed": 7,
        "iaido_speed": 50,
        "thousand_cuts_speed": 80,
        "step_back_slow_speed_mult": 0.3,    # 0.3 = 30% speed remaining (70% Slow)
        "step_back_duration_ms": 1500,
        "sp_step_back_duration_ms": 1500,
        "iaido_freeze_duration_ms": 1300,
        "thousand_cuts_airborne_ms": 1300,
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
        "move_speed": round(RUNNING_SPEED * HERO_CONFIG["move_speed_mult"], 2),
        "base_armor": HERO_CONFIG["base_armor"],
        "base_magic_resist": HERO_CONFIG["base_magic_resist"],
    }

    def __init__(self, player_type, enemy):
        super().__init__(player_type, enemy)
        cfg = self.HERO_CONFIG
        # ----- Core -----
        self.player_type = player_type
        self.name = "Phantom Assassin"
        self.hitbox_rect = pygame.Rect(0, 0, 45, 80)
        self.x = 50
        self.y = 50
        self.width = 200
        self.y_visual_offset = 108

        self.char_size = 1.4    


        # ----- Hero Specifications (populated from HERO_CONFIG) -----
        self.strength = cfg["str"]
        self.intelligence = cfg["int"]
        self.agility = cfg["agi"]

        # Trait: Innate Critical Strike
        self.crit_chance = cfg["crit_chance"]
        self.crit_damage = cfg["crit_damage"]

        self.base_health_regen = cfg["base_hp_regen"]
        self.base_mana_regen = cfg["base_mana_regen"]
        self.base_attack_damage = cfg["base_atk"]

        self.base_attack_speed = cfg["base_atk_speed"]
        self.base_attack_time = cfg["base_atk_time_ms"]
        
        self.base_animation_speed = cfg["base_anim_speed"]
        self.min_animation_speed = cfg["min_anim_speed"]
        self.attack_speed_modifier = cfg["atk_speed_mod"]
        
        self.atk1_mana_cost = cfg["atk1_mana_cost"]
        self.atk2_mana_cost = cfg["atk2_mana_cost"]
        self.atk3_mana_cost = cfg["atk3_mana_cost"]
        self.sp_mana_cost = cfg["sp_mana_cost"]
        
        self.atk1_cooldown = cfg["atk1_cooldown"]
        self.atk2_cooldown = cfg["atk2_cooldown"]
        self.atk3_cooldown = cfg["atk3_cooldown"]
        self.atk4_cooldown = cfg["atk4_cooldown"]
                
        self.sp_atk1_mana_cost = cfg["sp_atk1_mana_cost"]
        self.sp_atk2_mana_cost = cfg["sp_atk2_mana_cost"]
        self.sp_atk3_mana_cost = cfg["sp_atk3_mana_cost"]
        self.sp_atk4_mana_cost = cfg["sp_atk4_mana_cost"]

        self.special_atk1_cooldown = cfg["sp_atk1_cooldown"]
        self.special_atk2_cooldown = cfg["sp_atk2_cooldown"]
        self.special_atk3_cooldown = cfg["sp_atk3_cooldown"]
        self.special_atk4_cooldown = cfg["sp_atk4_cooldown"]

        self.void_slash_hitbox_size_modifier = cfg["void_slash_hitbox_mod"]
        self.void_slash_cast_range = cfg["void_slash_cast_range"]
        self.void_slash_speed = cfg["void_slash_speed"]
        self.secondary_void_slash_speed_multiplier = cfg["sp_void_slash_speed_mult"]
        self.void_slash_delay = cfg["void_slash_delay_ms"]
        self.secondary_void_slash_raw_delay = cfg["sp_void_slash_extra_delay_ms"]
        self.secondary_void_slash_delay = self.void_slash_delay + self.secondary_void_slash_raw_delay
        self.void_slash_damage = cfg["atk1_dmg"]
        self.secondary_void_slash_damage_multiplier = cfg["sp_atk1_secondary_dmg_mult"]

        self.iaido_delay = cfg["iaido_delay_ms"]

        self.step_back_max_distance = cfg["step_back_max_distance"]
        self.iaido_max_distance = cfg["iaido_max_distance"]
        self.thousand_cuts_max_distance = cfg["thousand_cuts_max_distance"]

        self.step_back_speed = cfg["step_back_speed"]
        self.iaido_speed = cfg["iaido_speed"]
        self.thousan_cuts_speed = cfg["thousand_cuts_speed"]

        self.step_back_stun_duration = cfg["step_back_duration_ms"]
        self.iaido_stun_duration = cfg["iaido_freeze_duration_ms"]
        self.thousan_cuts_airborne_duration = cfg["thousand_cuts_airborne_ms"]

        self.special_step_back_stun_duration = cfg["sp_step_back_duration_ms"]

        

        # Damage table
        self.base_damage = {
            'atk1dmg': (self.void_slash_damage, 0),
            'atk2dmg': (cfg["atk2_dmg"], cfg["atk2_final_dmg"]),
            'atk3dmg': (cfg["atk3_dmg"], cfg["atk3_final_dmg"]),
            'atk4dmg': (cfg["atk4_dmg"], 0),

            'atk5dmg': (self.void_slash_damage * self.secondary_void_slash_damage_multiplier, 0),
            'atk6dmg': (cfg["sp_atk2_dmg"], cfg["sp_atk2_final_dmg"]),
            'atk7dmg': (cfg["sp_atk3_dmg"], cfg["sp_atk3_final_dmg"]),
            'atk8dmg': (cfg["sp_atk4_dmg"], 0),
        }

        # Sound Effects
        #   - str [0] file path
        #   - int [1] max volume
        sound1 = [resource_path(r'assets\sound effects\wanderer_magician\shine-8-268901 1.mp3'), 0.8]
        sound2 = [resource_path(r'assets\sound effects\wanderer_magician\wind-chimes-2-199848 2.mp3'), 0.8]
        sound3 = [resource_path(r'assets\sound effects\wanderer_magician\elemental-magic-spell-impact-outgoing-228342 3.mp3'), 0.8]
        sound4 = [resource_path(r'assets\sound effects\wanderer_magician\Rasengan Sound Effect 4.mp3'), 0.8]
        self.sound1 = self.load_sound(sound1[0], sound1[1])
        self.sound2 = self.load_sound(sound2[0], sound2[1])
        self.sound3 = self.load_sound(sound3[0], sound3[1])
        self.sound4 = self.load_sound(sound4[0], sound4[1])


        # Character Frame Source (remove the counting number)
        #   - str [0] file path
        #   - int [1] frame count - turn it into tuple to make it column and rows
        #   - bool [2] starts at zero 
        basic_attack_animation = [resource_path(r'assets\attacks\Basic Attack\wanderer magician\basic atk\basic atk_'), 5, False, 'frames']
        jumping_animation = [resource_path(r'assets\characters\Phantom Assassin\Jump.png'), (1,2), False, 'spritesheet']
        falling_animation = [resource_path(r'assets\characters\Phantom Assassin\Fall.png'), (1,2), False, 'spritesheet']

        running_animation = [resource_path(r'assets\characters\Phantom Assassin\Run.png'), (1,8), False, 'spritesheet']
        idle_animation = [resource_path(r'assets\characters\Phantom Assassin\Idle.png'), (1,8), False, 'spritesheet']
        death_animation = [resource_path(r'assets\characters\Phantom Assassin\Death.png'), (1,6), False, 'spritesheet']
        atk1_animation = [resource_path(r'assets\characters\Phantom Assassin\Attack1.png'), (1,6), False, 'spritesheet']
        atk2_animation = [resource_path(r'assets\characters\Phantom Assassin\Attack2.png'), (1,6), False, 'spritesheet']
        # atk3_animation = [resource_path(r'assets\characters\Phantom Assassin\Attack3.png'), (1,6), False, 'spritesheet']
        # atk4_animation = [resource_path(r'assets\characters\Phantom Assassin\Attack4.png'), (1,6), False, 'spritesheet']


        # Attack Frame Source (remove the counting number)
        #   - str [0] file path
        #   - int [1] frame count
        #   - bool [2] starts at zero
        #   - int [3] size multiplier
        #   - str [4] type: 'frames' or 'spritesheet'
        #   - bool [5] flipped
        # file path,                            frame count, starts at zero, size, type, flipped

        # circle slash 
        atk1 = [resource_path(r'assets\attacks\Phantom Assassin\circle slash.png'), (4, 5), False, 1.5, 'spritesheet', False]
        # cool slashes
        atk2 = [resource_path(r'assets\attacks\Phantom Assassin\cool slashes.png'), (4, 5), False, 3, 'spritesheet', False]
        # dash slash
        atk3 = [resource_path(r'assets\attacks\Phantom Assassin\dash slash.png'), (6, 5), False, 1, 'spritesheet', False]
        # dash
        atk4 = [resource_path(r'assets\attacks\Phantom Assassin\dash.png'), (1, 6), False, 2, 'spritesheet', False]
        # slashes
        atk5 = [resource_path(r'assets\attacks\Phantom Assassin\slashes.png'), (4, 5), False, 3, 'spritesheet', False]
        # x slash
        atk6 = [resource_path(r'assets\attacks\Phantom Assassin\x slash.png'), (3, 5), False, 1, 'spritesheet', False]
        # cool x slash
        atk7 = [resource_path(r'assets\attacks\Phantom Assassin\cool x slash.png'), (2, 5), False, 1, 'spritesheet', False]
        # cool dash slash
        atk8 = [resource_path(r'assets\attacks\Phantom Assassin\cool dash slash.png'), (3, 5), False, 1, 'spritesheet', False]

        # Attack Frame Count
        #   - if not spritesheet, use actual attack count
        self.attack_frames = {
            'atk1frames': atk1[1][0] * atk1[1][1], # 20
            'atk2frames': atk2[1][0] * atk2[1][1], # 20
            'atk3frames': atk3[1][0] * atk3[1][1], # 30
            'atk4frames': atk4[1][0] * atk4[1][1], # 6
            'atk5frames': atk5[1][0] * atk5[1][1], # 20
            'atk6frames': (atk6[1][0] * atk6[1][1]) - 1, # 14 # -1 frame is deleted
            'atk7frames': atk7[1][0] * atk7[1][1], # 10
            'atk8frames': atk8[1][0] * atk8[1][1], # 45

        }

        


        # For projectile damage
        # self.sample = self.base_damage['atk4dmg'][0]

        # Sound volumes are dynamically synced by load_sound() via _DynamicVolumeSound

        # basic slash animation frames
        basic_slash = [resource_path(r'assets\attacks\Basic Attack\1'), BASIC_SLASH_ANIMATION, 1, BASIC_SLASH_SIZE, 0]
        self.basic_slash = self.load_img_frames_flipped_tile_method(basic_slash[0], basic_slash[1], basic_slash[2], basic_slash[3], basic_slash[4], True, False)
        self.basic_slash_flipped = self.load_img_frames_flipped_tile_method(basic_slash[0], basic_slash[1], basic_slash[2], basic_slash[3], basic_slash[4], True, True)
        
        # Skill Icons Source
        default_skill_size = (ICON_WIDTH, ICON_HEIGHT) #touple type shi
        sk_1 = [resource_path(r'assets\skill icons\phantom_assassin\1.jpg'), default_skill_size]
        sk_2 = [resource_path(r'assets\skill icons\phantom_assassin\2.jpg'), default_skill_size]
        sk_3 = [resource_path(r'assets\skill icons\phantom_assassin\3.jpg'), default_skill_size]
        sk_4 = [resource_path(r'assets\skill icons\phantom_assassin\4.jpg'), default_skill_size]
        sp = [resource_path(r'assets\skill icons\phantom_assassin\sp.jpg'), default_skill_size]
        sp_sk_1 = [resource_path(r'assets\skill icons\phantom_assassin\1 sp.jpg'), default_skill_size]
        # sp_sk_2 = [resource_path(r'assets\skill icons\phantom_assassin\2 sp.jpg'), default_skill_size]
        sp_sk_3 = [resource_path(r'assets\skill icons\phantom_assassin\3 sp.jpg'), default_skill_size]
        sp_sk_4 = [resource_path(r'assets\skill icons\phantom_assassin\4 sp.jpg'), default_skill_size]

        skill_1_icon = self.load_img_scaled(sk_1[0], sk_1[1])
        skill_2_icon = self.load_img_scaled(sk_2[0], sk_2[1])
        skill_3_icon = self.load_img_scaled(sk_3[0], sk_3[1])
        skill_4_icon = self.load_img_scaled(sk_4[0], sk_4[1])
        special_icon = self.load_img_scaled(sp[0], sp[1])
        special_skill_1_icon = self.load_img_scaled(sp_sk_1[0], sp_sk_1[1])
        special_skill_2_icon = skill_2_icon # same
        special_skill_3_icon = self.load_img_scaled(sp_sk_3[0], sp_sk_3[1])
        special_skill_4_icon = self.load_img_scaled(sp_sk_4[0], sp_sk_4[1])
        
        # Load Attack Frames (use the frame source)
        self.atk1 = self.load_img_frames_v2(atk1[0], atk1[1], atk1[2], atk1[3], atk1[4], atk1[5])
        self.atk1_flipped = self.load_img_frames_v2(atk1[0], atk1[1], atk1[2], atk1[3], atk1[4], True)

        self.atk2 = self.load_img_frames_v2(atk2[0], atk2[1], atk2[2], atk2[3], atk2[4], atk2[5])
        self.atk2_flipped = self.load_img_frames_v2(atk2[0], atk2[1], atk2[2], atk2[3], atk2[4], True)

        self.atk3 = self.load_img_frames_v2(atk3[0], atk3[1], atk3[2], atk3[3], atk3[4], atk3[5])
        self.atk4 = self.load_img_frames_v2(atk4[0], atk4[1], atk4[2], atk4[3], atk4[4], atk4[5])
        self.atk4_flipped = self.load_img_frames_v2(atk4[0], atk4[1], atk4[2], atk4[3], atk4[4], True)

        self.atk5 = self.load_img_frames_v2(atk5[0], atk5[1], atk5[2], atk5[3], atk5[4], atk5[5])
        self.atk6 = self.load_img_frames_v2(atk6[0], atk6[1], atk6[2], atk6[3], atk6[4], atk6[5])
        self.atk6.pop(-2)
        self.atk7 = self.load_img_frames_v2(atk7[0], atk7[1], atk7[2], atk7[3], atk7[4], atk7[5])
        self.atk8 = self.load_img_frames_v2(atk8[0], atk8[1], atk8[2], atk8[3], atk8[4], atk8[5])

        # inherited (please confirm the atk_frames if the attack is correct)
        self.atk1_damage = (
            self.base_damage['atk1dmg'][0],
            self.base_damage['atk1dmg'][1]
        )

        self.atk2_damage = (
            self.dmg_per_frame(self.base_damage['atk2dmg'][0], self.atk6),
            self.base_damage['atk2dmg'][1]
        )

        self.atk3_damage = (
            self.dmg_per_frame(self.base_damage['atk3dmg'][0], self.atk3),
            self.base_damage['atk3dmg'][1]
        )

        self.sp_damage = (
            self.dmg_per_frame(self.base_damage['atk4dmg'][0], self.atk5),
            self.base_damage['atk4dmg'][1]
        )

        
        self.sp_atk1_damage = (
            self.base_damage['atk5dmg'][0],
            self.base_damage['atk5dmg'][1]
        )

        self.sp_atk2_damage = (
            self.dmg_per_frame(self.base_damage['atk6dmg'][0], self.atk7),
            self.base_damage['atk6dmg'][1]
        )

        self.sp_atk3_damage = (
            self.dmg_per_frame(self.base_damage['atk7dmg'][0], self.atk8),
            self.base_damage['atk7dmg'][1]
        )

        self.sp_atk4_damage = (
            self.dmg_per_frame(self.base_damage['atk8dmg'][0], self.atk2),
            self.base_damage['atk8dmg'][1]
        )

        
        self.blank_frame = [
            pygame.transform.rotozoom(
            pygame.image.load(resource_path(r"assets\attacks\forest ranger\atk4\blank frame\beam_extension_effect_10.png")).convert_alpha(),
            angle=0, scale=1.0)
            ]

        # Load Character Frames (search for the correct method to use in the base class (Player))
        self.player_jump = self.load_img_frames_v2(jumping_animation[0], jumping_animation[1], jumping_animation[2], self.char_size, jumping_animation[3])
        self.player_jump_flipped = self.load_img_frames_v2(jumping_animation[0], jumping_animation[1], jumping_animation[2], self.char_size, jumping_animation[3], True)
        self.player_falling = self.load_img_frames_v2(falling_animation[0], falling_animation[1], falling_animation[2], self.char_size, falling_animation[3])
        self.player_falling_flipped = self.load_img_frames_v2(falling_animation[0], falling_animation[1], falling_animation[2], self.char_size, falling_animation[3], True)  

        self.player_jump = self.player_jump + self.player_falling
        self.player_jump_flipped = self.player_jump_flipped + self.player_falling_flipped
         
        self.player_idle = self.load_img_frames_v2(idle_animation[0], idle_animation[1], idle_animation[2], self.char_size, idle_animation[3])
        self.player_idle_flipped = self.load_img_frames_v2(idle_animation[0], idle_animation[1], idle_animation[2], self.char_size, idle_animation[3], True)
        self.player_run = self.load_img_frames_v2(running_animation[0], running_animation[1], running_animation[2], self.char_size, running_animation[3])
        self.player_run_flipped = self.load_img_frames_v2(running_animation[0], running_animation[1], running_animation[2], self.char_size, running_animation[3], True)
        self.player_death = self.load_img_frames_v2(death_animation[0], death_animation[1], death_animation[2], self.char_size, death_animation[3])
        self.player_death_flipped = self.load_img_frames_v2(death_animation[0], death_animation[1], death_animation[2], self.char_size, death_animation[3], True)
        self.player_atk1 = self.load_img_frames_v2(atk1_animation[0], atk1_animation[1], atk1_animation[2], self.char_size, atk1_animation[3])
        self.player_atk1_flipped = self.load_img_frames_v2(atk1_animation[0], atk1_animation[1], atk1_animation[2], self.char_size, atk1_animation[3], True)
        self.player_atk2 = self.player_atk1
        self.player_atk2_flipped = self.player_atk1_flipped
        self.player_atk3 = self.load_img_frames_v2(atk2_animation[0], atk2_animation[1], atk2_animation[2], self.char_size, atk2_animation[3])
        self.player_atk3_flipped = self.load_img_frames_v2(atk2_animation[0], atk2_animation[1], atk2_animation[2], self.char_size, atk2_animation[3], True)
        self.player_sp = self.player_atk3
        self.player_sp_flipped = self.player_atk3_flipped

        self.player_basic = self.player_atk1
        self.player_basic_flipped = self.player_atk1_flipped

        # Player Image and Rect
        self.image = self.player_idle[self.player_idle_index]
        self.rect = self.image.get_rect(midbottom = (self.x_pos, self.y_pos))

        # Application
        self.max_health = self.strength * self.str_mult
        self.max_mana = self.intelligence * self.int_mult
        self.health = self.max_health
        self.mana = self.max_mana

        self.health_regen = self.calculate_regen(self.base_health_regen, self.hp_regen_per_str, self.strength) #0.8 + 40 * 0.01 = 1.2
        self.last_health_regen = self.health_regen
        self.mana_regen = self.calculate_regen(self.base_mana_regen, self.mana_regen_per_int, self.intelligence) #5.3 + 40 * 0.01 = 5.7
        self.basic_attack_damage = self.calculate_regen(self.base_attack_damage, self.agi_mult, self.agility, basic_attack=True) # 0.1 + 26 * 0.1 = 2.7

        self.attack_speed = self.calculate_effective_as()
        self.recalculate_resistances()
        self.basic_attack_animation_speed = self.calculate_attack_animation_speed()
        
        # set to new hp/mana
        self.white_health_p1 = self.health
        self.white_mana_p1 = self.mana   
        self.white_health_p2 = self.health
        self.white_mana_p2 = self.mana 

        # Player Icon Rects
        self.setup_skill_icon_rects(
            skill_icons=[
                skill_1_icon,
                skill_2_icon,
                skill_3_icon,
                skill_4_icon
            ],
            special_icon=special_icon,
            special_skill_icons=[
                special_skill_1_icon,
                special_skill_2_icon,
                special_skill_3_icon,
                special_skill_4_icon
            ],
            x_pos_spacing = X_POS_SPACING,
            start_offset_x = START_OFFSET_X,
            spacing_x = SPACING_X,
            skill_y_offset = SKILL_Y_OFFSET,
            default_x_pos = DEFAULT_X_POS,
        )

        # mana values
        self.mana_cost_list = [
            self.atk1_mana_cost,
            self.atk2_mana_cost,
            self.atk3_mana_cost,
            self.sp_mana_cost
        ]
        self.special_mana_cost_list = [
            self.sp_atk1_mana_cost,
            self.sp_atk2_mana_cost,
            self.sp_atk3_mana_cost,
            self.sp_atk4_mana_cost
        ]
        # modify the index on which skill has lowest mana cost
        self.lowest_mana_cost = self.mana_cost_list[0]

        self.void_slash_frame_duration, self.void_slash_repeat_animation = self.skill_duration(
                        set_mode = ('seconds', 500),
                        frame_count = self.count_atk_frames(self.atk1),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=100
        )

        self.void_slash_hitbox_size = self.calculate_hitbox_size(self.atk1, self.void_slash_hitbox_size_modifier)
        self.void_slash_distance = self.calculate_attack_range(self.void_slash_cast_range, self.void_slash_hitbox_size, self.void_slash_speed, self.attack_frames['atk1frames'], self.void_slash_frame_duration)

        
        # apply Attacks class (responsible for all skills)
        # --------------- Basic Skills ---------------
        self.attacks = [
            # Skills
            Attacks(
                skill_rect = self.skill_1_rect,
                skill_img = skill_1_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.mana_cost_list[0],
                cooldown = self.atk1_cooldown, damage=[self.base_damage['atk1dmg'][0], self.base_damage['atk1dmg'][1]],
                skill_name='Void Slash',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red'], 'Distance': [f'{self.void_slash_distance}' + ' units', 'green']},
                skill_desc='Slashes through fabric space, damages@enemies hit in its vicinity.'
            ),
            
            Attacks(
                skill_rect = self.skill_2_rect,
                skill_img = skill_2_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.mana_cost_list[1],
                cooldown = self.atk2_cooldown, damage=[self.base_damage['atk2dmg'][0], self.base_damage['atk2dmg'][1]],
                skill_name='Step Back',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red'], 'Dash max distance': [f'{self.step_back_max_distance}' + ' units', 'green']},
                skill_desc=f'Counters opening from behind, sliding@backwards to slash the enemy off guard.@- Slow: 70% ({(self.step_back_stun_duration)/1000:.1f}s) | Brief stun on hit'
            ),
            Attacks(
                skill_rect = self.skill_3_rect,
                skill_img = skill_3_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.mana_cost_list[2],
                cooldown = self.atk3_cooldown, damage=[self.base_damage['atk3dmg'][0], self.base_damage['atk3dmg'][1]],
                skill_name='Iaido Casualty',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red'], 'Dash max distance': [f'{self.iaido_max_distance}' + ' units', 'green']},
                skill_desc=f'Warps reality on cast, slashes through@the enemy. After a short delay, the@damage is then dealt.@- Freeze duration: 1.0s ({self.iaido_delay/1000:.1f}s cast delay)'
            ),
            Attacks(
                skill_rect = self.skill_4_rect,
                skill_img = skill_4_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.mana_cost_list[3],
                cooldown = self.atk4_cooldown, damage=[self.base_damage['atk4dmg'][0], self.base_damage['atk4dmg'][1]],
                skill_name='Thousand Cuts',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red'], 'Dash max distance': [f'{self.thousand_cuts_max_distance}' + ' units', 'green']},
                skill_desc=f'Delivers consecutive slashes on an area,@affected enemies are damaged@ and unable to move.@- Airborne duration: {(self.thousan_cuts_airborne_duration)/1000:.1f}'
            ),
            # Basic Attack (icon can be changed)
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon, hero=self,
                skill_name='Basic Attack', skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs a swift melee slash.'
            ),
            # Special Skill
            Attacks(
                skill_rect=self.special_rect, skill_img=special_icon, mana=0, mana_cost=0, special_skill=True, cooldown=DEFAULT_SPECIAL_SKILL_COOLDOWN,
                skill_name='Activate Special',
                skill_stats={'Type': ['Special', 'white'], 'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS-1)*100,1)}%', 'green'], 'Move Speed': ['+ 10%', 'green'], 'Duration': ['20s', 'white']},
                skill_desc='Provides unique buffs and abilities to hero.'
            )
        ]
     
        for n, atk in enumerate(self.attacks):
            atk.skill_count = n


        # --------------- Special Skills ---------------
        self.attacks_special = [
            # Skills
            Attacks(
                skill_rect = self.special_skill_1_rect,
                skill_img = special_skill_1_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.special_mana_cost_list[0],
                cooldown = self.special_atk1_cooldown, damage=[self.base_damage['atk1dmg'][0] + self.base_damage['atk5dmg'][0], self.base_damage['atk1dmg'][1] + self.base_damage['atk5dmg'][1]],
                skill_name='Void Slash',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red'], 'Distance': [f'{self.void_slash_distance}' + ' units', 'green']},
                skill_desc=f'Slashes through fabric space, damages@enemies hit in its vicinity. Secondary@slash at {self.secondary_void_slash_raw_delay/1000:.1f}s after the first slash.@- Secondary slash damage: {int(self.secondary_void_slash_damage_multiplier*100)}%@- Secondary slash speed: {round(self.secondary_void_slash_speed_multiplier*100, 1):g}%'
            ),
            Attacks(
                skill_rect = self.special_skill_2_rect,
                skill_img = special_skill_2_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.special_mana_cost_list[1],
                cooldown = self.special_atk2_cooldown, damage=[self.base_damage['atk6dmg'][0], self.base_damage['atk6dmg'][1]],
                skill_name='Step Back',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red'], 'Dash max distance': [f'{self.step_back_max_distance}' + ' units', 'green']},
                skill_desc=f'Counters opening from behind, sliding@backwards to slash and launch the enemy.@- Slow: 70% ({(self.special_step_back_stun_duration)/1000:.1f}s) | Brief stun on hit'
            ),
            Attacks(
                skill_rect = self.special_skill_3_rect,
                skill_img = special_skill_3_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.special_mana_cost_list[2],
                cooldown = self.special_atk3_cooldown, damage=[self.base_damage['atk7dmg'][0], self.base_damage['atk7dmg'][1]],
                skill_name='Iaijutsu',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red'], 'Dash max distance': [f'{self.iaido_max_distance}' + ' units', 'green']},
                skill_desc=f'Warps reality on cast, slashes through@the enemy. After a short delay, the@damage is then dealt.@- Freeze duration: 1.0s ({self.iaido_delay/1000:.1f}s cast delay)'
            ),
            Attacks(
                skill_rect = self.special_skill_4_rect,
                skill_img = special_skill_4_icon,
                mana = self.mana,
                # ----------------------
                mana_cost = self.special_mana_cost_list[3],
                cooldown = self.special_atk4_cooldown, damage=[self.base_damage['atk8dmg'][0], self.base_damage['atk8dmg'][1]],
                skill_name='Thousand Cuts',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red'], 'Dash max distance': [f'{self.thousand_cuts_max_distance}' + ' units', 'green']},
                skill_desc=f'Delivers consecutive slashes on an area,@affected enemies are damaged@ and unable to move.@- Airborne duration: {(self.thousan_cuts_airborne_duration)/1000:.1f}'
            ),
            # Basic Attack (icon can be changed)
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon, hero=self,
                skill_name='Basic Attack', skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs a swift melee slash.'
            )
        ]

        # Define which skills have i-frames (invulnerability)
        self.skill_iframes_config = dict(cfg["iframes"])

        # Apply speed modifier to base speed
        self.speed = RUNNING_SPEED * cfg["move_speed_mult"]
        self.default_speed = self.speed

        self.skill_1 = self.attacks[0]
        self.skill_2 = self.attacks[1]
        self.skill_3 = self.attacks[2]
        self.skill_4 = self.attacks[3]
        self.basic_attack = self.attacks[4]
        self.activate_special = self.attacks[5]

        self.special_skill_1 = self.attacks_special[0]
        self.special_skill_2 = self.attacks_special[1]
        self.special_skill_3 = self.attacks_special[2]
        self.special_skill_4 = self.attacks_special[3]
        self.special_attack = self.attacks_special[4]
        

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
            self.player_movement(right_hotkey, left_hotkey, jump_hotkey, current_time,
                speed_modifier = 0,
                special_active_speed = self.HERO_CONFIG["special_speed_bonus"],
                jump_force = self.jump_force,
                jump_force_modifier = 0.04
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
                    
                    # frame_duration, repeat_animation = self.skill_duration(
                    #     set_mode = ('seconds', 500),
                    #     frame_count = self.count_atk_frames(self.atk1),
                    #     repeat_animation=1,
                    #     frame_divisor=1,
                    #     set_max_frame_duration=100
                    # )
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', self.void_slash_cast_range, True),
                        y=self.attack_position(self.rect, 'y', -3, False),
                        frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                        frame_duration=self.void_slash_frame_duration,
                        repeat_animation=self.void_slash_repeat_animation,
                        speed=self.void_slash_speed if self.facing_right else -self.void_slash_speed,
                        dmg=self.atk1_damage[0],
                        final_dmg=self.atk1_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, 500),
                        sound=(True, self.sound1, None, None),

                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4
                        ))
                    
                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(
                        running=False, animation="attacking1",
                        ani_index="player_atk1", ani_index_flipped="player_atk1")
        



            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    # frame_duration, repeat_animation = self.skill_duration(
                    #     set_mode = ('seconds', 500),
                    #     frame_count = self.count_atk_frames(self.atk1),
                    #     repeat_animation=1,
                    #     frame_divisor=1,
                    #     set_max_frame_duration=100
                    # )
                    for i in [(self.void_slash_delay, self.void_slash_speed, self.atk1_damage[0]), (self.secondary_void_slash_delay, self.void_slash_speed * self.secondary_void_slash_speed_multiplier, self.sp_atk1_damage[0])]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', self.void_slash_cast_range, True),
                            y=self.attack_position(self.rect, 'y', -3, False),
                            frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                            frame_duration=self.void_slash_frame_duration,
                            repeat_animation=self.void_slash_repeat_animation,
                            speed=i[1] if self.facing_right else -i[1],
                            dmg=i[2],
                            final_dmg=self.sp_atk1_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            delay=(True, i[0]),
                            sound=(True, self.sound1, None, None),

                            hitbox_scale_x=0.4,
                            hitbox_scale_y=0.4
                            ))
                    
                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(
                        running=False, animation="attacking1",
                        ani_index="player_atk1", ani_index_flipped="player_atk1")


















        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    s2_slow_grp = f"pa_s2_slow_{id(self)}_{current_time}"
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', self.step_back_stun_duration),
                        frame_count = self.count_atk_frames(self.atk6),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=100
                    )
                    
                    # BLANK FRAME
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.blank_frame),
                        frame_duration=50,
                        repeat_animation=20,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(False, 500),
                        sound=(True, self.sound2, None, None),
                        follow=(False,True),
                        follow_self=True,
                        stop_movement=(True, 3, 2, self.HERO_CONFIG["step_back_slow_speed_mult"]),
                        stun=(True, 10),
                        slow_group_id=s2_slow_grp,


                        hitbox_scale_x=0.2,
                        hitbox_scale_y=0.4,

                        spawn_attack={
                            'use_attack_onhit_pos': True,

                            'attack_kwargs': {
                                'frames': self.atk6,
                                'frame_duration': frame_duration,
                                'repeat_animation': repeat_animation,
                                'speed': 0,
                                'dmg': self.atk2_damage[0] / max(1, repeat_animation),
                                'final_dmg': self.atk2_damage[1] / max(1, repeat_animation), # divide by repeat_animation so 1.5s loop deals exact tooltip damage
                                'who_attacks': self,
                                'who_attacked': self.enemy,
                                'moving': False,
                                'sound': (True, self.sound2, None, None),
                                'delay': (False, 0),
                                'stop_movement': (True, 3, 2, 0.3),
                                'slow_group_id': s2_slow_grp,
                                'follow': (False, True),
                                'follow_offset': (0, 0),
                                'hitbox_scale_x': 0.3,
                                'hitbox_scale_y': 0.4,
                            }
                        }
                    ))
                    
                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(
                        running=False, animation="attacking2",
                        ani_index="player_atk2", ani_index_flipped="player_atk2")


                   
                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    sp_s2_slow_grp = f"pa_sp_s2_slow_{id(self)}_{current_time}"
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', self.special_step_back_stun_duration),
                        frame_count = self.count_atk_frames(self.atk7),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=100
                    )
                    
                    # BLANK FRAME
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.blank_frame),
                        frame_duration=50,
                        repeat_animation=20,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(False, 500),
                        sound=(True, self.sound2, None, None),
                        follow=(False,True),
                        follow_self=True,
                        stop_movement=(True, 3, 2, self.HERO_CONFIG["step_back_slow_speed_mult"]),
                        slow_group_id=sp_s2_slow_grp,


                        hitbox_scale_x=0.2,
                        hitbox_scale_y=0.4,

                        spawn_attack={
                            'use_attack_onhit_pos': True,

                            'attack_kwargs': {
                                'frames': self.atk7,
                                'frame_duration': frame_duration,
                                'repeat_animation': repeat_animation,
                                'speed': self.directional_speed(5),
                                'dmg': self.sp_atk2_damage[0] / max(1, repeat_animation),
                                'final_dmg': self.sp_atk2_damage[1] / max(1, repeat_animation), # divide by repeat_animation so 1.5s loop deals exact tooltip damage
                                'who_attacks': self,
                                'who_attacked': self.enemy,
                                'moving': True,
                                'continuous_dmg': True,
                                'sound': (True, self.sound2, None, None),
                                'delay': (False, 0),
                                'stop_movement': (True, 3, 2, 0.3),
                                # 'follow': (False, True),
                                'stun':(True, 10),
                                'slow_group_id': sp_s2_slow_grp,
                                'follow_offset': (0, 0),
                                'hitbox_scale_x': 0.3,
                                'hitbox_scale_y': 0.4,
                            }
                        }
                    ))

                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(
                        running=False, animation="attacking2",
                        ani_index="player_atk2", ani_index_flipped="player_atk2")

        





















        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', self.iaido_stun_duration),
                        frame_count = self.count_atk_frames(self.atk2),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )
                    # dash ani
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', -15, True),
                        y=self.attack_position(self.rect, 'y', -30, False),
                        frames=self.attack_frame_count(self.atk4, self.atk4_flipped),
                        frame_duration=frame_duration,
                        repeat_animation=repeat_animation,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, self.iaido_delay),
                        sound=(True, self.sound3, None, None),


                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4
                        ))
                    

                    
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', 1000),
                        frame_count = self.count_atk_frames(self.atk3),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )

                    # BLANK FRAME
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.blank_frame),
                        frame_duration=50,
                        repeat_animation=20,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, self.iaido_delay),
                        sound=(True, self.sound3, None, None),
                        follow=(False,True),
                        follow_self=True,
                        stop_movement=(True, 1, 2),


                        hitbox_scale_x=0.2,
                        hitbox_scale_y=0.4,

                        spawn_attack={
                            'use_attack_onhit_pos': True,

                            'attack_kwargs': {
                                'frames': self.atk3,
                                'frame_duration': frame_duration,
                                'repeat_animation': repeat_animation,
                                'speed': 0,
                                'dmg': self.atk3_damage[0],
                                'final_dmg': self.atk3_damage[1],
                                'who_attacks': self,
                                'who_attacked': self.enemy,
                                'moving': False,
                                'sound': (True, self.sound3, None, None),
                                'delay': (True, self.iaido_delay),
                                'stop_movement': (True, 1, 2),
                                'follow': (False, True),
                                'follow_offset': (0, 0),
                                'hitbox_scale_x': 0.3,
                                'hitbox_scale_y': 0.4,
                            }
                        }
                        ))
                    
                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(
                        running=False, animation="attacking3",
                        ani_index="player_atk3", ani_index_flipped="player_atk3")
                    

                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', self.iaido_stun_duration),
                        frame_count = self.count_atk_frames(self.atk2),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )
                    # dash ani
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', -15, True),
                        y=self.attack_position(self.rect, 'y', -30, False),
                        frames=self.attack_frame_count(self.atk4, self.atk4_flipped),
                        frame_duration=frame_duration,
                        repeat_animation=repeat_animation,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, self.iaido_delay),
                        sound=(True, self.sound3, None, None),


                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4
                        ))
                    

                    
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', 1000),
                        frame_count = self.count_atk_frames(self.atk8),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )

                    # BLANK FRAME
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', 0, False),
                        frames=self.attack_frame_count(self.blank_frame),
                        frame_duration=50,
                        repeat_animation=20,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, self.iaido_delay),
                        sound=(True, self.sound3, None, None),
                        follow=(False,True),
                        follow_self=True,
                        stop_movement=(True, 1, 2),


                        hitbox_scale_x=0.2,
                        hitbox_scale_y=0.4,

                        spawn_attack={
                            'use_attack_onhit_pos': True,

                            'attack_kwargs': {
                                'frames': self.atk8,
                                'frame_duration': frame_duration,
                                'repeat_animation': repeat_animation,
                                'speed': 0,
                                'dmg': self.sp_atk3_damage[0],
                                'final_dmg': self.sp_atk3_damage[1],
                                'who_attacks': self,
                                'who_attacked': self.enemy,
                                'moving': False,
                                'sound': (True, self.sound3, None, None),
                                'delay': (True, self.iaido_delay),
                                'stop_movement': (True, 1, 2),
                                'follow': (False, True),
                                'follow_offset': (0, 0),
                                'hitbox_scale_x': 0.3,
                                'hitbox_scale_y': 0.4,
                            }
                        }
                        ))
                    
                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(
                        running=False, animation="attacking3",
                        ani_index="player_atk3", ani_index_flipped="player_atk3")





















        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', self.thousan_cuts_airborne_duration),
                        frame_count = self.count_atk_frames(self.atk4),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )
                    # dash ani
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', -70, False),
                        frames=self.attack_frame_count(self.atk4, self.atk4_flipped),
                        frame_duration=frame_duration,
                        repeat_animation=1,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, 500),
                        sound=(True, self.sound3, None, None),


                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4
                        ))
                    

                    
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', self.thousan_cuts_airborne_duration),
                        frame_count = self.count_atk_frames(self.atk5),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )

                    # slashes
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 260, True),
                        y=self.attack_position(self.rect, 'y', -110, False),
                        frames=self.attack_frame_count(self.atk5),
                        frame_duration=frame_duration,
                        repeat_animation=repeat_animation,
                        speed=0,
                        dmg=self.sp_damage[0],
                        final_dmg=self.sp_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=False,
                        delay=(True, 900),
                        sound=(True, self.sound4, None, None),
                        stun=(True, -30),

                        hitbox_scale_x=0.5,
                        hitbox_scale_y=0.3
                        ))
                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(
                        running=False, animation="sp_attacking",
                        ani_index="player_sp", ani_index_flipped="player_sp")
                    


                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):

                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', 1300),
                        frame_count = self.count_atk_frames(self.atk4),
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )
                    # dash ani
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, True),
                        y=self.attack_position(self.rect, 'y', -70, False),
                        frames=self.attack_frame_count(self.atk4, self.atk4_flipped),
                        frame_duration=frame_duration,
                        repeat_animation=1,
                        speed=0,
                        dmg=0,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, 500),
                        sound=(True, self.sound3, None, None),

                        hitbox_scale_x=0.4,
                        hitbox_scale_y=0.4
                        ))
                    

                    
                    frame_duration, repeat_animation = self.skill_duration(
                        set_mode = ('seconds', 1300),
                        frame_count = self.attack_frames['atk2frames'],
                        repeat_animation=1,
                        frame_divisor=1,
                        set_max_frame_duration=80
                    )

                    # slashes
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 260, True),
                        y=self.attack_position(self.rect, 'y', -110, False),
                        frames=self.attack_frame_count(self.atk2),
                        frame_duration=frame_duration,
                        repeat_animation=repeat_animation,
                        speed=0,
                        dmg=self.sp_atk4_damage[0],
                        final_dmg=self.sp_atk4_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=False,
                        delay=(True, 900),
                        sound=(True, self.sound4, None, None),
                        stun=(True, -30),

                        hitbox_scale_x=0.5,
                        hitbox_scale_y=0.3
                        ))
                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(
                        running=False, animation="sp_attacking",
                        ani_index="player_sp", ani_index_flipped="player_sp")

        























        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 85, True),
                        y=self.attack_position(self.rect, 'y', -35, False),
                        frames=self.attack_frame_count(self.basic_slash, self.basic_slash_flipped),
                        frame_duration=BASIC_FRAME_DURATION,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, self.calculate_attack_delay(500)),
                        sound=(True, self.basic_sound, None, None),

                        hitbox_scale_x=0.7,
                        hitbox_scale_y=0.4,

                        is_basic_attack=True
                        ))
                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(
                        running=False, animation="basic_attacking",
                        ani_index="player_basic", ani_index_flipped="player_basic")
                        
                    
                    self.modify_attack_state(current_time, 'basic')
                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 85, True),
                        y=self.attack_position(self.rect, 'y', -35, False),
                        frames=self.attack_frame_count(self.basic_slash, self.basic_slash_flipped),
                        frame_duration=BASIC_FRAME_DURATION,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, self.calculate_attack_delay(500)),
                        sound=(True, self.basic_sound, None, None),

                        hitbox_scale_x=0.7,
                        hitbox_scale_y=0.4,

                        is_basic_attack=True
                        ))
                    self.consume_mana(self.attacks_special, 4)
                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(
                        running=False, animation="basic_attacking",
                        ani_index="player_basic", ani_index_flipped="player_basic")
                        
                    
                    self.modify_attack_state(current_time, 'basic')

        elif self.is_pressing(special_hotkey) and not self.is_busy_attacking():
            if self.special >= MAX_SPECIAL:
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
            self.run_animation(self.running_animation_speed)
        elif self.attacking1:
            self.atk1_animation()
        elif self.attacking2:
            self.trigger_dash('attacking2', speed=-self.step_back_speed, max_distance=self.step_back_max_distance, delay=100)
            self.atk2_animation()
        elif self.attacking3:
            self.trigger_dash('attacking3', speed=self.iaido_speed, max_distance=self.iaido_max_distance, delay=500)
            self.atk3_animation()
        elif self.sp_attacking:
            self.y_velocity = -2.5
            self.trigger_dash('sp_attacking', speed=self.thousan_cuts_speed, max_distance=self.thousand_cuts_max_distance, delay=500)

            self.sp_animation()
        elif self.basic_attacking:
            self.basic_animation()
        else:
            self.simple_idle_animation(RUNNING_ANIMATION_SPEED)

        # dash fix
        if not self.attacking2 and not self.attacking3 and not self.sp_attacking:
            self.reset_dash()



        # if self.dashing:
        #     print('DASSSHING!')
        # print(self.dash_delay_triggered)

        # Apply gravity
        self.y_velocity += DEFAULT_GRAVITY
        self.y_pos += self.y_velocity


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

    def _sync_rect_to_pos(self):
        self.rect.midbottom = (self.x_pos, self.y_pos)
        self.rect.y += self.y_visual_offset
        self.update_hitbox()