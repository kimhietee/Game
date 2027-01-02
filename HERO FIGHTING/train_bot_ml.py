"""
Offline Machine Learning Training & Evaluation CLI for HERO FIGHTING Bot AI.

Trains:
1. Per-hero PPO Actor-Critic combat networks (`ai_models/combat/<Hero_Name>.npz`)
   via two-stage curriculum:
     - Stage A: Behavioral Cloning (BC) warm-start from the hero-aware Tactical Teacher
     - Stage B: Proximal Policy Optimization (PPO-Clip + GAE) against a rotating
       opponent pool (Legacy Bot + Tactical Teacher + Self-Play checkpoints) with
       randomized matchups and counter-itemized builds.
2. Neural Counter-Itemization model (`ai_models/itemizer/itemizer_model.npz`)
   via real headless match outcomes across all hero matchups and player item builds.

Usage examples (from D:\\Game\\HERO FIGHTING):
    python train_bot_ml.py --all
    python train_bot_ml.py --hero Fire_Wizard --bc-matches 8 --ppo-matches 24
    python train_bot_ml.py --train-items --item-matches 80
    python train_bot_ml.py --eval --eval-matches 6
"""

from __future__ import annotations

import argparse
import concurrent.futures
import multiprocessing
import os
import sys
import time
from typing import Dict, List, Optional, Tuple

import numpy as np

# Ensure headless SDL drivers before importing pygame/heroes
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import global_vars
from bot_ml.controller import clear_model_cache, combat_model_path, get_combat_model
from bot_ml.features import ACTION_DIM, OBS_DIM
from bot_ml.hero_profiles import HERO_NAMES, NUM_HEROES, get_hero_name
from bot_ml.itemizer import MLItemizer, get_itemizer
from bot_ml.nn import ActorCriticNet, PPOTrainer
from bot_ml.sim_env import run_simulated_match
from bot_ml.tactical_teacher import TEACHER_STYLES


def _sample_random_items(itemizer: MLItemizer, rng: np.random.Generator, n_items: int = 4) -> List[str]:
    pool = list(itemizer.item_names)
    rng.shuffle(pool)
    chosen: List[str] = []
    ab = 0
    max_ab = int(getattr(global_vars, "MAX_ABILITY_ITEMS", 2))
    for name in pool:
        if len(chosen) >= n_items:
            break
        if name in itemizer.ability_items and ab >= max_ab:
            continue
        chosen.append(name)
        if name in itemizer.ability_items:
            ab += 1
    return chosen


def _concat_rollouts(rollouts: List[Dict[str, np.ndarray]]) -> Dict[str, np.ndarray]:
    valid = [r for r in rollouts if r and len(r.get("actions", [])) > 0]
    if not valid:
        return {}
    keys = ("obs", "actions", "log_probs", "values", "masks", "rewards", "dones", "advantages", "returns")
    return {k: np.concatenate([r[k] for r in valid], axis=0) for k in keys}


