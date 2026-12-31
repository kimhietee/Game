# HERO FIGHTING — Machine Learning Bot AI & Counter-Itemization Guide

This document explains the real Machine Learning Bot AI and Counter-Itemization system implemented for **Single Player** mode across all 9 heroes.

---

## 1. Architecture Overview

| Module | Responsibility |
|---|---|
| `bot_ml/nn.py` | Pure-NumPy Deep Learning engine: orthogonal-initialized `ActorCriticNet` (94 -> 128 -> 128 -> 15 policy / 1 value), `AdamOptimizer` with global gradient norm clipping, masked softmax, GAE, PPO-Clip, Behavioral Cloning (`bc_update`), and `ItemScorerNet` (152 -> 96 -> 64 -> 1). |
| `bot_ml/hero_profiles.py` | Canonical profiles for all 9 heroes (skill ranges, special-mode swaps, archetypes) and dynamic 30-dim feature extraction for all 41 items from `item_data.json`. |
| `bot_ml/player_profiler.py` | Live 10-dim `OpponentBehaviorTracker` (rolling player habits persisted to `ai_models/player_profile.json`) + `HumanGameplayRecorder` capturing P1 human actions for post-match imitation learning. |
| `bot_ml/features.py` | 94-dim normalized combat observation vector (spatial, resources, cooldowns, opponent state, live `attack_display` incoming projectile/AoE radar, bonus cube tracker, opponent hero one-hot, item threat context, 10-dim live player habit reader) + exact 15-action legality mask. |
| `bot_ml/tactical_teacher.py` | Hero-specialized tactical teacher (`balanced`, `rushdown`, `zoner`, `jumper`, `skill_spammer`) used for Behavioral Cloning warm-start and diverse playstyle sparring. |
| `bot_ml/itemizer.py` | `MLItemizer` — trainable neural contextual counter-itemizer conditioned on **Bot Hero + Player Hero + Player Items**, enforcing `MAX_ITEM=4`, `MAX_ABILITY_ITEMS=2`, and PvP soft-cap diminishing returns. |
| `bot_ml/sim_env.py` | Fast headless real-engine simulator with virtual clock patching (`pygame.time.get_ticks`, `time.time`) and in-memory sprite/audio caching for rapid offline training at exact combat fidelity. |
| `bot_ml/controller.py` | `MLBotController` runtime inference (15 Hz decision cadence) + live Single Player post-match continual online PPO, Human Gameplay Imitation, `player_profile.json` habit updates, & Itemizer learning. |
| `train_bot_ml.py` | Standalone CLI to train any single hero, train all 9 heroes, train the ML Counter-Itemizer on real matches, and benchmark win rates vs the Legacy Bot. |
| `ai_models/` | Saved trained weights & profiles: `ai_models/combat/<Hero_Name>.npz` (9 per-hero models), `ai_models/itemizer/itemizer_model.npz` + `itemizer_stats.json`, and `ai_models/player_profile.json`. |

---

## 2. How Single Player Integration Works

- **Hero Selection (P2 / Bot Screen)**:
  - **`AI Hero`** toggle (cyan, OFF by default in Single Player): automatically counterpicks P2's hero against P1's selected hero and items (`select_counter_hero` in `bot_ml/itemizer.py`) when Fight is clicked, combining hero matchup priors, item-threat heuristics, and empirical matchup win rates from `ai_models/itemizer/itemizer_stats.json`. Clicking `Random Hero` or picking a hero manually clears `AI Hero`.
  - **`AI Items`** toggle (cyan, ON by default in Single Player): automatically runs `MLItemizer.select_items(...)` once Player 1's hero and items are finalized (even when P1 uses Random Hero or Random Item) to draft a 4-item counter-build.
  - Selecting P2 items manually, or toggling `Random Item` / `All Items`, automatically yields control to your manual choice.
- **In-Game Settings (`Settings` menu)** *(all AI toggles persist in `ai_models/ai_settings.json` across restarts)*:
  - **`ML Bot AI`**: toggle live between the trained Neural PPO Bot (`ml`) and the original rule-based bot (`legacy`).
  - **`Bot Live Learn`** *(ON by default)*: continually learns locally after every Single Player match (PPO combat adaptation, Player Habit Profile updates in `ai_models/player_profile.json`, gentle Human Gameplay Imitation, and Counter-Itemizer + Counter-Hero matchup stats). All live-learned weights & stats are saved exclusively to the gitignored **`ai_models/local/`** overlay folder so playtesting never pollutes Git or overwrites official base checkpoints. Automatically paused when `Developer Mode` cheats or `All Items` are active.
  - **`Auto Update AI`** *(ON by default)*: automatically checks & downloads Official AI updates on game startup in a non-blocking background thread (zero gameplay lag; updates apply cleanly on the next match if downloaded mid-fight, and fail quietly if offline).
  - **`Update AI Now`**: manually check and download the latest Official AI manifest (`ai_models/manifest.json`) with live status feedback.

