"""
bot_ml — Actual Machine Learning Bot AI & Counter-Itemization package for HERO FIGHTING.

Components:
- nn.py: Pure-NumPy Actor-Critic MLP, ItemScorerNet, Adam optimizer, GAE + PPO-Clip trainer.
- hero_profiles.py: Real hero & item metadata extracted from hero_codes/ and item_data.json.
- features.py: 84-dim combat observation encoder, projectile radar, and 15-action legality mask.
- tactical_teacher.py: Hero-aware tactical policy for Behavioral Cloning warm-start & curriculum.
- itemizer.py: Contextual neural counter-itemizer based on player hero and player items.
- sim_env.py: Fast headless real-engine match simulator for offline training & evaluation.
- controller.py: Runtime ML bot controller + post-match online continual learning.
"""

from bot_ml.hero_profiles import HERO_NAMES, HERO_TO_IDX
from bot_ml.itemizer import MLItemizer, get_itemizer, select_counter_hero
from bot_ml.controller import MLBotController, get_combat_model, notify_single_player_match_end
from bot_ml.player_profiler import HumanGameplayRecorder, OpponentBehaviorTracker
from bot_ml.ai_sync import (
    apply_ai_settings_to_globals,
    check_and_update_official_ai,
    consume_pending_reload,
    export_trainer_patch,
    get_sync_status,
    merge_trainer_patches,
    publish_manifest,
    save_globals_to_ai_settings,
    start_background_update,
)

__all__ = [
    "HERO_NAMES",
    "HERO_TO_IDX",
    "MLItemizer",
    "get_itemizer",
    "select_counter_hero",
    "MLBotController",
    "get_combat_model",
    "notify_single_player_match_end",
    "OpponentBehaviorTracker",
    "HumanGameplayRecorder",
    "apply_ai_settings_to_globals",
    "save_globals_to_ai_settings",
    "check_and_update_official_ai",
    "start_background_update",
    "get_sync_status",
    "consume_pending_reload",
    "publish_manifest",
    "export_trainer_patch",
    "merge_trainer_patches",
]
