# Campaign Mode Design & Difficulty Contract (`HERO FIGHTING`)

This document is the authoritative reference for Campaign Mode UI layout, pagination, boss cadence, and difficulty scaling—written so both developers and task-manager/feature chats stay aligned when adding Level 3+ or difficulty selectors.

---

## 1. Difficulty Scaling Rule (**Normal = Baseline for All Levels**)

**Core rule:** **Normal** (`2 Stars`, `1.00×`) is the baseline for **every** campaign level. All level definitions and wave enemy counts in [`wave_manager.py`](../wave_manager.py) (`_build_level_waves` and `CAMPAIGN_LEVELS`) describe the **Normal** baseline.

| Tier | Stars | Multiplier | Change vs Normal | Example (`Base = 20` enemies) |
|---|---:|---:|---:|---:|
| **Easy** | 1 Star (`★`) | `0.70×` | **30% easier** (`-30%`) | **14 enemies** |
| **Normal** *(Baseline)* | 2 Stars (`★★`) | `1.00×` | **Base** (`100%`) | **20 enemies** |
| **Hard** | 3 Stars (`★★★`) | `1.50×` | **50% harder** (`+50%`) | **30 enemies** |

Current levels in `wave_manager.py`:

| Level | Stage | Base Rating | Easy (`-30%`) | Normal (`Base`) | Hard (`+50%`) |
|---|---|---|---:|---:|---:|
| Level 1 | Waterfall Plains | Normal (`2★`) | 18 enemies | **25 enemies** | 38 enemies |
| Level 2 | Dark Forest | Hard (`3★`) | 23 enemies | **33 enemies** | 50 enemies |

- Helper contract in `wave_manager.py`:
  - `CAMPAIGN_DIFFICULTY_TIERS`: canonical `(key, label, stars, mult, modifier, color)` table.
  - `get_level_base_enemy_count(level)` -> Normal baseline enemy count.
  - `get_level_difficulty_enemy_counts(base_count)` -> computes Easy / Normal / Hard counts using round-half-up (`max(1, int(base_count * mult + 0.5))`).

---

## 2. Level Select Grid, Pagination & Boss Cadence

Implemented in [`campaign.py`](../campaign.py) (`CampaignLevelSelectView`, `CampaignLevelTile`, `CampaignLevelTooltip`):

- **5×4 Grid (`20` levels per page):** `CAMPAIGN_LEVELS_PER_PAGE = 20` (`GRID_COLS = 5`, `GRID_ROWS = 4`).
- **20th Level = Boss Stage:** `CAMPAIGN_BOSS_INTERVAL = 20`. Every 20th level (`20, 40, ...`)—or any entry with `'is_boss': True`—renders with a crimson-gold Boss border accent and `BOSS` badge, and `[BOSS]` tag in the tooltip.
- **Pagination (`▶` / `◀`):** After Level `20`, clicking the bottom-right **Next** (`▶`) button advances to Page 2 (`Levels 21–40`), and **Prev** (`◀`) returns to the previous page (`Arrow Right` / `Arrow Left` keyboard shortcuts are also supported).
- **Per-Tile Layout:**
  - **Top:** `1–3` difficulty rating stars (`Star.png`) centered above the tile box.
  - **Center:** Numbered square tile (`assets/UI/more/{id}.png` for `1.png`, `2.png`, etc., or auto-generated matching gold-numbered `52×52` frame scaled cleanly for `3+`).
  - **Bottom:** Name plaque (`assets/UI/more/Button BG shadow.png` 9-sliced to `188×30`) displaying `short_name` in `slkscr.ttf`.
- **Hover Tooltip (`CampaignLevelTooltip`):**
  - Renders over a dark/gold 9-sliced `assets/UI/buttons/Button BG.png` panel showing stage title, environment & wave count, base enemy count + per-wave split, **Star Difficulty** rating, the *"Normal is the baseline for all levels"* note, real `Star.png` icons alongside **Easy / Normal / Hard** enemy counts, and stage highlights.

---

## 3. UI Assets Used

| Role | Asset Path | Notes |
|---|---|---|
| Top-left Menu button | `assets/UI/more/BTN MENU.png` | Existing `campaign_back_button` at `(60, 25)` |
| Level tiles `1`, `2` (+ matching template for `3+`) | `assets/UI/more/1.png`, `assets/UI/more/2.png` | Scaled crisply (`72×72`); `1.png` matte shadow converted to alpha in memory |
| Difficulty stars | `assets/UI/more/Star.png` | `20×19` above tiles, `16×15` inside tooltip |
| Name plaque | `assets/UI/more/Button BG shadow.png` | 9-sliced to `188×30` |
| Tooltip panel | `assets/UI/buttons/Button BG.png` | 9-sliced dynamically to fit content |
| Pagination arrows | `assets/UI/more/Arrow Right.png`, `assets/UI/more/Arrow Left.png` | Tinted gold on a `54×54` square frame at bottom-right |
| Font | `assets/font/slkscr.ttf` | `TEXT_ANTI_ALIASING = False` |

---

## 4. Extending Campaign Levels

To add **Level 3** (or Levels 3–20+):
1. Add wave definitions in `_build_level_waves(level, screen_w)` and platforms in `build_level_platforms(level, ...)` inside [`wave_manager.py`](../wave_manager.py).
2. Add the level entry to `CAMPAIGN_LEVELS` with `'short_name'`, `'difficulty'`, `'difficulty_stars'` (`1–3`), and `'is_boss'` (`True` for every 20th level or special bosses).
3. `CampaignLevelSelectView` will automatically place the new box into the `5×4` grid, synthesize its gold-numbered box (unless a custom `assets/UI/more/{id}.png` is added), paginate automatically beyond 20 levels, and compute all hover tooltip enemy counts from the Normal baseline.