def train_hero_combat(
    hero_name: str,
    bc_matches: int = 8,
    ppo_matches: int = 24,
    batch_matches: int = 4,
    max_frames: int = 2400,
    seed: int = 42,
    fresh: bool = False,
    verbose: bool = True,
) -> Dict[str, float]:
    """Train one hero's ActorCriticNet with BC warm-start + PPO RL curriculum."""
    hname = get_hero_name(hero_name)
    rng = np.random.default_rng(seed + HERO_NAMES.index(hname) * 101)
    itemizer = get_itemizer(official_mode=True)

    if fresh:
        net = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=128, hidden2=128, seed=seed)
    else:
        net, _ = get_combat_model(hname, force_reload=True, prefer_local=False)

    trainer = PPOTrainer(net, lr=1.8e-3, clip_eps=0.20, vf_coef=0.5, ent_coef=0.015)
    t_start = time.perf_counter()

    # ── Stage A: Behavioral Cloning Warm-Start from Tactical Teacher ─────────
    bc_loss = 0.0
    bc_acc = 0.0
    if bc_matches > 0:
        bc_rollouts = []
        for m in range(bc_matches):
            opp_hero = HERO_NAMES[m % NUM_HEROES]
            p2_items = _sample_random_items(itemizer, rng, n_items=int(rng.integers(0, 5)))
            p1_items, _ = itemizer.select_items(hname, opp_hero, p2_items) if p2_items else ([], "")
            opp_mode = "legacy" if (m % 2 == 0) else "teacher"
            opp_style = TEACHER_STYLES[(m // 2) % len(TEACHER_STYLES)] if opp_mode == "teacher" else "balanced"
            res = run_simulated_match(
                hero1_name=hname,
                hero2_name=opp_hero,
                p1_mode="teacher",
                p2_mode=opp_mode,
                p1_net=net,
                p1_items=p1_items,
                p2_items=p2_items,
                record_p1=True,
                record_p2=False,
                max_frames=max_frames,
                seed=int(rng.integers(1, 10_000_000)),
                p1_teacher_style="balanced",
                p2_teacher_style=opp_style,
            )
            if res["p1_rollout"]:
                bc_rollouts.append(res["p1_rollout"])

        data = _concat_rollouts(bc_rollouts)
        if data:
            bc_stats = trainer.bc_update(
                obs=data["obs"],
                actions=data["actions"],
                masks=data["masks"],
                returns=data["returns"],
                epochs=6,
                batch_size=128,
                lr=2.5e-3,
                rng=rng,
            )
            bc_loss = bc_stats["bc_loss"]
            bc_acc = bc_stats["bc_acc"]
            if verbose:
                print(f"  [{hname}] BC warm-start ({len(data['actions'])} steps): loss={bc_loss:.3f} acc={bc_acc*100:.1f}%")

    # ── Stage B: PPO Reinforcement Learning Curriculum + Self-Play ───────────
    ppo_wins = 0
    ppo_total = 0
    self_play_snapshot = net.clone()
    rollout_buf: List[Dict[str, np.ndarray]] = []
    last_ppo_stats = {"pi_loss": 0.0, "vf_loss": 0.0, "entropy": 0.0, "approx_kl": 0.0}

    for m in range(ppo_matches):
        opp_hero = HERO_NAMES[(m + int(rng.integers(0, NUM_HEROES))) % NUM_HEROES]
        use_items = (m % 3 != 0)
        p2_items = _sample_random_items(itemizer, rng, n_items=4) if use_items else []
        p1_items, _ = itemizer.select_items(hname, opp_hero, p2_items) if use_items else ([], "")

        # Curriculum opponent rotation: Legacy -> Tactical Teacher (diverse styles) -> Self-Play snapshot
        r_opp = m % 4
        opp_style = "balanced"
        if r_opp == 0:
            opp_mode = "legacy"
            opp_net = None
        elif r_opp in (1, 2):
            opp_mode = "teacher"
            opp_net = None
            opp_style = TEACHER_STYLES[(m // 2) % len(TEACHER_STYLES)]
        else:
            opp_mode = "ml"
            if opp_hero == hname:
                opp_net = self_play_snapshot
            else:
                opp_net, _ = get_combat_model(opp_hero, prefer_local=False)

        res = run_simulated_match(
            hero1_name=hname,
            hero2_name=opp_hero,
            p1_mode="ml",
            p2_mode=opp_mode,
            p1_net=net,
            p2_net=opp_net,
            p1_items=p1_items,
            p2_items=p2_items,
            p1_deterministic=False,
            p2_deterministic=False,
            p1_temperature=0.85,
            p2_temperature=0.85,
            record_p1=True,
            record_p2=False,
            max_frames=max_frames,
            seed=int(rng.integers(1, 10_000_000)),
            p2_teacher_style=opp_style,
        )
        ppo_total += 1
        if res["winner"] == "p1":
            ppo_wins += 1
        if res["p1_rollout"]:
            rollout_buf.append(res["p1_rollout"])

        if len(rollout_buf) >= batch_matches or m == ppo_matches - 1:
            batch = _concat_rollouts(rollout_buf)
            rollout_buf.clear()
            if batch:
                # Linear LR anneal across PPO matches
                frac = 1.0 - 0.65 * (m / max(1, ppo_matches))
                last_ppo_stats = trainer.ppo_update(
                    obs=batch["obs"],
                    actions=batch["actions"],
                    old_log_probs=batch["log_probs"],
                    returns=batch["returns"],
                    advantages=batch["advantages"],
                    masks=batch["masks"],
                    epochs=4,
                    batch_size=128,
                    lr=4.5e-4 * frac,
                    target_kl=0.03,
                    rng=rng,
                )
                net.metadata["matches_trained"] = int(net.metadata.get("matches_trained", 0)) + batch_matches
                if (m + 1) % max(4, batch_matches * 2) == 0:
                    self_play_snapshot = net.clone()

    # Save trained hero policy checkpoint
    save_path = combat_model_path(hname)
    net.save(save_path)
    elapsed = time.perf_counter() - t_start
    wr = (ppo_wins / max(1, ppo_total)) * 100.0
    if verbose:
        print(
            f"  [{hname}] PPO done ({ppo_matches} matches in {elapsed:.1f}s): "
            f"train_WR={wr:.1f}% ent={last_ppo_stats['entropy']:.2f} "
            f"vf_loss={last_ppo_stats['vf_loss']:.3f} -> {os.path.basename(save_path)}"
        )
    return {
        "hero": hname,
        "bc_steps": int(len(data["actions"])) if bc_matches > 0 and "data" in locals() and data else 0,
        "bc_loss": bc_loss,
        "bc_acc": bc_acc,
        "ppo_matches": int(ppo_matches),
        "train_wr": wr,
        "entropy": float(last_ppo_stats["entropy"]),
        "vf_loss": float(last_ppo_stats["vf_loss"]),
        "elapsed_s": elapsed,
        "steps_trained": int(net.metadata.get("steps_trained", 0)),
        "save_path": save_path,
    }


def _worker_train_hero(cfg: Dict) -> Dict[str, float]:
    """Top-level picklable worker for parallel per-hero PPO training."""
    return train_hero_combat(
        hero_name=cfg["hero_name"],
        bc_matches=cfg["bc_matches"],
        ppo_matches=cfg["ppo_matches"],
        batch_matches=cfg["batch_matches"],
        max_frames=cfg["max_frames"],
        seed=cfg["seed"],
        fresh=cfg["fresh"],
        verbose=False,
    )


def _worker_run_item_match(cfg: Dict) -> Dict:
    """Top-level picklable worker for running one headless itemizer match."""
    bot_hero = cfg["bot_hero"]
    player_hero = cfg["player_hero"]
    p_items = cfg["p_items"]
    bot_items = cfg["bot_items"]
    bot_net, bot_trained = get_combat_model(bot_hero, prefer_local=False)
    plr_net, plr_trained = get_combat_model(player_hero, prefer_local=False)
    res = run_simulated_match(
        hero1_name=player_hero,
        hero2_name=bot_hero,
        p1_mode="ml" if plr_trained else "teacher",
        p2_mode="ml" if bot_trained else "teacher",
        p1_net=plr_net if plr_trained else None,
        p2_net=bot_net if bot_trained else None,
        p1_items=p_items,
        p2_items=bot_items,
        p1_deterministic=False,
        p2_deterministic=False,
        p1_temperature=0.45,
        p2_temperature=0.45,
        max_frames=cfg["max_frames"],
        seed=cfg["seed"],
    )
    return {
        "bot_hero": bot_hero,
        "player_hero": player_hero,
        "p_items": p_items,
        "bot_items": bot_items,
        "bot_won": (res["winner"] == "p2"),
        "hp_margin": float(res["p2_hp_pct"] - res["p1_hp_pct"]),
    }


def _worker_eval_hero(cfg: Dict) -> Dict:
    """Top-level picklable worker for evaluating one hero's trained ML policy vs Legacy Bot."""
    hname = cfg["hero_name"]
    matches_per_hero = cfg["matches_per_hero"]
    max_frames = cfg["max_frames"]
    rng = np.random.default_rng(cfg["seed"])
    itemizer = get_itemizer(force_reload=True, official_mode=True)
    net, loaded = get_combat_model(hname, force_reload=True, prefer_local=False)

    wins = 0
    draws = 0
    hp_margins: List[float] = []
    for m in range(matches_per_hero):
        opp_hero = HERO_NAMES[(HERO_NAMES.index(hname) + m) % NUM_HEROES]
        p2_items = _sample_random_items(itemizer, rng, n_items=4)
        p1_items, _ = itemizer.select_items(hname, opp_hero, p2_items)
        res = run_simulated_match(
            hero1_name=hname,
            hero2_name=opp_hero,
            p1_mode="ml",
            p2_mode="legacy",
            p1_net=net,
            p1_items=p1_items,
            p2_items=p2_items,
            p1_deterministic=True,
            max_frames=max_frames,
            seed=int(rng.integers(1, 10_000_000)),
        )
        if res["winner"] == "p1":
            wins += 1
        elif res["winner"] == "draw":
            draws += 1
        hp_margins.append(float(res["hp_margin_p1"]))

    wr = 100.0 * wins / max(1, matches_per_hero)
    avg_m = float(np.mean(hp_margins)) * 100.0 if hp_margins else 0.0
    return {
        "hero": hname,
        "loaded": loaded,
        "win_rate": wr,
        "wins": wins,
        "draws": draws,
        "matches": matches_per_hero,
        "avg_hp_margin_pct": avg_m,
    }


def train_itemizer_matches(
    num_matches: int = 72,
    max_frames: int = 2200,
    seed: int = 2026,
    workers: int = 1,
    verbose: bool = True,
) -> Dict[str, float]:
    """
    Train the ML Counter-Itemizer (`ItemScorerNet` + empirical matchup stats) using
    REAL headless combat matches across all heroes and diverse player item builds.
    """
    rng = np.random.default_rng(seed)
    itemizer = get_itemizer(force_reload=True, official_mode=True)
    t_start = time.perf_counter()

    wins = 0
    total_loss = 0.0

    # Curated archetype player builds to make sure the itemizer sees strong healing,
    # shield/DR, tank, glass-cannon, and spell-nuker player builds repeatedly!
    archetype_player_builds = [
        ["Undead Marrow", "Elixir", "Enchanted Bracelet", "Last Breath"],        # Heavy Sustain/Heal
        ["Unwavering Banner", "Wrench of Protection", "Tough Stone", "Crimson Orb"],  # Heavy Shield/DR
        ["War Helmet", "Vitality Booster", "Crimson Hearthstone", "Last Breath"],  # Tank HP Stack
        ["Machete", "Spirit Feather", "Old Axe", "Mercy Flintlock"],             # Physical Crit DPS
        ["Crimson Crystal", "Princess Necklace", "Ruby", "Mana Essence"],        # Spell Caster Burst
        ["Mysterious Mushroom", "Corrupted Booster", "Crimson Crystal", "Cheese"],  # Glass Cannon Burst
        ["Arcane Orb", "Tough Stone", "Iron Bulwark", "Unbound Shackle"],        # Anti-Spell/CC Tank
    ]

    if workers > 1:
        batch_sz = max(2, workers * 2)
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as executor:
            m = 0
            while m < num_matches:
                end_m = min(num_matches, m + batch_sz)
                cfgs = []
                for idx_m in range(m, end_m):
                    bot_hero = HERO_NAMES[idx_m % NUM_HEROES]
                    player_hero = HERO_NAMES[(idx_m // NUM_HEROES + int(rng.integers(0, NUM_HEROES))) % NUM_HEROES]
                    if idx_m % 2 == 0:
                        p_items = list(archetype_player_builds[idx_m % len(archetype_player_builds)])
                    else:
                        p_items = _sample_random_items(itemizer, rng, n_items=4)
                    bot_items, _reason = itemizer.select_items(
                        bot_hero=bot_hero,
                        player_hero=player_hero,
                        player_item_names=p_items,
                        explore_eps=0.22,
                        ucb_coef=0.35,
                        rng=rng,
                    )
                    cfgs.append({
                        "bot_hero": bot_hero,
                        "player_hero": player_hero,
                        "p_items": p_items,
                        "bot_items": bot_items,
                        "max_frames": max_frames,
                        "seed": int(rng.integers(1, 10_000_000)),
                    })

                for out in executor.map(_worker_run_item_match, cfgs):
                    if out["bot_won"]:
                        wins += 1
                    loss = itemizer.record_match_outcome(
                        bot_hero=out["bot_hero"],
                        player_hero=out["player_hero"],
                        player_item_names=out["p_items"],
                        bot_item_names=out["bot_items"],
                        bot_won=out["bot_won"],
                        hp_margin=out["hp_margin"],
                        lr=1.4e-3,
                        save=False,
                    )
                    total_loss += loss
                m = end_m
    else:
        for m in range(num_matches):
            bot_hero = HERO_NAMES[m % NUM_HEROES]
            player_hero = HERO_NAMES[(m // NUM_HEROES + int(rng.integers(0, NUM_HEROES))) % NUM_HEROES]

            if m % 2 == 0:
                p_items = list(archetype_player_builds[m % len(archetype_player_builds)])
            else:
                p_items = _sample_random_items(itemizer, rng, n_items=4)

            # Draft bot items with UCB + mild epsilon exploration
            bot_items, _reason = itemizer.select_items(
                bot_hero=bot_hero,
                player_hero=player_hero,
                player_item_names=p_items,
                explore_eps=0.22,
                ucb_coef=0.35,
                rng=rng,
            )

            # Fight using trained ML models (or teacher if not yet trained)
            bot_net, bot_trained = get_combat_model(bot_hero, prefer_local=False)
            plr_net, plr_trained = get_combat_model(player_hero, prefer_local=False)
            res = run_simulated_match(
                hero1_name=player_hero,
                hero2_name=bot_hero,
                p1_mode="ml" if plr_trained else "teacher",
                p2_mode="ml" if bot_trained else "teacher",
                p1_net=plr_net if plr_trained else None,
                p2_net=bot_net if bot_trained else None,
                p1_items=p_items,
                p2_items=bot_items,
                p1_deterministic=False,
                p2_deterministic=False,
                p1_temperature=0.80,
                p2_temperature=0.80,
                max_frames=max_frames,
                seed=int(rng.integers(1, 10_000_000)),
            )
            bot_won = (res["winner"] == "p2")
            if bot_won:
                wins += 1
            hp_margin = float(res["p2_hp_pct"] - res["p1_hp_pct"])

            loss = itemizer.record_match_outcome(
                bot_hero=bot_hero,
                player_hero=player_hero,
                player_item_names=p_items,
                bot_item_names=bot_items,
                bot_won=bot_won,
                hp_margin=hp_margin,
                lr=1.4e-3,
                save=False,
            )
            total_loss += loss

    itemizer.save()
    elapsed = time.perf_counter() - t_start
    wr = (wins / max(1, num_matches)) * 100.0
    avg_loss = total_loss / max(1, num_matches)
    if verbose:
        print(
            f"[MLItemizer] Trained on {num_matches} real matches in {elapsed:.1f}s ({workers}w): "
            f"bot_WR={wr:.1f}% avg_BCE_loss={avg_loss:.4f} -> {itemizer.model_path}"
        )
    return {"matches": num_matches, "bot_wr": wr, "avg_loss": avg_loss, "elapsed_s": elapsed}


def evaluate_all_heroes(
    matches_per_hero: int = 6,
    max_frames: int = 2400,
    seed: int = 777,
    workers: int = 1,
) -> Dict[str, Dict[str, float]]:
    """Benchmark every hero's trained ML Bot + ML Counter-Itemizer vs Legacy Bot."""
    clear_model_cache()
    results: Dict[str, Dict[str, float]] = {}

    print(f"\n=== ML Bot Evaluation vs Legacy Bot (All 9 Heroes, {workers}w) ===")
    total_wins = 0
    total_games = 0

    if workers > 1:
        max_w = min(workers, len(HERO_NAMES))
        cfgs = [
            {
                "hero_name": hname,
                "matches_per_hero": matches_per_hero,
                "max_frames": max_frames,
                "seed": seed + idx * 97,
            }
            for idx, hname in enumerate(HERO_NAMES)
        ]
        with concurrent.futures.ProcessPoolExecutor(max_workers=max_w) as executor:
            ordered = list(executor.map(_worker_eval_hero, cfgs))
    else:
        ordered = [
            _worker_eval_hero({
                "hero_name": hname,
                "matches_per_hero": matches_per_hero,
                "max_frames": max_frames,
                "seed": seed + idx * 97,
            })
            for idx, hname in enumerate(HERO_NAMES)
        ]

    for row in ordered:
        hname = row["hero"]
        loaded = row["loaded"]
        wr = row["win_rate"]
        wins = row["wins"]
        draws = row["draws"]
        avg_m = row["avg_hp_margin_pct"]
        total_wins += wins
        total_games += matches_per_hero
        results[hname] = {
            "win_rate": wr,
            "wins": wins,
            "draws": draws,
            "matches": matches_per_hero,
            "avg_hp_margin_pct": avg_m,
        }
        tag = "TRAINED" if loaded else "UNTRAINED"
        print(f"  {hname:<18} [{tag}]  WR={wr:5.1f}% ({wins}/{matches_per_hero}, {draws} draws)  avg_HP_margin={avg_m:+5.1f}%")

    overall_wr = 100.0 * total_wins / max(1, total_games)
    print(f"  OVERALL ML vs Legacy: {overall_wr:.1f}% ({total_wins}/{total_games})\n")
    return results


def _resolve_workers(requested: int, default_multi: bool) -> int:
    if requested > 0:
        return int(requested)
    if default_multi:
        return max(1, min(4, os.cpu_count() or 1))
    return 1


def main():
    parser = argparse.ArgumentParser(description="Train and evaluate HERO FIGHTING ML Bot AI & Counter-Itemizer.")
    parser.add_argument("--hero", type=str, default=None, help="Train a specific hero (e.g. Fire_Wizard).")
    parser.add_argument("--shadow-spar", type=str, default=None, help="Spar a bot hero locally against your cloned human hero policy (e.g. --shadow-spar Chthulu).")
    parser.add_argument("--vs-human-hero", type=str, default="Wind_Hashashin", help="Human hero clone to spar against when using --shadow-spar.")
    parser.add_argument("--spar-matches", type=int, default=24, help="Simulated matches for --shadow-spar.")
    parser.add_argument("--all", action="store_true", help="Train all 9 heroes and the ML Counter-Itemizer.")
    parser.add_argument("--train-items", action="store_true", help="Train the ML Counter-Itemizer on real matches.")
    parser.add_argument("--eval", action="store_true", help="Evaluate all 9 trained hero bots vs legacy bots.")
    parser.add_argument("--bc-matches", type=int, default=8, help="Behavioral Cloning warm-start matches per hero.")
    parser.add_argument("--ppo-matches", type=int, default=24, help="PPO RL self-play/curriculum matches per hero.")
    parser.add_argument("--batch-matches", type=int, default=4, help="Matches per PPO update batch.")
    parser.add_argument("--item-matches", type=int, default=72, help="Real headless matches for ML itemizer training.")
    parser.add_argument("--eval-matches", type=int, default=6, help="Evaluation matches per hero.")
    parser.add_argument("--max-frames", type=int, default=2400, help="Max simulated frames per match (60 FPS).")
    parser.add_argument("--workers", type=int, default=0, help="Parallel worker processes (0 = auto: min(4, CPUs) for multi-hero/item/eval, 1 for --hero).")
    parser.add_argument("--fresh", action="store_true", help="Start fresh neural weights instead of continuing from saved.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument("--export-patch", type=str, default=None, help="Export local trained AI weights/stats to a trainer .zip patch.")
    parser.add_argument("--trainer-name", type=str, default="trainer", help="Trainer label stored inside --export-patch metadata.")
    parser.add_argument("--merge-patches", nargs="+", default=None, help="Federated-merge one or more trusted trainer .zip patches into ai_models/.")
    parser.add_argument("--base-retention", type=float, default=0.25, help="Fraction of current official weights retained when merging trainer patches (0..0.85).")
    parser.add_argument("--publish-manifest", action="store_true", help="Write/bump official ai_models/manifest.json with SHA-256 hashes for players to download.")
    parser.add_argument("--manifest-version", type=int, default=None, help="Explicit official AI version number for --publish-manifest (auto-increments if omitted).")
    parser.add_argument("--notes", type=str, default="", help="Optional release/patch notes.")
    args = parser.parse_args()

    did_any = False

    if args.export_patch:
        did_any = True
        from bot_ml.ai_sync import export_trainer_patch
        info = export_trainer_patch(args.export_patch, trainer_name=args.trainer_name, notes=args.notes)
        print(
            f"[Export Patch] Saved {info['files_included']} files -> {info['zip_path']} "
            f"(trainer={info['trainer_name']}, base=v{info['base_version']})"
        )

    if args.merge_patches:
        did_any = True
        from bot_ml.ai_sync import merge_trainer_patches
        summary = merge_trainer_patches(
            args.merge_patches,
            base_retention=args.base_retention,
            backup=True,
        )
        print(
            f"[Merge Patches] Merged {summary['patches_merged']} patch(es): "
            f"combat_heroes={summary['combat_heroes_updated']}, "
            f"itemizer_net={summary['itemizer_net_updated']}, "
            f"itemizer_stat_keys={summary['itemizer_stats_keys_updated']} "
            f"(backup: {summary['backup_dir']})"
        )

    if args.shadow_spar:
        did_any = True
        from bot_ml.shadow_sparring import run_shadow_sparring
        print(f"=== Shadow Sparring {args.shadow_spar} vs Cloned Human {args.vs_human_hero} ===")
        run_shadow_sparring(
            bot_hero=args.shadow_spar,
            human_hero=args.vs_human_hero,
            matches=args.spar_matches,
            batch_matches=args.batch_matches,
            max_frames=args.max_frames,
            seed=args.seed,
            save_local=True,
        )

    if args.hero:
        did_any = True
        print(f"=== Training Combat ML Policy for {args.hero} ===")
        train_hero_combat(
            hero_name=args.hero,
            bc_matches=args.bc_matches,
            ppo_matches=args.ppo_matches,
            batch_matches=args.batch_matches,
            max_frames=args.max_frames,
            seed=args.seed,
            fresh=args.fresh,
        )

    if args.all:
        did_any = True
        n_workers = _resolve_workers(args.workers, default_multi=True)
        print(f"=== Training All 9 Heroes (BC Warm-Start + PPO RL Curriculum, {n_workers} workers) ===")
        t_all = time.perf_counter()
        if n_workers > 1:
            max_w = min(n_workers, len(HERO_NAMES))
            with concurrent.futures.ProcessPoolExecutor(max_workers=max_w) as executor:
                fut_map = {
                    executor.submit(
                        _worker_train_hero,
                        {
                            "hero_name": hname,
                            "bc_matches": args.bc_matches,
                            "ppo_matches": args.ppo_matches,
                            "batch_matches": args.batch_matches,
                            "max_frames": args.max_frames,
                            "seed": args.seed,
                            "fresh": args.fresh,
                        },
                    ): hname
                    for hname in HERO_NAMES
                }
                for fut in concurrent.futures.as_completed(fut_map):
                    st = fut.result()
                    hname = st["hero"]
                    if st["bc_steps"] > 0:
                        print(f"  [{hname}] BC warm-start ({st['bc_steps']} steps): loss={st['bc_loss']:.3f} acc={st['bc_acc']*100:.1f}%")
                    print(
                        f"  [{hname}] PPO done ({st['ppo_matches']} matches in {st['elapsed_s']:.1f}s): "
                        f"train_WR={st['train_wr']:.1f}% ent={st['entropy']:.2f} "
                        f"vf_loss={st['vf_loss']:.3f} -> {os.path.basename(st['save_path'])}"
                    )
        else:
            for hname in HERO_NAMES:
                train_hero_combat(
                    hero_name=hname,
                    bc_matches=args.bc_matches,
                    ppo_matches=args.ppo_matches,
                    batch_matches=args.batch_matches,
                    max_frames=args.max_frames,
                    seed=args.seed,
                    fresh=args.fresh,
                )
        print(f"=== All 9 Heroes Finished in {time.perf_counter() - t_all:.1f}s ===")

        if args.item_matches > 0:
            print(f"\n=== Training ML Counter-Itemizer on Real Headless Matches ({n_workers} workers) ===")
            train_itemizer_matches(
                num_matches=args.item_matches,
                max_frames=args.max_frames,
                seed=args.seed + 999,
                workers=n_workers,
            )

    if args.train_items and not args.all:
        did_any = True
        n_workers = _resolve_workers(args.workers, default_multi=True)
        print(f"=== Training ML Counter-Itemizer on Real Headless Matches ({n_workers} workers) ===")
        train_itemizer_matches(
            num_matches=args.item_matches,
            max_frames=args.max_frames,
            seed=args.seed + 999,
            workers=n_workers,
        )

    if args.publish_manifest:
        did_any = True
        from bot_ml.ai_sync import publish_manifest
        mpath, manifest = publish_manifest(version=args.manifest_version, notes=args.notes)
        print(
            f"[Official AI] Published v{manifest['version']} ({len(manifest['files'])} files, "
            f"balance={manifest['balance_version']}) -> {mpath}"
        )
        print("  Push ai_models/combat/*.npz, ai_models/itemizer/*, and ai_models/manifest.json to GitHub so players auto-update.")

    if args.eval or not did_any:
        n_workers = _resolve_workers(args.workers, default_multi=True)
        evaluate_all_heroes(
            matches_per_hero=args.eval_matches,
            max_frames=args.max_frames,
            seed=args.seed + 555,
            workers=n_workers,
        )


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
