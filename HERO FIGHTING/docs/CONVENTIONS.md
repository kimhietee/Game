# HERO FIGHTING — Naming & Project Structure Conventions

This guide defines the naming rules for all **new** code and assets, plus a **Legacy Name Map** so existing files, classes, and asset folders are never confusing.

---

## 1. Rules for All New Code & Assets

| Category | Convention | Examples |
|---|---|---|
| **Python modules & folders** | `lowercase_snake_case` | `wave_manager.py`, `arena_platform.py`, `campaign.py` |
| **Classes** | `PascalCase` (no underscores) | `CampaignLevelTile`, `SummonManager`, `InfoTooltip` |
| **Functions, methods, variables** | `lowercase_snake_case` (descriptive) | `custom_size`, `grid_x_offset`, `get_level_stars()` |
| **Constants & global flags** | `UPPER_SNAKE_CASE` | `DEFAULT_GRAVITY`, `CAMPAIGN_LEVELS_PER_PAGE`, `DEBUG_HITBOX_AND_DISTANCE` |
| **New asset folders & files** | `lowercase_snake_case`, **no spaces** | `assets/attacks/necromancer/`, `assets/ui/btn_next.png` |
| **Documentation & guides** | Place inside `docs/` | `docs/CAMPAIGN_DESIGN.md`, `docs/SUMMON_ARCHITECTURE.md` |
| **Automated tests** | Place inside `tests/` | `tests/test_v1_baseline.py`, `tests/test_lan_sync.py` |

**Why no spaces / consistent lowercase for new assets?**
Windows (NTFS) ignores casing, so `CIty/` vs `city/` works locally—but Linux, macOS, Android, and iOS are case-sensitive. Matching asset folder names directly to hero/feature `snake_case` names also removes lookup guesswork.

---

## 2. Project Directory Map

| Path | Responsibility |
|---|---|
| `gameloop.py` | Main entry point (`main_menu()` title screen, `menu()` hub, match loops, LAN sync, menus) |
| `global_vars.py` | Shared screen dimensions (`1280×720`), constants, cached fonts, global flags |
| `player.py` | Base `Player` class (physics, inputs, status effects, HUD bars, items, tooltips) |
| `heroes.py` | Shared combat & lobby systems (`Attacks`, `Attack_Display`, `Item`, `PlayerSelector`, `InfoTooltip`, hero/item/map selection, LAN lobby) |
| `hero_codes/` | Individual hero classes (one `snake_case.py` file per hero) |
| `summon.py` & `summons/` | `SummonConfig`, `Summon`, `SummonManager`, and concrete summon subclasses |
| `campaign.py` & `wave_manager.py` | Campaign Level Select UI, hero/difficulty select, combat loop, wave & level definitions |
| `enemy.py` & `arena_platform.py` | Campaign enemy classes & solid/pass-through/moving arena platforms |
| `button.py` & `text_input_field.py` | Shared UI widgets (`ImageButton`, `RectButton`, `ModalObject`, `DisplaySkillInfo`, `create_title`, `TextInputField`) |
| `dev_mode.py` | Developer Mode testing hotkeys (`F1`–`F12`, `BACKSPACE`), hoverable in-game `DEV [?]` guide HUD, and Settings tooltip |
| `loader.py` & `key.py` | SQLite user/stats database (`database/game.db`) and per-user keybind persistence (`key_settings/`) |
| `network.py`, `net_client.py`, `net_server.py` | TCP/UDP LAN transport, room discovery, host server |
| `sprite_loader.py` & `Animate_BG.py` | Spritesheet slicing and animated background playback |
| `docs/` | Architecture guides, lore, workflow rules, and design contracts |
| `tests/` | Automated headless regression & LAN loopback test suites |

---

## 3. Legacy Name Map (Quick Reference — Do Not Break)

These historical names are kept for backwards compatibility across branches and assets:

### Hero Code ↔ Asset Folder Mappings
| Hero Class (`hero_codes/`) | Attack Assets Folder | Profile / Icon Quirks |
|---|---|---|
| `Yurei` (`hero_codes/yurei.py`) | `assets/attacks/Onre/` | Profile icon: `assets/skill icons/onre/Yuriei.jpg` |
| `Chthulu` (`hero_codes/chthulu.py`) | `assets/attacks/soul destroyer/` | Old internal name was *Soul Destroyer* |
| `Wind_Hashashin` (`hero_codes/wind_hashashin.py`) | `assets/attacks/wind hasashin/` | Folder omits the second `h` |

### Code & Module Quirks
| Legacy Name | What It Actually Is | Preferred Modern Name / Usage |
|---|---|---|
| `import heroes as main` | `heroes.py` (attacks, items, selectors, lobby) | `gameloop.py` is the actual entry point |
| `loader.py` | SQLite DB (`database/game.db`) + JSON helpers | Not an image loader (images use `sprite_loader.py`) |
| `gameloop.main_menu()` | Title / Splash screen (`PLAY` button) | Entry screen before `menu()` |
| `gameloop.menu()` | Main Hub (Campaign, Single Player, Multiplayer, Settings, etc.) | Core mode-selection menu |
| `ImageButton(..., fku=True, scale_val=(w, h))` | Exact `(w, h)` button resizing | Prefer `ImageButton(..., custom_size=(w, h))` (`fku`/`scale_val` kept as aliases) |
| `ImageBro` (`heroes.py`) | Flexible hover tooltip box | Prefer `InfoTooltip` (`ImageBro` kept as alias) |
| `hitboxanddistance` (`global_vars.py`) | Debug toggle for `SHOW_HITBOX` & `DRAW_DISTANCE` | Prefer `DEBUG_HITBOX_AND_DISTANCE` (`hitboxanddistance` kept as alias) |
| `button.create_title()` | Single source of truth for title rendering | Re-exported by `heroes.py` (duplicate removed) |
| `global_vars.load_font()` | Single source of truth for dynamic font loading | Re-exported by `gameloop.py` (duplicate removed) |
