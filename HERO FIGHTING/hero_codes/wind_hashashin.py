from path_helper import resource_path
import pygame
from player import Player
from heroes import Attacks, Attack_Display, load_attack, load_attack_flipped
import global_vars
from global_vars import (
    DEFAULT_CHAR_SIZE_2, DEFAULT_GRAVITY, X_POS_SPACING, START_OFFSET_X,
    SPACING_X, SKILL_Y_OFFSET, DEFAULT_X_POS, ICON_WIDTH, ICON_HEIGHT,
    BASIC_FRAME_DURATION, DEFAULT_BASIC_ATK_DMG_BONUS, SPECIAL_DURATION,
    MAX_SPECIAL, DISABLE_MANA_REGEN, DISABLE_HEAL_REGEN,
    RUNNING_ANIMATION_SPEED, RUNNING_SPEED, attack_display
)

# Animation Counts
WIND_HASHASHIN_BASIC_COUNT = 4
WIND_HASHASHIN_JUMP_COUNT = 6
WIND_HASHASHIN_RUN_COUNT = 8
WIND_HASHASHIN_IDLE_COUNT = 8
WIND_HASHASHIN_ATK1_COUNT = 7  # using the sp animation
WIND_HASHASHIN_ATK2_COUNT = 7
WIND_HASHASHIN_ATK3_COUNT = 26
WIND_HASHASHIN_SP_COUNT = 30
WIND_HASHASHIN_DEATH_COUNT = 19

# Attack Sprite Scales
WIND_HASHASHIN_ATK1_SIZE = 0.8  # smoke
WIND_HASHASHIN_ATK2_SIZE = 0.8  # tornado
WIND_HASHASHIN_ATK3_SIZE = 1    # circle
WIND_HASHASHIN_SP_SIZE = 1      # x slash
WIND_HASHASHIN_ATK3_SPECIAL_SIZE = 2


