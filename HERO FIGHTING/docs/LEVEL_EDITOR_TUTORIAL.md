# Campaign Level Editor — Step-by-Step Tutorial

A visual guide to creating, editing, testing, and organizing all **40 Campaign Stages** (plus new Enemies, Abilities, Backgrounds, and Upgrade rules) using [campaign_level_editor.py](file:///d:/Game/HERO%20FIGHTING/campaign_level_editor.py).

---

## 1. Launching the Editor

From the project root (`d:\Game\HERO FIGHTING`), run:

```powershell
python campaign_level_editor.py
```

Or open a specific saved stage directly:

```powershell
python campaign_level_editor.py campaign_levels/level_10.json
```

> **Tip:** Hover over any button, toggle, or field for a built-in **Tooltip** showing what it does and its keyboard shortcut. Press **`F1`** (or click **`?`**) anytime to open the Shortcuts & Gestures window.

---

## 2. Workspace Overview

The Pro Studio window has four main zones:

| Zone | Location | What You Do Here |
| :--- | :--- | :--- |
| **Top Toolbar** | Top | File actions, **Campaign (40)** browser, **Registries** studio, **Templates ▾**, Zoom/Camera preview (`-`, `Fit`, `+`, `Cam`), Undo/Redo, **▶ Playtest in Game**, and Help (`?`). |
| **Left Palette** | Left | Choose editing mode (**Select `V`**, **Draw Platform `P`**, **Place Enemy `E`**, **Add Waypoint `W`**), platform presets, alignment helpers, and the searchable **Enemy Palette**. |
| **Arena Canvas** | Center | Drag & drop platforms, hero spawn, waypoints, and enemy spawn positions; preview wide scrolling arenas (`1280`–`4096 px`) and the `1280×720` in-game camera frame. |
| **Bottom Timeline** | Bottom | Manage wave tabs (`+Wave`, `Dup`, `Del`, `◀`/`▶`), wave clear rewards, timeline scrubbing (`Space`), and batch spawn tools (**Auto-Stagger**, **Sort Time**, **Mirror Flanks**, **+Flank Pair**). |
| **Right Panel** | Right | 4 tabs: **Inspector** (edit selected object), **Wave** (enemy list + Threat Bar Graph), **Outliner** (full scene hierarchy), and **Level** (Arena width, Parallax, Upgrade Points, Item Slots, Difficulty multipliers). |

---

## 3. Tutorial Walkthrough: Editing or Creating a Level

### Step 1 — Load or Pick a Campaign Slot (`1–40`)
1. Click **`Campaign (40)`** on the toolbar (or `File → Campaign Browser (40 Stages)...`).
2. Switch between **Page 1 (Levels 1–20)** and **Page 2 (Levels 21–40)**.
3. Click any card and choose:
   - **`Load Selected`** — loads an existing stage (`level_<N>.json`) or starts from the built-in template.
   - **`Create Blank Here`** — initializes a fresh empty stage in that slot.
   - **`Save Current Here`** — writes your currently open level into the selected slot number (`campaign_levels/level_<N>.json`).

---

### Step 2 — Set Background, Wide Arena Width & Arena Layout Template
1. Open the **`Level`** tab in the right panel:
   - **Title / Short Name / Environment**: Labels shown in Campaign Level Select and tooltips.
   - **Background**: Pick any of the **70+ backgrounds** (or click **`Studio`** beside it to jump straight to the Backgrounds Registry).
   - **Arena Width & Parallax Spd**:
     - Standard 1-screen duels use **`1280`**.
     - Wide scrolling levels use **`1600`**, **`1920`**, **`2560`**, or up to **`4096 px`** (click quick-set buttons `1280`, `1920`, `2560` to resize fast).
     - Adjust **Parallax Spd** (`0.00` = fixed backdrop, `0.40–0.65` = smooth horizontal camera scroll parallax).
2. *(Optional)* Use **`Templates ▾`** in the toolbar to populate platforms automatically:
   - `Flat Duel Arena (1280px)`
   - `Classic Tiered Ledges (1280px)`
   - `Dual Towers & High Bridge (1280px)`
   - `Gliding Sky Bridge (1280px)`
   - `Bouncy Aerial Coliseum (1280px)`
   - `Wide Scrolling Gauntlet (2560px)` (auto-expands arena width to `2560px`)
3. Toggle **`Cam`** in the toolbar to see the dashed cyan **`1280×720 INITIAL CAMERA VIEW`** rectangle centered around your Hero Spawn, plus **`1280px`** sector divider lines.

---

### Step 3 — Navigating & Panning Wide Arenas
- **Zoom In / Out**: Scroll `Mouse Wheel` (or click `-` / `+` on the toolbar).
- **Pan Horizontally**: `Ctrl + Mouse Wheel`, drag with **Middle Mouse Button**, or drag the **horizontal scrollbar** below the canvas.
- **Pan Vertically**: `Shift + Mouse Wheel`.
- **Reset View**: Click **`Fit`** on the toolbar to frame the entire arena.
- **Jump to Objects**: Open the **Outliner** tab on the right and click any platform, wave enemy, or Hero Spawn to select it and automatically pan the camera there.

---

### Step 4 — Building & Adjusting Platforms
1. Click **`Draw Platform (P)`** (or press **`P`**), choose a **Platform Preset** (`pass_through`, `solid`, `moving`, `breakable`, `bouncy`, `slippery`), then click-drag on the canvas.
2. Press **`V`** (**Select** tool) to click, drag-move, or drag corner/edge handles to resize platforms.
3. Tune platform properties in the **Inspector** tab:
   - **Type**:
     - `pass_through`: Jump up through from below; land on top.
     - `solid`: Blocks from all sides.
     - `moving`: Moves along waypoints — press **`W`** (**Add Waypoint**) and click destinations on the canvas (adjust `move_speed` and `move_loop` in Inspector).
     - `breakable`: Breaks after `breakable_hp` landings and respawns after `respawn_time` ms.
     - `bouncy`: Launches hero upward (`bounce_force`).
     - `slippery`: Ice-like movement boost (`friction`).
4. Use **Platform Helpers** on the left palette:
   - `Ctrl+D`: Duplicate selected platform
   - `M`: Mirror Left ↔ Right across the arena center
   - `Center X`, `Align Top/Mid/Bot`, `Distribute H`: Clean multi-select alignment (`Shift+Click` to select multiple platforms)
5. Check the green **Jump Height Guide** (`J`) and red **Top HUD Zone** (`y < 118 px`) so platforms remain reachable and don't hide behind the HUD.

---

### Step 5 — Designing Waves, Enemies & Abilities
1. In the **Enemy Palette** (left panel), use the **Search** box to filter enemies by name/role (e.g., `slime`, `boss`, `wizard`, `healer`). Toggle **Elite** if placing elite units.
2. Press **`E`** (**Place Enemy** tool) and click inside the arena to spawn the selected enemy in the active wave (`Snap to Surface` automatically lands them on platforms if dropped above one).
3. Click any enemy on the canvas (or in the **Wave** / **Outliner** tabs) to edit in the **Inspector**:
   - **Core**: `Type`, `Delay (ms)`, `X`, `Y` (`None` = ground), `HP Mult`, `DMG Mult`, `Speed Mult`, `Elite` toggle.
   - **Phase 1 Overrides**:
     - **Custom Name**: Displays custom boss/mini-boss title in combat & HUD (e.g. `Pyre Warden`).
     - **Sprite Scale**: Size multiplier (`1.0` default, `1.25–1.35` for imposing elites).
     - **AI Profile**: Override behavior (`chase_melee`, `ranged_kite`, `flank_dash`, `shield_tank`, `healer_support`, `boss_multiphase`).
     - **Abilities...**: Opens the multi-select **Ability Picker** to assign fixed abilities (e.g. `ground_slow`, `ground_root`, `ground_slam`, `fireball`, `ally_heal`, `summon_minions`), or revert to catalog defaults.
     - **Boss (Top HP Bar)**: Shows the oversized top HUD boss bar for this enemy during battle.
4. Use the **Bottom Timeline** to coordinate spawns:
   - Switch wave tabs or add/duplicate/reorder waves (`+Wave`, `Dup`, `Del`, `◀`, `▶`).
   - Pick the wave's post-clear **Reward** (`hp`, `mana`, `shield`, `damage`, `special`, or `auto`).
   - Drag enemy timing bars directly on the timeline, or click **`Auto-Stagger`**, **`Sort Time`**, **`Mirror Flanks L<->R`**, and **`+Flank Pair`**.
   - Check the **Wave Threat Graph** bar chart (above the Wave enemy list) to spot difficulty spikes across waves (`W1`, `W2`, ...).

---

### Step 6 — Configuring Upgrade Points, Item Slots & Enemy Scaling
In the **`Level`** tab (right panel):
- **Max Slots (1–10)**: Total item slots unlocked on this stage (zero-overlap HUD tray auto-scales `1–10` slots).
- **Max Ability (0–10)**: Cap on active ability items a player can equip.
- **Hero Pts Gain / Item Pts Gain**: Points earned when completing this stage. The live **`Cumulative L1..N`** readout automatically totals points from Level 1 through your current level ID.
- **Max Forge Rank**: Highest Item Forge rank allowed in Player Selection for this stage (`1–15`).
- **Enemy HP Mult / Enemy DMG Mult / Enemy Spd Mult**: Level-wide enemy multipliers (useful for fast late-game balance tuning without editing every spawn individually).
- Toggle **Boss Stage (`is_boss`)** if this stage should carry the red `[BOSS]` badge on the Campaign Level Select tile.

---

### Step 7 — Live Modding with Registry Studio (Zero Code)
Click **`Registries`** on the toolbar to open the 4-tab **Registry Studio**:
1. **Enemies Registry** ([campaign_enemies.json](file:///d:/Game/HERO%20FIGHTING/campaign_enemies.json)): Edit base HP, damage, speed, sprite scale, AI profile, tint RGB, default abilities, or clone an entry to create a new enemy variant.
2. **Abilities Registry** ([campaign_abilities.json](file:///d:/Game/HERO%20FIGHTING/campaign_abilities.json)): Edit cooldowns, damage, radius, telegraph duration, summon counts, or add new ability variants.
3. **Backgrounds Registry** ([campaign_backgrounds.json](file:///d:/Game/HERO%20FIGHTING/campaign_backgrounds.json)): Inspect preview frames, labels, modes (`animate_bg`, `frames`, `gif`, `static`, `parallax`), or register new backdrop assets.
4. **Upgrades Config** ([campaign_upgrades_config.json](file:///d:/Game/HERO%20FIGHTING/campaign_upgrades_config.json)): Adjust Hero stat upgrade percentages/caps and Item Forge scaling (`bonus_scale_per_rank`).

Saving inside any Registry Studio tab immediately writes the JSON file and reloads the editor's Enemy Palette, Background list, and Canvas previews.

---

## 4. Validating, Playtesting & Saving to Campaign
1. Click the **Validation** status bar (`Level` tab or toolbar check) — aim for **`OK (Ready to Play)`** (`0` Errors, `0` Warnings, confirming jump reachability, valid IDs, and HUD clearance).
2. Choose your Hero, Difficulty (`EASY` / `NORMAL` / `HARD`), and optional `DevMode` in the top-right bar, then click **`▶ Playtest in Game`** to test your exact level inside the live Pygame engine!
3. Click **`Save To Campaign`** (or use **`Campaign (40)` → `Save Current Here`**) to write `campaign_levels/level_<N>.json`. Campaign Mode automatically picks up your changes the next time you open Level Select.

---

## 5. Quick Shortcuts & Mouse Reference

| Key / Gesture | Action |
| :--- | :--- |
| **`V`** / **`P`** / **`E`** / **`W`** | Switch tool: Select / Draw Platform / Place Enemy / Add Waypoint |
| **`Esc`** | Return to Select tool |
| **`G`** / **`S`** / **`H`** / **`J`** | Toggle Grid / Snap-to-Grid / Hitboxes / Jump Guide |
| **`M`** | Mirror selected platform Left ↔ Right |
| **`Ctrl+D`** / **`Delete`** | Duplicate / Delete selected item |
| **`Arrow Keys`** / **`Shift+Arrows`** | Nudge selected item by `1 px` / `10 px` |
| **`Space`** | Play / Pause wave timeline preview |
| **`Mouse Wheel`** / **`Ctrl+Wheel`** / **`Shift+Wheel`** | Zoom / Pan Left-Right / Pan Up-Down |
| **`Middle-Mouse Drag`** | Free pan anywhere in wide arenas |
| **`Ctrl+Z`** / **`Ctrl+Y`** | Undo / Redo |
| **`Ctrl+S`** / **`Ctrl+O`** | Save / Open JSON |
| **`F1`** | Open Shortcuts & Guide dialog |
