"""
Machine Learning Counter-Itemization System for HERO FIGHTING (Single Player).

Uses a trainable neural scoring network (`ItemScorerNet`) plus empirical matchup
statistics to draft optimal 4-item builds (respecting MAX_ABILITY_ITEMS=2 and PvP
soft caps) conditioned on:
  1. The Bot's selected hero (synergies, scaling, mana needs, range, mobility)
  2. The Player's selected hero (healing, CC, physical vs spell DPS, HP tankiness, burst)
  3. The Player's equipped items (shields, DR, lifesteal/heal, glass-cannon burst, HP stacking)

Learns both from offline headless match training (`train_bot_ml.py --train-items`)
and online after real Single Player matches against the human player.
"""

from __future__ import annotations

import json
import math
import os
from typing import Dict, List, Optional, Tuple

import numpy as np

import global_vars
from path_helper import resource_path
from bot_ml.hero_profiles import (
    HERO_ARCHETYPE_DIM,
    HERO_NAMES,
    ITEM_FEAT_DIM,
    NUM_HEROES,
    aggregate_items_vector,
    get_hero_name,
    get_item_feature_map,
    hero_archetype_vec,
    hero_one_hot,
    load_item_catalog,
)
from bot_ml.nn import ItemScorerNet

ITEMIZER_INTERACTION_DIM = 12
ITEMIZER_FEAT_DIM = (
    NUM_HEROES
    + HERO_ARCHETYPE_DIM
    + NUM_HEROES
    + HERO_ARCHETYPE_DIM
    + ITEM_FEAT_DIM  # opp items agg
    + ITEM_FEAT_DIM  # current partial bot build agg
    + ITEM_FEAT_DIM  # candidate item
    + ITEMIZER_INTERACTION_DIM
)  # 9 + 16 + 9 + 16 + 30 + 30 + 30 + 12 = 152

# Non-stackable or counter-unique items that should never be duplicated in a build
NON_STACKABLE_ITEMS = {
    "Venom Vial",
    "Siegebreaker",
    "Unbound Shackle",
    "Iron Bulwark",
    "Ancient Elixir",
    "Last Breath",
    "Unwavering Banner",
    "Wrench of Protection",
    "Burning Fury",
    "Elixir",
    "Crimson Orb",
    "Arcane Orb",
    "Curse of Warlord",
    "Mana Essence",
    "Mysterious Mushroom",
}


def _default_itemizer_paths(local: bool = False) -> Tuple[str, str]:
    root = resource_path("ai_models")
    base_dir = os.path.join(root, "local", "itemizer") if local else os.path.join(root, "itemizer")
    return (
        os.path.join(base_dir, "itemizer_model.npz"),
        os.path.join(base_dir, "itemizer_stats.json"),
    )


def compute_opponent_threats(opp_hero_name: str, opp_items_vec: np.ndarray) -> Dict[str, float]:
    """Derive interpretable threat intensities from opponent hero + opponent items."""
    oa = hero_archetype_vec(opp_hero_name)
    # oa indices: 0=hp, 1=mp, 2=atk, 3=as, 4=spd, 5=spell, 6=phys, 7=heal, 8=cc,
    #             9=mob, 10=burst, 11=mana_hunger, 12=crit, 13=special, 14=ranged, 15=tank
    # item vec indices:
    # 0=hp, 1=hp_reg, 2=mp, 3=mp_sus, 4=atk, 5=as, 6=crit, 7=sp, 8=out_amp, 9=ls_p,
    # 10=ls_s, 11=heal_amp, 12=cdr, 13=mp_red, 14=ms, 15=sp_inc, 16=dr, 17=risk,
    # 18=return, 19=shield, 20=b_phys, 21=b_spell, 22=anti_heal, 23=anti_shield,
    # 24=shackle, 25=bulwark, 26=anti_tank, 27=anti_mana, 28=save, 29=is_ab

    healing_threat = float(np.clip(
        0.70 * oa[7]
        + 0.45 * opp_items_vec[9]
        + 0.45 * opp_items_vec[10]
        + 0.40 * opp_items_vec[11]
        + 0.25 * opp_items_vec[1],
        0.0,
        1.8,
    ))
    shield_dr_threat = float(np.clip(
        0.55 * opp_items_vec[16]
        + 0.60 * opp_items_vec[19]
        + 0.55 * opp_items_vec[20]
        + 0.55 * opp_items_vec[21]
        + 0.35 * opp_items_vec[25],
        0.0,
        1.8,
    ))
    cc_threat = float(np.clip(oa[8], 0.0, 1.2))
    tank_hp_threat = float(np.clip(
        0.65 * oa[15] + 0.45 * opp_items_vec[0] + 0.20 * opp_items_vec[16],
        0.0,
        1.8,
    ))
    phys_threat = float(np.clip(
        0.65 * oa[6]
        + 0.35 * opp_items_vec[4]
        + 0.30 * opp_items_vec[5]
        + 0.45 * opp_items_vec[6]
        + 0.25 * opp_items_vec[26],
        0.0,
        1.8,
    ))
    spell_threat = float(np.clip(
        0.65 * oa[5]
        + 0.45 * opp_items_vec[7]
        + 0.30 * opp_items_vec[12]
        + 0.25 * opp_items_vec[8],
        0.0,
        1.8,
    ))
    mana_vuln = float(np.clip(
        0.75 * oa[11] + 0.20 * oa[5] - 0.18 * opp_items_vec[3],
        0.0,
        1.4,
    ))
    burst_threat = float(np.clip(
        0.55 * oa[10]
        + 0.45 * opp_items_vec[8]
        + 0.35 * opp_items_vec[6]
        + 0.35 * opp_items_vec[7],
        0.0,
        1.8,
    ))
    return {
        "healing": healing_threat,
        "shield_dr": shield_dr_threat,
        "cc": cc_threat,
        "tank_hp": tank_hp_threat,
        "phys": phys_threat,
        "spell": spell_threat,
        "mana_vuln": mana_vuln,
        "burst": burst_threat,
    }


