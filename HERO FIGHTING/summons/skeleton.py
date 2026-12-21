"""
summons/skeleton.py — Reference Summon implementation built on SummonConfig.
Uses shared Summon physics, AI modes, platform awareness, and resource_path().
"""

import pygame
from global_vars import DEFAULT_CHAR_SIZE_2, BASIC_FRAME_DURATION, RUNNING_SPEED
from path_helper import resource_path
from summon import Summon, SummonConfig, register_summon_class


SKELETON_IDLE_COUNT = 8
SKELETON_RUN_COUNT = 8
SKELETON_ATTACK_COUNT = 7

SKELETON_IDLE_PATH = r"assets\characters\others\crystal\Elementals_Crystal_Mauler_Free_v1.0\animations\PNG\idle\idle_"
SKELETON_RUN_PATH = r"assets\characters\others\crystal\Elementals_Crystal_Mauler_Free_v1.0\animations\PNG\run\run_"
SKELETON_ATTACK_PATH = r"assets\characters\others\crystal\Elementals_Crystal_Mauler_Free_v1.0\animations\PNG\1_atk\1_atk_"


class Skeleton(Summon):
    """Reference melee skeleton summon configured via SummonConfig."""

    DEFAULT_CONFIG = SummonConfig(
        name="Skeleton",
        summon_type="skeleton",
        duration_ms=15000,
        max_active_per_owner=3,
        strength=20,
        agility=15,
        max_health=60,
        basic_attack_damage=3.0,
        speed=RUNNING_SPEED * 0.85,
        ai_mode="chase_melee",
        attack_range=55,
        attack_cooldown=1000,
        attack_frame_duration=BASIC_FRAME_DURATION,
        hitbox_size=(40, 80),
        platform_aware=True,
    )

    def __init__(self, player_type, enemy, owner=None, config=None, **kwargs):
        super().__init__(
            player_type=player_type,
            enemy=enemy,
            summon_type="skeleton",
            owner=owner,
            config=config,
            **kwargs,
        )

        idle_prefix = resource_path(SKELETON_IDLE_PATH)
        run_prefix = resource_path(SKELETON_RUN_PATH)
        atk_prefix = resource_path(SKELETON_ATTACK_PATH)

        self.idle_frames = self.load_img_frames(idle_prefix, SKELETON_IDLE_COUNT, size=DEFAULT_CHAR_SIZE_2)
        self.idle_frames_flipped = self.load_img_frames_flipped(idle_prefix, SKELETON_IDLE_COUNT, size=DEFAULT_CHAR_SIZE_2)

        self.run_frames = self.load_img_frames(run_prefix, SKELETON_RUN_COUNT, size=DEFAULT_CHAR_SIZE_2)
        self.run_frames_flipped = self.load_img_frames_flipped(run_prefix, SKELETON_RUN_COUNT, size=DEFAULT_CHAR_SIZE_2)

        self.attack_frames = self.load_img_frames(atk_prefix, SKELETON_ATTACK_COUNT, size=DEFAULT_CHAR_SIZE_2)
        self.attack_frames_flipped = self.load_img_frames_flipped(atk_prefix, SKELETON_ATTACK_COUNT, size=DEFAULT_CHAR_SIZE_2)

        if self.facing_right:
            self.image = self.idle_frames[0] if self.idle_frames else pygame.Surface((40, 80))
        else:
            self.image = self.idle_frames_flipped[0] if self.idle_frames_flipped else pygame.Surface((40, 80))
        self._sync_rect_to_pos()


register_summon_class("skeleton", Skeleton)
