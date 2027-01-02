"""
Persistent Per-Hero Online Replay Buffers for HERO FIGHTING ML Bot AI.

Stores recent real Single Player matches under `ai_models/local/replay/` (gitignored):
1. `OnlineReplayBuffer`: keeps the last N real PPO match rollouts per bot hero so
   post-match online PPO trains across recent matches together instead of overfitting
   or forgetting from a single short match.
   - Refreshes `old_log_probs` under the current policy for older replay episodes
     and applies mild recency decay to past advantages so KL early-stopping never
     stalls on stale log-probs.
2. `HumanBCReplayBuffer`: keeps recent strong human P1 demonstration trajectories per
   human hero so Behavioral Cloning reinforces consistent human combos & spacing.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional

import numpy as np

from path_helper import resource_path
from bot_ml.features import ACTION_DIM, OBS_DIM
from bot_ml.hero_profiles import get_hero_name


def default_replay_dir() -> str:
    return os.path.join(resource_path("ai_models"), "local", "replay")


def _ppo_replay_path(hero_name: str, replay_dir: Optional[str] = None) -> str:
    hname = get_hero_name(hero_name)
    root = replay_dir or default_replay_dir()
    return os.path.join(root, f"{hname}_ppo.npz")


def _human_bc_replay_path(hero_name: str, replay_dir: Optional[str] = None) -> str:
    hname = get_hero_name(hero_name)
    root = replay_dir or default_replay_dir()
    return os.path.join(root, f"{hname}_human_bc.npz")


def _trim_episodes(
    episodes: List[Dict[str, np.ndarray]],
    max_episodes: int,
    max_steps: int,
) -> List[Dict[str, np.ndarray]]:
    """Keep the most recent episodes within both episode-count and total-step caps."""
    if not episodes:
        return []
    kept: List[Dict[str, np.ndarray]] = []
    total_steps = 0
    for ep in reversed(episodes[-max_episodes:]):
        n = int(len(ep["actions"]))
        if n <= 0:
            continue
        if kept and total_steps + n > max_steps:
            break
        kept.append(ep)
        total_steps += n
    kept.reverse()
    return kept


class OnlineReplayBuffer:
    """
    Rolling per-hero replay buffer for real Single Player PPO rollouts.
    Each stored episode retains its own per-episode GAE advantages and returns
    so match boundaries never bleed together.
    """

    KEYS = ("obs", "actions", "log_probs", "returns", "advantages", "masks")

    def __init__(
        self,
        hero_name: str,
        max_episodes: int = 8,
        max_steps: int = 4000,
        replay_dir: Optional[str] = None,
    ):
        self.hero_name = get_hero_name(hero_name)
        self.max_episodes = max(1, int(max_episodes))
        self.max_steps = max(128, int(max_steps))
        self.path = _ppo_replay_path(self.hero_name, replay_dir=replay_dir)
        self.episodes: List[Dict[str, np.ndarray]] = []

    def load(self) -> "OnlineReplayBuffer":
        self.episodes = []
        if not os.path.isfile(self.path):
            return self
        try:
            with np.load(self.path, allow_pickle=False) as data:
                lengths = data["ep_lengths"].astype(np.int64)
                obs = data["obs"].astype(np.float32)
                actions = data["actions"].astype(np.int64)
                log_probs = data["log_probs"].astype(np.float32)
                returns = data["returns"].astype(np.float32)
                advantages = data["advantages"].astype(np.float32)
                masks = data["masks"].astype(np.float32)
            if obs.ndim != 2 or obs.shape[1] != OBS_DIM or masks.shape[1] != ACTION_DIM:
                return self
            cursor = 0
            for ln in lengths:
                ln_i = int(ln)
                if ln_i <= 0 or cursor + ln_i > len(actions):
                    continue
                sl = slice(cursor, cursor + ln_i)
                self.episodes.append(
                    {
                        "obs": obs[sl],
                        "actions": actions[sl],
                        "log_probs": log_probs[sl],
                        "returns": returns[sl],
                        "advantages": advantages[sl],
                        "masks": masks[sl],
                    }
                )
                cursor += ln_i
            self.episodes = _trim_episodes(self.episodes, self.max_episodes, self.max_steps)
        except Exception:
            self.episodes = []
        return self

    def add_episode(self, rollout: Dict[str, np.ndarray]) -> None:
        if not rollout or len(rollout.get("actions", [])) == 0:
            return
        ep = {
            "obs": np.asarray(rollout["obs"], dtype=np.float32),
            "actions": np.asarray(rollout["actions"], dtype=np.int64),
            "log_probs": np.asarray(rollout["log_probs"], dtype=np.float32),
            "returns": np.asarray(rollout["returns"], dtype=np.float32),
            "advantages": np.asarray(rollout["advantages"], dtype=np.float32),
            "masks": np.asarray(rollout["masks"], dtype=np.float32),
        }
        if ep["obs"].ndim != 2 or ep["obs"].shape[1] != OBS_DIM or ep["masks"].shape[1] != ACTION_DIM:
            return
        self.episodes.append(ep)
        self.episodes = _trim_episodes(self.episodes, self.max_episodes, self.max_steps)

    def save(self) -> None:
        if not self.episodes:
            return
        parent = os.path.dirname(os.path.abspath(self.path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        lengths = np.array([len(ep["actions"]) for ep in self.episodes], dtype=np.int32)
        payload = {
            "ep_lengths": lengths,
            "obs": np.concatenate([ep["obs"] for ep in self.episodes], axis=0).astype(np.float32),
            "actions": np.concatenate([ep["actions"] for ep in self.episodes], axis=0).astype(np.int64),
            "log_probs": np.concatenate([ep["log_probs"] for ep in self.episodes], axis=0).astype(np.float32),
            "returns": np.concatenate([ep["returns"] for ep in self.episodes], axis=0).astype(np.float32),
            "advantages": np.concatenate([ep["advantages"] for ep in self.episodes], axis=0).astype(np.float32),
            "masks": np.concatenate([ep["masks"] for ep in self.episodes], axis=0).astype(np.float32),
        }
        tmp_path = f"{self.path}.tmp.{os.getpid()}.npz"
        np.savez_compressed(tmp_path, **payload)
        os.replace(tmp_path, self.path)

    def build_training_batch(
        self,
        net=None,
        recency_decay: float = 0.85,
        max_total_steps: int = 2400,
    ) -> Dict[str, np.ndarray]:
        """
        Combine stored episodes into one PPO training batch.
        - The newest episode keeps its exact behavior log_probs and full advantage weight (1.0).
        - Older replay episodes get their log_probs refreshed under `net` (preventing stale-KL
          early stop) and mild recency decay (`recency_decay ** age`) on their advantages.
        """
        if not self.episodes:
            return {}

        selected = _trim_episodes(self.episodes, self.max_episodes, max_total_steps)
        n_eps = len(selected)
        obs_list, act_list, lp_list, ret_list, adv_list, mask_list = [], [], [], [], [], []

        for idx, ep in enumerate(selected):
            age = (n_eps - 1) - idx  # 0 for newest episode
            weight = float(recency_decay ** age)
            obs_list.append(ep["obs"])
            act_list.append(ep["actions"])
            ret_list.append(ep["returns"])
            adv_list.append((ep["advantages"] * weight).astype(np.float32))
            mask_list.append(ep["masks"])

            if age == 0 or net is None:
                lp_list.append(ep["log_probs"])
            else:
                lp_list.append(net.action_log_probs(ep["obs"], ep["actions"], ep["masks"]))

        return {
            "obs": np.concatenate(obs_list, axis=0).astype(np.float32),
            "actions": np.concatenate(act_list, axis=0).astype(np.int64),
            "log_probs": np.concatenate(lp_list, axis=0).astype(np.float32),
            "returns": np.concatenate(ret_list, axis=0).astype(np.float32),
            "advantages": np.concatenate(adv_list, axis=0).astype(np.float32),
            "masks": np.concatenate(mask_list, axis=0).astype(np.float32),
            "num_episodes": n_eps,
        }


class HumanBCReplayBuffer:
    """
    Rolling per-hero replay buffer for strong human gameplay demonstrations `(obs, actions, masks)`.
    Allows post-match Behavioral Cloning to train across the last several human matches together
    instead of forgetting previous combos after a single match.
    """

    def __init__(
        self,
        hero_name: str,
        max_episodes: int = 6,
        max_steps: int = 2400,
        replay_dir: Optional[str] = None,
    ):
        self.hero_name = get_hero_name(hero_name)
        self.max_episodes = max(1, int(max_episodes))
        self.max_steps = max(64, int(max_steps))
        self.path = _human_bc_replay_path(self.hero_name, replay_dir=replay_dir)
        self.episodes: List[Dict[str, np.ndarray]] = []

    def load(self) -> "HumanBCReplayBuffer":
        self.episodes = []
        if not os.path.isfile(self.path):
            return self
        try:
            with np.load(self.path, allow_pickle=False) as data:
                lengths = data["ep_lengths"].astype(np.int64)
                obs = data["obs"].astype(np.float32)
                actions = data["actions"].astype(np.int64)
                masks = data["masks"].astype(np.float32)
            if obs.ndim != 2 or obs.shape[1] != OBS_DIM or masks.shape[1] != ACTION_DIM:
                return self
            cursor = 0
            for ln in lengths:
                ln_i = int(ln)
                if ln_i <= 0 or cursor + ln_i > len(actions):
                    continue
                sl = slice(cursor, cursor + ln_i)
                self.episodes.append(
                    {"obs": obs[sl], "actions": actions[sl], "masks": masks[sl]}
                )
                cursor += ln_i
            self.episodes = _trim_episodes(self.episodes, self.max_episodes, self.max_steps)
        except Exception:
            self.episodes = []
        return self

    def add_episode(self, ds: Dict[str, np.ndarray]) -> None:
        if not ds or len(ds.get("actions", [])) == 0:
            return
        ep = {
            "obs": np.asarray(ds["obs"], dtype=np.float32),
            "actions": np.asarray(ds["actions"], dtype=np.int64),
            "masks": np.asarray(ds["masks"], dtype=np.float32),
        }
        if ep["obs"].ndim != 2 or ep["obs"].shape[1] != OBS_DIM or ep["masks"].shape[1] != ACTION_DIM:
            return
        self.episodes.append(ep)
        self.episodes = _trim_episodes(self.episodes, self.max_episodes, self.max_steps)

    def save(self) -> None:
        if not self.episodes:
            return
        parent = os.path.dirname(os.path.abspath(self.path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        lengths = np.array([len(ep["actions"]) for ep in self.episodes], dtype=np.int32)
        payload = {
            "ep_lengths": lengths,
            "obs": np.concatenate([ep["obs"] for ep in self.episodes], axis=0).astype(np.float32),
            "actions": np.concatenate([ep["actions"] for ep in self.episodes], axis=0).astype(np.int64),
            "masks": np.concatenate([ep["masks"] for ep in self.episodes], axis=0).astype(np.float32),
        }
        tmp_path = f"{self.path}.tmp.{os.getpid()}.npz"
        np.savez_compressed(tmp_path, **payload)
        os.replace(tmp_path, self.path)

    def build_dataset(self) -> Optional[Dict[str, np.ndarray]]:
        if not self.episodes:
            return None
        return {
            "obs": np.concatenate([ep["obs"] for ep in self.episodes], axis=0).astype(np.float32),
            "actions": np.concatenate([ep["actions"] for ep in self.episodes], axis=0).astype(np.int64),
            "masks": np.concatenate([ep["masks"] for ep in self.episodes], axis=0).astype(np.float32),
            "num_episodes": len(self.episodes),
        }