def compute_domain_prior_score(
    bot_hero_name: str,
    opp_hero_name: str,
    opp_items_vec: np.ndarray,
    build_vec: np.ndarray,
    cand_name: str,
    cand_vec: np.ndarray,
    already_picked: List[str],
) -> float:
    """
    Game-truth matchup + synergy utility target in [0.05, 0.95] used ONLY for
    initial supervised pretraining of ItemScorerNet (and as a mild regularizer before
    real matches dominate). Captures exact HERO FIGHTING item counterplay & soft caps.
    """
    ba = hero_archetype_vec(bot_hero_name)
    threats = compute_opponent_threats(opp_hero_name, opp_items_vec)

    # 1. Bot hero core synergy with candidate item stats
    synergy = 0.0
    # Spell casters love Spell Power, CDR, Mana Sustain, Spell Lifesteal, Mana
    synergy += ba[5] * (
        0.65 * cand_vec[7]
        + 0.42 * cand_vec[10]
        + 0.38 * cand_vec[12]
        + 0.30 * cand_vec[3]
        + 0.20 * cand_vec[2]
    )
    # Mana-hungry heroes love Mana Reduce, Mana Sustain, Mana Pool
    synergy += ba[11] * (0.45 * cand_vec[13] + 0.42 * cand_vec[3] + 0.28 * cand_vec[2])
    # Physical / Auto-attack heroes love ATK, AS, Crit, Physical Lifesteal
    synergy += ba[6] * (
        0.58 * cand_vec[4]
        + 0.52 * cand_vec[5]
        + 0.55 * cand_vec[6]
        + 0.45 * cand_vec[9]
    )
    # Innate crit heroes (Phantom Assassin!) get extra huge value from Machete + AS
    synergy += ba[12] * (0.50 * cand_vec[6] + 0.30 * cand_vec[5])
    # Healers (Water Princess, Wanderer Magician) love Heal Amp (Elixir/Corrupted)
    synergy += ba[7] * (0.55 * cand_vec[11])
    # Slow heroes (Chthulu, Fire Knight, Water Princess) value MS highly & dislike Tough Stone slow
    low_speed_need = max(0.0, 0.65 - ba[4])
    synergy += low_speed_need * 0.55 * cand_vec[14]
    # Squishy heroes (Forest Ranger, Yurei, Fire Wizard, PA) appreciate HP/shields/saves and dislike high risk
    squishy = max(0.0, 0.60 - ba[15])
    synergy += squishy * (0.30 * cand_vec[0] + 0.28 * cand_vec[19] + 0.25 * cand_vec[28] - 0.35 * cand_vec[17])
    # Tanky brawlers (Fire Knight, Chthulu) scale well with HP, regen, DR, Burning Fury
    synergy += ba[15] * (0.35 * cand_vec[0] + 0.25 * cand_vec[1] + 0.22 * cand_vec[16])
    # Universal outgoing damage & special power
    synergy += 0.38 * cand_vec[8] + 0.24 * ba[13] * cand_vec[15]
    # Note: Mysterious Mushroom / Corrupted Booster carry defensive risk
    synergy -= 0.16 * cand_vec[17] * (0.4 + threats["burst"])

    # 2. Direct Counter-Itemization against Player's Hero + Player's Items!
    counter = 0.0
    # Venom Vial (anti-heal) vs healers / lifesteal / Elixir / Last Breath
    # Slightly stronger when bot can reliably apply basic attacks (ranged or decent AS/melee)
    basic_apply = 0.55 + 0.45 * max(ba[6], ba[14])
    counter += 1.35 * cand_vec[22] * max(0.0, threats["healing"] - 0.18) * basic_apply
    # Siegebreaker (anti-shield & DR pierce) vs Banner/Wrench/Orbs/Tough Stone/Bulwark
    counter += 1.40 * cand_vec[23] * max(0.0, threats["shield_dr"] - 0.12)
    # Unbound Shackle & Iron Bulwark vs heavy CC heroes (Yurei, Water Princess, Fire Knight, Chthulu, Forest Ranger, PA)
    counter += 1.05 * cand_vec[24] * max(0.0, threats["cc"] - 0.45)
    counter += 0.90 * cand_vec[25] * max(0.0, threats["cc"] - 0.45)
    # Titan's Fang (% Max HP on hit) vs tanks / War Helmet / Vitality Booster
    counter += 1.25 * cand_vec[26] * max(0.0, threats["tank_hp"] - 0.35) * basic_apply
    # Crimson Orb & Curse of Warlord vs physical/crit auto-attackers
    counter += 1.05 * cand_vec[20] * max(0.0, threats["phys"] - 0.35)
    counter += 0.95 * cand_vec[18] * max(0.0, threats["phys"] - 0.30) * (0.6 + 0.4 * ba[15])
    # Arcane Orb vs spell casters / Crimson Crystal stacks
    counter += 1.10 * cand_vec[21] * max(0.0, threats["spell"] - 0.35)
    # Mana Leech vs mana-dependent heroes (strongest on fast attackers / ranged / melee bruisers)
    counter += 1.10 * cand_vec[27] * max(0.0, threats["mana_vuln"] - 0.30) * (0.40 + 0.60 * max(ba[6], ba[3]))
    # Ancient Elixir / Last Breath / Tough Stone vs heavy burst assassins/nukers
    counter += 0.85 * cand_vec[28] * max(0.0, threats["burst"] - 0.45)
    counter += 0.55 * cand_vec[16] * max(0.0, threats["burst"] - 0.40)

    # 3. Build Synergy & Diminishing-Returns / Soft-Cap Awareness
    # Crit + Attack Speed synergy
    build_syn = 0.0
    if cand_vec[6] > 0.2 and build_vec[5] > 0.3:
        build_syn += 0.30
    if cand_vec[5] > 0.3 and build_vec[6] > 0.2:
        build_syn += 0.28
    # Spell Power + Spell Lifesteal / Mana Essence synergy
    if cand_vec[10] > 0.2 and build_vec[7] > 0.3:
        build_syn += 0.25
    if cand_vec[7] > 0.3 and build_vec[10] > 0.2:
        build_syn += 0.22
    # Heal Amp + Last Breath / Lifesteal synergy
    if cand_vec[11] > 0.3 and (build_vec[9] + build_vec[10] + build_vec[28]) > 0.4:
        build_syn += 0.24

    # Soft-cap waste penalty (PvP caps: DR soft 20% hard 40%, CDR soft 30%, Mana Reduce soft 30%)
    penalty = 0.0
    if cand_vec[16] > 0.1 and build_vec[16] >= 1.0:
        penalty += 0.65 * cand_vec[16]
    if cand_vec[12] > 0.1 and build_vec[12] >= 1.4:
        penalty += 0.55 * cand_vec[12]
    if cand_vec[13] > 0.1 and build_vec[13] >= 1.4:
        penalty += 0.55 * cand_vec[13]
    # Don't stack two pure counter items of the exact same counter niche
    for col in (22, 23, 24, 25, 26, 27):
        if cand_vec[col] > 0.3 and build_vec[col] > 0.3:
            penalty += 0.90
    # Slight penalty for over-stacking pure mana items when already high mana sustain
    if (cand_vec[2] + cand_vec[3]) > 0.8 and (build_vec[2] + build_vec[3]) > 1.8:
        penalty += 0.35
    # Slight penalty for stacking too many defensive items with zero offense
    if len(already_picked) >= 2 and (build_vec[0] + build_vec[16] + build_vec[19] + build_vec[28]) > 2.2:
        if (cand_vec[4] + cand_vec[5] + cand_vec[6] + cand_vec[7] + cand_vec[8] + cand_vec[23]) < 0.25:
            penalty += 0.40
    # Duplicate penalty
    if cand_name in already_picked:
        penalty += 1.60 if cand_name in NON_STACKABLE_ITEMS else 0.70

    raw_score = 0.25 + 0.52 * synergy + 0.68 * counter + build_syn - penalty
    prob = 1.0 / (1.0 + math.exp(-max(-10.0, min(10.0, (raw_score - 0.75) * 1.45))))
    return float(np.clip(prob, 0.05, 0.95))


