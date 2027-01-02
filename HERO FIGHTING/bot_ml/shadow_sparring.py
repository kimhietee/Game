"""
Shadow Sparring Trainer for HERO FIGHTING ML Bot AI.

Lets a bot hero train fast headless PPO episodes against the player's own cloned
hero model (`ai_models/local/combat/<human_hero>.npz`) seeded with the player's
saved playstyle habits (`ai_models/player_profile.json`), saving the resulting
counter-adapted policy strictly to `ai_models/local/combat/<bot_hero>.npz`.

Not run automatically at import or during gameplay; invoke on demand via
`python train_bot_ml.py --shadow-spar <BotHero> --vs-human-hero <HumanHero>`.
"""

from __future__ import annotations

import time
from typing import Dict, List, Optional

import numpy as np

from bot_ml.controller import combat_model_path, get_combat_model
from bot_ml.hero_profiles import get_hero_name
from bot_ml.itemizer import get_itemizer
from bot_ml.nn import ActorCriticNet, PPOTrainer
from bot_ml.sim_env import run_simulated_match


def _concat_rollouts(rollouts: List[Dict[str, np.ndarray]]) -> Dict[str, np.ndarray]:
    valid = [r for r in rollouts if r and len(r.get("actions", [])) > 0]
    if not valid:
        return {}
    keys = ("obs", "actions", "log_probs", "values", "masks", "rewards", "dones", "advantages", "returns")
    return {k: np.concatenate([r[k] for r in valid], axis=0) for k in keys}


def run_shadow_sparring(
    bot_hero: str,
    human_hero: str,
    matches: int = 24,
    batch_matches: int = 4,
    max_frames: int = 2400,
    lr: float = 2.8e-4,
    seed: int = 42,
    save_local: bool = True,
    bot_net: Optional[ActorCriticNet] = None,
    human_net: Optional[ActorCriticNet] = None,
    profile_path: Optional[str] = None,
    verbose: bool = True,
) -> Dict[str, float | str]:
    """
    Spar `bot_hero` against the cloned `human_hero` policy in fast headless simulation
    and apply bounded PPO updates to `bot_hero`'s local checkpoint.
    """
    b_name = get_hero_name(bot_hero)
    h_name = get_hero_name(human_hero)
    rng = np.random.default_rng(seed)

    if bot_net is None:
        bot_net, _ = get_combat_model(b_name, force_reload=True, prefer_local=True)
    if human_net is None:
        human_net, _ = get_combat_model(h_name, force_reload=True, prefer_local=True)
    # Keep a frozen copy of the human clone when mirroring the same hero
    shadow_opp_net = human_net.clone()

    itemizer = get_itemizer()
    trainer = PPOTrainer(bot_net, lr=lr, ent_coef=0.014, clip_eps=0.18)

    t0 = time.perf_counter()
    wins = 0
    total = 0
    rollout_buf: List[Dict[str, np.ndarray]] = []
    last_stats = {"pi_loss": 0.0, "vf_loss": 0.0, "entropy": 0.0, "approx_kl": 0.0}

    n_matches = max(1, int(matches))
    batch_sz = max(1, int(batch_matches))

    for m in range(n_matches):
        use_items = (m % 2 == 0)
        p2_items: List[str] = []
        p1_items: List[str] = []
        if use_items:
            p2_items, _ = itemizer.select_items(h_name, b_name, [])
            p1_items, _ = itemizer.select_items(b_name, h_name, p2_items)

        res = run_simulated_match(
            hero1_name=b_name,
            hero2_name=h_name,
            p1_mode="ml",
            p2_mode="ml",
            p1_net=bot_net,
            p2_net=shadow_opp_net,
            p1_items=p1_items,
            p2_items=p2_items,
            p1_deterministic=False,
            p2_deterministic=False,
            p1_temperature=0.65,
            p2_temperature=0.22,
            record_p1=True,
            record_p2=False,
            max_frames=max_frames,
            seed=int(rng.integers(1, 10_000_000)),
            p1_seed_profile_hero=h_name,
            profile_path=profile_path,
            p1_use_habit_bias=False,
            p2_use_habit_bias=False,
        )
        total += 1
        if res["winner"] == "p1":
            wins += 1
        if res["p1_rollout"]:
            rollout_buf.append(res["p1_rollout"])

        if len(rollout_buf) >= batch_sz or m == n_matches - 1:
            batch = _concat_rollouts(rollout_buf)
            rollout_buf.clear()
            if batch and len(batch["actions"]) >= 12:
                frac = 1.0 - 0.50 * (m / max(1, n_matches))
                last_stats = trainer.ppo_update(
                    obs=batch["obs"],
                    actions=batch["actions"],
                    old_log_probs=batch["log_probs"],
                    returns=batch["returns"],
                    advantages=batch["advantages"],
                    masks=batch["masks"],
                    epochs=4,
                    batch_size=96,
                    lr=lr * frac,
                    target_kl=0.03,
                    rng=rng,
                )
                bot_net.metadata["shadow_spar_matches"] = (
                    int(bot_net.metadata.get("shadow_spar_matches", 0)) + batch_sz
                )
                bot_net.metadata["matches_trained"] = (
                    int(bot_net.metadata.get("matches_trained", 0)) + batch_sz
                )

    save_path = combat_model_path(b_name, local=True)
    if save_local:
        bot_net.save(save_path)

    elapsed = time.perf_counter() - t0
    wr = (wins / max(1, total)) * 100.0
    if verbose:
        print(
            f"[Shadow Spar] {b_name} vs cloned {h_name} ({total} matches in {elapsed:.1f}s): "
            f"WR={wr:.1f}% ent={last_stats['entropy']:.2f} vf_loss={last_stats['vf_loss']:.3f}"
            + (f" -> {save_path}" if save_local else " (dry-run)")
        )
    return {
        "bot_hero": b_name,
        "human_hero": h_name,
        "matches": float(total),
        "win_rate": float(wr),
        "elapsed_s": float(elapsed),
        "entropy": float(last_stats["entropy"]),
        "vf_loss": float(last_stats["vf_loss"]),
        "save_path": save_path if save_local else "",
    }