---

## 3. Training & Evaluating Offline (`train_bot_ml.py`)

Run from `D:\Game\HERO FIGHTING`:

```powershell
# Train all 9 heroes (BC warm-start + PPO RL curriculum) and the ML Counter-Itemizer using 4 CPU workers
python -u train_bot_ml.py --all --workers 4 --bc-matches 10 --ppo-matches 32 --item-matches 90 --eval

# Train one specific hero deeper (continues from its saved checkpoint by default)
python -u train_bot_ml.py --hero Fire_Wizard --bc-matches 4 --ppo-matches 40

# Train from scratch for a specific hero
python -u train_bot_ml.py --hero Phantom_Assassin --fresh --bc-matches 10 --ppo-matches 40

# Train only the ML Counter-Itemizer on real headless matches (multi-core)
python -u train_bot_ml.py --train-items --workers 4 --item-matches 120

# Benchmark all 9 heroes' ML Bots vs Legacy Bots (multi-core)
python -u train_bot_ml.py --eval --workers 4 --eval-matches 8
```

Pass `--workers 0` (the default) to auto-select `min(4, CPU cores)` for multi-hero, itemizer, and evaluation runs, or `--workers 1` for single-process runs.

---

## 4. Counter-Itemization Logic Learned by `MLItemizer`

`MLItemizer` scores every candidate item sequentially for slots 1..4 based on:
1. **Bot Hero Synergy** (e.g., Spell Power / Mana Essence / CDR for Fire Wizard & Water Princess; Machete / Attack Speed / Lifesteal for Phantom Assassin & Forest Ranger; HP / Sustain / Mobility for Chthulu & Fire Knight).
2. **Counter to Player's Hero & Equipped Items**:
   - vs Healing / Lifesteal / `Elixir` / `Last Breath` / `Water Princess` / `Wanderer Magician` -> **Venom Vial** (Grievous Wounds)
   - vs Shields / DR (`Unwavering Banner`, `Wrench of Protection`, `Crimson Orb`, `Arcane Orb`, `Tough Stone`) -> **Siegebreaker** (+40% vs shields, 35% DR pierce)
   - vs Heavy CC (`Yurei`, `Water Princess`, `Fire Knight`, `Chthulu`, `Forest Ranger`, `Phantom Assassin`) -> **Unbound Shackle** / **Iron Bulwark**
   - vs High HP Tanks (`Fire Knight`, `Chthulu`, `War Helmet`, `Vitality Booster`) -> **Titan's Fang**
   - vs Physical/Crit DPS -> **Crimson Orb** / **Curse of Warlord**
   - vs Spell Burst -> **Arcane Orb**
   - vs Mana-Hungry Casters -> **Mana Leech**
   - vs Glass-Cannon Burst (`Mysterious Mushroom`, `Corrupted Booster`, Assassins) -> **Ancient Elixir** / **Last Breath**
3. **Real Match Outcome Learning**: Every offline item-training match and every live Single Player match updates `ItemScorerNet` via Adam backpropagation and updates empirical matchup win statistics.

---

## 5. Official AI Publishing & Trusted-Trainer Patch Merging

Normal players automatically download **Official AI** releases published by the developer (verified via SHA-256 checksums, tensor shape checks, and `balance_version` compatibility in `ai_models/manifest.json`). Only you and selected trainers contribute updates:

```powershell
# 1. Selected trainer (or your PC after live playtesting) exports a compact patch .zip:
python train_bot_ml.py --export-patch trainer_pc.zip --trainer-name "PC-Playtest"

# 2. Developer merges 1 or more trainer patches safely (Federated Weighted Delta Averaging
#    for neural weights + exact delta summation for itemizer_stats.json, with automatic backup):
python train_bot_ml.py --merge-patches trainer_pc.zip friend1.zip

# 3. Developer publishes a new Official AI version (bumps manifest.json version + SHA-256 hashes):
python train_bot_ml.py --publish-manifest --notes "Official AI v2: merged PC playtests"

# 4. Push to GitHub so every player with Auto Update AI ON (or clicking Update AI Now) receives it:
git add "ai_models/combat/*.npz" "ai_models/itemizer/*" "ai_models/manifest.json"
git commit -m "Publish Official AI v2"
git push origin feat/item-rebalance
```

Personal files (`ai_models/local/`, `ai_models/ai_settings.json`, `ai_models/player_profile.json`, `ai_models/.backups/`) are ignored by `ai_models/.gitignore` and always remain strictly local (they are never pushed when you `git push` code/balance changes between PC and laptop). `--export-patch` automatically reads from `ai_models/local/` first when present.