def build_itemizer_features(
    bot_hero_name: str,
    opp_hero_name: str,
    opp_items_vec: np.ndarray,
    build_vec: np.ndarray,
    cand_name: str,
    cand_vec: np.ndarray,
    already_picked: List[str],
    slot_idx: int,
) -> np.ndarray:
    """Build the 152-dim contextual feature vector for ItemScorerNet."""
    bh_oh = hero_one_hot(bot_hero_name)
    bh_arch = hero_archetype_vec(bot_hero_name)
    oh_oh = hero_one_hot(opp_hero_name)
    oh_arch = hero_archetype_vec(opp_hero_name)
    threats = compute_opponent_threats(opp_hero_name, opp_items_vec)

    inter = np.zeros((ITEMIZER_INTERACTION_DIM,), dtype=np.float32)
    inter[0] = cand_vec[22] * threats["healing"]
    inter[1] = cand_vec[23] * threats["shield_dr"]
    inter[2] = (cand_vec[24] + cand_vec[25]) * threats["cc"]
    inter[3] = cand_vec[26] * threats["tank_hp"]
    inter[4] = (cand_vec[20] + cand_vec[18]) * threats["phys"]
    inter[5] = cand_vec[21] * threats["spell"]
    inter[6] = cand_vec[27] * threats["mana_vuln"] * (0.4 + 0.6 * bh_arch[6])
    inter[7] = cand_vec[28] * threats["burst"]
    inter[8] = float(
        bh_arch[5] * (cand_vec[7] + 0.6 * cand_vec[10] + 0.5 * cand_vec[12])
        + bh_arch[6] * (cand_vec[4] + 0.8 * cand_vec[5] + 0.8 * cand_vec[6] + 0.6 * cand_vec[9])
        + bh_arch[11] * (0.6 * cand_vec[3] + 0.6 * cand_vec[13])
        + bh_arch[7] * cand_vec[11]
    ) / 2.5
    # Soft-cap / redundancy indicator
    softcap_waste = 0.0
    if cand_vec[16] > 0.1 and build_vec[16] >= 1.0:
        softcap_waste += 1.0
    if cand_vec[12] > 0.1 and build_vec[12] >= 1.4:
        softcap_waste += 0.8
    if cand_vec[13] > 0.1 and build_vec[13] >= 1.4:
        softcap_waste += 0.8
    inter[9] = float(min(2.0, softcap_waste))
    inter[10] = 1.0 if cand_name in already_picked else 0.0
    inter[11] = float(slot_idx) / 4.0

    feat = np.concatenate([
        bh_oh,
        bh_arch,
        oh_oh,
        oh_arch,
        np.clip(opp_items_vec / 2.0, -2.0, 2.5),
        np.clip(build_vec / 2.0, -2.0, 2.5),
        cand_vec,
        inter,
    ]).astype(np.float32)
    return feat


