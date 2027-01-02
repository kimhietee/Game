"""
Runtime ML Bot Controller & Continual Online Learner for HERO FIGHTING.

Attached to Single Player bots created by `bot_ai.create_bot(...)` when
`global_vars.BOT_AI_MODE == 'ml'`.

Features:
- Per-hero ActorCriticNet checkpoints stored in `ai_models/combat/<Hero_Name>.npz`
- Clean 15 Hz decision cadence (`ACTION_REPEAT = 4` frames) deduplicated by `FRAME_COUNTER`
- Live Single Player trajectory recording + bounded post-match online PPO update
- Automatic post-match ML Itemizer update (skipped whenever Dev Mode cheats were used)
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

import numpy as np

import global_vars
from path_helper import resource_path
from bot_ml.features import (
    ACTION_ADVANCE,
    ACTION_DIM,
    ACTION_IDLE,
    ACTION_RETREAT,
    ACTION_BASIC_ATTACK,
    ACTION_GRAB_CUBE,
    OBS_DIM,
    apply_action_to_bot,
    extract_observation,
)
from bot_ml.hero_profiles import get_hero_name, get_hero_skill_meta, item_names_from_hero
from bot_ml.itemizer import get_itemizer
from bot_ml.nn import ActorCriticNet, PPOTrainer, compute_gae
from bot_ml.player_profiler import HumanGameplayRecorder, OpponentBehaviorTracker, update_player_profile
from bot_ml.replay_buffer import HumanBCReplayBuffer, OnlineReplayBuffer
from bot_ml.tactical_reflex import compute_habit_counter_bias, maybe_trigger_utility_reflexes
from bot_ml.tactical_teacher import choose_tactical_action

ACTION_REPEAT = 4  # 60 FPS / 4 = 15 decisions per second (human-like reaction & crisp combos)
# Actions that should only trigger on the first frame of a decision window (avoid double-triggering)
_ONE_SHOT_ACTIONS = {7, 8, 9, 10, 11, 12, 13}  # skills 1-4 & special
# Movement/basic actions held smoothly across ACTION_REPEAT frames
_HOLD_ACTIONS = {ACTION_IDLE, ACTION_ADVANCE, ACTION_RETREAT, ACTION_BASIC_ATTACK, ACTION_GRAB_CUBE}

_COMBAT_MODEL_CACHE: Dict[str, ActorCriticNet] = {}
_COMBAT_TRAINER_CACHE: Dict[str, PPOTrainer] = {}


def combat_model_path(hero_name: str, local: bool = False) -> str:
    hname = get_hero_name(hero_name)
    root = resource_path("ai_models")
    if local:
        return os.path.join(root, "local", "combat", f"{hname}.npz")
    return os.path.join(root, "combat", f"{hname}.npz")


def get_combat_model(
    hero_name: str,
    force_reload: bool = False,
    prefer_local: bool = True,
) -> Tuple[ActorCriticNet, bool]:
    """
    Load (or return cached) ActorCriticNet for `hero_name`.
    When `prefer_local=True` (live gameplay), loads the player's gitignored
    `ai_models/local/combat/<Hero>.npz` overlay first if present, falling back to
    the official `ai_models/combat/<Hero>.npz` checkpoint.
    Returns `(net, loaded_from_disk)`.
    """
    if not force_reload:
        try:
            from bot_ml.ai_sync import consume_pending_reload
            consume_pending_reload()
        except Exception:
            pass
    hname = get_hero_name(hero_name)
    if not force_reload and prefer_local and hname in _COMBAT_MODEL_CACHE:
        net = _COMBAT_MODEL_CACHE[hname]
        loaded = int(net.metadata.get("bc_updates", 0)) + int(net.metadata.get("ppo_updates", 0)) > 0
        return net, loaded

    local_path = combat_model_path(hname, local=True)
    official_path = combat_model_path(hname, local=False)
    path = local_path if (prefer_local and os.path.isfile(local_path)) else official_path
    loaded = False
    if os.path.isfile(path):
        try:
            net = ActorCriticNet.load(path, expected_obs_dim=OBS_DIM, expected_action_dim=ACTION_DIM)
            loaded = True
        except Exception as exc:
            print(f"[MLBot] Failed to load {path} ({exc}); creating fresh network.")
            net = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=128, hidden2=128)
    else:
        net = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=128, hidden2=128)

    if prefer_local:
        _COMBAT_MODEL_CACHE[hname] = net
        _COMBAT_TRAINER_CACHE.pop(hname, None)
    return net, loaded


def get_combat_trainer(hero_name: str, lr: float = 1.5e-4) -> PPOTrainer:
    hname = get_hero_name(hero_name)
    if hname not in _COMBAT_TRAINER_CACHE:
        net, _ = get_combat_model(hname)
        _COMBAT_TRAINER_CACHE[hname] = PPOTrainer(net, lr=lr, ent_coef=0.012, clip_eps=0.18)
    return _COMBAT_TRAINER_CACHE[hname]


def clear_model_cache() -> None:
    _COMBAT_MODEL_CACHE.clear()
    _COMBAT_TRAINER_CACHE.clear()


def _effective_hp(hero) -> float:
    return (
        max(0.0, float(getattr(hero, "health", 0.0)))
        + max(0.0, float(getattr(hero, "temp_hp", 0.0)))
        + max(0.0, float(getattr(hero, "physical_barrier", 0.0)))
        + max(0.0, float(getattr(hero, "spell_barrier", 0.0)))
    )


def compute_step_reward(
    prev_snap: Optional[Dict],
    curr_snap: Dict,
    action: int,
    hero_name: str,
) -> float:
    """
    Dense combat reward shaping shared by offline PPO training and live Single Player learning.
    """
    if prev_snap is None:
        return 0.0

    self_max_hp = max(1.0, prev_snap["self_max_hp"])
    opp_max_hp = max(1.0, prev_snap["opp_max_hp"])

    dmg_dealt = max(0.0, prev_snap["opp_eff_hp"] - curr_snap["opp_eff_hp"]) / opp_max_hp
    dmg_taken = max(0.0, prev_snap["self_eff_hp"] - curr_snap["self_eff_hp"]) / self_max_hp
    # Real healing beyond tiny passive frame regen
    raw_heal = curr_snap["self_hp"] - prev_snap["self_hp"]
    heal_gain = max(0.0, raw_heal - 0.35) / self_max_hp

    r = 2.60 * dmg_dealt - 2.15 * dmg_taken + 1.05 * heal_gain

    # Reward landing hard CC (stun / freeze / root / silence)
    if (not prev_snap["opp_cc"]) and curr_snap["opp_cc"]:
        r += 0.16

    # Reward dodging an imminent incoming projectile / ground zone cleanly
    if prev_snap["threat_imminent"] >= 0.55 and dmg_taken <= 1e-5 and action in (3, 4, 5, 8, 10, 12):
        r += 0.08

    # Gentle engagement / anti-stall shaping
    meta = get_hero_skill_meta(hero_name)
    dist = curr_snap["abs_dx"]
    if meta["preferred_min"] <= dist <= meta["preferred_max"] + 80.0:
        r += 0.006
    elif dist > meta["preferred_max"] + 280.0 and action == ACTION_RETREAT:
        r -= 0.015

    # Mild penalty for lingering cornered while enemy is close
    if curr_snap["cornered"] and dist < 180.0 and action == ACTION_RETREAT:
        r -= 0.012

    # Tiny step cost to incentivize decisive play
    r -= 0.0025
    return float(r)


def snapshot_combat_state(bot, target, aux: Dict) -> Dict:
    threat = aux.get("threat")
    arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
    return {
        "self_hp": max(0.0, float(getattr(bot, "health", 0.0))),
        "self_eff_hp": _effective_hp(bot),
        "self_max_hp": max(1.0, float(getattr(bot, "max_health", 100.0))),
        "opp_hp": max(0.0, float(getattr(target, "health", 0.0))) if target is not None else 0.0,
        "opp_eff_hp": _effective_hp(target) if target is not None else 0.0,
        "opp_max_hp": max(1.0, float(getattr(target, "max_health", 100.0))) if target is not None else 100.0,
        "opp_cc": bool(aux.get("opp_cc", False)),
        "threat_imminent": float(threat["imminent"]) if threat is not None else 0.0,
        "abs_dx": float(aux.get("abs_dx", 0.0)),
        "cornered": min(float(getattr(bot, "x_pos", 640.0)), arena_w - float(getattr(bot, "x_pos", 640.0))) < 110.0,
    }


class MLBotController:
    """
    Per-bot runtime ML controller driving decisions and collecting match trajectories.
    """

    def __init__(
        self,
        bot,
        net: Optional[ActorCriticNet] = None,
        deterministic: bool = False,
        temperature: float = 0.18,
        record_trajectory: bool = True,
        action_repeat: int = ACTION_REPEAT,
        policy_mode: str = "ml",
        rng: Optional[np.random.Generator] = None,
        teacher_style: str = "balanced",
        is_simulated: bool = False,
        profile_path: Optional[str] = None,
        replay_dir: Optional[str] = None,
        use_habit_bias: Optional[bool] = None,
        seed_profile_hero: Optional[str] = None,
    ):
        self.bot = bot
        self.hero_name = get_hero_name(bot)
        self.policy_mode = policy_mode  # 'ml' | 'teacher'
        if net is not None:
            self.net = net
            self.model_trained = True
        else:
            self.net, self.model_trained = get_combat_model(self.hero_name)

        self.deterministic = bool(deterministic)
        self.temperature = float(temperature)
        self.record_trajectory = bool(record_trajectory)
        self.action_repeat = max(1, int(action_repeat))
        self.rng = rng if rng is not None else np.random.default_rng()
        self.teacher_style = str(teacher_style)
        self.is_simulated = bool(is_simulated)
        self._profile_path = profile_path
        self._replay_dir = replay_dir
        # Live Single Player bots exploit habit-counter logit bias by default;
        # offline simulated training keeps pure network logits unless explicitly enabled.
        self.use_habit_bias = (not self.is_simulated) if use_habit_bias is None else bool(use_habit_bias)
        self._seed_profile_hero = get_hero_name(seed_profile_hero) if seed_profile_hero else None

        self.habit_tracker = OpponentBehaviorTracker(
            use_saved_profile=bool(self._seed_profile_hero),
            player_hero=self._seed_profile_hero,
            profile_path=profile_path,
        )
        self.human_recorder = HumanGameplayRecorder()
        self._profile_seeded_for: Optional[str] = self._seed_profile_hero

        self._last_frame_id = -1
        self._hold_counter = 0
        self._current_action = ACTION_IDLE
        self._last_cube_info: Optional[Dict] = None
        self._prev_snap: Optional[Dict] = None
        self._dev_tainted = False
        self._match_learned = False

        # Trajectory buffers (for PPO offline or online update)
        self.traj_obs: List[np.ndarray] = []
        self.traj_actions: List[int] = []
        self.traj_log_probs: List[float] = []
        self.traj_values: List[float] = []
        self.traj_masks: List[np.ndarray] = []
        self.traj_rewards: List[float] = []
        self.traj_dones: List[float] = []

    def reset_episode(self) -> None:
        self._last_frame_id = -1
        self._hold_counter = 0
        self._current_action = ACTION_IDLE
        self._last_cube_info = None
        self._prev_snap = None
        self._dev_tainted = False
        self._match_learned = False
        self._profile_seeded_for = self._seed_profile_hero
        self.habit_tracker.reset(
            use_saved_profile=bool(self._seed_profile_hero),
            player_hero=self._seed_profile_hero,
        )
        self.human_recorder.reset()
        self.traj_obs.clear()
        self.traj_actions.clear()
        self.traj_log_probs.clear()
        self.traj_values.clear()
        self.traj_masks.clear()
        self.traj_rewards.clear()
        self.traj_dones.clear()

    def _is_human_opponent(self, target) -> bool:
        return bool(
            (not self.is_simulated)
            and target is not None
            and (not getattr(global_vars, "HERO1_BOT", False))
            and getattr(target, "ml_controller", None) is None
        )

    def _is_dev_cheat_active(self) -> bool:
        if not getattr(global_vars, "DEV_MODE", False):
            return False
        return bool(
            getattr(global_vars, "DEV_GOD_MODE", False)
            or getattr(global_vars, "DEV_NO_COOLDOWN", False)
            or getattr(global_vars, "DEV_FREEZE_ENEMIES", False)
            or getattr(global_vars, "all_items", False)
        )

    def step(self) -> None:
        """
        Called from `Bot.bot_logic()`. Deduplicates multiple calls within the same game
        frame (`FRAME_COUNTER`) so `Bot.update()` + `gameloop.py` never double-tick.
        """
        frame_id = int(getattr(global_vars, "FRAME_COUNTER", 0))
        if frame_id > 0 and frame_id == self._last_frame_id:
            return
        self._last_frame_id = frame_id

        if self._is_dev_cheat_active():
            self._dev_tainted = True

        self.bot.ensure_target()
        target = getattr(self.bot, "target", None)
        if target is None or target is self.bot or self.bot.is_dead() or getattr(self.bot, "reviving", False):
            apply_action_to_bot(self.bot, target, ACTION_IDLE)
            return

        # Keep enemy_distance / facing helpers fresh for any HUD/debug consumers
        self.bot.enemy_on_right = self.bot.x_pos < target.x_pos
        self.bot.enemy_on_left = self.bot.x_pos > target.x_pos
        self.bot.enemy_distance = int(abs(target.x_pos - self.bot.x_pos))

        # Decide whether to run a new policy step or hold current action
        if self._hold_counter > 0:
            self._hold_counter -= 1
            # For one-shot skill presses, release the trigger on hold frames so we don't spam-cast
            if self._current_action in _ONE_SHOT_ACTIONS:
                apply_action_to_bot(self.bot, target, ACTION_IDLE)
            elif self._current_action in _HOLD_ACTIONS:
                apply_action_to_bot(self.bot, target, self._current_action, self._last_cube_info)
            else:
                # Jump directional holds horizontal drift smoothly while airborne
                if self._current_action == 3:
                    apply_action_to_bot(self.bot, target, ACTION_ADVANCE)
                elif self._current_action == 4:
                    apply_action_to_bot(self.bot, target, ACTION_RETREAT)
                else:
                    apply_action_to_bot(self.bot, target, ACTION_IDLE)
            return

        # New decision step: update live opponent habit reader & human imitation recorder
        arena_w = float(getattr(global_vars, "TOTAL_WIDTH", 1280) or 1280.0)
        is_human = self._is_human_opponent(target)
        if is_human and self._profile_seeded_for is None:
            opp_hname = get_hero_name(target)
            self.habit_tracker.reset(use_saved_profile=True, player_hero=opp_hname)
            self._profile_seeded_for = opp_hname

        self.habit_tracker.observe(self.bot, target, arena_w=arena_w)
        obs, mask, aux = extract_observation(
            self.bot, target, hero_name=self.hero_name, habit_tracker=self.habit_tracker
        )
        if is_human and getattr(global_vars, "BOT_ONLINE_LEARNING", True) and not self._dev_tainted:
            self.human_recorder.observe_step(target, self.bot, extract_observation, arena_w=arena_w)

        curr_snap = snapshot_combat_state(self.bot, target, aux)

        # Accumulate reward for the most recent real decision (including damage/heals
        # that land while the hero is mid-animation in a forced-IDLE busy window!)
        if self.record_trajectory and self._prev_snap is not None and len(self.traj_actions) > 0:
            step_r = compute_step_reward(self._prev_snap, curr_snap, self._current_action, self.hero_name)
            if len(self.traj_rewards) < len(self.traj_actions):
                self.traj_rewards.append(step_r)
                self.traj_dones.append(0.0)
            else:
                self.traj_rewards[-1] += step_r

        # Trigger optional Universal Dash / Active Item reflexes when enabled in game settings
        maybe_trigger_utility_reflexes(
            self.bot,
            target,
            aux,
            habit_vec=self.habit_tracker.get_vector(),
            hero_name=self.hero_name,
        )

        # Forced-no-choice frames (stunned/frozen/mid-animation busy where only IDLE is legal):
        # execute IDLE cleanly WITHOUT diluting the BC/PPO dataset with trivial IDLE transitions.
        if float(np.sum(mask > 0.5)) <= 1.0:
            self._prev_snap = curr_snap
            self._current_action = ACTION_IDLE
            self._last_cube_info = aux.get("cube")
            self._hold_counter = self.action_repeat - 1
            apply_action_to_bot(self.bot, target, ACTION_IDLE, self._last_cube_info)
            return

        # Choose action via neural ActorCriticNet or Tactical Teacher
        if self.policy_mode == "teacher":
            action = choose_tactical_action(
                self.bot, target, mask, aux, rng=self.rng, style=self.teacher_style
            )
            log_prob = 0.0
            value = 0.0
        elif self.model_trained or int(self.net.metadata.get("bc_updates", 0)) > 0 or int(self.net.metadata.get("ppo_updates", 0)) > 0:
            habit_bias = (
                compute_habit_counter_bias(
                    self.bot,
                    target,
                    mask,
                    aux,
                    habit_vec=self.habit_tracker.get_vector(),
                    hero_name=self.hero_name,
                )
                if self.use_habit_bias
                else None
            )
            action, log_prob, value, _probs = self.net.act(
                obs,
                mask=mask,
                deterministic=self.deterministic,
                temperature=self.temperature,
                rng=self.rng,
                logit_bias=habit_bias,
            )
        else:
            # Untrained cold fallback: use tactical teacher while still recording obs/log_prob so it learns!
            action = choose_tactical_action(self.bot, target, mask, aux, rng=self.rng)
            _, _, value, probs = self.net.act(obs, mask=mask, deterministic=False, rng=self.rng)
            log_prob = float(np.log(max(float(probs[action]), 1e-8)))

        if self.record_trajectory:
            self.traj_obs.append(obs)
            self.traj_actions.append(int(action))
            self.traj_log_probs.append(float(log_prob))
            self.traj_values.append(float(value))
            self.traj_masks.append(mask)

        self._prev_snap = curr_snap
        self._current_action = int(action)
        self._last_cube_info = aux.get("cube")
        self._hold_counter = self.action_repeat - 1

        apply_action_to_bot(self.bot, target, self._current_action, self._last_cube_info)

    def finalize_trajectory(self, terminal_reward: float) -> Dict[str, np.ndarray]:
        """Close the final transition with `terminal_reward` and return numpy rollout arrays."""
        n = len(self.traj_actions)
        if n == 0:
            return {}
        # Ensure reward list matches action count
        while len(self.traj_rewards) < n:
            self.traj_rewards.append(0.0)
            self.traj_dones.append(0.0)
        self.traj_rewards[-1] += float(terminal_reward)
        self.traj_dones[-1] = 1.0

        obs = np.stack(self.traj_obs, axis=0).astype(np.float32)
        actions = np.array(self.traj_actions, dtype=np.int64)
        log_probs = np.array(self.traj_log_probs, dtype=np.float32)
        values = np.array(self.traj_values, dtype=np.float32)
        masks = np.stack(self.traj_masks, axis=0).astype(np.float32)
        rewards = np.array(self.traj_rewards, dtype=np.float32)
        dones = np.array(self.traj_dones, dtype=np.float32)
        advantages, returns = compute_gae(rewards, values, dones, last_value=0.0, gamma=0.99, lam=0.95)
        return {
            "obs": obs,
            "actions": actions,
            "log_probs": log_probs,
            "values": values,
            "masks": masks,
            "rewards": rewards,
            "dones": dones,
            "advantages": advantages,
            "returns": returns,
        }

    def on_match_end(self, bot_won: bool, opponent_hero=None, save: bool = True) -> Optional[Dict[str, float]]:
        """
        Called once when a live Single Player match finishes.
        Performs a fast, safe bounded online PPO policy update + ML Itemizer outcome update.
        """
        if self._match_learned:
            return None
        self._match_learned = True

        if not getattr(global_vars, "BOT_ONLINE_LEARNING", True):
            return None
        if self._dev_tainted or self._is_dev_cheat_active():
            return None
        if self.policy_mode != "ml":
            return None

        opp = opponent_hero if opponent_hero is not None else getattr(self.bot, "target", None)
        self_hp_pct = max(0.0, float(self.bot.health)) / max(1.0, float(self.bot.max_health))
        opp_hp_pct = (max(0.0, float(opp.health)) / max(1.0, float(opp.max_health))) if opp is not None else 0.0
        hp_margin = float(np.clip(self_hp_pct - opp_hp_pct, -1.0, 1.0))

        term_r = 5.0 if bot_won else -5.0
        rollout = self.finalize_trajectory(term_r)
        metrics: Dict[str, float] = {}

        if rollout and len(rollout["actions"]) >= 12:
            trainer = get_combat_trainer(self.hero_name, lr=2.2e-4)
            # Combine the latest match with recent human matches from the rolling replay buffer
            # (only load/save disk replay when `save=True` or an explicit `replay_dir` was given)
            use_disk_replay = bool(save or self._replay_dir is not None)
            if use_disk_replay:
                replay_buf = OnlineReplayBuffer(self.hero_name, replay_dir=self._replay_dir).load()
                replay_buf.add_episode(rollout)
                if save:
                    try:
                        replay_buf.save()
                    except Exception as exc:
                        print(f"[MLBot] Warning: failed to save PPO replay for {self.hero_name}: {exc}")
                train_batch = replay_buf.build_training_batch(net=self.net, recency_decay=0.85)
            else:
                train_batch = dict(rollout)
                train_batch["num_episodes"] = 1

            ppo_stats = trainer.ppo_update(
                obs=train_batch["obs"],
                actions=train_batch["actions"],
                old_log_probs=train_batch["log_probs"],
                returns=train_batch["returns"],
                advantages=train_batch["advantages"],
                masks=train_batch["masks"],
                epochs=4,
                batch_size=64,
                lr=2.2e-4,
                target_kl=0.035,
                rng=self.rng,
            )
            self.net.metadata["online_matches"] = int(self.net.metadata.get("online_matches", 0)) + 1
            self.net.metadata["matches_trained"] = int(self.net.metadata.get("matches_trained", 0)) + 1
            if bot_won:
                self.net.metadata["online_wins"] = int(self.net.metadata.get("online_wins", 0)) + 1
            self.model_trained = True
            metrics.update(ppo_stats)
            metrics["replay_episodes"] = float(train_batch.get("num_episodes", 1))
            metrics["replay_steps"] = float(len(train_batch["actions"]))

            if save:
                try:
                    self.net.save(combat_model_path(self.hero_name, local=True))
                except Exception as exc:
                    print(f"[MLBot] Warning: failed to save online model for {self.hero_name}: {exc}")

        # Online update for the ML Counter-Itemizer (only when bot had <= MAX_ITEM standard items)
        if opp is not None and not getattr(global_vars, "all_items", False):
            bot_items = item_names_from_hero(self.bot)
            opp_items = item_names_from_hero(opp)
            if 0 < len(bot_items) <= int(getattr(global_vars, "MAX_ITEM", 4)):
                try:
                    itemizer = get_itemizer()
                    item_loss = itemizer.record_match_outcome(
                        bot_hero=self.hero_name,
                        player_hero=get_hero_name(opp),
                        player_item_names=opp_items,
                        bot_item_names=bot_items,
                        bot_won=bot_won,
                        hp_margin=hp_margin,
                        lr=1.0e-3,
                        save=save,
                    )
                    metrics["itemizer_loss"] = float(item_loss)
                except Exception as exc:
                    print(f"[MLBot] Warning: online itemizer update failed: {exc}")

        # Persist human habit profile & imitate strong human P1 play on the human's hero net
        if self._is_human_opponent(opp):
            opp_hero_name = get_hero_name(opp)
            try:
                update_player_profile(
                    opp_hero_name,
                    self.habit_tracker.get_vector(),
                    self.habit_tracker.samples,
                    save=save,
                    profile_path=self._profile_path,
                )
            except Exception as exc:
                print(f"[MLBot] Warning: player profile update failed: {exc}")

            human_ds = self.human_recorder.get_dataset(min_samples=16)
            human_played_well = (not bot_won) or (self_hp_pct < 0.55)
            if human_ds is not None and human_played_well:
                try:
                    opp_net, _ = get_combat_model(opp_hero_name)
                    opp_trainer = get_combat_trainer(opp_hero_name, lr=1.5e-4)
                    use_disk_replay = bool(save or self._replay_dir is not None)
                    if use_disk_replay:
                        bc_buf = HumanBCReplayBuffer(opp_hero_name, replay_dir=self._replay_dir).load()
                        bc_buf.add_episode(human_ds)
                        if save:
                            try:
                                bc_buf.save()
                            except Exception as exc:
                                print(f"[MLBot] Warning: failed to save Human BC replay for {opp_hero_name}: {exc}")
                        bc_ds = bc_buf.build_dataset() or human_ds
                    else:
                        bc_ds = human_ds

                    imitation_epochs = 3 if (not bot_won) else 2
                    bc_stats = opp_trainer.bc_update(
                        obs=bc_ds["obs"],
                        actions=bc_ds["actions"],
                        masks=bc_ds["masks"],
                        epochs=imitation_epochs,
                        batch_size=64,
                        lr=1.5e-4,
                        label_smoothing=0.06,
                        class_balance=True,
                        rng=self.rng,
                    )
                    opp_net.metadata["human_imitation_matches"] = int(opp_net.metadata.get("human_imitation_matches", 0)) + 1
                    opp_net.metadata["human_imitation_steps"] = int(opp_net.metadata.get("human_imitation_steps", 0)) + int(len(human_ds["actions"]))
                    if save:
                        opp_net.save(combat_model_path(opp_hero_name, local=True))
                    metrics["human_bc_loss"] = float(bc_stats["bc_loss"])
                    metrics["human_bc_steps"] = float(len(bc_ds["actions"]))
                except Exception as exc:
                    print(f"[MLBot] Warning: human imitation update failed for {opp_hero_name}: {exc}")

        return metrics


def notify_single_player_match_end(winner: str, hero1, hero2, hero3=None) -> None:
    """
    Hook called from `gameloop.py` when a local Single Player match ends.
    Triggers online learning on any ML-controlled bot in the match.
    """
    if not getattr(global_vars, "SINGLE_MODE_ACTIVE", False):
        return
    if getattr(global_vars, "active_net_client", None) is not None:
        return
    if not getattr(global_vars, "BOT_ONLINE_LEARNING", True):
        return

    h2_won = (winner == "hero2")
    if hero2 is not None and hasattr(hero2, "ml_controller") and hero2.ml_controller is not None:
        hero2.ml_controller.on_match_end(bot_won=h2_won, opponent_hero=hero1, save=True)

    if hero3 is not None and hasattr(hero3, "ml_controller") and hero3.ml_controller is not None:
        hero3.ml_controller.on_match_end(bot_won=h2_won, opponent_hero=hero1, save=True)

    if getattr(global_vars, "HERO1_BOT", False) and hero1 is not None and hasattr(hero1, "ml_controller") and hero1.ml_controller is not None:
        hero1.ml_controller.on_match_end(bot_won=(winner == "hero1"), opponent_hero=hero2, save=True)
