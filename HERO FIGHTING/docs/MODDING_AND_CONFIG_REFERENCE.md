# HERO FIGHTING — Modding & Configuration Reference

> **Living Reference Guide**: Whenever you want to rebalance PvP, adjust an item's logic or passive cooldown, tweak a hero's skills, customize Campaign enemies/abilities/backgrounds/levels, or tune Hero Upgrades and Item Forge scaling, use the Quick-Find Index below.
> *(Updated through Campaign Overhaul **Phase 2** — keep updating the changelog at the bottom as Phases 3 & 4 add features.)*

---

## 1. Quick-Find Index

| What You Want to Change | Primary Config / Data File | Core Logic File & Function / Class |
| :--- | :--- | :--- |
| Global toggle `CAMPAIGN_UNLOCK_ALL_LEVELS`, caps, screen size, ground Y | — | [global_vars.py](file:///d:/Game/HERO%20FIGHTING/global_vars.py) |
| Settings screen toggles & tooltips | — | [gameloop.py](file:///d:/Game/HERO%20FIGHTING/gameloop.py) (`settings()`) |
| Hero base attributes, skill damages, mana costs, cooldowns, traits | Per-hero module in `hero_codes/` | [fire_wizard.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/fire_wizard.py), [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) |
| Shared Hero physics, soft caps, DR cap, regen, movement, status effects | [status_effects_data.json](file:///d:/Game/HERO%20FIGHTING/status_effects_data.json) | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) (`Player`, `apply_soft_cap`) |
| Item stats, descriptions, categories (`normal` / `passive` / `active`), CDs | [item_data.json](file:///d:/Game/HERO%20FIGHTING/item_data.json) | [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) (`Item`), [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) (`apply_item_bonuses`) |
| Special item effects (Immortality, Venom Vial, Mana Leech, Siegebreaker, etc.) | [item_data.json](file:///d:/Game/HERO%20FIGHTING/item_data.json) | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py), [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) (`Attack_Display._apply_damage`) |
| Campaign Hero Upgrade stats (7 stats) & Item Forge +% per rank | [campaign_upgrades_config.json](file:///d:/Game/HERO%20FIGHTING/campaign_upgrades_config.json) | [campaign_upgrades.py](file:///d:/Game/HERO%20FIGHTING/campaign_upgrades.py) |
| Campaign progression, unlocks, stars, remembered allocations | [campaign_progress.json](file:///d:/Game/HERO%20FIGHTING/campaign_progress.json) (auto-created) | [campaign_progress.py](file:///d:/Game/HERO%20FIGHTING/campaign_progress.py) |
| Campaign levels (waves, platforms, `arena_width`, `max_item_slots`, upgrade pts) | `campaign_levels/*.json` (when created) | [campaign_level_data.py](file:///d:/Game/HERO%20FIGHTING/campaign_level_data.py), [wave_manager.py](file:///d:/Game/HERO%20FIGHTING/wave_manager.py) |
| Campaign enemies (base HP, DMG, speed, spritesheets, `faces_left`, `ai_profile`) | [campaign_enemies.json](file:///d:/Game/HERO%20FIGHTING/campaign_enemies.json) | [enemy.py](file:///d:/Game/HERO%20FIGHTING/enemy.py) |
| Enemy modular abilities (`ground_slow`, `fireball`, `ally_heal`, `summon_minions`, etc.) | [campaign_abilities.json](file:///d:/Game/HERO%20FIGHTING/campaign_abilities.json) | [enemy_abilities.py](file:///d:/Game/HERO%20FIGHTING/enemy_abilities.py) |
| Campaign backgrounds (`animate_bg`, `frames`, `gif`, `static`, `parallax`) | [campaign_backgrounds.json](file:///d:/Game/HERO%20FIGHTING/campaign_backgrounds.json) | [campaign_bg.py](file:///d:/Game/HERO%20FIGHTING/campaign_bg.py) |
| Platform physics (solid, pass-through, moving, breakable, bouncy, slippery) | Level JSON `platforms[]` | [arena_platform.py](file:///d:/Game/HERO%20FIGHTING/arena_platform.py) (`Platform`) |

---

## 2. Global Constants & Settings

Key settings in [global_vars.py](file:///d:/Game/HERO%20FIGHTING/global_vars.py):

- **Screen & World Floor**:
  - `width = 1280`, `height = 720`
  - `DEFAULT_Y_POS = ((int(height)) * 0.76) * 1.05` (`574.56`, floor baseline `574`)
  - `HERO_FIGHTING_WINDOWED`: set env var to `1`/`true` to launch windowed instead of fullscreen (used by `--playtest` and automated tests).
- **Campaign Progression Toggle**:
  - `CAMPAIGN_UNLOCK_ALL_LEVELS = True` (default `True` during active development; set `False` for release progression, or toggle live in Settings -> **"Unlock All Levels"** inside `gameloop.py::settings()`).
  - Note: Even with `CAMPAIGN_UNLOCK_ALL_LEVELS = True`, opening any Stage `L` still grants the exact cumulative upgrade points defined across levels `1..L`.
- **Standard Item Limits (PvP & Fallback)**:
  - `MAX_ITEM = 4` (baseline slots for PvP and Campaign levels that don't override `max_item_slots`).
  - `MAX_ABILITY_ITEMS = 2` (max Passive/Active ability items in PvP and default Campaign levels unless overridden by level `max_ability_items`).
- **Combat & Special Bar Constants**:
  - `MAX_SPECIAL = 200`, `SPECIAL_DURATION_SECONDS = 20`, `SPECIAL_MULTIPLIER = 1`, `SPECIAL_ACTIVE_GAIN_MULT = 0.20`
  - `MIN_ATTACK_SPEED = 20`, `MAX_ATTACK_SPEED = 700`, `AGILITY_AS_BONUS = 1`
  - `DEFAULT_GRAVITY = 0.6`, `DEFAULT_JUMP_FORCE = -13`, `RUNNING_SPEED = 2.2`

---

## 3. Heroes (Base Stats, Skills & Traits)

Each playable hero is defined in `hero_codes/<hero_name>.py`:

- [fire_wizard.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/fire_wizard.py) (`Fire_Wizard`)
- [wanderer_magician.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/wanderer_magician.py) (`Wanderer_Magician`)
- [fire_knight.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/fire_knight.py) (`Fire_Knight`)
- [wind_hashashin.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/wind_hashashin.py) (`Wind_Hashashin`)
- [water_princess.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/water_princess.py) (`Water_Princess`)
- [forest_ranger.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/forest_ranger.py) (`Forest_Ranger`)
- [yurei.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/yurei.py) (`Yurei`)
- [chthulu.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/chthulu.py) (`Chthulu`)
- [phantom_assassin.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/phantom_assassin.py) (`Phantom_Assassin`)

Inside each hero class's `__init__`:
- **Primary Stats**: `self.strength`, `self.intelligence`, `self.agility` (which scale Max HP via `str_mult`, Max Mana via `int_mult`, Basic Attack Damage via `agi_mult`, plus regen rates — see `Player` base defaults in `player.py`).
- **Attack Speed & Basic Attack**: `self.base_attack_damage`, `self.base_attack_speed`, `self.base_attack_time`, `self.attack_speed_modifier`.
- **Mana Costs & Cooldowns (ms)**: `self.atk1_mana_cost`..`self.sp_mana_cost`, `self.atk1_cooldown`..`self.atk4_cooldown` (and `sp_atk*_mana_cost`, `special_atk*_cooldown`).
- **Tooltip Card Data**: `HERO_DISPLAY_DATA` dict near top of each hero file drives hero select hover cards.
- **Projectiles in Wide Campaign Arenas**: Any hero skill spawning or clamping relative to arena width should read `getattr(self, 'limit_movement_right', getattr(global_vars, 'width', 1280))` rather than hardcoding `1280`.

---

## 4. Items & Special Item Logic (PvP Balancing Guide)

### 4.1 Item Stat Definitions — [item_data.json](file:///d:/Game/HERO%20FIGHTING/item_data.json)

Every item is loaded into `heroes.items` from [item_data.json](file:///d:/Game/HERO%20FIGHTING/item_data.json) (`heroes.py` `Item` loop). Each entry has:
- `"name"`, `"category"` (`"normal"`, `"passive"`, or `"active"` — `passive`/`active` count against `MAX_ABILITY_ITEMS` and display magenta/cyan borders)
- `"bonus_type"` (array of bonus keys) & `"bonus_value"` (matching numeric floats)
- `"description"` — Main bold/bright effect text (`@` acts as explicit newline break in Dota-style tooltips)
- `"note"` *(optional)* — Secondary mechanic note rendered automatically on a **new line in smaller, low-opacity white text** (`alpha=145`, `@` also breaks lines). Use this for non-hero scaling (`"20% effective vs non-heroes."`), cap notices, trigger lists, initial delays, or cooldown notes so the main `"description"` stays clean and scannable!
- `"cooldown"` (seconds, `0` if purely stat item)
- Optional item-specific tuning keys (read directly from JSON — no Python edits needed!):
  - `"revive_hp_ratio"` (Ancient Elixir revive HP %, default `0.45`)
  - `"shield_cap"` (Wrench of Protection max shield, default `30`)
  - `"barrier_cap"` (Crimson Orb / Arcane Orb max barrier, default `30`)
  - `"banner_ooc_delay"` & `"banner_regen_rate"` (Unwavering Banner out-of-combat delay & regen/sec, defaults `5.0`, `2.0`)
  - `"disable_guard_dr"` (Iron Bulwark dict: `{"silence": 0.08, "slow": 0.10, "root": 0.15, "freeze_stun": 0.20}`)
  - `"flintlock_min_mod"`, `"flintlock_min_hp"`, `"flintlock_max_hp"` (Mercy Flintlock scaling curve)
- Optional VFX fields: `"attack_frames"`, `"attack_count"`, `"attack_frame_duration"`, `"attack_repeat"`, `"frame_type"` (`"frames"` or `"spritesheet"`), `"vfx_tint"`, `"vfx_tint_negative"`.

### 4.2 Stat Pipeline & Global Reduction Caps — `player.py`

1. **Global Cap Constants** at the top of [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) (lines `25–29`):
   - `PVP_MAX_DAMAGE_REDUCTION = 0.40` — Hard cap for Damage Reduction / Armor / Magic Resist in PvP (**NO soft cap**, stacks linearly up to 40%, enforced in `apply_item_bonuses()`, `take_damage()`, Hero Tooltip, and Iron Bulwark status tooltip).
   - `CAMPAIGN_MAX_DAMAGE_REDUCTION = 0.85` — Anti-immortality guardrail in Campaign mode (also configurable via `campaign_upgrades_config.json` -> `item_forge.campaign_caps.dmg_reduce_per`).
   - `PVP_MAX_MANA_REDUCE = None` — **Uncapped** (`None` = linear sum, only floored at `1.0` so mana cost never goes negative). Change to a float like `0.60` if you ever want a cap!
   - `PVP_MAX_CD_REDUCE = None` — **Uncapped** (`None` = linear sum, only floored at `1.0` so cooldown never goes negative).
2. **`Player.apply_item_bonuses()`** (`player.py` Stage 1–6) runs deterministically:
   - Stage 1: Primary Flat (`all_stats_flat`, `str_flat`, `int_flat`, `agi_flat`)
   - Stage 2: Primary % (`all_stats_per`, `str_per`, `int_per`, `agi_per`)
   - Stage 3: Delta Derived updates to `max_health`, `max_mana`, `basic_attack_damage`, regens
   - Stage 4: Derived Flat (`hp_flat`, `mana_flat`, `atk_flat`, `hp_regen_flat`, `mana_regen_flat`, `atk_speed_flat`, `move_speed_flat`, `mana_burn_flat`, `extra_temp_hp`, `banner_temp_hp`, barriers)
   - Stage 5: Derived % & Combat Modifiers (`hp_per`, `mana_per`, `atk_per`, `spell_power_per`, `outgoing_damage_per`, `crit_chance_per`, `crit_dmg_per`, `lifesteal_per`, `spell_lifesteal_per`, `grievous_wounds`, `shatter_cleaver`, `dr_pierce_per`, `max_hp_on_hit`, `execute_basic_atk`, etc.)
   - Stage 6: Reduction Limits & Derived Engine Sync (linear DR capped at `PVP_MAX_DAMAGE_REDUCTION = 0.40` in PvP / `0.85` in Campaign; linear uncapped Mana Cost Reduction & Cooldown Reduction).

### 4.3 Where Each Special Item's Behavior Is Implemented

| Item Name | JSON Keys (`item_data.json`) | Exact Logic Location | How to Modify / Rebalance |
| :--- | :--- | :--- | :--- |
| **Ancient Elixir (Immortality)** | `immortality`, `revive_hp_ratio`, `cooldown` | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `_try_trigger_ancient_elixir()`, `update_revive()` | Change `cooldown` or `revive_hp_ratio` (`0.45`) right in `item_data.json`; post-revive grace (`1000` ms) & `70%` reverse-heal threshold live in `update_revive()`. |
| **Last Breath** | `heal_when_low` (`1.2`), `cooldown` (`50`) | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `_try_trigger_last_breath()`, `item_activation()` | Adjust Strength scaling multiplier & CD in `item_data.json`, or `0.30` HP trigger threshold in `player.py`. |
| **Wrench of Protection** | `temp_hp_increase` (`10`), `shield_cap` (`30`), `cooldown` (`10`) | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `apply_item_bonuses()`, `item_activation()` | Edit shield gain, `shield_cap`, & CD right in `item_data.json`; `5.0s` initial delay is in `item_activation()`. |
| **Unwavering Banner** | `extra_temp_hp`, `banner_temp_hp`, `banner_ooc_delay`, `banner_regen_rate`, `cooldown` | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `apply_item_bonuses()`, `item_activation()`, `take_damage()` | Edit static/banner shield, `banner_ooc_delay` (`5.0`), `banner_regen_rate` (`2.0`), and `cooldown` (`5`) right in `item_data.json`. |
| **Crimson Orb / Arcane Orb** | `physical_barrier_increase`, `spell_barrier_increase`, `barrier_cap` (`30`), `cooldown` (`10`) | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `apply_item_bonuses()`, `item_activation()` | Edit tick gain, `barrier_cap`, & CD right in `item_data.json`. |
| **Burning Fury** | `spawn_flame`, `cooldown` (`10`) | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `item_activation()` | Change `18.0` base spell dmg or `[-150, -50, 50, 150]` flame pillar offsets in `player.py`. |
| **Elixir** | `elixir_restore_hp`, `elixir_restore_mana`, `heal_received_per`, `mana_restore_per` | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `item_activation()` | Edit all values & cooldown directly in `item_data.json`. |
| **Unbound Shackle** | `unbound_shackle` (`2.0`), `cooldown` (`15`) | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `apply_item_bonuses()`, `movement_status()` | Duration & CD come directly from `item_data.json`. |
| **Venom Vial** | `grievous_wounds` (`0.50`), `venom_dps` (`2.0`) | [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) `_apply_damage`; [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `apply_grievous_wounds_effect()` | Healing reduction % and DPS come from `item_data.json`; `4000` ms duration is in `heroes.py`. |
| **Siegebreaker** | `shatter_cleaver` (`0.40`), `dr_pierce_per` (`0.35`), `shatter_cleaver_base` (`0.10`) | [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) `_apply_damage`; [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `take_damage()` | Edit all 3 bonus values directly in `item_data.json`. |
| **Iron Bulwark** | `disable_guard`, `disable_guard_dr` | [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `_get_disable_guard_dr()` | Edit `disable_guard_dr` tiers (`silence`, `slow`, `root`, `freeze_stun`) directly in `item_data.json`. |
| **Titan's Fang** | `max_hp_on_hit` (`0.015`) | [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) `_apply_damage` | Edit `%` in `item_data.json`; non-hero cap (`5.0`) is `titans_fang_boss_cap` in `player.py`. |
| **Mercy Flintlock** | `execute_basic_atk`, `flintlock_min_mod`, `flintlock_min_hp`, `flintlock_max_hp` | [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) `_apply_damage`; [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `apply_item_bonuses()` | All 4 threshold/scale parameters are data-driven inside `item_data.json`. |
| **Mana Leech** | `mana_burn_flat`, `mana_burn_flat_dmg_per` | [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) `_apply_damage`; [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `take_mana_burn()` | Edit mana burn & % bonus dmg directly in `item_data.json`. |
| **Mana Essence** | `mana_refund_per` (`0.36`) | [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py) `_apply_damage`; [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) `queue_mana_essence()` | `0.20` non-hero efficiency in `heroes.py`; `%` refunded in `item_data.json`. |

---

## 5. Campaign Upgrades & Item Forge

- Config file: [campaign_upgrades_config.json](file:///d:/Game/HERO%20FIGHTING/campaign_upgrades_config.json) (reloaded via `campaign_level_data.reload_registries()`).
- Engine & UI: [campaign_upgrades.py](file:///d:/Game/HERO%20FIGHTING/campaign_upgrades.py).
- **7 Hero Upgrade Stats**: `max_hp`, `attack_dmg`, `spell_power`, `mana_regen`, `speed_as`, `defense`, `special_cdr`. Edit `label`, `short_desc`, `max_rank`, or per-point `effects` right in JSON!
- **Cumulative Points per Level**: Every level defines `hero_upgrade_points_gain` and `item_upgrade_points_gain` (`campaign_level_data.compute_cumulative_upgrade_points()`). Jumping to Level `L` (even with `Unlock All Levels = True`) sums all gains from levels `<= L`.
- **Item Forge Rules (`item_forge`)**:
  - `bonus_scale_per_rank`: default `0.18` (+18% per rank).
  - `drawback_types`: `["dmg_increase_per", "health_cost_per"]` — drawbacks are NEVER amplified when upgrading an item (and negative values like Tough Stone's `-0.10` `move_speed_per` or Corrupted Booster's `-0.12` `hp_per` stay unchanged).
  - `non_scaling_types`: `["immortality", "spawn_flame", "disable_guard"]` — boolean trigger flags remain `1`.
- **Campaign UI Layout Bounds (`1280x720`)**:
  - Hero Select Upgrades Panel: `HERO_SELECT_UPGRADE_PANEL_RECT = Rect(572, 148, 684, 318)`
  - Hero Select Dynamic Slots Tray (1–10 slots): `HERO_SELECT_SLOT_TRAY_RECT = Rect(136, 584, 408, 128)`
  - In-Game HUD Equipped Items (1–10 slots): `INGAME_ITEM_HUD_BOUNDS = Rect(130, 14, 254, 102)`
  - Campaign HP & Mana HUD bars auto-scale inside `215px` (`player.py::player_status()`) so high Campaign upgrade HP/Mana never overlaps the center Boss HP Bar.

---

## 6. Campaign Progression & Unlocking

- Managed by [campaign_progress.py](file:///d:/Game/HERO%20FIGHTING/campaign_progress.py) and persisted in `campaign_progress.json` per user profile (`"__guest__"` when offline).
- When `global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS = True`, all levels are immediately playable.
- When `False`, only Level 1 starts unlocked; clearing Level `N` on any difficulty (Easy=1★, Normal=2★, Hard=3★) unlocks Level `N+1` and saves earned stars + last Hero/Item upgrade allocations.

---

## 7. Campaign Levels, Wide Parallax Arenas & Platforms

Levels live in `campaign_levels/level_<N>.json` (plus built-in Level 1 & 2 templates in [campaign_level_data.py](file:///d:/Game/HERO%20FIGHTING/campaign_level_data.py) and [wave_manager.py](file:///d:/Game/HERO%20FIGHTING/wave_manager.py)).

Key per-level JSON fields:
- `arena_width` (`1280..4096`): Setting `> 1280` activates the smooth scrolling camera, multi-layer/panoramic parallax backdrop, and offscreen enemy edge indicators (`< N` / `M >`) in [campaign.py](file:///d:/Game/HERO%20FIGHTING/campaign.py).
- `parallax_speed` (`0.0..1.0`): Horizontal parallax speed multiplier for single-layer backgrounds on wide arenas.
- `max_item_slots` (`1..10`) & `max_ability_items` (`0..10`): Controls equipped slot capacity for that stage.
- `hero_upgrade_points_gain`, `item_upgrade_points_gain`, `max_item_upgrade_rank`: Controls upgrade point progression & forge rank cap.
- `hero_stat_bonuses`: Optional stage-specific hero flat/% modifiers applied cleanly in `apply_campaign_hero_upgrades()`.
- `level_enemy_mults`: `{"hp": 1.0, "dmg": 1.0, "speed": 1.0}` applied multiplicatively across all enemies in that level.
- `platforms[]`: Uses all [arena_platform.py](file:///d:/Game/HERO%20FIGHTING/arena_platform.py) types (`pass_through`, `solid`, `moving`, `breakable`, `bouncy`, `slippery`).
- **Difficulty Tiers (`wave_manager.py`)**:
  - `EASY`: `0.70x` count, `0.85x` HP, `0.85x` DMG, `0.95x` speed
  - `NORMAL`: `1.00x` baseline
  - `HARD`: `1.50x` count, `1.20x` HP, `1.15x` DMG, `1.05x` speed

---

## 8. Enemies, Fixed Abilities & Backgrounds (Dynamic Registries)

- **Enemies** — [campaign_enemies.json](file:///d:/Game/HERO%20FIGHTING/campaign_enemies.json) & [enemy.py](file:///d:/Game/HERO%20FIGHTING/enemy.py):
  - Supports both folder frame sequences and grid spritesheets (`mode: "sheet"` with `cols`, `rows`), `faces_left` auto-mirroring (used by `DemonSlimeBoss`), `tint_rgb` palette variants, `sprite_scale`, `feet_offset`, 6 `ai_profile` behaviors (`chase_melee`, `ranged_kite`, `flank_dash`, `shield_tank`, `healer_support`, `boss_multiphase` with Phase 2 enrage `<= 50%` HP), `default_abilities`, plus per-spawn overrides (`scale`, `custom_name`, `is_boss`, `stat_overrides`).
  - Call `enemy.reload_enemy_registry()` to refresh classes after editing `campaign_enemies.json`.
- **Enemy Abilities** — [campaign_abilities.json](file:///d:/Game/HERO%20FIGHTING/campaign_abilities.json) & [enemy_abilities.py](file:///d:/Game/HERO%20FIGHTING/enemy_abilities.py):
  - 11 built-in modular abilities across kinds: `ground_slow`, `ground_root`, `ground_slam`, `projectile`, `dash_strike`, `shield_guard`, `ally_heal`, `summon_minions`.
- **Backgrounds** — [campaign_backgrounds.json](file:///d:/Game/HERO%20FIGHTING/campaign_backgrounds.json) & [campaign_bg.py](file:///d:/Game/HERO%20FIGHTING/campaign_bg.py):
  - 70 unique verified backgrounds across 5 lazy-loaded LRU-cached modes: `animate_bg`, `frames`, `gif`, `static`, `parallax`.

---

## 9. Campaign Level Editor Pro Studio (`campaign_level_editor.py` & `campaign_editor_dialogs.py`)

Run `python campaign_level_editor.py` to launch the standalone visual editor (`pygame`-free GUI process). For a complete step-by-step walkthrough, see [LEVEL_EDITOR_TUTORIAL.md](file:///d:/Game/HERO%20FIGHTING/docs/LEVEL_EDITOR_TUTORIAL.md). New in Phase 3:

- **Hover Tooltips (`ToolTip` / `attach_tooltip`)**: Every toolbar action, tool mode, layout helper, template menu, wave control, and inspector override displays contextual tooltips with hotkey hints.
- **40-Stage Campaign Browser (`Campaign (40)` button)**: Visual `5×4` stage browser across **Page 1 (Levels 1–20)** and **Page 2 (Levels 21–40)**; supports loading any slot, saving the open level directly into a numbered slot (`campaign_levels/level_<N>.json`), creating blank slots, or deleting slot files.
- **Live Registry Studio (`Registries` button / `Studio` next to Background)**: Built-in 4-tab JSON editor for **Enemies** (`campaign_enemies.json`), **Abilities** (`campaign_abilities.json`), **Backgrounds** (`campaign_backgrounds.json`), and **Upgrades Config** (`campaign_upgrades_config.json`) — saving immediately reloads `campaign_level_data` catalogs, canvas artwork caches, and the searchable Enemy Palette.
- **Arena Layout Templates (`Templates ▾`)**: One-click arena presets (`flat_duel`, `tiered_stone`, `symmetrical_towers`, `moving_bridge`, `bouncy_sky`, `wide_gauntlet`).
- **Wide-Arena Pan/Zoom & 1280px Camera Frame**:
  - Edit battlefields from `1280px` up to `4096px` wide (`1280` / `1920` / `2560` quick buttons or spinbox in **Level** tab).
  - Toggle `Cam` to preview the `1280×720` in-game initial viewport centered on the Hero Spawn, with `1280px` sector guides.
  - Mouse wheel zooms (`Ctrl+Wheel` horizontal pan, `Shift+Wheel` vertical pan, Middle-mouse drag pans anywhere, `Fit` resets zoom/pan, horizontal scrollbar navigates wide arenas).
- **Enemy Inspector Overrides (Phase 1)**: Set `Custom Name`, `Sprite Scale`, `AI Profile` (`AI_PROFILES`), multi-select `Abilities...` picker (`AbilityPickerDialog`), and `Boss (Top HP Bar)` toggle per enemy spawn.
- **Level Tab Progression Controls (Phase 2)**: Configure `arena_width`, `parallax_speed`, `max_item_slots` (`1–10`), `max_ability_items` (`0–10`), `hero_upgrade_points_gain`, `item_upgrade_points_gain`, `max_item_upgrade_rank`, cumulative point preview across `1..id`, and `level_enemy_mults` (`hp`, `damage`, `speed`).
- **Outliner & Wave Threat Graph**: Hierarchical **Outliner** tab to locate and focus Hero Spawn, Platforms, Waves, and Enemies; **Wave** tab threat bar graph showing relative effective HP & enemy volume per wave (`W1`, `W2`, ...).
- **Shortcuts (`?` / `F1`)**: Full interactive hotkey & mouse gesture reference (`HelpShortcutsDialog`).

---

## 10. 40-Stage Campaign Structure & Generator (`campaign_levels/` & `tools/generate_campaign_levels.py`)

All 40 stages live as editable JSON files (`campaign_levels/level_1.json` .. `level_40.json`) across **2 pages × 20 levels**:

- **Page 1 (Levels 1–20)**:
  - **Act I (L1–10)**: Introductory plains/forests (`L1–L4`), Mini-Boss **Vanguard Kael** (`L5`), Moving/Parallax mechanics (`L6–L9`, including `mossy_parallax` multi-layer backdrop on `L7`), culminating in Act I Boss **Swamp Sovereign** (`L10`, `DemonSlimeBoss`).
  - **Act II (L11–20)**: Elemental casters & wide canyons (`L11–L19`), Mini-Boss **Pyre Warden** (`L15`, `CinderJuggernaut`), ending with Page 1 Final Boss **Infernal Overlord** (`L20`, `DemonSlimeBoss`).
- **Page 2 (Levels 21–40)**:
  - **Act III (L21–30)**: Neon/Cyber & Pixel Horizon arenas (`L21–L29`), Mini-Boss **Zero-Frame Spectre** (`L25`, `NeonPhantom`), ending with Act III Boss **Citadel Harbinger** (`L30`, `VoidReaver`).
  - **Act IV (L31–40)**: High-intensity wide gauntlets (`L31–L39`, up to `2880 px` wide on `L38` & `L40`), Mini-Boss **Abyssal Behemoth** (`L35`) and **Void Echo** (`L39`), culminating in the **Grand Campaign Finale (`L40`: Throne of the Eclipse)** with Twin Apex Bosses (**Eclipse Colossus** + **Eternal Sovereign**).

### Progression Milestones
| Level | Max Slots | Max Ability | Max Forge Rank | Cumulative Pts (Hero / Item) | Level Mults (`hp` / `dmg` / `speed`) |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **L1** | 4 | 2 | 3 | 0 / 0 | `1.00 / 1.00 / 1.00` |
| **L2** | 4 | 2 | 3 | 1 / 1 | `1.00 / 1.00 / 1.00` |
| **L10 (Boss)** | 5 | 2 | 4 | 10 / 10 | `1.35 / 1.18 / 1.05` |
| **L20 (Boss)** | 7 | 3 | 6 | 23 / 23 | `1.85 / 1.42 / 1.12` |
| **L30 (Boss)** | 9 | 4 | 8 | 45 / 45 | `2.70 / 1.78 / 1.20` |
| **L36–39** | 10 | 5 | 10 | 58..64 | `3.60..4.05` / `2.12..2.29` / `1.26..1.29` |
| **L40 (Finale)** | 10 | 5 | 10 | 68 / 68 | `4.20 / 2.35 / 1.30` |

- Each of the 40 stages uses a **unique background** from [campaign_backgrounds.json](file:///d:/Game/HERO%20FIGHTING/campaign_backgrounds.json).
- Re-run `python tools/generate_campaign_levels.py` ([generate_campaign_levels.py](file:///d:/Game/HERO%20FIGHTING/tools/generate_campaign_levels.py)) anytime to regenerate defaults cleanly, or edit individual stages in [campaign_level_editor.py](file:///d:/Game/HERO%20FIGHTING/campaign_level_editor.py).

---

## 11. Living Update Log

- **Phase 1**: Added 15 dynamic enemies (`campaign_enemies.json`), 11 modular enemy abilities (`campaign_abilities.json`), 70 backgrounds (`campaign_backgrounds.json`), spritesheet/facing/tint support (`enemy.py`, `enemy_abilities.py`), and imported slash/FX/platform/background packs.
- **Phase 2**: Added progressive campaign unlocking + `campaign_progress.py` + Settings `"Unlock All Levels"` toggle (`global_vars.CAMPAIGN_UNLOCK_ALL_LEVELS`); cumulative Hero Stats (7 stats) & Item Forge upgrades (`campaign_upgrades_config.json`, `campaign_upgrades.py`); zero-overlap dynamic item trays (1–10 slots) & Campaign bar scaling; lazy LRU background manager (`campaign_bg.py`) + wide scrolling parallax arenas & offscreen enemy edge indicators (`campaign.py`, `wave_manager.py`).
- **Phase 3**: Upgraded `campaign_level_editor.py` + added `campaign_editor_dialogs.py` with hover tooltips, 40-Stage Campaign Browser, 4-tab live Registry Studio, 6 Arena Templates, wide-arena zoom/pan & `1280×720` camera preview frame, searchable enemy palette, Phase 1 enemy/AI/ability overrides, Phase 2 progression/wide-arena Level controls, Scene Outliner, Wave Threat Graph, and `F1` Shortcuts guide.
- **Phase 4**: Added `tools/generate_campaign_levels.py` and generated all 40 balanced, unique-background stages in `campaign_levels/` (2 pages × 20), updated `test_08` baseline UI pagination checks for 40 levels, fixed `level_enemy_mults["dmg"]` editor key sync, and created `docs/LEVEL_EDITOR_TUTORIAL.md`.