class MLItemizer:
    """
    Trainable Neural Contextual Counter-Itemizer.

    Combines `ItemScorerNet` predictions with empirical per-matchup item winrate
    tracking and UCB exploration during training.
    """

    def __init__(
        self,
        model_path: Optional[str] = None,
        stats_path: Optional[str] = None,
        official_mode: bool = False,
    ):
        official_m, official_s = _default_itemizer_paths(local=False)
        local_m, local_s = _default_itemizer_paths(local=True)
        self.official_mode = bool(official_mode)
        if model_path is not None:
            self.model_path = model_path
            self._fallback_model_path = None
        elif self.official_mode:
            self.model_path = official_m
            self._fallback_model_path = None
        else:
            # Live gameplay: read local overlay if present else official base; always save to gitignored local overlay
            self.model_path = local_m
            self._fallback_model_path = official_m

        if stats_path is not None:
            self.stats_path = stats_path
            self._fallback_stats_path = None
        elif self.official_mode:
            self.stats_path = official_s
            self._fallback_stats_path = None
        else:
            self.stats_path = local_s
            self._fallback_stats_path = official_s

        self.catalog = load_item_catalog()
        self.item_features = get_item_feature_map()
        self.item_names: List[str] = [entry["name"] for entry in self.catalog]
        self.ability_items = {
            entry["name"]
            for entry in self.catalog
            if str(entry.get("category", "normal")).lower() in ("passive", "active")
        }

        # Empirical matchup table: key "BotHero|OppHero|ItemName" -> [wins_sum, count]
        self.matchup_stats: Dict[str, List[float]] = {}
        self.net = self._load_or_bootstrap()
        self._load_stats()

    def _load_or_bootstrap(self) -> ItemScorerNet:
        load_path = self.model_path
        if not os.path.isfile(load_path) and self._fallback_model_path and os.path.isfile(self._fallback_model_path):
            load_path = self._fallback_model_path
        if os.path.isfile(load_path):
            try:
                return ItemScorerNet.load(load_path, expected_feat_dim=ITEMIZER_FEAT_DIM)
            except Exception as exc:
                print(f"[MLItemizer] Could not load saved model ({exc}); bootstrapping fresh model.")
        net = ItemScorerNet(feat_dim=ITEMIZER_FEAT_DIM, hidden1=96, hidden2=64, lr=2.0e-3, seed=1337)
        self.bootstrap_pretrain(net, steps=260, batch_size=64, seed=1337)
        try:
            net.save(self.model_path)
        except Exception:
            pass
        return net

    def _load_stats(self) -> None:
        load_path = self.stats_path
        if not os.path.isfile(load_path) and self._fallback_stats_path and os.path.isfile(self._fallback_stats_path):
            load_path = self._fallback_stats_path
        if os.path.isfile(load_path):
            try:
                with open(load_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    self.matchup_stats = data
            except Exception:
                self.matchup_stats = {}

    def save(self) -> None:
        self.net.save(self.model_path)
        os.makedirs(os.path.dirname(os.path.abspath(self.stats_path)), exist_ok=True)
        tmp = self.stats_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.matchup_stats, fh, indent=2)
        os.replace(tmp, self.stats_path)

    def bootstrap_pretrain(
        self,
        net: Optional[ItemScorerNet] = None,
        steps: int = 260,
        batch_size: int = 64,
        seed: int = 1337,
    ) -> float:
        """
        Pretrain ItemScorerNet via supervised gradient descent on stratified
        (bot_hero, opp_hero, opp_items, partial_build, candidate_item) matchups
        using game-truth counter-item physics so the neural network starts smart
        before real match RL/bandit fine-tuning.
        """
        target_net = net if net is not None else self.net
        rng = np.random.default_rng(seed)
        last_loss = 0.0

        for _ in range(max(1, steps)):
            xs = []
            ys = []
            for _b in range(batch_size):
                bh = HERO_NAMES[int(rng.integers(0, NUM_HEROES))]
                oh = HERO_NAMES[int(rng.integers(0, NUM_HEROES))]

                # Sample realistic opponent item sets (0..4 items)
                n_opp = int(rng.integers(0, 5))
                opp_picks = list(rng.choice(self.item_names, size=n_opp, replace=False)) if n_opp > 0 else []
                opp_vec = aggregate_items_vector(opp_picks)

                # Sample partial bot build (0..3 items)
                slot_idx = int(rng.integers(0, 4))
                picked = list(rng.choice(self.item_names, size=slot_idx, replace=False)) if slot_idx > 0 else []
                build_vec = aggregate_items_vector(picked)

                cand_name = self.item_names[int(rng.integers(0, len(self.item_names)))]
                cand_vec = self.item_features[cand_name]

                feat = build_itemizer_features(bh, oh, opp_vec, build_vec, cand_name, cand_vec, picked, slot_idx)
                score = compute_domain_prior_score(bh, oh, opp_vec, build_vec, cand_name, cand_vec, picked)
                xs.append(feat)
                ys.append(score)

            last_loss = target_net.train_batch(np.stack(xs, axis=0), np.array(ys, dtype=np.float32))
        return last_loss

    def _empirical_bonus(self, bot_hero: str, opp_hero: str, item_name: str, explore_ucb: float = 0.0) -> Tuple[float, float]:
        """Return (empirical_winrate_delta, ucb_exploration_bonus)."""
        key = f"{bot_hero}|{opp_hero}|{item_name}"
        rec = self.matchup_stats.get(key)
        if not rec or rec[1] <= 0:
            ucb = explore_ucb * 0.22 if explore_ucb > 0.0 else 0.0
            return 0.0, ucb
        wins_sum, count = float(rec[0]), float(rec[1])
        # Bayesian shrinkage toward 0.50 with prior strength 6
        emp_wr = (wins_sum + 3.0) / (count + 6.0)
        # Weight grows smoothly with sample count (max ~0.25 influence on logit-scale score)
        weight = min(0.28, 0.04 * math.sqrt(count))
        delta = weight * (emp_wr - 0.5)
        ucb = explore_ucb * math.sqrt(math.log(count + 2.0) / (count + 1.0)) * 0.14 if explore_ucb > 0.0 else 0.0
        return delta, ucb

    def select_items(
        self,
        bot_hero,
        player_hero,
        player_item_names: Optional[List[str]] = None,
        max_items: Optional[int] = None,
        max_ability_items: Optional[int] = None,
        explore_eps: float = 0.0,
        ucb_coef: float = 0.0,
        rng: Optional[np.random.Generator] = None,
    ) -> Tuple[List[str], str]:
        """
        Sequentially draft up to `max_items` counter-items for `bot_hero` against
        (`player_hero`, `player_item_names`), strictly enforcing `max_ability_items`.

        Returns (chosen_item_names, human_readable_reason).
        """
        bh = get_hero_name(bot_hero)
        oh = get_hero_name(player_hero)
        p_items = [n for n in (player_item_names or []) if n in self.item_features]
        opp_vec = aggregate_items_vector(p_items)

        n_slots = int(max_items if max_items is not None else getattr(global_vars, "MAX_ITEM", 4))
        max_ab = int(max_ability_items if max_ability_items is not None else getattr(global_vars, "MAX_ABILITY_ITEMS", 2))
        gen = rng if rng is not None else np.random.default_rng()

        chosen: List[str] = []
        build_vec = np.zeros((ITEM_FEAT_DIM,), dtype=np.float32)
        ab_count = 0

        for slot_idx in range(n_slots):
            candidates: List[str] = []
            feats: List[np.ndarray] = []

            for name in self.item_names:
                if name in chosen:
                    continue
                if name in self.ability_items and ab_count >= max_ab:
                    continue
                cvec = self.item_features[name]
                candidates.append(name)
                feats.append(build_itemizer_features(bh, oh, opp_vec, build_vec, name, cvec, chosen, slot_idx))

            if not candidates:
                break

            x_batch = np.stack(feats, axis=0)
            nn_scores, _ = self.net.forward(x_batch)

            final_scores = np.zeros((len(candidates),), dtype=np.float32)
            for idx, cname in enumerate(candidates):
                emp_delta, ucb_bonus = self._empirical_bonus(bh, oh, cname, explore_ucb=ucb_coef)
                final_scores[idx] = float(nn_scores[idx]) + emp_delta + ucb_bonus

            if explore_eps > 0.0 and float(gen.random()) < explore_eps:
                # Sample from top-8 candidates softmax so exploration stays meaningful
                top_k = min(8, len(candidates))
                top_idxs = np.argsort(final_scores)[-top_k:]
                logits = (final_scores[top_idxs] - np.max(final_scores[top_idxs])) * 8.0
                probs = np.exp(logits)
                probs = probs / np.sum(probs)
                pick_idx = int(gen.choice(top_idxs, p=probs))
            else:
                pick_idx = int(np.argmax(final_scores))

            pick_name = candidates[pick_idx]
            chosen.append(pick_name)
            build_vec += self.item_features[pick_name]
            if pick_name in self.ability_items:
                ab_count += 1

        reason = self.explain_build(bh, oh, p_items, chosen)
        return chosen, reason

    def record_match_outcome(
        self,
        bot_hero,
        player_hero,
        player_item_names: List[str],
        bot_item_names: List[str],
        bot_won: bool,
        hp_margin: float = 0.0,
        lr: float = 1.2e-3,
        save: bool = True,
    ) -> float:
        """
        Perform real supervised/bandit gradient update on ItemScorerNet and update
        empirical matchup win statistics from a completed match outcome.

        `hp_margin` in [-1, 1] is (bot_hp_pct - player_hp_pct) at match end.
        """
        bh = get_hero_name(bot_hero)
        oh = get_hero_name(player_hero)
        p_items = [n for n in (player_item_names or []) if n in self.item_features]
        b_items = [n for n in (bot_item_names or []) if n in self.item_features]
        if not b_items:
            return 0.0

        opp_vec = aggregate_items_vector(p_items)
        # Smooth outcome target in [0.08, 0.92]: win/loss dominates + HP margin refines credit
        win_val = 1.0 if bot_won else 0.0
        target_y = float(np.clip(0.5 + 0.34 * (2.0 * win_val - 1.0) + 0.14 * float(np.clip(hp_margin, -1.0, 1.0)), 0.08, 0.92))

        xs = []
        ys = []
        partial_names: List[str] = []
        partial_vec = np.zeros((ITEM_FEAT_DIM,), dtype=np.float32)

        for slot_idx, iname in enumerate(b_items):
            cvec = self.item_features[iname]
            xs.append(build_itemizer_features(bh, oh, opp_vec, partial_vec, iname, cvec, partial_names, slot_idx))
            ys.append(target_y)
            partial_names.append(iname)
            partial_vec += cvec

            # Update empirical matchup stats
            key = f"{bh}|{oh}|{iname}"
            prev = self.matchup_stats.get(key, [0.0, 0.0])
            self.matchup_stats[key] = [float(prev[0]) + target_y, float(prev[1]) + 1.0]

        loss = self.net.train_batch(np.stack(xs, axis=0), np.array(ys, dtype=np.float32), lr=lr)
        self.net.metadata["real_matches_learned"] = int(self.net.metadata.get("real_matches_learned", 0)) + 1

        if save:
            try:
                self.save()
            except Exception as exc:
                print(f"[MLItemizer] Warning: failed to save model ({exc})")
        return loss

    def explain_build(
        self,
        bot_hero_name: str,
        opp_hero_name: str,
        player_item_names: List[str],
        chosen_items: List[str],
    ) -> str:
        """Produce a short counter-build explanation tag for HUD/logs."""
        opp_vec = aggregate_items_vector(player_item_names)
        threats = compute_opponent_threats(opp_hero_name, opp_vec)
        tags: List[str] = []
        for name in chosen_items:
            if name == "Venom Vial" and threats["healing"] > 0.25:
                tags.append("Venom Vial (anti-heal)")
            elif name == "Siegebreaker" and threats["shield_dr"] > 0.20:
                tags.append("Siegebreaker (anti-shield/DR)")
            elif name in ("Unbound Shackle", "Iron Bulwark") and threats["cc"] > 0.50:
                tags.append(f"{name} (anti-CC)")
            elif name == "Titan's Fang" and threats["tank_hp"] > 0.40:
                tags.append("Titan's Fang (anti-tank)")
            elif name in ("Arcane Orb", "Spellward Ring") and threats["spell"] > 0.40:
                tags.append(f"{name} (anti-spell)")
            elif name in ("Crimson Orb", "Curse of Warlord", "Scale Mail") and threats["phys"] > 0.40:
                tags.append(f"{name} (anti-phys)")
            elif name == "Mana Leech" and threats["mana_vuln"] > 0.35:
                tags.append("Mana Leech (mana burn)")
            elif name in ("Ancient Elixir", "Last Breath") and threats["burst"] > 0.50:
                tags.append(f"{name} (anti-burst)")
        if not tags:
            return f"Synergy build for {bot_hero_name.replace('_', ' ')} vs {opp_hero_name.replace('_', ' ')}"
        return "Counters: " + ", ".join(tags[:3])


