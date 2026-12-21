# Changelog

All notable changes in **HERO FIGHTING** since `v0.9-pre-baseline`.

## [v1.0-baseline] — Clean Architectural & Gameplay Baseline

### Core Stability & Performance
- Renamed `platform.py` to `arena_platform.py` (`campaign.py` updated) so Python's stdlib `platform` module is no longer shadowed.
- Added in-memory keybind caching (`_KEYBINDS_CACHE`, `invalidate_cache()`, shallow-copy returns in `read_settings()`) in `key.py` to avoid per-frame file reads.
- Cleaned up `gameloop.py` (`NET_STATE_TICK_MS = 1000 / NET_STATE_TICK_HZ`, removed dead `apply_hero_state()` loop and unused `is_paused` globals/handlers).
- Fixed escape-sequence `SyntaxWarning`s across docstrings and key labels in `player.py`.

### Dota 2-Style Tooltips, Items & Unified Display Cache
- Upgraded `DisplaySkillInfo` in `button.py` with background/icon caching (`_BG_CACHE`, `_ICON_CACHE`), `'gold'`/`'yellow'`/`'gray'` palette support, `@@` paragraph spacer handling, and `set_pos()` repositioning without rebuilding surfaces.
- Added `Attacks` tooltip caching (`info_bubble`, `_tooltip_cache_key`), dynamic Basic Attack stats (`Damage`, `Attack Speed`, `Cooldown`), and `Special Cost` display in `heroes.py`.
- Upgraded `Item` tooltips (`Item.update()`, `Item.generate_tooltip_stats()`, cached `DisplaySkillInfo`) and added in-game HUD item hover (`ingame_rect`) in `gameloop.py` and `campaign.py`.
- Unified `HERO_DISPLAY_DATA` across all 9 hero classes as the single source of truth for `build_hero_display_cache()`, fixing stat drift (`Chthulu`, `Fire_Knight`, etc.) and hover typos (`Phantom Assassin`, `Iaido Casualty`).

### Mouse-Click Skill Casting & HUD Feedback
- Added `Player.can_accept_mouse_skills()` and `Player.get_mouse_skill_inputs()` in `player.py` supporting rising-edge Skills 1–4 and Special plus holdable Basic Attack.
- Added per-frame `global_vars.FRAME_COUNTER` input caching so LAN input sync (`gameloop.py`) and local `Player.inputs()` never drop a rising-edge click.
- Blocked clicks automatically when paused, dead, summoned (`is_summon`), or controlled by bot AI (`SINGLE_MODE_ACTIVE`, `HERO1_BOT`).
- Added subtle hover borders and cached press flash overlays in `Attacks.draw_skill_icon()`.

### Hero Codebase Standardization (All 9 Heroes)
- Standardized all 7 legacy heroes (`water_princess.py`, `yurei.py`, `chthulu.py`, `fire_knight.py`, `wind_hashashin.py`, `forest_ranger.py`, `wanderer_magician.py`) alongside `fire_wizard.py` and `phantom_assassin.py`:
  - Consistent `HERO_DISPLAY_DATA`, `setup_skill_icon_rects`, and complete Dota 2 tooltips across all 99 base + special skill slots (`11` per hero).
  - Replaced all raw `pygame.image.load(...)` asset calls inside `hero_codes/*.py` with `resource_path(...)`.
  - Fixed hero-specific bugs (`Water Princess` `sound_3` reference, `Wind Hashashin` Special 2nd lookup, `Forest Ranger` typo & platform-aware arrow Y spawns) while preserving every unique mechanic.

### Platform Physics Hardening
- Updated `Platform.check_landing()` in `arena_platform.py` to track `_prev_y_pos`, preventing upward jump snapping on both solid and pass-through/one-way platforms.
- Hardened `Player.update()` moving-platform latching (carries `delta_x`, snaps without falling flicker) and walking-off-edge gravity activation.
- Overrode `_sync_rect_to_pos()` in `phantom_assassin.py` and `chthulu.py` so padded sprite feet (`108` px / `28` px) and hitboxes align consistently on ground and elevated platforms.
- Updated `Platform.apply_effects()` and `Enemy` (`enemy.py`) so `default_speed` is tracked, active slows are preserved on slippery platforms, and leaving slippery platforms restores base speed cleanly without cumulative drift.

### Extensible Summon Architecture
- Documented the complete design contract in `docs/SUMMON_ARCHITECTURE.md`.
- Implemented `SummonConfig` (with `inherit_owner_stats`, `status_immunities`, `extra_attrs`, and lifecycle `hooks`), `Summon(Player)`, `SummonManager`, and `summons/skeleton.py` reference summon.
- Integrated `SummonManager` (`update`, `draw`, `shift_timers`, `clear`) into `gameloop.py` and `campaign.py`.
- Added modular AI modes (`chase_melee`, `kiting_ranged`, `guard_owner`, `stationary_turret`), pause-safe timers, active caps, and victory exclusion (`counts_for_victory = False`, `winner = None`).

### Verification & Documentation
- Added headless 7-part verification suite `tests/test_v1_baseline.py` covering stdlib `platform` safety, zero `SyntaxWarning` compilation, all 9 heroes + 99 tooltips + items + bots, mouse skill casting, platform physics across all 9 heroes & platform types, summon lifecycle/AI, keybind caching, and Campaign wave builders (`Ran 7 tests in 113.490s — OK`).
- Added `PROJECT_ROADMAP.md` and `docs/GIT_AND_WORKFLOW.md`.
