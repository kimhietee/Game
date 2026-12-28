# HERO FIGHTING — Project Roadmap

This document tracks the current baseline state and prioritized next milestones from **`v1.0-baseline`**.

---

## Completed in `v1.0-baseline`
- **Core Stability**: Renamed `platform.py` to `arena_platform.py`, cached keybinds (`key.py`), fixed LAN tick constants and pause/docstring warnings (`gameloop.py`, `player.py`).
- **Dota 2 UI & Tooltips**: Cached `DisplaySkillInfo` bubbles, upgraded `Item` hover tooltips (select screen & in-game HUD), completed all 99 hero skill tooltips, and unified `HERO_DISPLAY_DATA` across all 9 heroes.
- **Mouse Skill Casting**: Clickable Skills 1–4 / Special (rising edge) and holdable Basic Attack across Single Player, Campaign, Local PvP, and LAN with hover/press HUD borders.
- **Hero Architecture Standardization**: Brought all 9 hero modules to the `Fire_Wizard` / `Phantom_Assassin` layout with `resource_path()` everywhere.
- **Platform Physics Hardening**: Verified landing, moving carry, edge walk-off, sprite/hitbox alignment (`Phantom_Assassin`, `Chthulu`), and `Enemy` slippery-platform speed handling across all 9 heroes.
- **Dynamic Summon System**: Built config-driven `SummonConfig` / `Summon` / `SummonManager`, `summons/skeleton.py`, Campaign & PvP loop integration, and `docs/SUMMON_ARCHITECTURE.md`.
- **Automated Regression Suite**: Added headless `tests/test_v1_baseline.py` (`Ran 7 tests ... OK`) and Git baseline workflow (`docs/GIT_AND_WORKFLOW.md`).

---

## Next Milestones (Prioritized)

### 1. New Summoner Hero (High Priority)
- **Goal**: Ship the first dedicated hero built on `SummonConfig` + `SummonManager` (`docs/SUMMON_ARCHITECTURE.md`).
- **Scope**:
  - Implement hero class under `hero_codes/` using standardized `HERO_DISPLAY_DATA`, `setup_skill_icon_rects`, and complete 11 Dota 2 skill tooltips.
  - Define unique summon unit(s) under `summons/` (e.g., melee blocker, ranged kiting caster, or guard turret) leveraging `inherit_owner_stats`, `abilities`, and `grants_owner_special_ratio`.
  - Add extendible tests to `tests/test_v1_baseline.py`.

### 2. Campaign Mode Level 3+ & Encounter Polish
- **Goal**: Expand `wave_manager.py` and `campaign.py` beyond Levels 1–2 and playtest difficulty curves manually in real SDL windows.
- **Difficulty Baseline & Level Select Contract** (see [`docs/CAMPAIGN_DESIGN.md`](docs/CAMPAIGN_DESIGN.md)):
  - **Normal (`2★`, `1.00×`) is the baseline for all levels**: **Easy (`1★`) = 30% easier (`0.70×`)**, **Hard (`3★`) = 50% harder (`1.50×`)** (e.g., `20` base enemies -> Easy `14`, Normal `20`, Hard `30`).
  - **Pagination & Boss Cadence**: `20` level boxes per page (`5×4` pixel-art grid); every `20th` level (`20, 40, ...`) is a **Boss** level; bottom-right Next (`▶`) advances to the next page.
- **Scope**:
  - Add Level 3+ wave compositions, platform layouts (including breakable/bouncy/moving mixes), and unique boss abilities/summons using `SummonManager.spawn(..., owner=boss)`.
  - Audit Campaign reward pacing and end-of-level transitions.

### 3. LAN P2 Skill Visual Sync & Summon Serialization (`Implemented on prototype/v1.1-all-in-one` — Pending Playtest)
- **Completed in Prototype**:
  - Audited and fixed transport framing/locks (`network.py`, `net_server.py`, `net_client.py`), lossless `skill_event` replay across all 9 heroes (`consume_skill_events_for_p2`), relative timers, 6-slot interpolation, P2 `Attack_Display`/item host-authority guards, `reset_all()`/pause/rematch/win-attribution fixes, and `serialize_summon()` / `apply_summons_state()` replication.
  - Verified headless over real TCP loopback via [`tests/test_lan_sync.py`](tests/test_lan_sync.py) (`6/6 OK`) and [`tests/test_v1_baseline.py`](tests/test_v1_baseline.py) (`7/7 OK`).
- **Remaining**:
  - Live manual 2-machine/2-window LAN playtest before merging `prototype/v1.1-all-in-one` into `master`.

### 4. Display Settings (Windowed / Fullscreen Toggle)
- **Goal**: Let players toggle fullscreen, borderless, or windowed modes (`720p` / scaled) cleanly from the settings menu without restarting manually.
- **Scope**:
  - Centralize display flags in `global_vars.py`, persist user preference in SQLite/JSON settings, and verify mouse skill coordinates under scaled/windowed layouts.

### 5. Audio Mixing & UI/HUD Polish
- **Goal**: Balance SFX/BGM volume controls, fill any missing skill SFX, and polish button/tooltip spacing across 16:9 resolutions.

---

## Orchestration Guide (How to Delegate Next Tasks)
- **Inside a Single Conversation (Subagents)**: Best when multiple isolated modules follow one proven template (e.g., refactoring several heroes in parallel, or running independent research + test updates).
- **Separate Standalone Sidebar Chats**: Best for distinct feature domains that need deep focus and clean context windows:
  - *Chat A*: **New Summoner Hero** (reads `docs/SUMMON_ARCHITECTURE.md`, `hero_codes/fire_wizard.py`, `summon.py`).
  - *Chat B*: **Campaign Level 3+ & Boss AI** (reads `wave_manager.py`, `campaign.py`, `enemy.py`, `arena_platform.py`).
  - *Chat C*: **LAN P2 Sync & Summon Replication** (reads `gameloop.py`, `docs/serialize_hero_guide.md`, `summon.py`).
- Follow [`docs/CONVENTIONS.md`](docs/CONVENTIONS.md) for all new file, symbol, and asset names (and check its Legacy Name Map before touching older asset paths).
- Before merging any branch from any chat back into `master`, run `tests/test_v1_baseline.py` headless and verify 0 failures (see `docs/GIT_AND_WORKFLOW.md`).