HERO_COUNTER_PRIORS: Dict[str, Dict[str, Tuple[float, str]]] = {
    "Fire_Wizard": {
        "Wind_Hashashin": (0.38, "mobility & burst bypass flames"),
        "Chthulu": (0.34, "5s silence shuts down spell combo"),
        "Forest_Ranger": (0.32, "long-range kiting outside flame range"),
        "Yurei": (0.28, "stealth + long freeze punishes immobile caster"),
        "Phantom_Assassin": (0.24, "burst dive vs fragile caster"),
    },
    "Wanderer_Magician": {
        "Wind_Hashashin": (0.38, "gap-close dash & clone pressure"),
        "Phantom_Assassin": (0.34, "burst dive & freeze vs ranged mage"),
        "Chthulu": (0.30, "silence blocks Healing Wind & spells"),
        "Fire_Knight": (0.22, "stun lock punishes cast animations"),
    },
    "Fire_Knight": {
        "Forest_Ranger": (0.40, "long-range kite & root vs slow bruiser"),
        "Water_Princess": (0.34, "freeze & sustain outlast melee burst"),
        "Yurei": (0.30, "stealth & ranged freeze control slow melee"),
        "Wanderer_Magician": (0.26, "ranged poke & sustain"),
    },
    "Wind_Hashashin": {
        "Chthulu": (0.38, "5s silence & high HP stop dash combos"),
        "Fire_Knight": (0.34, "chain stun & high HP beat diver"),
        "Water_Princess": (0.30, "AoE freeze & heal punish close dives"),
        "Yurei": (0.26, "root/freeze & stealth counter melee dive"),
    },
    "Water_Princess": {
        "Chthulu": (0.40, "5s silence denies heals & vortex"),
        "Phantom_Assassin": (0.32, "crit burst overwhelms healing"),
        "Fire_Wizard": (0.30, "raw spell burst punches through sustain"),
        "Forest_Ranger": (0.26, "sustained ranged DPS & kiting"),
    },
    "Forest_Ranger": {
        "Wind_Hashashin": (0.40, "Wind Dash & Omnislash close gap fast"),
        "Phantom_Assassin": (0.36, "dash burst deletes low-HP archer"),
        "Yurei": (0.32, "invulnerable stealth closes distance safely"),
        "Chthulu": (0.24, "Eldritch Flight & silence pressure"),
    },
    "Yurei": {
        "Chthulu": (0.38, "5s silence, tankiness & AoE burst"),
        "Fire_Knight": (0.34, "high HP & AoE stuns punish stealth exit"),
        "Water_Princess": (0.30, "AoE freeze & sustain survive combo"),
        "Fire_Wizard": (0.24, "wide ground flames pressure melee stealth"),
    },
    "Chthulu": {
        "Forest_Ranger": (0.42, "hard kites slow Chthulu & punishes self-damage"),
        "Wanderer_Magician": (0.34, "ranged poke & sustain"),
        "Water_Princess": (0.30, "freeze & heal outlast burst"),
        "Fire_Wizard": (0.26, "high burst punishes self-damage ult"),
    },
    "Phantom_Assassin": {
        "Fire_Knight": (0.40, "high HP & chain stuns stop assassin combo"),
        "Chthulu": (0.36, "tankiness & 5s silence shut down burst"),
        "Water_Princess": (0.30, "AoE freeze & healing survive dive"),
        "Yurei": (0.24, "stealth invulnerability & freeze counter burst"),
    },
}