class _WindHashashinFlurryDisplay(Attack_Display):
    """Basic Omnislash flurry supporting mid-ult retargeting and Campaign AoE wave cleave."""

    def __init__(self, *args, campaign_cleave_radius=95.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.campaign_cleave_radius = float(campaign_cleave_radius)

    def _apply_damage(self, enemy, damage_amount, is_final=False):
        dealt = super()._apply_damage(enemy, damage_amount, is_final=is_final)
        caster = self.who_attacks
        if (
            self.campaign_cleave_radius <= 0
            or caster is None
            or not hasattr(caster, '_is_primary_ult_target')
            or caster._is_primary_ult_target(enemy)
            or enemy is None
        ):
            return dealt
        ex, ey = getattr(enemy, 'x_pos', 0), getattr(enemy, 'y_pos', 0)
        for other in list(getattr(caster, 'enemy', ()) or ()):
            if other is None or other is enemy or (hasattr(other, 'is_dead') and other.is_dead()):
                continue
            if hasattr(other, 'is_invulnerable') and other.is_invulnerable():
                continue
            ox, oy = getattr(other, 'x_pos', 0), getattr(other, 'y_pos', 0)
            if ((ox - ex) ** 2 + (oy - ey) ** 2) ** 0.5 <= self.campaign_cleave_radius:
                super()._apply_damage(other, damage_amount, is_final=is_final)
        return dealt


class _WindHashashinCloneDisplay(Attack_Display):
    """Shadow clone display (visual or slash) that retargets within 300px to the same target class on kill."""

    def __init__(self, *args, expects_primary=False, paired_atk=None, max_transfer_range=300.0, **kwargs):
        super().__init__(*args, **kwargs)
        self._expects_primary = bool(expects_primary)
        self._paired_atk = paired_atk
        self._max_transfer_range = float(max_transfer_range)

    def _retarget_in_class(self):
        caster = self.who_attacks
        if caster is None or not hasattr(caster, '_is_primary_ult_target'):
            return None
        cur_targets = [t for t in self.who_attacked if t is not None and (not hasattr(t, 'is_dead') or not t.is_dead())]
        if cur_targets:
            return cur_targets[0]
        cx, cy = self.rect.center
        best, best_d = None, self._max_transfer_range + 1e-6
        for cand in list(getattr(caster, 'enemy', ()) or ()):
            if cand is None or (hasattr(cand, 'is_dead') and cand.is_dead()):
                continue
            if hasattr(cand, 'is_cc_immune') and cand.is_cc_immune():
                continue
            if caster._is_primary_ult_target(cand) != self._expects_primary:
                continue
            ox = getattr(cand, 'x_pos', getattr(cand.rect, 'centerx', cx))
            oy = getattr(cand, 'y_pos', getattr(cand.rect, 'centery', cy))
            dist = ((ox - cx) ** 2 + (oy - cy) ** 2) ** 0.5
            if dist <= self._max_transfer_range and dist < best_d:
                best, best_d = cand, dist
        if best is not None:
            for obj in (self, self._paired_atk):
                if obj is None or not obj.alive():
                    continue
                obj.who_attacked = [best]
                obj.enemy_states = {best: {'colliding': False, 'damaged': False, 'following': False}}
                obj._followed_enemy = best
            return best
        return None

    def update(self):
        cur = [t for t in self.who_attacked if t is not None and (not hasattr(t, 'is_dead') or not t.is_dead())]
        if not cur:
            new_t = self._retarget_in_class()
            if new_t is None:
                if self._paired_atk is not None and self._paired_atk.alive():
                    self._paired_atk.kill_self()
                self.kill_self()
                return
        super().update()


class Wind_Hashashin(Player):
    # =========================================================================
    #  HERO CONFIG — Edit ANY stat, cost, cooldown, damage, clone, or mechanic
    #  here! Gameplay, Hero Select tooltip, and skill tooltips auto-sync.
    # =========================================================================
    HERO_CONFIG = {
        # --- Base Attributes & Chassis ---
        "str": 36,
        "int": 40,
        "agi": 32,
        "base_armor": 0.01,
        "base_magic_resist": 0.02,
        "base_hp_regen": 0.0,
        "base_mana_regen": 5.5,
        "base_atk": 1.8,
        "base_atk_speed": 105,
        "base_atk_time_ms": 1450,
        "base_anim_speed": 120,
        "min_anim_speed": 50,
        "atk_speed_mod": 0.6,
        "move_speed_mult": 1.2,          # multiplied by RUNNING_SPEED (2.2 -> 2.64)
        "special_speed_bonus": 0.1,      # +10% move speed while Special mode is active
        # --- Trait ---
        "mana_reduction_trait": 0.15,    # 15% Mana Cost Reduction applied to base costs below
        # --- Base Mana Costs (before 15% trait discount) ---
        "base_atk1_mana_cost": 50,
        "base_atk2_mana_cost": 70,
        "base_sp_atk2_mana_cost": 100,
        "base_atk3_mana_cost": 130,
        "base_sp_atk3_mana_cost": 150,
        "base_sp_mana_cost": 200,
        # --- Cooldowns (ms) ---
        "atk1_cooldown": 6000,
        "atk2_cooldown": 8500,
        "sp_atk2_cooldown": 12000,
        "atk3_cooldown": 17000,
        "sp_atk3_cooldown": 19000,
        "sp_cooldown": 48000,
        # --- Skill Damages ---
        "atk1_dmg": 16,                  # Basic S1 Wind Dash smoke
        "sp_atk1_dmg": 20,               # Special S1 Wind Dash gusts
        "atk2_tornado_dmg": 60,          # S2 Tornado DoT pool (scaled by ani frames)
        "atk2_slash_dmg": 9,             # S2 X-slash (+5 final)
        "atk3_circle_dmg": 10,           # S3 Enslice circle (+5 final)
        "atk3_slash_dmg": 13,            # S3 Enslice X-slash (+5 final)
        "sp_atk3_dmg": 50,               # Special S3 Flaming Tornado
        "atk4_dmg_per_hit": 16.5,        # Basic S4 Omnislash (x omnislash_hits = 66.0)
        "sp_atk4_main_dmg_per_hit": 11.0,# Special S4 hero flurry (x omnislash_hits = 44.0)
        "sp_atk4_clone_dmg_per_hit": 2.5,# Special S4 per clone (x omnislash_hits = 10.0 each)
        # --- S1/S2/S3 Ranges, Speeds & CC ---
        "dash_speed": 12,
        "dash_max_distance": 500,
        "sp_dash_speed": 15,
        "sp_dash_max_distance": 700,
        "tornado_speed": 10,
        "tornado_cast_range": 30,
        "tornado_slow": 0.5,             # 50% speed remaining (50% slow)
        "tornado_slow_duration_ms": 1400,
        "enslice_stun_duration_ms": 1400,
        "sp_tornado_speed": 7,
        "sp_tornado_cast_range": 130,
        "sp_tornado_airborne_duration_ms": 1800,
        # --- S4 Omnislash & Mark of Death Clone Settings ---
        "omnislash_hits": 4,                          # Slash repeats for hero & each clone
        "mark_of_death_clone_delays_ms": [500, 1500, 2500],  # Length = main-target clone count (3); values = spawn delays (ms)
        "max_rush_pass_clones": 5,                    # Max extra clones spawned on passed non-heroes during Special S4 rush
        "clone_retarget_range": 300.0,                # Max px a clone jumps to another target of same class on kill
        "ult_rush_range": 450.0,                      # Basic S4 rush distance (px)
        "sp_ult_rush_range": 550.0,                   # Special S4 rush distance (px)
        "ult_rush_speed": 24.0,                       # Rush speed (px/frame)
        "ult_retarget_range": 350.0,                  # Mid-ult retarget distance when current victim dies
        "ult_campaign_cleave_radius": 95.0,           # Basic S4 AoE wave cleave radius on non-heroes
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
        self.name = "Wind Hashashin"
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

        # Costs & Cooldowns (15% mana cost reduction trait)
        percen = cfg["mana_reduction_trait"]
        base1 = cfg["base_atk1_mana_cost"]
        base2 = cfg["base_atk2_mana_cost"]
        special_base2 = cfg["base_sp_atk2_mana_cost"]
        base3 = cfg["base_atk3_mana_cost"]
        special_base3 = cfg["base_sp_atk3_mana_cost"]
        base4 = cfg["base_sp_mana_cost"]

        self.atk1_mana_cost = int(base1 - (base1 * percen))
        self.atk2_mana_cost = int(base2 - (base2 * percen))
        self.special_atk2_mana_cost = int(special_base2 - (special_base2 * percen))
        self.atk3_mana_cost = int(base3 - (base3 * percen))
        self.special_atk3_mana_cost = int(special_base3 - (special_base3 * percen))
        self.sp_mana_cost = int(base4 - (base4 * percen))

        self.atk1_cooldown = cfg["atk1_cooldown"]
        self.atk2_cooldown = cfg["atk2_cooldown"]
        self.special_atk2_cooldown = cfg["sp_atk2_cooldown"]
        self.atk3_cooldown = cfg["atk3_cooldown"]
        self.special_atk3_cooldown = cfg["sp_atk3_cooldown"]
        self.sp_cooldown = cfg["sp_cooldown"]

        # Skill Settings
        self.dash_speed = cfg["dash_speed"]
        self.dash_max_distance = cfg["dash_max_distance"]
        self.special_dash_speed = cfg["sp_dash_speed"]
        self.special_dash_max_distance = cfg["sp_dash_max_distance"]
        self.tornado_speed = cfg["tornado_speed"]
        self.tornado_cast_range = cfg["tornado_cast_range"]
        self.tornado_slow = cfg["tornado_slow"]
        self.tornado_slow_duration = cfg["tornado_slow_duration_ms"]
        self.enslice_stun_duration = cfg["enslice_stun_duration_ms"]
        self.special_tornado_speed = cfg["sp_tornado_speed"]
        self.special_tornado_cast_range = cfg["sp_tornado_cast_range"]
        self.special_tornado_airborne_duration = cfg["sp_tornado_airborne_duration_ms"]
        self.omnislash_count = cfg["omnislash_hits"]
        self.mark_of_death_count = list(cfg["mark_of_death_clone_delays_ms"])
        self.max_rush_pass_clones = int(cfg["max_rush_pass_clones"])
        self.clone_retarget_range = float(cfg["clone_retarget_range"])
        self.ult_rush_range = float(cfg["ult_rush_range"])
        self.sp_ult_rush_range = float(cfg["sp_ult_rush_range"])
        self.ult_rush_speed = float(cfg["ult_rush_speed"])
        self.ult_retarget_range = float(cfg["ult_retarget_range"])
        self.ult_campaign_cleave_radius = float(cfg["ult_campaign_cleave_radius"])

        # Damage Setup
        self.raw_atk1_dmg = cfg["atk1_dmg"]
        self.raw_atk2_dmg = cfg["atk2_tornado_dmg"]
        self.raw_atk2_dmg_2nd = cfg["atk2_slash_dmg"]
        self.raw_atk3_dmg = cfg["atk3_circle_dmg"]
        self.raw_atk3_dmg_2nd = cfg["atk3_slash_dmg"]
        self.raw_atk4_dmg = cfg["atk4_dmg_per_hit"]

        self.atk1_ani_count = None
        self.atk2_ani_count = 45
        self.atk2_ani_count_2nd = 15
        self.atk3_ani_count = 20
        self.atk3_ani_count_2nd = self.atk2_ani_count_2nd  # same attack
        self.atk4_ani_count = None
        self.tornado_frame_duration = round(self.tornado_slow_duration / self.atk2_ani_count, 2)

        self.raw_sp_atk1_dmg = cfg["sp_atk1_dmg"]
        self.raw_sp_atk2_dmg = 26
        self.raw_sp_atk3_dmg = cfg["sp_atk3_dmg"]
        self.raw_sp_atk4_dmg = cfg["sp_atk4_main_dmg_per_hit"]
        self.raw_sp_atk4_dmg_2nd = cfg["sp_atk4_clone_dmg_per_hit"]

        self.sp_atk3_ani_count = 20
        self.sp_atk4_ani_count = 10
        self.sp_atk4_ani_count_2nd = 10
        self.special_tornado_frame_duration = round(self.special_tornado_airborne_duration / self.sp_atk3_ani_count, 2)

        self.base_damage = {
            'atk1dmg': (self.raw_atk1_dmg, 0),
            'sp_atk1dmg': (self.raw_sp_atk1_dmg, 0),
            'atk2dmg': (self.raw_atk2_dmg, 0),
            'atk2dmg_2nd': (self.raw_atk2_dmg_2nd, 5),
            'atk3dmg': (self.raw_atk3_dmg, 5),
            'atk3dmg_2nd': (self.raw_atk3_dmg_2nd, 5),
            'atk4dmg': (self.raw_atk4_dmg, 0),
            'sp_atk3dmg': (self.raw_sp_atk3_dmg, 0),
            'sp_atk4dmg': (self.raw_sp_atk4_dmg, 0),
            'sp_atk4dmg_2nd': (self.raw_sp_atk4_dmg_2nd, 0),
        }

        # ----- Assets -----
        # Sound Effects
        sound1 = [resource_path('assets/sound effects/wind hashashin/1st.mp3'), 0.8]
        sound2 = [resource_path('assets/sound effects/wind hashashin/2nd.mp3'), 0.8]
        sound3 = [resource_path('assets/sound effects/wind hashashin/3rd.mp3'), 0.8]
        sound4 = [resource_path('assets/sound effects/wind hashashin/4th 1, slash.mp3'), 0.6]
        x_slash_sfx = [resource_path('assets/sound effects/wind hashashin/x slash 2nd,3rd, 4th.mp3'), 0.6]
        sp_sfx2 = [resource_path('assets/sound effects/wind hashashin/4th 2, flesh hit.mp3'), 0.8]
        atk3_sp_sfx = [resource_path('assets/sound effects/fire knight/3rrd.mp3'), 0.8]

        self.atk1_sound = self.load_sound(sound1[0], sound1[1])
        self.atk2_sound = self.load_sound(sound2[0], sound2[1])
        self.atk3_sound = self.load_sound(sound3[0], sound3[1])
        self.sp_sound = self.load_sound(sound4[0], sound4[1])
        self.x_slash_sound = self.load_sound(x_slash_sfx[0], x_slash_sfx[1])
        self.sp_sound2 = self.load_sound(sp_sfx2[0], sp_sfx2[1])
        self.atk3_sound_special = self.load_sound(atk3_sp_sfx[0], atk3_sp_sfx[1])

        # Character Frame Source
        basic_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\3_atk\3_atk_'), WIND_HASHASHIN_BASIC_COUNT, 0]
        jump_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\j_up\j_up_'), WIND_HASHASHIN_JUMP_COUNT, 0]
        run_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\run\run_'), WIND_HASHASHIN_RUN_COUNT, 0]
        idle_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\idle\idle_'), WIND_HASHASHIN_IDLE_COUNT, 0]
        atk1_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\sp_atk\sp_atk_'), WIND_HASHASHIN_ATK1_COUNT, 0]
        atk2_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\air_atk\air_atk_'), WIND_HASHASHIN_ATK2_COUNT, 0]
        atk3_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\3_atk\3_atk_'), WIND_HASHASHIN_ATK3_COUNT, 0]
        sp_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\sp_atk\sp_atk_'), WIND_HASHASHIN_SP_COUNT, 0]
        death_ani = [resource_path(r'assets\characters\Wind hasashin\PNG\death\death_'), WIND_HASHASHIN_DEATH_COUNT, 0]

        # Load Character Frames
        self.player_basic = self.load_img_frames(basic_ani[0], basic_ani[1], basic_ani[2], self.char_size)
        self.player_basic_flipped = self.load_img_frames_flipped(basic_ani[0], basic_ani[1], basic_ani[2], self.char_size)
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

        # Ultimate skill clone animation using player sp frames
        self.real_sp = self.player_sp

        # Load Attack Frames
        self.atk1 = load_attack(
            filepath=resource_path(r"assets\attacks\wind hasashin\1.PNG"),
            frame_width=100,
            frame_height=100,
            rows=12,
            columns=5,
            scale=WIND_HASHASHIN_ATK1_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.atk2 = load_attack_flipped(
            filepath=resource_path(r"assets\attacks\wind hasashin\2.PNG"),
            frame_width=100,
            frame_height=100,
            rows=9,
            columns=5,
            scale=WIND_HASHASHIN_ATK2_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.atk3 = load_attack(
            filepath=resource_path(r"assets\attacks\wind hasashin\3.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=WIND_HASHASHIN_ATK3_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.sp = load_attack(
            filepath=resource_path(r"assets\attacks\wind hasashin\4.PNG"),
            frame_width=100,
            frame_height=100,
            rows=3,
            columns=5,
            scale=WIND_HASHASHIN_SP_SIZE,
            rotation=0,
            frame_duration=100
        )
        self.atk3_special = load_attack(
            filepath=resource_path(r"assets\attacks\fire knight\083.PNG"),
            frame_width=100,
            frame_height=100,
            rows=4,
            columns=5,
            scale=WIND_HASHASHIN_ATK3_SPECIAL_SIZE,
            rotation=0,
            frame_duration=100
        )

        # Player Image and Rect
        self.image = self.player_idle[self.player_idle_index]
        self.rect = self.image.get_rect(midbottom=(self.x_pos, self.y_pos))

        # Skill Icons Load
        skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\WindHashira.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_2_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\3yzqiwcug5qc1.jpeg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\What is Danmokou_.jpeg'), (ICON_WIDTH, ICON_HEIGHT))
        skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\download.jpeg'), (ICON_WIDTH, ICON_HEIGHT))
        special_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\aleksey-bayura-sketch-ninja1.jpg'), (ICON_WIDTH, ICON_HEIGHT))

        special_skill_1_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\7316955-HSC00001-7.jpg'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_2_icon = skill_3_icon  # Enslice swaps into slot 2 during Special
        special_skill_3_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\wmremove-transformed.jpeg'), (ICON_WIDTH, ICON_HEIGHT))
        special_skill_4_icon = self.load_img_scaled(resource_path(r'assets\skill icons\wind_hasashin\MarkForDeathIcon.webp'), (ICON_WIDTH, ICON_HEIGHT))

        # ----- Application -----
        self.max_health = (self.strength * self.str_mult)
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

        self.atk1_move_speed = 1
        self.atk2_move_speed = 1
        self.atk3_move_speed = 4

        # Inherited Attack Damages
        self.atk1_damage = (self.base_damage['atk1dmg'][0], self.base_damage['atk1dmg'][1])  # smoke dmg
        self.sp_atk1_damage = (self.base_damage['sp_atk1dmg'][0], self.base_damage['sp_atk1dmg'][1])
        self.atk2_damage = (self.dmg_per_frame(self.base_damage['atk2dmg'][0], self.atk2), self.base_damage['atk2dmg'][1])  # tornado
        self.atk2_damage_2nd = (self.dmg_per_frame(self.base_damage['atk2dmg_2nd'][0], self.sp), self.base_damage['atk2dmg_2nd'][1])  # x slash
        self.atk3_damage = (self.base_damage['atk3dmg'][0], self.base_damage['atk3dmg'][1])  # circle
        self.atk3_damage_2nd = (self.dmg_per_frame(self.base_damage['atk3dmg_2nd'][0], self.sp), self.base_damage['atk3dmg_2nd'][1])  # x slash
        self.sp_damage = (self.base_damage['atk4dmg'][0], self.base_damage['atk4dmg'][1])  # times 4

        self.sp_atk3_damage = (self.dmg_per_frame(self.base_damage['sp_atk3dmg'][0], self.atk3_special), self.base_damage['sp_atk3dmg'][1])
        self.sp_atk4_damage = (self.base_damage['sp_atk4dmg'][0], self.base_damage['sp_atk4dmg'][1])
        self.sp_atk4_damage_2nd = (self.base_damage['sp_atk4dmg_2nd'][0], self.base_damage['sp_atk4dmg_2nd'][1])

        # Ult Dash-Engage State
        self._ult_rushing = False
        self._ult_rush_is_special = False
        self._ult_rush_start_x = 0.0
        self._ult_rush_max = self.ult_rush_range
        self._ult_rush_speed = self.ult_rush_speed
        self._ult_rush_frame_idx = 4
        self._ult_rush_last_anim = 0
        self._ult_tracked_fallback = None
        self._ult_clone_spawned_ids = set()
        self._ult_non_hero_clones = 0
        self._active_ult_flurry_atk = None
        self._active_ult_is_special = False

        # Distances
        self.tornado_hitbox_size = self.calculate_hitbox_size(self.atk2)
        self.tornado_distance = self.calculate_attack_range(
            self.tornado_cast_range,
            self.tornado_hitbox_size,
            self.tornado_speed,
            self.atk2_ani_count,
            self.tornado_frame_duration,
            repeat=1
        )

        self.special_tornado_hitbox_size = self.calculate_hitbox_size(self.atk3)
        self.special_tornado_distance = self.calculate_attack_range(
            self.special_tornado_cast_range,
            self.special_tornado_hitbox_size,
            self.special_tornado_speed,
            self.sp_atk3_ani_count,
            self.special_tornado_frame_duration,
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
        self.mana_cost_list = [
            self.atk1_mana_cost,
            self.atk2_mana_cost,
            self.atk3_mana_cost,
            self.sp_mana_cost,
            self.special_atk2_mana_cost,
            self.special_atk3_mana_cost,
        ]
        self.special_mana_cost_list = [
            self.atk1_mana_cost,
            self.special_atk2_mana_cost,
            self.special_atk3_mana_cost,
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
                damage=[self.raw_atk1_dmg, self.atk1_damage[1]],
                skill_name='Wind Dash',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.dash_max_distance}' + ' units', 'green'],
                    'Speed': [f'{self.dash_speed}' + ' units', 'green'],
                },
                skill_desc='Dashes forward while leaving a gust@of wind moving away, that can damage@enemies. Can be cast while on air.'
            ),
            Attacks(
                skill_rect=self.skill_2_rect,
                skill_img=skill_2_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[1],
                cooldown=self.atk2_cooldown,
                damage=[self.raw_atk2_dmg * 0.15 + self.raw_atk2_dmg_2nd, self.atk2_damage_2nd[1]],
                skill_name='Tornado Slash',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.tornado_distance}' + ' units', 'green'],
                },
                skill_desc=f'Violently slashes the wind, summoning@a tornado that damages and slows@enemies caught in it.@- Slow: {int(self.tornado_slow*100)}%@- Slow Max Duration: {self.tornado_slow_duration/1000:.1f}s'
            ),
            Attacks(
                skill_rect=self.skill_3_rect,
                skill_img=skill_3_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[2],
                cooldown=self.atk3_cooldown,
                damage=[self.raw_atk3_dmg + self.raw_atk3_dmg_2nd, self.atk3_damage[1] + self.atk3_damage_2nd[1]],
                skill_name='Enslice',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                },
                skill_desc='Catches enemies instantly, slicing@through them.'
            ),
            Attacks(
                skill_rect=self.skill_4_rect,
                skill_img=skill_4_icon,
                mana=self.mana,
                mana_cost=self.mana_cost_list[3],
                cooldown=self.sp_cooldown,
                damage=[self.raw_atk4_dmg * self.omnislash_count, 0],
                skill_name='Omnislash',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Invulnerability': ['True', 'green'],
                    'Damage': [0, 'red'],
                    'Range': [f'{int(self.ult_rush_range)} units', 'green'],
                },
                skill_desc=f'Dashes forward up to {int(self.ult_rush_range)} units. Locks onto the@first Hero/Boss hit (or last enemy passed)@and unleashes rapid Omnislash strikes.'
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
                skill_desc='Performs rapid twin wind slashes.'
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
                    'Duration': ['20s', 'white'],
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
                cooldown=self.atk1_cooldown,
                damage=[self.raw_sp_atk1_dmg, self.atk1_damage[1]],
                skill_name='Wind Dash',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.special_dash_max_distance}' + ' units', 'green'],
                    'Speed': [f'{self.special_dash_speed}' + ' units', 'green'],
                },
                skill_desc='Dashes forward while leaving a trail of@6 wind gusts that slow and damage enemies@(once per cast). Can be cast while on air.'
            ),
            Attacks(
                skill_rect=self.special_skill_2_rect,
                skill_img=special_skill_2_icon,
                mana=self.mana,
                mana_cost=self.special_mana_cost_list[1],
                cooldown=self.special_atk2_cooldown,
                damage=[self.raw_atk3_dmg + self.raw_atk3_dmg_2nd, self.atk3_damage[1] + self.atk3_damage_2nd[1]],
                skill_name='Enslice',
                skill_stats={
                    'Lv': [1, 'blueviolet'],
                    'Damage': [0, 'red'],
                },
                skill_desc='Catches enemies instantly, slicing@through them.'
            ),
            Attacks(
                skill_rect=self.special_skill_3_rect,
                skill_img=special_skill_3_icon,
                mana=self.mana,
                mana_cost=self.special_mana_cost_list[2],
                cooldown=self.special_atk3_cooldown,
                damage=[self.raw_sp_atk3_dmg, self.sp_atk3_damage[1]],
                skill_name='Tornado Slash',
                skill_stats={
                    'Lv': [3, 'orange'],
                    'Damage': [0, 'red'],
                    'Distance': [f'{self.special_tornado_distance}' + ' units', 'green'],
                },
                skill_desc=f'Violently slashes the wind, summoning@a flaming tornado that damages and@enemies caught are airborned.@- Airborne max duration: {(self.special_tornado_airborne_duration)/1000}s'
            ),
            Attacks(
                skill_rect=self.special_skill_4_rect,
                skill_img=special_skill_4_icon,
                mana=self.mana,
                mana_cost=self.special_mana_cost_list[3],
                cooldown=self.sp_cooldown,
                damage=[
                    (self.raw_sp_atk4_dmg * self.omnislash_count)
                    + ((self.raw_sp_atk4_dmg_2nd * self.omnislash_count) * len(self.mark_of_death_count)),
                    0,
                ],
                skill_name='Mark of Death',
                skill_stats={
                    'Lv': [2, 'magenta'],
                    'Invulnerability': ['True', 'green'],
                    'Damage': [0, 'red'],
                    'Range': [f'{int(self.sp_ult_rush_range)} units', 'green'],
                },
                skill_desc=f'Dashes up to {int(self.sp_ult_rush_range)} units, spawning Shadow Clones@(max {self.max_rush_pass_clones}) on passed enemies until stopping on a@Hero/Boss to execute with {len(self.mark_of_death_count)} fatal clones.'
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
                skill_desc='Performs empowered wide wind slashes.'
            ),
        ]

        self.skill_iframes_config = dict(cfg["iframes"])

    def is_invulnerable(self) -> bool:
        return bool(
            getattr(self, '_ult_rushing', False)
            or (getattr(self, 'sp_attacking', False) and self.skill_iframes_config.get('sp_attacking', False))
            or super().is_invulnerable()
        )

    def is_cc_immune(self) -> bool:
        return bool(
            getattr(self, '_ult_rushing', False)
            or super().is_cc_immune()
        )

    def is_busy_attacking(self):
        return super().is_busy_attacking() or getattr(self, '_ult_rushing', False)

    def _is_primary_ult_target(self, target) -> bool:
        """True for Enemy Heroes and Campaign Boss/Elite enemies."""
        if target is None or (hasattr(target, 'is_dead') and target.is_dead()):
            return False
        if getattr(target, 'is_boss', False) or getattr(target, 'is_elite', False):
            return True
        if isinstance(target, Player) and not getattr(target, 'is_enemy', False) and not getattr(target, 'is_summon', False):
            return True
        return False

    def _stamp_ult_meta(self, atk_obj, is_special: bool):
        lst = getattr(self, 'attacks_special' if is_special else 'attacks', None) or []
        sk = lst[3] if len(lst) > 3 else None
        if sk is not None:
            atk_obj._source_skill_icon = getattr(sk, 'skill_img', None)
            atk_obj._source_skill_name = getattr(sk, 'skill_name', None)
        atk_obj._source_hero_name = 'Wind Hashashin'
        atk_obj._source_is_special = bool(is_special)
        atk_obj._source_skill_idx = 3

    def _start_ult_rush(self, is_special: bool):
        self._ult_rushing = True
        self._ult_rush_is_special = bool(is_special)
        self._ult_rush_start_x = float(self.x_pos)
        self._ult_rush_max = self.sp_ult_rush_range if is_special else self.ult_rush_range
        self._ult_rush_speed = self.ult_rush_speed
        self._ult_rush_frame_idx = 4
        self._ult_rush_last_anim = pygame.time.get_ticks()
        self._ult_tracked_fallback = None
        self._ult_clone_spawned_ids = set()
        self._ult_non_hero_clones = 0
        self._active_ult_flurry_atk = None
        self._active_ult_is_special = bool(is_special)
        self._sp_cast_is_special = bool(is_special)
        self.running = False

    def _spawn_mark_clone(self, target, delay_ms: int = 0, is_extra_clone: bool = False):
        if target is None:
            return
        is_primary = self._is_primary_ult_target(target)
        sfx_tuple = (False, None, None, None) if is_extra_clone else (True, self.sp_sound, self.x_slash_sound, self.sp_sound2)
        vis_sfx = (False, None, None, None) if is_extra_clone else (True, self.sp_sound, self.sp_sound2, self.x_slash_sound)
        slash_atk = _WindHashashinCloneDisplay(
            x=self.attack_position(self.rect, 'x', 0, False),
            y=self.attack_position(self.rect, 'y', 60, False),
            frames=self.atk1,
            frame_duration=5,
            repeat_animation=self.omnislash_count,
            speed=0,
            dmg=self.sp_atk4_damage_2nd[0],
            final_dmg=0,
            who_attacks=self,
            who_attacked=target,
            per_end_dmg=(False, True),
            disable_collide=True,
            sound=sfx_tuple,
            repeat_sound=not is_extra_clone,
            delay=(delay_ms > 0, delay_ms),
            expects_primary=is_primary,
            max_transfer_range=self.clone_retarget_range,
        )
        vis_atk = _WindHashashinCloneDisplay(
            x=target.x_pos if hasattr(target, 'x_pos') else target.rect.centerx,
            y=(target.y_pos - 150) if hasattr(target, 'y_pos') else target.rect.centery,
            frames=self.real_sp,
            frame_duration=120,
            repeat_animation=1,
            speed=0,
            dmg=0,
            final_dmg=0,
            who_attacks=self,
            who_attacked=target,
            per_end_dmg=(False, True),
            disable_collide=False,
            sound=vis_sfx,
            repeat_sound=not is_extra_clone,
            delay=(delay_ms > 0, delay_ms),
            follow=(False, True),
            follow_offset=(0, -80),
            status_effect='enemy_stick',
            expects_primary=is_primary,
            paired_atk=slash_atk,
            max_transfer_range=self.clone_retarget_range,
        )
        self._stamp_ult_meta(slash_atk, True)
        self._stamp_ult_meta(vis_atk, True)
        attack_display.add(vis_atk)
        attack_display.add(slash_atk)

    def _start_ult_flurry(self, target, is_special: bool):
        if target is None or (hasattr(target, 'is_dead') and target.is_dead()):
            return
        self.target = target
        dmg_per_hit = self.sp_atk4_damage[0] if is_special else self.sp_damage[0]
        fd = 5 if is_special else 0.1
        flurry = _WindHashashinFlurryDisplay(
            x=self.attack_position(self.rect, 'x', 0, False),
            y=self.attack_position(self.rect, 'y', 60, False),
            frames=self.atk1,
            frame_duration=fd,
            repeat_animation=self.omnislash_count,
            speed=0,
            dmg=dmg_per_hit,
            final_dmg=0,
            who_attacks=self,
            who_attacked=target,
            per_end_dmg=(False, True),
            disable_collide=True,
            sound=(True, self.sp_sound, self.x_slash_sound, self.sp_sound2),
            repeat_sound=True,
            damage_mode='single',
            campaign_cleave_radius=0.0 if is_special else self.ult_campaign_cleave_radius,
        )
        self._stamp_ult_meta(flurry, is_special)
        self._active_ult_flurry_atk = flurry
        self._active_ult_is_special = bool(is_special)
        attack_display.add(flurry)

        if is_special:
            for d_ms in self.mark_of_death_count:
                self._spawn_mark_clone(target, delay_ms=d_ms, is_extra_clone=False)

        self.modify_current_state(running=False, animation="sp_attacking", ani_index="player_sp", ani_index_flipped="player_sp")

    def _find_next_ult_target(self, max_range: float = 350.0):
        enemies_iter = self.enemy if isinstance(self.enemy, (list, tuple)) else ([self.enemy] if self.enemy is not None else [])
        best, best_key = None, None
        for cand in enemies_iter:
            if cand is None or (hasattr(cand, 'is_dead') and cand.is_dead()):
                continue
            if hasattr(cand, 'is_cc_immune') and cand.is_cc_immune():
                continue
            cx = getattr(cand, 'x_pos', cand.rect.centerx)
            cy = getattr(cand, 'y_pos', cand.rect.centery)
            dist = ((cx - self.x_pos) ** 2 + (cy - self.y_pos) ** 2) ** 0.5
            if dist <= max_range:
                prio = 0 if self._is_primary_ult_target(cand) else 1
                key = (prio, dist)
                if best_key is None or key < best_key:
                    best, best_key = cand, key
        return best

    def _step_ult_rush(self):
        now = pygame.time.get_ticks()
        rush_frames = self.player_sp[4:7] if self.facing_right else self.player_sp_flipped[4:7]
        if rush_frames:
            if now - self._ult_rush_last_anim >= 45:
                self._ult_rush_last_anim = now
                self._ult_rush_frame_idx = (self._ult_rush_frame_idx + 1) % len(rush_frames)
            self.image = rush_frames[self._ult_rush_frame_idx % len(rush_frames)]

        step = self._ult_rush_speed if self.facing_right else -self._ult_rush_speed
        new_x = self.x_pos + step
        half_w = self.hitbox_rect.width / 2
        min_x = self.limit_movement_left + half_w
        max_x = self.limit_movement_right - half_w
        hit_edge = (new_x <= min_x or new_x >= max_x)
        self.x_pos = max(min_x, min(max_x, new_x))
        self.y_velocity = 0
        self.rect.midbottom = (self.x_pos, self.y_pos)

        probe = pygame.Rect(0, 0, max(60, self.hitbox_rect.width + 16), max(85, self.hitbox_rect.height))
        probe.midbottom = (int(self.x_pos), int(self.y_pos))

        enemies_iter = self.enemy if isinstance(self.enemy, (list, tuple)) else ([self.enemy] if self.enemy is not None else [])
        colliding = []
        for cand in enemies_iter:
            if cand is None or (hasattr(cand, 'is_dead') and cand.is_dead()):
                continue
            if hasattr(cand, 'is_cc_immune') and cand.is_cc_immune():
                continue
            hb = getattr(cand, 'hitbox_rect', getattr(cand, 'rect', None))
            if hb is not None and probe.colliderect(hb):
                colliding.append(cand)

        for cand in colliding:
            if self._is_primary_ult_target(cand):
                self._ult_rushing = False
                self._start_ult_flurry(cand, is_special=self._ult_rush_is_special)
                return

        for cand in colliding:
            self._ult_tracked_fallback = cand
            if self._ult_rush_is_special and id(cand) not in self._ult_clone_spawned_ids and self._ult_non_hero_clones < self.max_rush_pass_clones:
                self._ult_clone_spawned_ids.add(id(cand))
                self._ult_non_hero_clones += 1
                self._spawn_mark_clone(cand, delay_ms=0, is_extra_clone=True)

        if abs(self.x_pos - self._ult_rush_start_x) >= self._ult_rush_max or hit_edge:
            self._ult_rushing = False
            fb = self._ult_tracked_fallback
            fb_alive = fb is not None and (not hasattr(fb, 'is_dead') or not fb.is_dead())
            if not self._ult_rush_is_special:
                if fb_alive:
                    self._start_ult_flurry(fb, is_special=False)
            else:
                if self._ult_non_hero_clones == 0 and fb_alive:
                    self._start_ult_flurry(fb, is_special=True)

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
                jump_force_modifier=0.1
            )

        # ---------- Casting ----------
        if self.is_frozen():
            return

        if self.is_silenced():
            hotkey1 = hotkey2 = hotkey3 = hotkey4 = special_hotkey = False
            if not basic_hotkey:
                return

        if self.is_pressing(hotkey1) and not self.is_busy_attacking():
            # Wind Dash can be cast while jumping/airborne
            if self.is_in_basic_mode():
                if self.is_skill_ready(self.attacks, 0):
                    attack_display.add(Attack_Display(
                        x=self.attack_position(self.rect, 'x', 0, False),
                        y=self.attack_position(self.rect, 'y', 60, False),
                        frames=self.atk1,
                        frame_duration=20,
                        repeat_animation=1,
                        speed=self.directional_speed(-1.5),
                        dmg=self.atk1_damage[0],
                        final_dmg=self.atk1_damage[1],
                        who_attacks=self,
                        who_attacked=self.enemy,
                        moving=True,
                        sound=(True, self.atk1_sound, None, None),
                        stop_movement=(True, 3, 2, 0.8)
                    ))

                    self.consume_mana(self.attacks, 0)
                    self.reset_skill_cooldown(self.attacks, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

            elif self.is_in_special_mode():
                if self.is_skill_ready(self.attacks_special, 0):
                    _wh_s1_gid = f"wh_s1_sp_{id(self)}_{current_time}"
                    _wh_s1_sgid = f"wh_s1_slow_{id(self)}_{current_time}"
                    for i in [0, 110, 220, 330, 440, 550]:  # 6 tighter gusts (12 dmg once per cast)
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 0, False),
                            y=self.attack_position(self.rect, 'y', 60, False),
                            frames=self.atk1,
                            frame_duration=10,
                            repeat_animation=1,
                            speed=self.directional_speed(-1),
                            dmg=self.sp_atk1_damage[0],
                            final_dmg=self.atk1_damage[1],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            sound=(True, self.atk1_sound, None, None),
                            delay=(True, i),
                            use_live_position_on_delay=True,
                            stop_movement=(True, 3, 1, 0.7),
                            damage_group_id=_wh_s1_gid,
                            damage_group_mode='once',
                            slow_group_id=_wh_s1_sgid,
                        ))

                    self.consume_mana(self.attacks_special, 0)
                    self.reset_skill_cooldown(self.attacks_special, 0, current_time)
                    self.modify_current_state(running=False, animation="attacking1", ani_index="player_atk1", ani_index_flipped="player_atk1")

        elif self.is_pressing(hotkey2) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 1):
                    for i in [
                        (self.atk2, True, self.tornado_cast_range, self.tornado_frame_duration, self.atk2_damage[0], False, self.atk2_damage[1]),
                        (self.sp, False, 70, 40, self.atk2_damage_2nd[0], False, self.atk2_damage_2nd[1]),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[2], True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=i[0],
                            frame_duration=i[3],
                            repeat_animation=1,
                            speed=self.directional_speed(self.tornado_speed),
                            dmg=i[4],
                            final_dmg=i[6],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=i[1],
                            continuous_dmg=i[1],
                            stun=(i[5], 40),
                            sound=(True, self.atk2_sound, self.x_slash_sound, None),
                            stop_movement=(i[1], 3, 2, self.tornado_slow)
                        ))

                    self.consume_mana(self.attacks, 1)
                    self.reset_skill_cooldown(self.attacks, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 1):
                    # Special slot 2 is Enslice
                    for i in [
                        (self.atk3, True, 100, self.enslice_stun_duration / len(self.atk3), self.atk3_damage[0], self.atk3_damage[1]),
                        (self.sp, False, 100, 50, self.atk3_damage_2nd[0], self.atk3_damage_2nd[1]),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[2], True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=i[0],
                            frame_duration=i[3],
                            repeat_animation=1,
                            speed=0,
                            dmg=i[4],
                            moving=i[1],
                            final_dmg=i[5],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            stun=(i[1], 0),
                            sound=(True, self.atk3_sound, self.x_slash_sound, None)
                        ))

                    self.consume_mana(self.attacks_special, 1)
                    self.reset_skill_cooldown(self.attacks_special, 1, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

        elif self.is_pressing(hotkey3) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 2):
                    for i in [
                        (self.atk3, True, 100, self.enslice_stun_duration / len(self.atk3), self.atk3_damage[0], self.atk3_damage[1]),
                        (self.sp, False, 100, 50, self.atk3_damage_2nd[0], self.atk3_damage_2nd[1]),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[2], True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=i[0],
                            frame_duration=i[3],
                            repeat_animation=1,
                            speed=0,
                            dmg=i[4],
                            moving=i[1],
                            final_dmg=i[5],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            stun=(i[1], 0),
                            sound=(True, self.atk3_sound, self.x_slash_sound, None)
                        ))

                    self.consume_mana(self.attacks, 2)
                    self.reset_skill_cooldown(self.attacks, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking3", ani_index="player_atk3", ani_index_flipped="player_atk3")

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 2):
                    # Special slot 3 is Tornado Slash (Lv 3)
                    for i in [
                        (self.atk3_special, True, self.special_tornado_cast_range, self.special_tornado_frame_duration, self.sp_atk3_damage[0], True, self.atk2_damage[1], -20),
                        (self.sp, False, 70, 40, self.atk2_damage_2nd[0] * 2, False, self.atk2_damage_2nd[1], 50),
                    ]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', i[2], True),
                            y=self.attack_position(self.rect, 'y', i[7], False),
                            frames=i[0],
                            frame_duration=i[3],
                            repeat_animation=1,
                            speed=self.directional_speed(self.special_tornado_speed),
                            dmg=i[4],
                            final_dmg=i[6],
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=i[1],
                            continuous_dmg=i[1],
                            stun=(i[5], 10),
                            sound=(True, self.atk3_sound_special, self.x_slash_sound, None)
                        ))

                    self.consume_mana(self.attacks_special, 2)
                    self.reset_skill_cooldown(self.attacks_special, 2, current_time)
                    self.modify_current_state(running=False, animation="attacking2", ani_index="player_atk2", ani_index_flipped="player_atk2")

        elif self.is_pressing(hotkey4) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks, 3):
                    self.consume_mana(self.attacks, 3)
                    self.reset_skill_cooldown(self.attacks, 3, current_time)
                    self._start_ult_rush(is_special=False)

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.is_skill_ready(self.attacks_special, 3):
                    self.consume_mana(self.attacks_special, 3)
                    self.reset_skill_cooldown(self.attacks_special, 3, current_time)
                    self._start_ult_rush(is_special=True)

        elif self.is_pressing(basic_hotkey) and not self.is_busy_attacking():
            if self.is_in_basic_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    for i in [0, 300]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 60, True),
                            y=self.attack_position(self.rect, 'y', 50, False),
                            frames=self.attack_frame_count(self.basic_slash2, self.basic_slash2_flipped),
                            frame_duration=BASIC_FRAME_DURATION / 2,
                            repeat_animation=1,
                            speed=self.directional_speed(4),
                            dmg=self.basic_attack_damage,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            sound=(True, self.basic_sound, None, None),
                            moving=True,
                            delay=(True, self.calculate_attack_delay(i)),
                            hitbox_scale_y=0.3,
                            hitbox_scale_x=0.3,
                            is_basic_attack=True
                        ))

                    self.consume_mana(self.attacks, 4)
                    self.reset_skill_cooldown(self.attacks, 4, current_time)
                    self.modify_current_state(running=False, animation="basic_attacking", ani_index="player_basic", ani_index_flipped="player_basic")
                    self.basic_sound.play()
                    self.modify_attack_state(current_time, 'basic')

            elif self.is_in_special_mode() and not self.is_jumping():
                if self.can_basic_attack():
                    for i in [0, 300]:
                        attack_display.add(Attack_Display(
                            x=self.attack_position(self.rect, 'x', 60, True),
                            y=self.attack_position(self.rect, 'y', 15, False),
                            frames=self.attack_frame_count(self.basic_slash2, self.basic_slash2_flipped),
                            frame_duration=BASIC_FRAME_DURATION / 2,
                            repeat_animation=2,
                            speed=self.directional_speed(6),
                            dmg=self.basic_attack_damage * DEFAULT_BASIC_ATK_DMG_BONUS,
                            final_dmg=0,
                            who_attacks=self,
                            who_attacked=self.enemy,
                            moving=True,
                            heal=False,
                            continuous_dmg=False,
                            per_end_dmg=(False, False),
                            disable_collide=False,
                            stun=(False, 0),
                            sound=(True, self.basic_sound, None, None),
                            kill_collide=False,
                            delay=(True, self.calculate_attack_delay(i)),
                            hitbox_scale_y=0.4,
                            hitbox_scale_x=0.4,
                            hitbox_offset_y=40,
                            is_basic_attack=True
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
        elif getattr(self, '_ult_rushing', False):
            self._step_ult_rush()
            self.atk1_move_speed, self.atk2_move_speed = 1, 1
        elif self.running and not self.jumping:
            self.run_animation(self.running_animation_speed + 3)
            self.atk1_move_speed, self.atk2_move_speed = 1, 1
        elif self.attacking1:
            self.atk1_animation()
            if not self.special_active:
                self.trigger_dash('attacking1', speed=self.dash_speed, max_distance=self.dash_max_distance, delay=0)
            else:
                self.trigger_dash('attacking1', speed=self.special_dash_speed, max_distance=self.special_dash_max_distance, delay=0)
        elif self.sp_attacking:
            # Lock onto target (or hop within 350px if target dies mid-ult) without forcing facing flip
            if self.target is None or self.target.is_dead():
                nxt = self._find_next_ult_target(max_range=self.ult_retarget_range)
                if nxt is not None:
                    self.target = nxt
                    fl = getattr(self, '_active_ult_flurry_atk', None)
                    if fl is not None and fl.alive():
                        fl.who_attacked = [nxt]
                        fl.enemy_states = {nxt: {'colliding': False, 'damaged': False, 'following': False}}
                else:
                    self.target = None
                    self.sp_attacking = False
                    fl = getattr(self, '_active_ult_flurry_atk', None)
                    if fl is not None and fl.alive():
                        fl.kill_self()
                    self._active_ult_flurry_atk = None
            if self.sp_attacking and self.target is not None and not self.target.is_dead():
                self.x_pos = self.target.x_pos
                self.y_pos = self.target.y_pos
                self.y_velocity = 0
                self.jumping = False
                self.on_platform = None
            self.sp_animation()
            self.atk1_move_speed, self.atk2_move_speed = 1, 1
        elif self.jumping:
            self.jump_animation()
            self.atk1_move_speed, self.atk2_move_speed = 1, 1
        elif self.attacking2:  # not special: skill 2; special: skill 3
            self.atk1_move_speed += 0.4
            self.atk2_animation()
        elif self.attacking3:
            self.atk3_animation(2)  # animation speed increase
            self.atk1_move_speed, self.atk2_move_speed = 1, 1
        elif self.basic_attacking:
            self.basic_animation()
        else:
            self.simple_idle_animation(RUNNING_ANIMATION_SPEED + 3)
            self.atk1_move_speed, self.atk2_move_speed = 1, 1

        # Apply reduced gravity (-2%) unless locked onto target during ultimate or rushing
        if not self.sp_attacking and not getattr(self, '_ult_rushing', False):
            self.y_velocity += (DEFAULT_GRAVITY - (DEFAULT_GRAVITY * 0.02))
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
