from path_helper import resource_path
import pygame
import random
from player import Player
from heroes import Attacks, Attack_Display
import global_vars
from global_vars import (
    DEFAULT_CHAR_SIZE, DEFAULT_GRAVITY, X_POS_SPACING, START_OFFSET_X, 
    SPACING_X, SKILL_Y_OFFSET, DEFAULT_X_POS, ICON_WIDTH, ICON_HEIGHT, 
    BASIC_FRAME_DURATION, DEFAULT_ANIMATION_SPEED, DEFAULT_BASIC_ATK_DMG_BONUS,
    SPECIAL_DURATION, MAX_SPECIAL, DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    DEFAULT_HEALTH_REGENERATION, DEFAULT_MANA_REGENERATION,
    RUNNING_ANIMATION_SPEED, attack_display, screen, RUNNING_SPEED
)

class Fire_Wizard(Player):
    # =========================================================================
    #  HERO CONFIG — Edit ANY stat, trait, cost, cooldown, damage, or skill
    #  setting here! Gameplay, Hero Select tooltip, and skill tooltips auto-sync.
    # =========================================================================
    HERO_CONFIG = {
        # --- Base Attributes & Chassis ---
        "str": 36,
        "int": 46,
        "agi": 22,
        "base_armor": 0.00,
        "base_magic_resist": 0.05,
        "base_hp_regen": 0.0,
        "base_mana_regen": 5.45,
        "base_atk": 0.8,
        "base_atk_speed": 100,
        "base_atk_time_ms": 1750,
        "base_anim_speed": 120,
        "min_anim_speed": 70,
        "atk_speed_mod": 0.5,
        "move_speed_mult": 1.0,          # multiplied by RUNNING_SPEED (2.2 -> 2.20)
        "special_speed_bonus": 0.1,      # +10% move speed while Special mode is active
        # --- Trait: Spell Power + Slow Burn ---
        "has_slow_burn_trait": True,
        "spell_power_trait": 0.10,       # +10% Spell Power on all spells
        "slow_burn_instant_pct": 1.00,   # 1.00 = full 100% instant spell dmg (0.80 = 80/20 split)
        "slow_burn_damage_pct": 0.20,    # +20% bonus Slow Burn damage over slow_burn_duration_ms
        "slow_burn_duration_ms": 5000,   # Slow Burn total duration (ms)
        "slow_burn_tick_interval_ms": 500,  # Slow Burn tick interval (ms -> 10 ticks)
        "cast_anim_speed": 88,
        # --- Mana Costs (Basic / Special) ---
        "atk1_mana_cost": 50,
        "atk2_mana_cost": 75,
        "atk3_mana_cost": 100,
        "sp_mana_cost": 200,
        "sp_atk1_mana_cost": 50,
        "sp_atk2_mana_cost": 80,
        "sp_atk3_mana_cost": 80,
        "sp_atk4_mana_cost": 200,
        # --- Cooldowns (ms, Basic / Special) ---
        "atk1_cooldown": 7000,
        "atk2_cooldown": 11500,
        "atk3_cooldown": 20000,
        "atk4_cooldown": 48000,
        "sp_atk1_cooldown": 7000,
        "sp_atk2_cooldown": 15000,
        "sp_atk3_cooldown": 20000,
        "sp_atk4_cooldown": 54000,
        # --- Raw Skill Damages (before +10% Spell Power trait & +20% Slow Burn) ---
        "atk1_raw_dmg": 11,
        "atk2_raw_dmg": 16,
        "atk3_raw_dmg": 30,
        "atk4_raw_dmg": 38,              # + atk4_raw_final (8) = 46 * 1.10 = 50.6
        "atk4_raw_final": 8,
        "sp_atk3_raw_dmg": 34,           # * fire_spire_damage_mult (0.7) * 1.10 = 26.18
        "sp_atk4_blast_raw_dmg": 30,     # + sp_atk4_blast_final (7) = 37
        "sp_atk4_blast_final": 7,
        "sp_atk4_ball_raw_dmg": 14,      # Giant fireball impact (total 51 * 1.10 = 56.1)
        "sp_atk4_aura_raw_dmg": 10,      # Burning aura ticks (/ 22 frames)
        # --- Projectile & Skill Settings ---
        "fireball_cast_range": 20,
        "sp_fireball_cast_range": 20,
        "fire_spire_cast_range": 120,
        "fireblast_cast_range": 200,
        "fireball_speed": 6,
        "sp_fireball_speed": 7,
        "fire_spire_speed": 1,
        "fireball_frame_duration": 100,
        "fireball_hitbox_size_mod": 0.4,
        "sp_fireball_offsets": [0, 33, 67, 100],
        "sp_fireball_damage_mult": 0.33,
        "fire_repeat_default": 6,
        "fire_total_duration_ms": 20000,
        "sp_fire_total_duration_ms": 15000,
        "sp_fire_delay_interval": 50,
        "sp_fire_damage_mult": 0.5,
        "fire_count_offsets": [120, 240, 360],
        "sp_fire_count_offsets": [-600, -480, -360, -240, -120, 0, 120, 240, 360, 480, 600],
        "fire_spire_repeat": 2,
        "fire_spire_frame_duration": 60,
        "fire_spire_damage_mult": 0.7,
        "sp_ult_trail_blast_delays_ms": [360, 720, 1080, 1440],  # 4 trailing Fireblasts
        "fire_blast_damage_mult": 0.9,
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
        self.name = "Fire Wizard"
        self.hitbox_rect = pygame.Rect(0, 0, 50, 90)
        self.x = 50
        self.y = 50
        self.width = 200
        self.char_size = DEFAULT_CHAR_SIZE
        
        # ----- Hero Specifications (populated from HERO_CONFIG) -----
        self.strength = cfg["str"]
        self.intelligence = cfg["int"]
        self.agility = cfg["agi"]
        # Trait: Spell Power + Slow Burn config
        self.has_slow_burn_trait = cfg["has_slow_burn_trait"]
        self.spell_power_trait = cfg["spell_power_trait"]
        self.slow_burn_instant_pct = cfg["slow_burn_instant_pct"]
        self.slow_burn_damage_pct = cfg["slow_burn_damage_pct"]
        self.slow_burn_duration_ms = cfg["slow_burn_duration_ms"]
        self.slow_burn_tick_interval_ms = cfg["slow_burn_tick_interval_ms"]
        self.cast_animation_speed = cfg["cast_anim_speed"]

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
        
        self.sp_atk1_mana_cost = cfg["sp_atk1_mana_cost"]
        self.sp_atk2_mana_cost = cfg["sp_atk2_mana_cost"]
        self.sp_atk3_mana_cost = cfg["sp_atk3_mana_cost"]
        self.sp_atk4_mana_cost = cfg["sp_atk4_mana_cost"]
        
        self.atk1_cooldown = cfg["atk1_cooldown"]
        self.atk2_cooldown = cfg["atk2_cooldown"]
        self.atk3_cooldown = cfg["atk3_cooldown"]
        self.atk4_cooldown = cfg["atk4_cooldown"]

        self.special_atk1_cooldown = cfg["sp_atk1_cooldown"]
        self.special_atk2_cooldown = cfg["sp_atk2_cooldown"]
        self.special_atk3_cooldown = cfg["sp_atk3_cooldown"]
        self.special_atk4_cooldown = cfg["sp_atk4_cooldown"]

        # Projectile & Skill Settings
        self.fireball_cast_range = cfg["fireball_cast_range"]
        self.special_fireball_cast_range = cfg["sp_fireball_cast_range"]
        self.fire_spire_cast_range = cfg["fire_spire_cast_range"]
        self.fireblast_cast_range = cfg["fireblast_cast_range"]

        self.fireball_speed = cfg["fireball_speed"]
        self.special_fireball_speed = cfg["sp_fireball_speed"]
        self.fire_spire_speed = cfg["fire_spire_speed"]
        
        self.fireball_frame_duration = cfg["fireball_frame_duration"]
        self.fireball_hitbox_size_modifier = cfg["fireball_hitbox_size_mod"]
        self.special_fireball_offsets = list(cfg["sp_fireball_offsets"])
        self.special_fireball_damage_mult = cfg["sp_fireball_damage_mult"]
        
        self.fire_repeat_default = cfg["fire_repeat_default"]
        self.fire_duration = cfg["fire_total_duration_ms"] / self.fire_repeat_default
        self.special_fire_duration = cfg["sp_fire_total_duration_ms"] / self.fire_repeat_default
        self.special_fire_delay_interval = cfg["sp_fire_delay_interval"]
        self.special_fire_damage_mult = cfg["sp_fire_damage_mult"]
        self.fire_count = list(cfg["fire_count_offsets"])
        self.special_fire_count = list(cfg["sp_fire_count_offsets"])
        
        self.fire_spire_repeat = cfg["fire_spire_repeat"]
        self.fire_spire_frame_duration = cfg["fire_spire_frame_duration"]
        self.fire_spire_damage_mult = cfg["fire_spire_damage_mult"]
        
        self.fire_blast_count = list(cfg["sp_ult_trail_blast_delays_ms"])
        self.fire_blast_damage_mult = cfg["fire_blast_damage_mult"]

        # Damage Setup (Trait: Spell Power + Slow Burn)
        dmg_mult = self.spell_power_trait
        self.base_damage = {
            'atk1dmg': (cfg["atk1_raw_dmg"] * (1 + dmg_mult), 0),
            'atk2dmg': (cfg["atk2_raw_dmg"] * (1 + dmg_mult), 0),
            'atk3dmg': (cfg["atk3_raw_dmg"] * (1 + dmg_mult), 0),
            'atk4dmg': (cfg["atk4_raw_dmg"] * (1 + dmg_mult), cfg["atk4_raw_final"] * (1 + dmg_mult)),

            'sp_atk1dmg': ((cfg["atk1_raw_dmg"] * self.special_fireball_damage_mult) * (1 + dmg_mult), 0),
            'sp_atk2dmg': ((cfg["atk2_raw_dmg"] * self.special_fire_damage_mult) * (1 + dmg_mult), 0),
            'sp_atk3dmg': ((cfg["sp_atk3_raw_dmg"] * self.fire_spire_damage_mult) * (1 + dmg_mult), 0),
            'sp_atk4dmg': (cfg["sp_atk4_blast_raw_dmg"] * (1 + dmg_mult), cfg["sp_atk4_blast_final"] * (1 + dmg_mult)),
            'sp_atk4dmg_2nd': (cfg["sp_atk4_ball_raw_dmg"] * (1 + dmg_mult), (cfg["sp_atk4_aura_raw_dmg"] * (1 + dmg_mult)) / 22.0),
        }

        # Sound Effects
        sound1 = [resource_path(r'assets\sound effects\fire_wizard\short-fire-whoosh_1-317280-[AudioTrimmer.com].mp3'), 0.8]
        sound2 = [resource_path(r'assets\sound effects\fire_wizard\fire-sound-efftect-21991.mp3'), 0.5]
        sound3 = [resource_path(r'assets\sound effects\fire_wizard\fire-sound-310285-[AudioTrimmer.com].mp3'), 0.8]
        sound4 = [resource_path(r'assets\sound effects\fire_wizard\052168_huge-explosion-85199.mp3'), 0.7]
        
        self.atk1_sound = self.load_sound(sound1[0], sound1[1])
        self.atk2_sound = self.load_sound(sound2[0], sound2[1])
        self.atk3_sound = self.load_sound(sound3[0], sound3[1])
        self.sp_sound = self.load_sound(sound4[0], sound4[1])

        # Character Frame Source
        basic_ani = [resource_path(r'assets\characters\Fire wizard\slash pngs\Attack_1_'), 10, 1]
        # basic_ani = [resource_path(r'assets\characters\stickman\attack\Frame0'), 6, 0]

        jump_ani = [resource_path(r'assets\characters\Fire wizard\jump pngs\Jump_'), 6, 1]
        run_ani = [resource_path(r'assets\characters\Fire wizard\run pngs\Run_'), 8, 1]
        idle_ani= [resource_path(r'assets\characters\Fire wizard\idle pngs\image_0-'), 7, 1]
        atk1_ani= [resource_path(r'assets\characters\Fire wizard\fireball pngs\image_0-'), 8, 1]
        sp_ani= [resource_path(r'assets\characters\Fire wizard\flame jet pngs\image_0-'), 14, 1]
        death_ani= [resource_path(r'assets\characters\Fire wizard\dead\tile00'), 6, 1]

        # Attack Frame Source
        atk1 = [resource_path(r'assets\attacks\fire wizard\atk1'), 10, 1, 3] # FIRE_WIZARD_ATK1 reduced from 12 to 10
        atk2 = [resource_path(r'assets\attacks\fire wizard\atk2'), 53, 1, 0.3]
        atk3 = [resource_path(r'assets\attacks\fire wizard\atk3\png_'), 34, 1, 0.3]
        sp_atk = [resource_path(r'assets\attacks\fire wizard\sp atk'), 28, 1, 1.3]

        self.attack_frames = {
            'atk1frames': atk1[1],
            'atk2frames': atk2[1],
            'atk3frames': atk3[1],
            'atk4frames': sp_atk[1],
        }

        # Load Attack Frames (Using Fire Wizard specific loading methods)
        self.atk1 = self.load_img_frames_tile_method(atk1[0], atk1[1], atk1[2], atk1[3])
        self.atk1_flipped = self.load_img_frames_flipped_tile_method(atk1[0], atk1[1], atk1[2], atk1[3])
        self.atk1_giant = self.load_img_frames_tile_method(atk1[0], atk1[1], atk1[2], 5.5)
        self.atk1_giant_flipped = self.load_img_frames_flipped_tile_method(atk1[0], atk1[1], atk1[2], 5.5)
        _aura_surf = pygame.Surface((220, 220), pygame.SRCALPHA)
        self.giant_aura_frames = [_aura_surf] * 10
        self.atk2 = self.load_img_frames_numbering_method(atk2[0], atk2[1], atk2[2], atk2[3])
        self.atk3 = self.load_img_frames_numbering_method_simple(atk3[0], atk3[1], atk3[2], atk3[3])
        self.sp = self.load_img_frames_numbering_method(sp_atk[0], sp_atk[1], sp_atk[2], sp_atk[3])

        # Load Character Frames
        self.player_basic = self.load_img_frames(basic_ani[0], basic_ani[1], basic_ani[2], self.char_size) # for stickman scale = 0.2
        self.player_basic_flipped = self.load_img_frames_flipped(basic_ani[0], basic_ani[1], basic_ani[2], self.char_size)
        
        self.player_jump = self.load_img_frames(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_jump_flipped = self.load_img_frames_flipped(jump_ani[0], jump_ani[1], jump_ani[2], self.char_size)
        self.player_idle = self.load_img_frames(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_idle_flipped = self.load_img_frames_flipped(idle_ani[0], idle_ani[1], idle_ani[2], self.char_size)
        self.player_run = self.load_img_frames(run_ani[0], run_ani[1], run_ani[2], self.char_size)
        self.player_run_flipped = self.load_img_frames_flipped(run_ani[0], run_ani[1], run_ani[2], self.char_size)    
        self.player_atk1 = self.load_img_frames(atk1_ani[0], atk1_ani[1], atk1_ani[2], self.char_size)
        self.player_atk1_flipped = self.load_img_frames_flipped(atk1_ani[0], atk1_ani[1], atk1_ani[2], self.char_size)  
        self.player_atk2 = self.player_atk1
        self.player_atk2_flipped = self.player_atk1_flipped
        self.player_atk3 = self.player_atk1
        self.player_atk3_flipped = self.player_atk1_flipped
        self.player_sp = self.load_img_frames(sp_ani[0], sp_ani[1], sp_ani[2], self.char_size)
        self.player_sp_flipped = self.load_img_frames_flipped(sp_ani[0], sp_ani[1], sp_ani[2], self.char_size)
        self.player_death = self.load_img_frames(death_ani[0], death_ani[1], death_ani[2], self.char_size)
        self.player_death_flipped = self.load_img_frames_flipped(death_ani[0], death_ani[1], death_ani[2], self.char_size)

        # Player Image and Rect
        self.image = self.player_idle[self.player_idle_index]
        self.rect = self.image.get_rect(midbottom = (self.x_pos, self.y_pos))

        # Application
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
        self.basic_attack_animation_speed = self.calculate_attack_animation_speed()
        self.bonus_type = "strength"
        self.bonus_value = self.strength

        self.speed = RUNNING_SPEED * cfg["move_speed_mult"]
        self.default_speed = self.speed
        # Set to new hp/mana
        self.white_health_p1 = self.health
        self.white_mana_p1 = self.mana   
        self.white_health_p2 = self.health
        self.white_mana_p2 = self.mana 

        # Inherited Attack Damages
        self.atk1_damage = (self.base_damage['atk1dmg'][0], self.base_damage['atk1dmg'][1])
        self.atk2_damage = (self.dmg_per_frame(self.base_damage['atk2dmg'][0], self.atk2), self.base_damage['atk2dmg'][1])
        self.atk3_damage = (self.dmg_per_frame(self.base_damage['atk3dmg'][0], self.atk3), self.base_damage['atk3dmg'][1])
        self.sp_damage = (self.dmg_per_frame(self.base_damage['atk4dmg'][0], self.sp), self.base_damage['atk4dmg'][1])
        
        self.sp_atk1_damage = (self.base_damage['sp_atk1dmg'][0], self.base_damage['sp_atk1dmg'][1])
        self.sp_atk2_damage = (self.dmg_per_frame(self.base_damage['sp_atk2dmg'][0], self.atk2), self.base_damage['sp_atk2dmg'][1])
        self.sp_atk3_damage = (self.dmg_per_frame(self.base_damage['sp_atk3dmg'][0], self.atk3), self.base_damage['sp_atk3dmg'][1])
        self.sp_atk4_damage = (self.dmg_per_frame(self.base_damage['sp_atk4dmg'][0], self.sp), self.base_damage['sp_atk4dmg'][1])
        self.sp_atk4_damage_2nd = (self.base_damage['sp_atk4dmg_2nd'][0], self.base_damage['sp_atk4dmg_2nd'][1])

        # Distances 
        self.fireball_hitbox_size = self.calculate_hitbox_size(self.atk1, self.fireball_hitbox_size_modifier)
        self.fire_spire_hitbox_size = self.calculate_hitbox_size(self.atk3)
        
        self.fireball_distance = self.calculate_attack_range(-self.fireball_cast_range, self.fireball_hitbox_size, self.fireball_speed, self.attack_frames['atk1frames'], self.fireball_frame_duration)
        self.special_fireball_distance = self.calculate_attack_range(-self.special_fireball_cast_range, self.fireball_hitbox_size, self.special_fireball_speed, self.attack_frames['atk1frames'], self.fireball_frame_duration)
        self.fire_spire_distance = self.calculate_attack_range(self.fire_spire_cast_range, self.fireball_hitbox_size, self.fire_spire_speed, self.attack_frames['atk3frames'], self.fire_spire_frame_duration)

        # Skill Icons Load
        skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\FireballIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\GlyphOfFireIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\RodOfPower29Icon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\MeteorIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\kim special icon.png'), (ICON_WIDTH, ICON_HEIGHT))

        special_skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\FlameReaveIcon29.webp'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\SmiteIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\fire_wizard\VolcanicOrb29Icon.webp'), (ICON_WIDTH, ICON_HEIGHT))

        # Setup Skill Icon Rects natively like PA
        self.setup_skill_icon_rects(
            skill_icons=[skill_1_icon, skill_2_icon, skill_3_icon, skill_4_icon],
            special_icon=special_icon,
            special_skill_icons=[special_skill_1_icon, skill_2_icon, special_skill_3_icon, special_skill_4_icon],
            x_pos_spacing = X_POS_SPACING,
            start_offset_x = START_OFFSET_X,
            spacing_x = SPACING_X,
            skill_y_offset = SKILL_Y_OFFSET,
            default_x_pos = DEFAULT_X_POS,
        )

        self.mana_cost_list = [self.atk1_mana_cost, self.atk2_mana_cost, self.atk3_mana_cost, self.sp_mana_cost]
        self.special_mana_cost_list = [self.sp_atk1_mana_cost, self.sp_atk2_mana_cost, self.sp_atk3_mana_cost, self.sp_atk4_mana_cost]
        self.lowest_mana_cost = self.mana_cost_list[0]

        # --------------- Basic Skills ---------------
        self.attacks = [
            Attacks(
                skill_rect=self.skill_1_rect, skill_img=skill_1_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[0], cooldown=self.atk1_cooldown, damage=[self.base_damage['atk1dmg'][0], self.base_damage['atk1dmg'][1]],
                skill_name='Fireball',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red'], 'Distance': [f'{self.fireball_distance}' + ' units', 'green']},
                skill_desc='Casts fireball in a short distance.@Enemies hit are damaged.'
            ),
            Attacks(
                skill_rect=self.skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[1], cooldown=self.atk2_cooldown, damage=[self.base_damage['atk2dmg'][0], self.base_damage['atk2dmg'][1]],
                skill_name='Inferno Flames',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red']},
                skill_desc=f'Sets the ground on fire, dealing damage@to enemies when in contact. Flames lasts@{self.fire_repeat_default} instances, each lasts {self.fire_duration/1000:.1f} seconds.@- Fire count: {len(self.fire_count)}@- Total Duration: {(self.fire_duration*self.fire_repeat_default)/1000:.1f}'
            ),
            Attacks(
                skill_rect=self.skill_3_rect, skill_img=skill_3_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[2], cooldown=self.atk3_cooldown, damage=[self.base_damage['atk3dmg'][0], self.base_damage['atk3dmg'][1]],
                skill_name='Incineration',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red']},
                skill_desc='Ignites burst of fire on the ground,dealing@damage in a short amount of time.'
            ),
            Attacks(
                skill_rect=self.skill_4_rect, skill_img=skill_4_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[3], cooldown=self.atk4_cooldown, damage=[self.base_damage['atk4dmg'][0], self.base_damage['atk4dmg'][1]],
                skill_name='Fire Blast',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0 , 'red']},
                skill_desc='Casts fireblast on vicinity. Deals a massive@amount of damage to enemies in the area.'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon, hero=self,
                skill_name='Basic Attack', skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs a basic melee attack.'
            ),
            Attacks(
                skill_rect=self.special_rect, skill_img=special_icon, mana=0, mana_cost=0, special_skill=True, cooldown=0,
                skill_name='Activate Special',
                skill_stats={'Type': ['Special', 'white'], 'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS-1)*100,1)}%', 'green'], 'Move Speed': ['+ 10%', 'green'], 'Duration': ['20s', 'white']},
                skill_desc=(
                    f'Provides unique buffs and empowered spells.@'
                    f'Trait: +{int(round(self.spell_power_trait * 100))}% Spell Power; spells deal full damage@'
                    f'plus +{int(round(self.slow_burn_damage_pct * 100))}% stacking Slow Burn over '
                    f'{self.slow_burn_duration_ms / 1000:.1f}s (every {self.slow_burn_tick_interval_ms / 1000:.1f}s).'
                )
            )
        ]

        # --------------- Special Skills ---------------
        self.attacks_special = [
            Attacks(
                skill_rect=self.special_skill_1_rect, skill_img=special_skill_1_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[0], cooldown=self.special_atk1_cooldown,
                damage=[self.base_damage['sp_atk1dmg'][0] * len(self.special_fireball_offsets), self.base_damage['sp_atk1dmg'][1] * len(self.special_fireball_offsets)],
                skill_name='Fireball',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red'], 'Distance': [f'{self.special_fireball_distance}' + ' units', 'green']},
                skill_desc=f'Casts a barrage of fireballs in a short@distance. Enemies hit along the line take@cumulative barrage damage.@- Fireball count: {len(self.special_fireball_offsets)} ({self.special_fireball_damage_mult*100:.0f}% dmg each)'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[1], cooldown=self.special_atk2_cooldown, damage=[self.base_damage['sp_atk2dmg'][0], self.base_damage['sp_atk2dmg'][1]],
                skill_name='Inferno Flames',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red']},
                skill_desc=f'Sets the area on fire around you, dealing half@damage to enemies in larger area. Flames lasts@{self.fire_repeat_default} instances, each lasts {self.special_fire_duration/1000:.1f} seconds.@- Fire count: {len(self.special_fire_count)}@- Total Duration: {(self.special_fire_duration*self.fire_repeat_default)/1000:.1f}'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect, skill_img=special_skill_3_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[2], cooldown=self.special_atk3_cooldown, damage=[self.base_damage['sp_atk3dmg'][0], self.base_damage['sp_atk3dmg'][1]],
                skill_name='Flame Spire',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red'], 'Distance': [f'{self.fire_spire_distance}' + ' units', 'green']},
                skill_desc=f'Ignites a moving spire of fire on the ground,@dealing damage to enemies in its path. Repeats@{self.fire_spire_repeat} times.'
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect, skill_img=special_skill_4_icon, mana=self.mana,
                mana_cost=self.special_mana_cost_list[3], cooldown=self.special_atk4_cooldown,
                damage=[self.base_damage['sp_atk4dmg_2nd'][0] + self.base_damage['sp_atk4dmg'][0], self.base_damage['sp_atk4dmg'][1]],
                skill_name='Fireblast',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0 , 'red'], 'Distance': ['~620 units', 'green']},
                skill_desc=(
                    f'Launches a massive forward fireball with a burning aura,@'
                    f'leaving {len(self.fire_blast_count)} trailing non-stacking Fireblasts behind it.@'
                    f'Every spell applies +{int(round(self.spell_power_trait * 100))}% Spell Power & '
                    f'+{int(round(self.slow_burn_damage_pct * 100))}% Slow Burn ({self.slow_burn_duration_ms / 1000:.1f}s).'
                )
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon, hero=self,
                skill_name='Basic Attack', skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs an empowered melee attack.'
            )
        ]

        self.skill_iframes_config = dict(cfg["iframes"])

    def _run_fast_cast(self, fn, animation_speed=0):
        prev = self.default_animation_speed
        self.default_animation_speed = self.cast_animation_speed
        try:
            fn(animation_speed)
        finally:
            self.default_animation_speed = prev

    def atk1_animation(self, animation_speed=0):
        self._run_fast_cast(super().atk1_animation, animation_speed)

    def atk2_animation(self, animation_speed=0):
        self._run_fast_cast(super().atk2_animation, animation_speed)

    def atk3_animation(self, animation_speed=0):
        self._run_fast_cast(super().atk3_animation, animation_speed)

    def input(self, hotkey1, hotkey2, hotkey3, hotkey4, right_hotkey, left_hotkey, jump_hotkey, basic_hotkey, special_hotkey):
        self.keys = pygame.key.get_pressed()
        current_time = pygame.time.get_ticks()

        if self.is_dead() or self.stunned or getattr(self, 'reviving', False):
            self.running = False
            return
        
        # ---------- Moving ----------
        if self.can_move():
            self.player_movement(right_hotkey, left_hotkey, jump_hotkey, current_time,
                speed_modifier = 0, special_active_speed = self.HERO_CONFIG["special_speed_bonus"], jump_force = self.jump_force, jump_force_modifier = 0)
            
        # ---------- Casting ----------
        if self.is_frozen(): return
        if self.is_silenced():
            hotkey1 = hotkey2 = hotkey3 = hotkey4 = special_hotkey = False
            if not basic_hotkey:
                return
            
        if self.is_pressing(hotkey1) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 0):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', -self.fireball_cast_range, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                        frame_duration=self.fireball_frame_duration,
                        repeat_animation=1,
                        speed=self.fireball_speed if self.facing_right else -self.fireball_speed,
                        dmg=self.atk1_damage[0],
                        final_dmg=self.atk1_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, 580),
                        sound=(True, self.atk1_sound, None, None),
                        hitbox_scale_x=self.fireball_hitbox_size_modifier,
                        hitbox_scale_y=self.fireball_hitbox_size_modifier
                    ))
                    
                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    for i, (x_off) in enumerate(self.special_fireball_offsets):
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', -x_off, True),
                            y=self.rect.centery - random.randint(-50, 50),
                            frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
                            frame_duration=self.fireball_frame_duration,
                            repeat_animation=1,
                            speed=self.special_fireball_speed if self.facing_right else -self.special_fireball_speed,
                            dmg=self.sp_atk1_damage[0],
                            final_dmg=self.sp_atk1_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            sound=(True, self.atk1_sound, None, None),
                            delay=(True, 540 + i * self.special_fire_delay_interval),
                            hitbox_scale_x=self.fireball_hitbox_size_modifier,
                            hitbox_scale_y=self.fireball_hitbox_size_modifier
                        ))
                    
                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    _fw_s2_group = f"fw_inferno_{id(self)}_{current_time}"
                    for i in self.fire_count:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i, True),
                            y=self.attack_position(self.rect, 'y', 30, False),
                            frames=self.attack_frame_count(self.atk2),
                            frame_duration=self.fire_duration / len(self.atk2),
                            repeat_animation=self.fire_repeat_default,
                            speed=5 if self.facing_right else -5,
                            dmg=self.atk2_damage[0],
                            final_dmg=self.atk2_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            delay=(True, 580),
                            sound=(True, self.atk2_sound, None, None),
                            status_effect='enemy_zone',
                            damage_group_id=_fw_s2_group
                        ))
                    
                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")
                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    _fw_s2_group = f"fw_inferno_sp_{id(self)}_{current_time}"
                    for i in self.special_fire_count:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i, True),
                            y=self.attack_position(self.rect, 'y', 30, False),
                            frames=self.attack_frame_count(self.atk2),
                            frame_duration=self.special_fire_duration / len(self.atk2),
                            repeat_animation=self.fire_repeat_default,
                            dmg=self.sp_atk2_damage[0],
                            final_dmg=self.sp_atk2_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            delay=(True, 580),
                            status_effect='enemy_zone',
                            damage_group_id=_fw_s2_group
                        ))
                    self.atk2_sound.play()
                    
                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', self.fire_spire_cast_range, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=self.fire_spire_frame_duration,
                        repeat_animation=1,
                        speed=0.5 if self.facing_right else -0.5,
                        dmg=self.atk3_damage[0],
                        final_dmg=self.atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 580),
                        sound=(True, self.atk3_sound, None, None),
                        status_effect='enemy_zone'
                    ))
                    
                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")
                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', self.fire_spire_cast_range, True),
                        y=self.attack_position(self.rect, 'y', 30, False),
                        frames=self.attack_frame_count(self.atk3),
                        frame_duration=self.fire_spire_frame_duration,
                        repeat_animation=self.fire_spire_repeat,
                        speed=self.fire_spire_speed if self.facing_right else -self.fire_spire_speed,
                        dmg=self.sp_atk3_damage[0],
                        final_dmg=self.sp_atk3_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        continuous_dmg=True,
                        sound=(True, self.atk3_sound, None, None),
                        delay=(True, 580),
                        status_effect='enemy_zone'
                    ))
                    
                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', self.fireblast_cast_range, True),
                        y=self.attack_position(self.rect, 'y', -100, False),
                        frames=self.attack_frame_count(self.sp),
                        frame_duration=80,
                        repeat_animation=1,
                        speed=5 if self.facing_right else -5,
                        dmg=self.sp_damage[0],
                        final_dmg=self.sp_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.sp_sound, None, None),
                        status_effect='enemy_zone'
                    ))
                    
                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")
                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    launch_delay = 300
                    fb_speed = 6.5
                    dir_sign = 1 if self.facing_right else -1
                    fb_start_x = self.attack_position(self.rect, 'x', 20, True)
                    fb_y = self.attack_position(self.rect, 'y', -20, False)

                    # 1) Giant Fireball (single pass, never repeats)
                    attack_display.add(Attack_Display(
                        x=fb_start_x,
                        y=fb_y,
                        frames=self.attack_frame_count(self.atk1_giant, self.atk1_giant_flipped),
                        frame_duration=160,
                        repeat_animation=1,
                        speed=dir_sign * fb_speed,
                        dmg=self.sp_atk4_damage_2nd[0],
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        delay=(True, launch_delay),
                        sound=(True, self.atk1_sound, None, None),
                        hitbox_scale_x=0.45,
                        hitbox_scale_y=0.45,
                    ))

                    # 2) Continuous burning aura moving along with Giant Fireball
                    attack_display.add(Attack_Display(
                        x=fb_start_x,
                        y=fb_y,
                        frames=self.giant_aura_frames,
                        frame_duration=160,
                        repeat_animation=1,
                        speed=dir_sign * fb_speed,
                        dmg=self.sp_atk4_damage_2nd[1],
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        continuous_dmg=True,
                        delay=(True, launch_delay),
                        hitbox_scale_x=0.6,
                        hitbox_scale_y=0.6,
                        status_effect='enemy_zone',
                    ))

                    # 3) 4 trailing non-stacking Fireblasts spawned 70px behind the Giant Fireball
                    _fw_s4_group = f"fw_sp4_{id(self)}_{current_time}"
                    arena_w = getattr(self, 'limit_movement_right', getattr(global_vars, 'width', 1280))
                    blast_y = self.attack_position(self.rect, 'y', -100, False)
                    for d_ms in self.fire_blast_count:
                        traveled = fb_speed * (d_ms / 16.67)
                        spawn_offset = max(20.0, traveled - 70.0)
                        bx = max(40.0, min(arena_w - 40.0, fb_start_x + dir_sign * spawn_offset))
                        attack_display.add(Attack_Display(
                            x=bx,
                            y=blast_y,
                            frames=self.attack_frame_count(self.sp),
                            frame_duration=80,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.sp_atk4_damage[0],
                            final_dmg=self.sp_atk4_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            delay=(True, launch_delay + d_ms),
                            sound=(True, self.sp_sound, None, None),
                            status_effect='enemy_zone',
                            damage_group_id=_fw_s4_group,
                            damage_group_mode='first_sprite',
                        ))

                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    for i in [200, 900]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 40, True),
                            y=self.attack_position(self.rect, 'y', 40, False),
                            frames=self.attack_frame_count(self.basic_slash, self.basic_slash_flipped),
                            frame_duration=BASIC_FRAME_DURATION,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.basic_attack_damage,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            delay=(True, self.calculate_attack_delay(i)),
                            sound=(True, self.basic_sound, None, None),
                            is_basic_attack=True
                        ))
                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="basic_attacking", ani_index="player_basic", ani_index_flipped="player_basic")
                    self.modify_attack_state(current_time, 'basic')
                    
            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack(): # Reusing can_basic_attack since it relies on the unified basic attack timer
                    for i in [200, 900]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 40, True),
                            y=self.attack_position(self.rect, 'y', 40, False),
                            frames=self.attack_frame_count(self.basic_slash, self.basic_slash_flipped),
                            frame_duration=BASIC_FRAME_DURATION,
                            repeat_animation=1,
                            speed=0,
                            dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            delay=(True, self.calculate_attack_delay(i)),
                            sound=(True, self.basic_sound, None, None),
                            is_basic_attack=True
                        ))
                    self.consume_mana(self.attacks_special, 4)
                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(running=False, animation="basic_attacking", ani_index="player_basic", ani_index_flipped="player_basic")
                    self.modify_attack_state(current_time, 'basic')

        elif self.is_pressing(special_hotkey) and not self.is_busy_attacking():
            if self.special >= MAX_SPECIAL:
                self.special_active = True
                self.special_sound.play()

    # def _trigger_attack_display_for_p2(self):
    #     """Spawns visual-only Attack_Display on the non-host client (P2) when
    #     apply_hero_state() detects a skill-start (False→True) transition.

    #     Rules:
    #     - dmg=0, final_dmg=0, disable_collide=True  →  purely cosmetic.
    #     - Mana / cooldowns are NOT touched here; the host snapshot owns those.
    #     - _p2_atk_just_triggered values: 1=atk1, 2=atk2, 3=atk3, 4=sp(atk4), 5=basic
    #     - _p2_atk_special_active: host-embedded special_active at cast-time (not stale snapshot).
    #     """
    #     import random as _rand
    #     sk = getattr(self, '_p2_atk_just_triggered', 0)
    #     if sk == 0:
    #         return

    #     # Use the host-embedded value, not self.special_active which may be
    #     # up to 50 ms stale due to the interpolated snapshot delay.
    #     _special = getattr(self, '_p2_atk_special_active', self.special_active)

    #     _vis = dict(dmg=0, final_dmg=0, disable_collide=True,
    #                 who_attacks=self, who_attacked=self.enemy)

    #     if sk == 1:
    #         if not _special:
    #             attack_display.add(Attack_Display(
    #                 x=self.attack_position(self.rect, 'x', -self.fireball_cast_range, True),
    #                 y=self.attack_position(self.rect, 'y', 30, False),
    #                 frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
    #                 frame_duration=self.fireball_frame_duration, repeat_animation=1,
    #                 speed=self.fireball_speed if self.facing_right else -self.fireball_speed,
    #                 moving=True, delay=(True, 800),
    #                 sound=(True, self.atk1_sound, None, None),
    #                 hitbox_scale_x=self.fireball_hitbox_size_modifier,
    #                 hitbox_scale_y=self.fireball_hitbox_size_modifier,
    #                 **_vis))
    #         else:
    #             for i, x_off in enumerate(self.special_fireball_offsets):
    #                 attack_display.add(Attack_Display(
    #                     x=self.attack_position(self.rect, 'x', -x_off, True),
    #                     y=self.rect.centery - _rand.randint(-50, 50),
    #                     frames=self.attack_frame_count(self.atk1, self.atk1_flipped),
    #                     frame_duration=self.fireball_frame_duration, repeat_animation=1,
    #                     speed=self.special_fireball_speed if self.facing_right else -self.special_fireball_speed,
    #                     moving=True,
    #                     sound=(True, self.atk1_sound, None, None),
    #                     delay=(True, 750 + i * self.special_fire_delay_interval),
    #                     hitbox_scale_x=self.fireball_hitbox_size_modifier,
    #                     hitbox_scale_y=self.fireball_hitbox_size_modifier,
    #                     **_vis))

    #     elif sk == 2:
    #         if not _special:
    #             for i in self.fire_count:
    #                 attack_display.add(Attack_Display(
    #                     x=self.attack_position(self.rect, 'x', i, True),
    #                     y=self.attack_position(self.rect, 'y', 30, False),
    #                     frames=self.attack_frame_count(self.atk2),
    #                     frame_duration=self.fire_duration / len(self.atk2),
    #                     repeat_animation=self.fire_repeat_default,
    #                     speed=5 if self.facing_right else -5,
    #                     delay=(True, 800),
    #                     sound=(True, self.atk2_sound, None, None),
    #                     **_vis))
    #         else:
    #             for i in self.special_fire_count:
    #                 attack_display.add(Attack_Display(
    #                     x=self.attack_position(self.rect, 'x', i, True),
    #                     y=self.attack_position(self.rect, 'y', 30, False),
    #                     frames=self.attack_frame_count(self.atk2),
    #                     frame_duration=self.special_fire_duration / len(self.atk2),
    #                     repeat_animation=self.fire_repeat_default,
    #                     delay=(True, 800),
    #                     **_vis))
    #             self.atk2_sound.play()

    #     elif sk == 3:
    #         if not _special:
    #             attack_display.add(Attack_Display(
    #                 x=self.attack_position(self.rect, 'x', self.fire_spire_cast_range, True),
    #                 y=self.attack_position(self.rect, 'y', 30, False),
    #                 frames=self.attack_frame_count(self.atk3),
    #                 frame_duration=self.fire_spire_frame_duration, repeat_animation=1,
    #                 speed=0.5 if self.facing_right else -0.5,
    #                 delay=(True, 800),
    #                 sound=(True, self.atk3_sound, None, None),
    #                 **_vis))
    #         else:
    #             attack_display.add(Attack_Display(
    #                 x=self.attack_position(self.rect, 'x', self.fire_spire_cast_range, True),
    #                 y=self.attack_position(self.rect, 'y', 30, False),
    #                 frames=self.attack_frame_count(self.atk3),
    #                 frame_duration=self.fire_spire_frame_duration,
    #                 repeat_animation=self.fire_spire_repeat,
    #                 speed=self.fire_spire_speed if self.facing_right else -self.fire_spire_speed,
    #                 moving=True,
    #                 sound=(True, self.atk3_sound, None, None),
    #                 delay=(True, 800),
    #                 **_vis))

    #     elif sk == 4:
    #         if not _special:
    #             attack_display.add(Attack_Display(
    #                 x=self.attack_position(self.rect, 'x', self.fireblast_cast_range, True),
    #                 y=self.attack_position(self.rect, 'y', -100, False),
    #                 frames=self.attack_frame_count(self.sp),
    #                 frame_duration=80, repeat_animation=1,
    #                 speed=5 if self.facing_right else -5,
    #                 sound=(True, self.sp_sound, None, None),
    #                 **_vis))
    #         else:
    #             for i in self.fire_blast_count:
    #                 attack_display.add(Attack_Display(
    #                     x=self.attack_position(self.rect, 'x', i, True),
    #                     y=self.attack_position(self.rect, 'y', -100, False),
    #                     frames=self.attack_frame_count(self.sp),
    #                     frame_duration=80, repeat_animation=1,
    #                     speed=5 if self.facing_right else -5,
    #                     sound=(True, self.sp_sound, None, None),
    #                     **_vis))

    #     elif sk == 5:
    #         for i in [200, 900]:
    #             attack_display.add(Attack_Display(
    #                 x=self.attack_position(self.rect, 'x', 40, True),
    #                 y=self.attack_position(self.rect, 'y', 40, False),
    #                 frames=self.attack_frame_count(self.basic_slash, self.basic_slash_flipped),
    #                 frame_duration=BASIC_FRAME_DURATION, repeat_animation=1,
    #                 speed=0, moving=True,
    #                 delay=(True, self.calculate_attack_delay(i)),
    #                 sound=(True, self.basic_sound, None, None),
    #                 **_vis))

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
            self.atk2_animation()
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