def select_counter_hero(
    player_hero,
    player_item_names: Optional[List[str]] = None,
    allow_mirror: bool = False,
    deterministic: bool = False,
    rng: Optional[np.random.Generator] = None,
    itemizer: Optional[MLItemizer] = None,
) -> Tuple[str, str]:
    """
    Pick a strong Single-Player AI hero counter against `player_hero` (+ `player_item_names`)
    combining kit matchup priors, item-threat adjustments, and empirical win rates.
    """
    oh = get_hero_name(player_hero)
    itm = itemizer if itemizer is not None else get_itemizer()
    p_items = [n for n in (player_item_names or []) if n in itm.item_features]
    opp_vec = aggregate_items_vector(p_items)
    threats = compute_opponent_threats(oh, opp_vec)
    priors = HERO_COUNTER_PRIORS.get(oh, {})

    candidates = [h for h in HERO_NAMES if (allow_mirror or h != oh)]
    if not candidates:
        candidates = list(HERO_NAMES)

    scored: List[Tuple[float, str, str]] = []
    for bh in candidates:
        prior_w, note = priors.get(bh, (0.05, "adaptable matchup"))
        ba = hero_archetype_vec(bh)

        # Item-threat adaptation bounded cleanly to [-0.12, +0.18]
        item_bonus = 0.0
        if threats["healing"] > 0.35:
            item_bonus += (threats["healing"] - 0.35) * (0.07 * float(ba[10]) + (0.07 if bh == "Chthulu" else 0.0))
        if threats["phys"] > 0.50 or threats["burst"] > 0.55:
            p_intensity = max(threats["phys"] - 0.50, threats["burst"] - 0.55, 0.0)
            item_bonus += p_intensity * (0.06 * float(ba[15]) + 0.05 * float(ba[8]))
        if threats["spell"] > 0.50:
            item_bonus += (threats["spell"] - 0.50) * ((0.08 if bh == "Chthulu" else 0.0) + 0.05 * float(ba[9]))
        if threats["tank_hp"] > 0.55 or threats["shield_dr"] > 0.40:
            t_intensity = max(threats["tank_hp"] - 0.55, threats["shield_dr"] - 0.40, 0.0)
            item_bonus += t_intensity * (0.06 * float(ba[14]) * float(ba[6]) + 0.05 * float(ba[5]) * float(ba[10]))
        item_bonus = float(np.clip(item_bonus, -0.12, 0.18))

        # Empirical hero-vs-hero win-rate shrinkage across recorded builds
        prefix = f"{bh}|{oh}|"
        sum_y = 0.0
        cnt = 0.0
        for k, val in itm.matchup_stats.items():
            if k.startswith(prefix) and isinstance(val, (list, tuple)) and len(val) >= 2:
                sum_y += float(val[0])
                cnt += float(val[1])
        emp_wr = (sum_y + 0.5 * 6.0) / (cnt + 6.0)
        emp_bonus = float(np.clip((emp_wr - 0.5) * 0.50, -0.22, 0.22))

        total_score = float(prior_w) + item_bonus + emp_bonus
        scored.append((total_score, bh, note))

    scored.sort(key=lambda x: x[0], reverse=True)
    if deterministic or len(scored) == 1:
        _, chosen_name, note = scored[0]
    else:
        top_k = min(3, len(scored))
        top_entries = scored[:top_k]
        raw_scores = np.array([e[0] for e in top_entries], dtype=np.float64)
        logits = (raw_scores - np.max(raw_scores)) * 12.0
        probs = np.exp(logits)
        probs = probs / np.sum(probs)
        gen = rng if rng is not None else np.random.default_rng()
        pick_idx = int(gen.choice(top_k, p=probs))
        _, chosen_name, note = top_entries[pick_idx]

    reason_str = f"AI Counterpick: {chosen_name.replace('_', ' ')} ({note} vs {oh.replace('_', ' ')})"
    return chosen_name, reason_str


_GLOBAL_ITEMIZER: Optional[MLItemizer] = None


def get_itemizer(force_reload: bool = False, official_mode: bool = False) -> MLItemizer:
    global _GLOBAL_ITEMIZER
    if official_mode:
        return MLItemizer(official_mode=True)
    if _GLOBAL_ITEMIZER is None or force_reload:
        _GLOBAL_ITEMIZER = MLItemizer(official_mode=False)
    return _GLOBAL_ITEMIZER
