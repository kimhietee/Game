# Changelog

All notable changes in **HERO FIGHTING** since `v0.9-pre-baseline`.

## [prototype/v1.1-all-in-one] — LAN Sync, P2 Hero Visuals & Stability

### Transport & Server Stability
- Bounded frame size (`MAX_MSG_BYTES`) and defensive UTF-8/JSON decoding in `network.py`.
- Added per-socket send locks (`client_send_locks`, `_safe_send_sock`, `_relay_to_others`), server-side `TCP_NODELAY`, locked `lobby`/`cube_states` access, opponent-only input relays, one-time `winner_declared` broadcast per match, dynamic UDP room names, and full disconnect cleanup in `net_server.py`.
- Added `_send_lock` + `_safe_send` across all `NetClient` send methods, 5s connect timeout, 6-slot snapshot history deque (`_state_history`), context-carrying `send_skill_event`, and `reset_match_state()` in `net_client.py`.

### Authoritative Input, Lossless Skill Replay & P2 Visuals (All 9 Heroes)
- Wired `Player.reset_skill_cooldown()` and `emit_skill_events_for_host()` to emit lossless `skill_event` packets (`1..5` + `6` special activation), replayed via `consume_skill_events_for_p2()` across all 9 heroes (`Fire_Wizard`, `Wanderer_Magician`, `Fire_Knight`, `Wind_Hashashin`, `Water_Princess`, `Forest_Ranger`, `Yurei`, `Chthulu`, `Phantom_Assassin`).
- Switched P1 host remote `hero2` input to level-triggered (matching own hero controls) and bypassed P2 `hero1.inputs()` so state/skill events never fight local input.
- Replaced raw host clock deadlines with relative countdown serialization (`immortality_remaining_ms`, `invisible_remaining_ms`, `casting_invisible`, `flying_remaining_ms`, `atk_hasted`/`atk_haste_remaining_ms`, `basic_cd_remaining_ms`, `items_cd`) in `gameloop.py` and `serialize_hero_guide.md`.
- Updated `apply_hero_game_state()` to sync `special_active` (with 300ms local guard), keep sustained airborne stuns pinned, and reset `Water_Princess` `player_atk1_2nd_index` + reconcile `_reconcile_p2_attack_flag` across 6 hero animation overrides.
- Guarded `trigger_dash()`, `Attack_Display.update()` (`heal_enemy`, `consume_mana`, `stun`, `stop_movement`), and `Player.item_activation()` against P2 authority drift, removed duplicate `temp_hp_increase` logic, and added P2 absorbed `temp_hp` damage popups and 6-slot `interp_xy()` bracketing + post-update pinning.

### LAN Summon Sync, Lobby, Rematch & Pause Hygiene
- Added `SUMMON_REGISTRY` (`register_summon_class`, `get_summon_class`), `net_id` / `_net_attack_seq`, mirror attack visuals, and P2 mirror mode in `summon.py` and `summons/skeleton.py`, synced via `serialize_summon()` and `apply_summons_state()`.
- Fixed LAN random hero pick desync (`random_pick_p1`/`p2`), restored opponent HUD portraits (`M1`), isolated `LAN_PAUSE_OPEN` input blocking, fixed self-quit returning `"opponent_left"`, corrected P2 win/loss DB attribution in `battle_end()`, added P2 cube SFX/popups, and expanded `reset_all()` across hero-specific states.

### Verification
- Added real TCP loopback LAN suite `tests/test_lan_sync.py` (`Ran 6 tests in 185.933s — OK`) alongside `tests/test_v1_baseline.py` (`Ran 7 tests in 128.069s — OK`).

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
