from path_helper import resource_path
import pygame
from player import Player
from heroes import Attacks, Attack_Display
from sprite_loader import load_attack
import global_vars
from global_vars import (
    black, green, gold, DEFAULT_CHAR_SIZE_2, DEFAULT_GRAVITY,
    X_POS_SPACING, START_OFFSET_X, SPACING_X, SKILL_Y_OFFSET, DEFAULT_X_POS,
    ICON_WIDTH, ICON_HEIGHT, JUMP_DELAY, DEFAULT_BASIC_ATK_DMG_BONUS,
    SPECIAL_DURATION, MAX_SPECIAL, DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    RUNNING_ANIMATION_SPEED, RUNNING_SPEED, DEFAULT_HEALTH_REGENERATION,
    DEFAULT_MANA_REGENERATION, attack_display
)


class Chthulu(Player):
    # =========================================================================
    #  HERO CONFIG — Edit ANY stat, trait scaling, cost, cooldown, damage,
    #  flight/slow/silence/self-cost setting here! Gameplay & tooltips auto-sync.
    # =========================================================================
    HERO_CONFIG = {
        # --- Base Attributes & Chassis ---
        "str": 37,
        "int": 40,
        "agi": 25,
        "base_armor": 0.08,
        "base_magic_resist": 0.04,
        "str_mult_bonus": 0.5,           # Trait: +10% STR scaling (5.0 -> 5.5 HP/STR)
        "int_mult_bonus": 0.5,           # Trait: +10% INT scaling (5.0 -> 5.5 MP/INT)
        "agi_mult_bonus": 0.05,          # Trait: +5% AGI scaling (0.20 -> 0.25 ATK/AGI)
        "base_hp_regen": 0.05,
        "base_mana_regen": 5.2,
        "base_atk": 2.5,
        "base_atk_speed": 100,
        "base_atk_time_ms": 1900,
        "base_anim_speed": 120,
        "min_anim_speed": 80,
        "atk_speed_mod": 0.5,
        "move_speed_mult": 0.70,         # multiplied by RUNNING_SPEED (2.2 -> 1.54)
        "special_speed_bonus": 0.1,      # +10% move speed while Special mode is active
        # --- Mana Costs (Basic = Special) ---
        "atk1_mana_cost": 50,
        "atk2_mana_cost": 80,
        "atk3_mana_cost": 100,
        "sp_mana_cost": 200,
        # --- Cooldowns (ms, Basic = Special) ---
        "atk1_cooldown": 18000,
        "atk2_cooldown": 17000,
        "atk3_cooldown": 24000,
        "sp_cooldown": 50000,
        # --- S1 Eldritch Flight ---
        "flight_duration_ms": 8000,      # Basic S1 Flight duration (8.0s)
        "sp_flight_duration_ms": 11000,  # Special S1 Flight duration (11.0s)
        "flight_speed_bonus": 1.0,       # +100% Move Speed while flying (1.54 -> 3.08)
        # --- S2 Abyssal Mire / Tide of Dread ---
        "atk2_dmg": 15.0,                # Basic S2 mire damage
        "atk2_duration_ms": 4000,        # 4.0s duration (55 frames)
        "sp_atk2_dmg": 22.0,             # Special S2 Tide of Dread damage
        "sp_atk2_duration_ms": 5500,     # 5.5s duration (55 frames)
        "atk2_slow_speed_mult": 0.3,     # 0.3 = 30% speed remaining (70% Slow)
        "sp_atk2_max_pools": 10,         # Max static mires spawned in Special S2
        "sp_atk2_single_target_pools": 7,# Pool count around a single enemy in 1v1
        # --- S3 Void Miasma / Plague of Silence ---
        "atk3_shroud_dmg": 10.0,         # Shroud DoT (20 frames)
        "atk3_cloud_dmg": 2.0,           # Periodic cloud DoT
        "atk3_tooltip_dmg": 20,          # Displayed S3 total damage
        "atk3_cloud_count": 10,          # Basic S3 cloud count (500ms interval)
        "sp_atk3_cloud_count": 20,       # Special S3 cloud count (300ms interval)
        # --- S4 Cataclysmic Burst / Eldritch Cataclysm ---
        "sp_self_hp_cost": 10.0,         # Basic S4 self-HP cost (scales with Spell Power)
        "sp_ult_self_hp_cost": 15.0,     # Special S4 self-HP cost (scales with Spell Power)
        "atk4_gas_dmg": 16.0,            # Basic S4 stage 1 gas
        "atk4_burst_dmg": 24.0,          # Basic S4 stage 2 burst
        "atk4_aftermath_dmg": 18.0,      # Basic S4 stage 3 aftermath (Total = 58.0)
        "sp_atk4_gas_dmg": 18.0,         # Special S4 stage 1 gas
        "sp_atk4_burst_dmg": 26.0,       # Special S4 stage 2 burst
        "sp_atk4_aftermath_dmg": 22.0,   # Special S4 stage 3 aftermath (Total = 66.0)
        "atk4_windup_slow_mult": 0.70,   # 0.70 = 30% Slow during charge
        "atk4_blast_slow_mult": 0.55,    # 0.55 = 45% Slow during blast/aftermath
        # --- Skill I-Frames ---
        "iframes": {
            "attacking1": False,
            "attacking2": False,
            "attacking3": False,
            "sp_attacking": False,
        },
    }

    # Auto-synced for Hero Select hover tooltip (edit HERO_CONFIG above!)
    HERO_DISPLAY_DATA = {
        "str": HERO_CONFIG["str"],
        "int": HERO_CONFIG["int"],
        "agi": HERO_CONFIG["agi"],
        "str_mult": 5.0 + HERO_CONFIG["str_mult_bonus"],
        "int_mult": 5.0 + HERO_CONFIG["int_mult_bonus"],
        "agi_mult": round(0.20 + HERO_CONFIG["agi_mult_bonus"], 2),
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
        self.name = "Chthulu"
        self.hitbox_rect = pygame.Rect(0, 0, 80, 115)
        self.x = 50
        self.y = 50
        self.width = 200
        self.y_visual_offset = 36

        # ----- Hero Specifications (populated from HERO_CONFIG) -----
        self.strength = cfg["str"]
        self.intelligence = cfg["int"]
        self.agility = cfg["agi"]

        self.str_mult += cfg["str_mult_bonus"]
        self.int_mult += cfg["int_mult_bonus"]
        self.agi_mult += cfg["agi_mult_bonus"]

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

        import random
        self._random = random
        self.atk1_cooldown = cfg["atk1_cooldown"]
        self.atk2_cooldown = cfg["atk2_cooldown"]
        self.atk3_cooldown = cfg["atk3_cooldown"]
        self.sp_cooldown = cfg["sp_cooldown"]

        # Damage Setup
        self.atk1_damage_2nd = 10                                  # Legacy wave attribute
        self.atk2_damage = (cfg["atk2_dmg"] / 55, 0)               # Skill 2 slow mire
        self.atk2_damage_2nd = (cfg["atk3_cloud_dmg"] / 40, 5)     # Skill 3 periodic poison clouds
        self.atk3_damage = (cfg["atk3_shroud_dmg"] / 20, 0)        # Skill 3 silence shroud
        self.sp_atk2_damage = (cfg["sp_atk2_dmg"] / 55, 0)         # Special Skill 2 Tide of Dread pools

        self.sp_damage = (0, 0)                                    # Skill 4 charge slow only (self HP paid directly)
        self.sp_atk1_damage = (cfg["atk4_gas_dmg"] / 10, 0)        # Skill 4 explosion gas
        self.sp_damage_2nd = (cfg["atk4_burst_dmg"], 0)            # Skill 4 explosion burst
        self.sp_damage_3rd = (cfg["atk4_aftermath_dmg"] / 25, 0)   # Skill 4 explosion aftermath

        self.sp_atk4_damage = (cfg["sp_atk4_gas_dmg"] / 10, 0)          # Special Skill 4 explosion gas
        self.sp_atk4_damage_2nd = (cfg["sp_atk4_burst_dmg"], 0)         # Special Skill 4 explosion burst
        self.special_sp_damage1 = (cfg["sp_atk4_aftermath_dmg"] / 25, 0)# Special Skill 4 aftermath

        # Chthulu-specific Animation & State Flags
        self.player_fly_index = 0
        self.player_fly_index_flipped = 0
        self.player_atk1_2nd_index = 0
        self.player_atk1_2nd_index_flipped = 0

        self.flying = False
        self.flying_duration = 0
        self._fly_pause_aware = True
        self._flying_is_special = False
        self._flying_max_s = cfg["flight_duration_ms"] / 1000.0

        # ----- Assets -----
        # Sound Effects
        self.atk1_sound = self.load_sound(resource_path('assets/sound effects/fire_wizard/short-fire-whoosh_1-317280-[AudioTrimmer.com].mp3'), 0.8)
        self.atk2_sound = self.load_sound(resource_path('assets/sound effects/fire knight/2nd.mp3'), 0.5)
        self.atk3_sound = self.load_sound(resource_path('assets/sound effects/fire knight/3rrd.mp3'), 0.8)
        self.sp_sound = self.load_sound(resource_path('assets/sound effects/fire knight/ult.mp3'), 0.8)

        # Skill Icons
        skill_1_icon = self.load_img_scaled(resource_path('assets/skill icons/soul_destroyer/sk1.jpeg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_2_icon = self.load_img_scaled(resource_path('assets/skill icons/soul_destroyer/sk2.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_3_icon = self.load_img_scaled(resource_path('assets/skill icons/soul_destroyer/sk3.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_4_icon = self.load_img_scaled(resource_path('assets/skill icons/soul_destroyer/sk4_2.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\soul_destroyer\sp_icon.jpg'), (ICON_WIDTH, ICON_HEIGHT))

        special_skill_3_icon = self.load_img_scaled(resource_path('assets/skill icons/soul_destroyer/sk3_2.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_4_icon = self.load_img_scaled(resource_path('assets/skill icons/soul_destroyer/sk4.jpg'), (ICON_WIDTH, ICON_HEIGHT))

        # Attack Frames
        self.atk2 = load_attack(
            filepath=resource_path(r"assets\attacks\soul destroyer\atk2\slow.PNG"),
            frame_width=100,
            frame_height=100,
            rows=11,
            columns=5,
            scale=1,
            rotation=0,
        )
        self.atk3 = load_attack(
            filepath=resource_path(r"assets\attacks\soul destroyer\atk3\silence.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=3,
            rotation=0,
        )
        self.sp = load_attack(
            filepath=resource_path(r"assets\attacks\soul destroyer\atk4\charge.PNG"),
            frame_width=100,
            frame_height=100,
            rows=7,
            columns=5,
            scale=3,
            rotation=0,
        )
        self.sp1 = load_attack(
            filepath=resource_path(r"assets\attacks\soul destroyer\atk4\explode.PNG"),
            frame_width=100,
            frame_height=100,
            rows=3,
            columns=5,
            scale=4,
            rotation=0,
        )
        self.sp2 = load_attack(
            filepath=resource_path(r"assets\attacks\soul destroyer\atk4\explode2.PNG"),
            frame_width=100,
            frame_height=100,
            rows=5,
            columns=5,
            scale=4,
            rotation=0,
        )
        self.sp3 = self.load_img_frames(
            folder=resource_path(r'assets\attacks\soul destroyer\atk4\Explosion_gas_circle\Explosion_gas_circle'),
            count=10,
            size=4,
        )
        self.blank_frame = [
            pygame.transform.rotozoom(
                pygame.image.load(resource_path(r"assets\attacks\forest ranger\atk4\blank frame\beam_extension_effect_10.png")).convert_alpha(),
                angle=0,
                scale=3.0,
            )
        ]

        # Character Frame Source
        basic_ani = [resource_path(r'assets\characters\soul_destroyer\PNG\1atk\1atk_'), 7, 0]
        jump_ani = [resource_path(r'assets\characters\soul_destroyer\PNG\fly\fly_'), 6, 0]
        run_ani = [resource_path(r'assets\characters\soul_destroyer\PNG\walk\walk_'), 12, 0]
        idle_ani = [resource_path(r'assets\characters\soul_destroyer\PNG\idle\idle_'), 15, 0]
        atk2_ani = [resource_path(r'assets\characters\soul_destroyer\PNG\2atk\2atk_'), 9, 0]
        sp_ani = [resource_path(r'assets\characters\soul_destroyer\PNG\hurt\hurt_'), 5, 0]
        death_ani = [resource_path(r'assets\characters\soul_destroyer\PNG\death\death_'), 11, 0]

        inc = 1
        self.player_basic = self.load_img_frames(basic_ani[0], basic_ani[1], basic_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_basic_flipped = self.load_img_frames_flipped(basic_ani[0], basic_ani[1], basic_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_jump = self.load_img_frames(jump_ani[0], jump_ani[1], jump_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_jump_flipped = self.load_img_frames_flipped(jump_ani[0], jump_ani[1], jump_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_idle = self.load_img_frames(idle_ani[0], idle_ani[1], idle_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_idle_flipped = self.load_img_frames_flipped(idle_ani[0], idle_ani[1], idle_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_run = self.load_img_frames(run_ani[0], run_ani[1], run_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_run_flipped = self.load_img_frames_flipped(run_ani[0], run_ani[1], run_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_fly = self.player_jump
        self.player_fly_flipped = self.player_jump_flipped
        self.player_atk2 = self.load_img_frames(atk2_ani[0], atk2_ani[1], atk2_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_atk2_flipped = self.load_img_frames_flipped(atk2_ani[0], atk2_ani[1], atk2_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_sp = self.load_img_frames(sp_ani[0], sp_ani[1], sp_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_sp_flipped = self.load_img_frames_flipped(sp_ani[0], sp_ani[1], sp_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_death = self.load_img_frames(death_ani[0], death_ani[1], death_ani[2], DEFAULT_CHAR_SIZE_2 * inc)
        self.player_death_flipped = self.load_img_frames_flipped(death_ani[0], death_ani[1], death_ani[2], DEFAULT_CHAR_SIZE_2 * inc)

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
            special_skill_icons=[skill_1_icon, skill_2_icon, special_skill_3_icon, special_skill_4_icon],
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
        _fl_s = cfg["flight_duration_ms"] / 1000.0
        _sp_fl_s = cfg["sp_flight_duration_ms"] / 1000.0
        _fl_pct = int(round(cfg["flight_speed_bonus"] * 100))
        _m2_s = cfg["atk2_duration_ms"] / 1000.0
        _spm2_s = cfg["sp_atk2_duration_ms"] / 1000.0
        _m2_slow = int(round((1.0 - cfg["atk2_slow_speed_mult"]) * 100))
        _s4_tot = cfg["atk4_gas_dmg"] + cfg["atk4_burst_dmg"] + cfg["atk4_aftermath_dmg"]
        _sps4_tot = cfg["sp_atk4_gas_dmg"] + cfg["sp_atk4_burst_dmg"] + cfg["sp_atk4_aftermath_dmg"]
        _w_slow = int(round((1.0 - cfg["atk4_windup_slow_mult"]) * 100))
        _b_slow = int(round((1.0 - cfg["atk4_blast_slow_mult"]) * 100))
        self.attacks = [
            Attacks(
                skill_rect=self.skill_1_rect, skill_img=skill_1_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[0], cooldown=self.atk1_cooldown,
                skill_name='Eldritch Flight',
                skill_stats={'Lv': [1, 'blueviolet'], 'Type': ['Buff', 'white'], 'Move Speed': [f'+ {_fl_pct}%', 'green'], 'Duration': [f'{_fl_s:.1f}s', 'white']},
                skill_desc=f'Spreads eldritch wings to take flight@for {_fl_s:.1f} seconds, gaining +{_fl_pct}% move speed.'
            ),
            Attacks(
                skill_rect=self.skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[cfg["atk2_dmg"], 0],
                skill_name='Abyssal Mire',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': [f'{_m2_s:.1f}s', 'white']},
                skill_desc=f'Curses the targeted enemy with creeping@darkness that damages and slows by {_m2_slow}%.@- Slow: {_m2_slow}%@- Slow duration: {_m2_s:.1f}s'
            ),
            Attacks(
                skill_rect=self.skill_3_rect, skill_img=skill_3_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[cfg["atk3_tooltip_dmg"], 0],
                skill_name='Void Miasma',
                skill_stats={'Lv': [1, 'blueviolet'], 'Damage': [0, 'red'], 'Duration': ['5.0s', 'white']},
                skill_desc=f'Shrouds self in silence fog for 5.0 seconds@that periodically emits {cfg["atk3_cloud_count"]} toxic clouds,@damaging and silencing nearby enemies.@- Cloud count: {cfg["atk3_cloud_count"]}'
            ),
            Attacks(
                skill_rect=self.skill_4_rect, skill_img=skill_4_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[3], cooldown=self.sp_cooldown,
                damage=[_s4_tot, 0],
                skill_name='Cataclysmic Burst',
                skill_stats={'Lv': [1, 'blueviolet'], 'Invulnerability': ['True', 'green'], 'Damage': [0, 'red']},
                skill_desc=f'Pays {cfg["sp_self_hp_cost"]:g} HP (scales with Spell Power) with brief@windup I-frames ({_w_slow}% slow), erupting into a@3-stage blast ({_b_slow}% slow for 3.0s).'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon, hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs a heavy eldritch strike.'
            ),
            Attacks(
                skill_rect=self.special_rect, skill_img=special_icon, mana=0, mana_cost=0, special_skill=True, cooldown=0,
                skill_name='Activate Special',
                skill_stats={'Type': ['Special', 'white'], 'Attack Increase': [f'{round((DEFAULT_BASIC_ATK_DMG_BONUS - 1) * 100, 1)}%', 'green'], 'Move Speed': [f'+ {int(round(cfg["special_speed_bonus"] * 100))}%', 'green'], 'Duration': ['20s', 'white']},
                skill_desc='Unleashes eldritch power, empowering skills@and granting bonus attack and move speed.@Trait: +10% Str/Int & +5% Agi scaling.'
            ),
        ]

        # ----- Special Skills -----
        self.attacks_special = [
            Attacks(
                skill_rect=self.special_skill_1_rect, skill_img=skill_1_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[0], cooldown=self.atk1_cooldown,
                skill_name='Eldritch Flight',
                skill_stats={'Lv': [2, 'magenta'], 'Type': ['Buff', 'white'], 'Move Speed': [f'+ {_fl_pct}%', 'green'], 'Duration': [f'{_sp_fl_s:.1f}s', 'white']},
                skill_desc=f'Spreads eldritch wings for an extended@{_sp_fl_s:.1f} seconds, gaining +{_fl_pct}% move speed.'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect, skill_img=skill_2_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[1], cooldown=self.atk2_cooldown,
                damage=[cfg["sp_atk2_dmg"], 0],
                skill_name='Tide of Dread',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': [f'{_spm2_s:.1f}s', 'white']},
                skill_desc=f'Spawns up to {cfg["sp_atk2_max_pools"]} static abyssal mires across@and around enemies in front (non-stacking,@slows new units too).@- Slow: {_m2_slow}% | Duration: {_spm2_s:.1f}s'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect, skill_img=special_skill_3_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[2], cooldown=self.atk3_cooldown,
                damage=[cfg["atk3_tooltip_dmg"], 0],
                skill_name='Plague of Silence',
                skill_stats={'Lv': [2, 'magenta'], 'Damage': [0, 'red'], 'Duration': ['5.0s', 'white']},
                skill_desc=f'Shrouds self in silence fog that emits@{cfg["sp_atk3_cloud_count"]} denser toxic clouds at a faster rate,@damaging and silencing nearby enemies.@- Cloud count: {cfg["sp_atk3_cloud_count"]}'
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect, skill_img=special_skill_4_icon, mana=self.mana,
                mana_cost=self.mana_cost_list[3], cooldown=self.sp_cooldown,
                damage=[_sps4_tot, 0],
                skill_name='Eldritch Cataclysm',
                skill_stats={'Lv': [2, 'magenta'], 'Invulnerability': ['True', 'green'], 'Damage': [0, 'red']},
                skill_desc=f'Pays {cfg["sp_ult_self_hp_cost"]:g} HP (scales with Spell Power) with brief@windup I-frames ({_w_slow}% slow), erupting into an@amplified 3-stage blast ({_b_slow}% slow for 3.0s).'
            ),
            Attacks(
                mana_cost=0, cooldown=self.basic_attack_cooldown, mana=self.mana,
                skill_rect=self.basic_icon_rect, skill_img=self.basic_icon, hero=self,
                skill_name='Basic Attack',
                skill_stats={'Type': ['Melee', 'white'], 'Damage': [0, 'red']},
                skill_desc='Performs an empowered eldritch strike.'
            ),
        ]

        self.skill_iframes_config = dict(cfg["iframes"])

    def run_animation(self, animation_speed=0):
        if not self.flying:
            if self.facing_right:
                self.player_run_index, _ = self.animate(self.player_run, self.player_run_index, loop=True)
            else:
                self.player_run_index_flipped, _ = self.animate(self.player_run_flipped, self.player_run_index_flipped, loop=True)
        else:
            if self.facing_right:
                self.player_fly_index, _ = self.animate(self.player_fly, self.player_fly_index, loop=True)
            else:
                self.player_fly_index_flipped, _ = self.animate(self.player_fly_flipped, self.player_fly_index_flipped, loop=True)

        self.last_atk_time -= animation_speed

    def simple_idle_animation(self, animation_speed=0):
        if not self.flying:
            if self.facing_right:
                self.player_idle_index, _ = self.animate(self.player_idle, self.player_idle_index, loop=True)
            else:
                self.player_idle_index_flipped, _ = self.animate(self.player_idle_flipped, self.player_idle_index_flipped, loop=True)
        else:
            if self.facing_right:
                self.player_fly_index, _ = self.animate(self.player_fly, self.player_fly_index, loop=True)
            else:
                self.player_fly_index_flipped, _ = self.animate(self.player_fly_flipped, self.player_fly_index_flipped, loop=True)

        self.last_atk_time -= animation_speed

    def is_invulnerable(self) -> bool:
        if super().is_invulnerable():
            return True
        if getattr(self, 'sp_attacking', False):
            idx = self.player_sp_index if self.facing_right else self.player_sp_index_flipped
            if idx < 3:
                return True
        return False

    def is_cc_immune(self) -> bool:
        if super().is_cc_immune():
            return True
        if getattr(self, 'sp_attacking', False):
            idx = self.player_sp_index if self.facing_right else self.player_sp_index_flipped
            if idx < 3:
                return True
        return False

    def take_damage(self, damage, add_mana_to_self=False, enemy=None, add_mana_to_enemy=False, mana_multiplier=1, is_basic_attack=False, damage_source='other'):
        if damage_source == 'self_cost':
            if self.is_dead() or self.is_hard_invulnerable() or damage is None or damage <= 0:
                return 0.0
            actual_cost = min(max(0.0, self.health - 1.0), float(damage))
            if actual_cost > 0:
                self.health = max(1.0, self.health - actual_cost)
                self.display_damage(actual_cost, color=(200, 70, 70))
            return actual_cost
        return super().take_damage(
            damage,
            add_mana_to_self=add_mana_to_self,
            enemy=enemy,
            add_mana_to_enemy=add_mana_to_enemy,
            mana_multiplier=mana_multiplier,
            is_basic_attack=is_basic_attack,
            damage_source=damage_source,
        )

    def player_movement(self, right_hotkey, left_hotkey, jump_hotkey, current_time, jump_force, speed_modifier=0, special_active_speed=0.1, jump_force_modifier=0):
        flying_speed_bonus = self.HERO_CONFIG["flight_speed_bonus"]
        if self.is_not_attacking():
            if self.special_active:
                effective_speed = special_active_speed
            else:
                effective_speed = speed_modifier

            if self.flying:
                if self.special_active:
                    effective_speed = special_active_speed + flying_speed_bonus
                else:
                    effective_speed = speed_modifier + flying_speed_bonus

            if right_hotkey:
                self.running = True
                self.facing_right = True
                self.x_pos += self.speed + (self.speed * effective_speed)
                if self.x_pos > self.limit_movement_right - (self.hitbox_rect.width / 2):
                    self.x_pos = self.limit_movement_right - (self.hitbox_rect.width / 2)
            elif left_hotkey:
                self.running = True
                self.facing_right = False
                self.x_pos -= self.speed + (self.speed * effective_speed)
                if self.x_pos < self.limit_movement_left + (self.hitbox_rect.width / 2):
                    self.x_pos = self.limit_movement_left + (self.hitbox_rect.width / 2)
            else:
                self.running = False

            if jump_hotkey and self.is_grounded() and current_time - self.last_atk_time > JUMP_DELAY:
                self.jumping = True
                self.on_platform = None
                self.y_velocity = jump_force * (1 + jump_force_modifier)
                self.last_atk_time = current_time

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
            cfg = self.HERO_CONFIG
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 0):
                    now_adj = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
                    self.atk1_sound.play()
                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.flying = True
                    self.flying_duration = now_adj + cfg["flight_duration_ms"]
                    self._flying_is_special = False
                    self._flying_max_s = cfg["flight_duration_ms"] / 1000.0

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 0):
                    now_adj = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
                    self.atk1_sound.play()
                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.flying = True
                    self.flying_duration = now_adj + cfg["sp_flight_duration_ms"]
                    self._flying_is_special = True
                    self._flying_max_s = cfg["sp_flight_duration_ms"] / 1000.0

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            cfg = self.HERO_CONFIG
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    target, target_detected = self.target_enemy(200)
                    attack_display.add(Attack_Display(
                        x=self.target.x_pos if target_detected else target,
                        y=self.attack_position(self.rect, 'y', 15, False),
                        frames=self.atk2,
                        frame_duration=cfg["atk2_duration_ms"] / max(1, len(self.atk2)),
                        repeat_animation=1,
                        dmg=self.atk2_damage[0],
                        final_dmg=self.atk2_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.atk3_sound, None, None),
                        stop_movement=(True, 3, 2, cfg["atk2_slow_speed_mult"]),
                        follow=(False, target_detected),
                        follow_offset=(0, 15),
                    ))
                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    sp_s2_dmg_grp = f"ch_sp_s2_dmg_{id(self)}_{current_time}"
                    sp_s2_slow_grp = f"ch_sp_s2_slow_{id(self)}_{current_time}"
                    enemies_raw = self.enemy if isinstance(self.enemy, list) else ([self.enemy] if self.enemy is not None else [])
                    sx, sy = self.rect.centerx, self.rect.centery
                    left_b = getattr(self, 'limit_movement_left', 0) + 60
                    right_b = getattr(self, 'limit_movement_right', 1280) - 60

                    in_area = []
                    for e in enemies_raw:
                        if e is None or (hasattr(e, 'is_dead') and e.is_dead()):
                            continue
                        dx = e.rect.centerx - sx
                        dy = abs(e.rect.centery - sy)
                        in_front = (0 <= dx <= 620) if self.facing_right else (-620 <= dx <= 0)
                        if in_front and dy < 260:
                            in_area.append((abs(dx), e))
                    in_area.sort(key=lambda pair: pair[0])
                    area_enemies = [e for _, e in in_area]

                    max_pools = int(cfg["sp_atk2_max_pools"])
                    single_pools = int(cfg["sp_atk2_single_target_pools"])
                    pool_positions = []
                    if not area_enemies:
                        base_y = self.attack_position(self.rect, 'y', 15, False)
                        for off in (120, 240, 360, 480):
                            px = max(left_b, min(right_b, self.attack_position(self.rect, 'x', off, True)))
                            pool_positions.append((px, base_y))
                    elif len(area_enemies) >= max_pools:
                        for e in area_enemies[:max_pools]:
                            px = max(left_b, min(right_b, e.rect.centerx))
                            py = max(180, min(self.y_pos + 15, e.rect.centery + 15))
                            pool_positions.append((px, py))
                    else:
                        for e in area_enemies:
                            px = max(left_b, min(right_b, e.rect.centerx))
                            py = max(180, min(self.y_pos + 15, e.rect.centery + 15))
                            pool_positions.append((px, py))
                        target_count = single_pools if len(area_enemies) == 1 else max_pools
                        idx = 0
                        while len(pool_positions) < target_count:
                            anchor = area_enemies[idx % len(area_enemies)]
                            idx += 1
                            px = max(left_b, min(right_b, anchor.rect.centerx + self._random.randint(-300, 300)))
                            py = max(180, min(self.y_pos + 15, anchor.rect.centery + 15 + self._random.randint(-50, 50)))
                            pool_positions.append((px, py))

                    self.atk2_sound.play()
                    for p_i, (px, py) in enumerate(pool_positions):
                        attack_display.add(Attack_Display(
                            x=px,
                            y=py,
                            frames=self.atk2,
                            frame_duration=cfg["sp_atk2_duration_ms"] / max(1, len(self.atk2)),
                            repeat_animation=1,
                            dmg=self.sp_atk2_damage[0],
                            final_dmg=self.sp_atk2_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(p_i == 0, self.atk3_sound, None, None),
                            stop_movement=(True, 3, 2, cfg["atk2_slow_speed_mult"]),
                            damage_group_id=sp_s2_dmg_grp,
                            damage_group_mode='first_sprite',
                            slow_group_id=sp_s2_slow_grp,
                            status_effect='enemy_zone',
                        ))
                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            cfg = self.HERO_CONFIG
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    attack_display.add(Attack_Display(
                        x=self.rect.centerx,
                        y=self.attack_position(self.rect, 'y', 10, False),
                        frames=self.atk3,
                        frame_duration=125,
                        repeat_animation=2,
                        speed=0,
                        dmg=self.atk3_damage[0],
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 400),
                        sound=(True, self.atk3_sound, None, None),
                        follow_self=True,
                        follow=(False, True),
                        follow_offset=(0, 20),
                        stop_movement=(True, 4, 1),
                        status_effect='self_aura',
                        periodic_spawn={
                            'attack_kwargs': {
                                'frames': self.atk3,
                                'frame_duration': 150,
                                'repeat_animation': 1,
                                'dmg': self.atk2_damage_2nd[0],
                                'final_dmg': 0,
                                'who_attacks': self,
                                'who_attacked': self.enemy,
                                'sound': (False, self.atk1_sound, None, None),
                                'stop_movement': (True, 4, 1),
                            },
                            'interval': 500,
                            'repeat_count': int(cfg["atk3_cloud_count"]),
                            'use_attack_pos': True,
                        },
                    ))
                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    attack_display.add(Attack_Display(
                        x=self.rect.centerx,
                        y=self.attack_position(self.rect, 'y', 10, False),
                        frames=self.atk3,
                        frame_duration=125,
                        repeat_animation=2,
                        speed=0,
                        dmg=self.atk3_damage[0],
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        delay=(True, 400),
                        sound=(True, self.atk3_sound, None, None),
                        follow_self=True,
                        follow=(False, True),
                        follow_offset=(0, 20),
                        stop_movement=(True, 4, 1),
                        status_effect='self_aura',
                        periodic_spawn={
                            'attack_kwargs': {
                                'frames': self.atk3,
                                'frame_duration': 150,
                                'repeat_animation': 1,
                                'dmg': self.atk2_damage_2nd[0],
                                'final_dmg': 0,
                                'who_attacks': self,
                                'who_attacked': self.enemy,
                                'sound': (False, self.atk1_sound, None, None),
                                'stop_movement': (True, 4, 1),
                            },
                            'interval': 300,
                            'repeat_count': int(cfg["sp_atk3_cloud_count"]),
                            'use_attack_pos': True,
                        },
                    ))
                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            cfg = self.HERO_CONFIG
            _w_mult = cfg["atk4_windup_slow_mult"]
            _b_mult = cfg["atk4_blast_slow_mult"]
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    ult_slow_grp = f"ch_s4_slow_{id(self)}_{current_time}"
                    self_cost = cfg["sp_self_hp_cost"] * (1.0 + getattr(self, 'spell_power', 0.0))
                    self.take_damage(self_cost, damage_source='self_cost')
                    for frames, dur, pos, delay, hb_scale, is_moving, dmg_tuple, slow_cfg in [
                        (self.sp, 30, (0, 10), (False, 0), (0.55, 0.5), False, self.sp_damage, (True, 3, 1, _w_mult)),
                        (self.sp3, 120, (0, 10), (True, 700), (0.4, 0.4), False, self.sp_atk1_damage, (False, 1, 2)),
                        (self.sp1, 50, (0, 10), (True, 780), (0.4, 0.5), True, self.sp_damage_2nd, (True, 3, 2, _b_mult)),
                        (self.sp2, 120, (0, -80), (True, 980), (0.4, 0.6), False, self.sp_damage_3rd, (True, 3, 2, _b_mult)),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', pos[0], True),
                            y=self.attack_position(self.rect, 'y', pos[1], False),
                            frames=frames,
                            frame_duration=dur,
                            repeat_animation=1,
                            speed=0,
                            dmg=dmg_tuple[0],
                            final_dmg=dmg_tuple[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=is_moving,
                            sound=(True, self.sp_sound, None, None),
                            stun=(False, 0),
                            delay=delay,
                            hitbox_scale_x=hb_scale[0],
                            hitbox_scale_y=hb_scale[1],
                            stop_movement=slow_cfg,
                            slow_group_id=ult_slow_grp if slow_cfg[0] else None,
                            status_effect='enemy_zone' if frames in (self.sp, self.sp1, self.sp2) else None,
                        ))
                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    ult_slow_grp = f"ch_sp_s4_slow_{id(self)}_{current_time}"
                    self_cost = cfg["sp_ult_self_hp_cost"] * (1.0 + getattr(self, 'spell_power', 0.0))
                    self.take_damage(self_cost, damage_source='self_cost')
                    for frames, dur, pos, delay, hb_scale, is_moving, dmg_tuple, slow_cfg in [
                        (self.sp, 30, (0, 10), (False, 0), (0.55, 0.5), False, self.sp_damage, (True, 3, 1, _w_mult)),
                        (self.sp3, 120, (0, 10), (True, 700), (0.4, 0.4), False, self.sp_atk4_damage, (False, 1, 2)),
                        (self.sp1, 50, (0, 10), (True, 780), (0.4, 0.5), True, self.sp_atk4_damage_2nd, (True, 3, 2, _b_mult)),
                        (self.sp2, 120, (0, -80), (True, 980), (0.4, 0.6), False, self.special_sp_damage1, (True, 3, 2, _b_mult)),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', pos[0], True),
                            y=self.attack_position(self.rect, 'y', pos[1], False),
                            frames=frames,
                            frame_duration=dur,
                            repeat_animation=1,
                            speed=0,
                            dmg=dmg_tuple[0],
                            final_dmg=dmg_tuple[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=is_moving,
                            sound=(True, self.sp_sound, None, None),
                            stun=(False, 0),
                            delay=delay,
                            hitbox_scale_x=hb_scale[0],
                            hitbox_scale_y=hb_scale[1],
                            stop_movement=slow_cfg,
                            slow_group_id=ult_slow_grp if slow_cfg[0] else None,
                            status_effect='enemy_zone' if frames in (self.sp, self.sp1, self.sp2) else None,
                        ))
                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 105, True),
                        y=self.attack_position(self.rect, 'y', 10, False),
                        frames=self.blank_frame,
                        frame_duration=600,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.basic_sound, None, None),
                        delay=(True, self.calculate_attack_delay(300)),
                        moving=True,
                        hitbox_scale_x=0.26,
                        hitbox_scale_y=0.6,
                        is_basic_attack=True,
                    ))
                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="basic_attacking", ani_index="player_basic", ani_index_flipped="player_basic")
                    self.basic_sound.play()
                    self.modify_attack_state(current_time, 'basic')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 105, True),
                        y=self.attack_position(self.rect, 'y', 10, False),
                        frames=self.blank_frame,
                        frame_duration=600,
                        repeat_animation=1,
                        speed=0,
                        dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                        final_dmg=0,
                        who_attacks=self,
                        who_attacked=self.enemy,
                        sound=(True, self.basic_sound, None, None),
                        delay=(True, self.calculate_attack_delay(300)),
                        moving=True,
                        hitbox_scale_x=0.26,
                        hitbox_scale_y=0.6,
                        is_basic_attack=True,
                    ))
                    self.consume_mana(self.attacks_special, 4)
                    self.reset_skill_cooldown(self.attacks_special, 4, current_time)
                    self.modify_current_state(running=False, animation="basic_attacking", ani_index="player_basic", ani_index_flipped="player_basic")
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
            self.run_animation(animation_speed=10 if not self.flying else self.running_animation_speed)
        elif self.attacking2:
            self.atk2_animation()
        elif self.sp_attacking:
            self.sp_animation(-5)
        elif self.basic_attacking:
            self.basic_animation()
        else:
            self.simple_idle_animation(RUNNING_ANIMATION_SPEED)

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

        if not getattr(self, 'reviving', False):
            if self.flying:
                now_adj = pygame.time.get_ticks() - getattr(global_vars, 'PAUSED_TOTAL_DURATION', 0)
                if now_adj >= self.flying_duration:
                    self.flying = False

        super().update()

    def _sync_rect_to_pos(self):
        self.rect.midbottom = (self.x_pos, self.y_pos)
        self.rect.y += int(self.y_visual_offset * 0.8)
        self.update_hitbox()
