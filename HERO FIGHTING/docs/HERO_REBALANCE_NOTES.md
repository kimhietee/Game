# Hero & Engine Rebalance Notes

Summary of all new engine hooks, item/campaign adjustments, status metadata updates, and hero rebalances implemented on `feat/item-rebalance`. Designed as a quick reference so you can locate and tune every mechanic directly.

---

## 1. Engine & Shared Combat Hooks

### `Attack_Display` New Parameters ([heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py))
- **`damage_group_id` / `damage_group_mode`**: Prevents multiple overlapping hitboxes from the same skill from stacking damage:
  - `'frame'` *(default)*: Only one sprite in the group can damage an enemy per game tick (used by synced same-delay multi-flames such as Fire Wizard S2 and Water Princess Special S4 watershot volleys).
  - `'once'`: Each enemy takes damage from at most one sprite across the group's entire lifetime (used by Wind Hashashin Special S1 multi-gust dash).
  - `'first_sprite'`: Locks each colliding enemy to the first sprite in the group that touched it (`owner-locked`), preventing stacked damage even when spawn delays are staggered out of phase (used by Fire Wizard Special S4 trailing Fireblasts, Water Princess S2 rains/vortices/shots & Special S4 bubbles, and Chthulu Special S2 `Tide of Dread`).
- **`slow_group_id`**: Passed to `compute_effective_slow_rate()` in [player.py](file:///d:/Game/HERO%20FIGHTING/player.py) and [enemy.py](file:///d:/Game/HERO%20FIGHTING/enemy.py). Multipliers sharing a `slow_group_id` take only the strongest slow rate (`min(...)`) instead of stacking multiplicatively.
- **`heal_allies`**: When `heal=True, heal_allies=True`, collides with and heals friendly summons/allies (`_apply_ally_heals()`), never granting Special meter. Healing spells (`_apply_heal()`, `heal_enemy()`) grant **0 Special** across all heroes.
- **`stun_chain_group` / `stun_chain_order`**: Ordered stun handoff for stationary multi-stage eruptions (Fire Knight Special S2), transferring airborne/stun lock cleanly from an earlier stage (`stun_chain_order` `0 -> 1 -> 2`) to the next eruption within `150px` even if gravity shifts the victim slightly upward or horizontally.

### Trait Mana Tooltip & Affordability ([player.py](file:///d:/Game/HERO%20FIGHTING/player.py), [heroes.py](file:///d:/Game/HERO%20FIGHTING/heroes.py))
- Heroes implementing `get_effective_mana_cost(base_cost, is_special=False)` display tooltips in `base (real)` format (e.g., Water Princess `100 (80)` Basic / `100 (75)` Special) via `bind_skill_hero_refs()`.
- Added `Player._effective_skill_mana_cost()` and `Attacks._effective_mana_cost()` so HUD affordance checks (`is_skill_ready()`, `can_cast_specific_skill()`, HUD cyan/red mana badge, and click readiness) evaluate the real reduced cost instead of locking out `250`/`300` display-cost skills when `max_mana` is `240`.

### Fire Wizard `Slow Burn` DoT Helper ([player.py](file:///d:/Game/HERO%20FIGHTING/player.py), [enemy.py](file:///d:/Game/HERO%20FIGHTING/enemy.py))
- Fire Wizard spells route `20%` of dealt spell damage into `add_slow_burn_stack_effect()` (`tick_slow_burn_dot()`), while `80%` lands immediately.
- Stacks run independently over **1.5s** (`4` ticks at `0.375s` intervals; bursts within `<200ms` merge without refreshing `expires_at`), share **1 pooled flame VFX** (`assets/attacks/fire wizard/atk2`, scale `0.18`), and render a live **Slow Burn** debuff icon on affected heroes.

---

## 2. Items, Platforms & Status Metadata

- **Mana Leech** ([item_data.json](file:///d:/Game/HERO%20FIGHTING/item_data.json)): Buffed to **`6` mana burn**, **`30%` burned-mana bonus damage**, and **`+10` Attack Speed** (`[6, 0.30, 10.0]`), still proccing per hit instance.
- **Campaign Platforms** ([wave_manager.py](file:///d:/Game/HERO%20FIGHTING/wave_manager.py)): Tightened Level 1 (`x=0.28/0.72, w=230` lower; `x=0.50, y=gy-170, w=280` upper) and Level 2 (`x=0.22/0.78, w=210` lower; `0.31..0.69, w=220, y=gy-175` moving upper) gaps so even grounded Chthulu (`0.70x` MS) can reach Platform 2.
- **Status Tooltips** ([status_effects_data.json](file:///d:/Game/HERO%20FIGHTING/status_effects_data.json)): Synced `Fire Wizard` (`Slow Burn`), `Water Princess` (`Aqua Mend -> self_zone`, `Abyssal Deluge -> Slowed`), `Forest Ranger` (`Haste`/`Haste+`), `Yurei` (`Spectral Veil`/`Haunting Vanish`), `Chthulu` (`Eldritch Flight+`, `Tide of Dread`, Ults), and `Phantom Assassin` (`Step Back -> Slowed` + `Stunned`).

---

## 3. Hero Rebalances Summary

| Hero | File | Key Adjustments |
| :--- | :--- | :--- |
| **Fire Wizard** | [fire_wizard.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/fire_wizard.py) | `STR 36, INT 46, AGI 22`; `14%` Spell Power + **Slow Burn** innate (`80%` instant / `20%` over `1.5s`); faster `88ms/f` casts (`580/540ms` delays); Special S4 casts non-looping **Giant Fireball** (`200 MP`, `70s` CD) + burn aura + `4` non-stacking trailing Fireblasts. |
| **Wanderer Magician** | [wanderer_magician.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/wanderer_magician.py) | `base_mana_regen = 5.80` with live trait scaling (`1.20x` Basic / `1.30x` Special, `~9.1–9.9` live regen); smoothed Starlight; `3.0s` (`2700ms` release / `187.5ms/f`) Arcane Orb; `Healing Wind` heals allies (`heal_allies=True`); `Curse of Affliction` unchanged. |
| **Fire Knight** | [fire_knight.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/fire_knight.py) | `0.88x` MS (`1.94`); Special S1 `3.5s` CD; S2 `2.0s` stun & stationary Special `Triple Eruption` (`speed=0`, `50ms/f`) using `stun_chain_group` handoff; S3 Scorching Tornado `2.5s` airborne stun. |
| **Wind Hashashin** | [wind_hashashin.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/wind_hashashin.py) | Special S1 fixed (`12` non-stacking dmg via `damage_group_mode='once'`, shared `slow_group_id`). S4 reworked with `_ult_rushing` dash-engage (`450/550px`, `24 px/f`, I-frames, Hero/Boss priority), Campaign `95px` AoE cleave (`_WindHashashinFlurryDisplay`), Special S4 clones (`_WindHashashinCloneDisplay`, max `5` non-hero clones + `3` main clones, `300px` retargeting, Spell Power scaling via `sp_atk4_damage`/`sp_atk4_damage_2nd`). Note: Hero/Boss vs summon differentiation uses `hasattr(e, 'player_type')` and `is_boss`/`is_elite`. |
| **Water Princess** | [water_princess.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/water_princess.py) | Basic S1 `Aqua Mend` reworked to `15` burst + self-heal (`3.0s`, `0` Special gain); Special S1 `Glacial Surge` reverted to original `2.5s` Freeze (`100ms/f`); S2 `34 / 48` non-stacking dmg (`50%` Special Slow instead of Freeze); Basic & Special S4 (`Leviathan's Vortex` & `Maelstrom Surge`) reverted to original freeze/stun timings (`3.5s`), damages, and volleys. |
| **Forest Ranger** | [forest_ranger.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/forest_ranger.py) | Haste rebalanced (`+150/+180` AS, `+40%/+50%` MS via `_active_haste_ms`, `8.0s` duration, `28s` CD, `125 MP`); removed stray blank buff sprites causing infinite Haste indicator; Basic S4 `30s` CD (`32` raw dmg, `75ms/f` draw, `750ms` delay); Special S4 `70s` CD (`120ms/f`). |
| **Yurei** | [yurei.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/yurei.py) | `AGI 33`, removed `special_bonus_mana`, normalized all `Onre/*.png` sheets to `128x128`. S2 `_YureiCloneDisplay` (`7.0s`, `hitbox_scale_y=0.45`, live `±speed`, `1.0s` turnaround homing on all clones, `1.5s` Freeze explosion on hit or expiry). S3 `_YureiSpiritLine` (`180ms` startup, `38 px/f` expand / `55 px/f` retract, Hero/Boss priority -> `2.5s / 3.0s` Freeze or nearest tracked non-hero). S4 `6.0s` stealth (`120 MP`, `30s` base CD, breaks on S1/S2/S3 or `damage > 0` during `>=500ms` alpha-95 basic-attack reveal). |
| **Chthulu** | [chthulu.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/chthulu.py) | `0.70x` MS (`1.54`, `10` walk anim speed) + `+100%` pause-aware Flight; Special S2 `Tide of Dread` spawns `<=10` static `5.5s` `atk2` pools (`22 dmg`, `70%` slow, `damage_group_mode='first_sprite'`, shared `slow_group_id`); Ult (`60s` CD, `200 MP`) adds windup I-frames (`player_sp_index < 3`), pays `10/15 * (1+spell_power)` HP via `damage_source='self_cost'` (clamped `>= 1.0` HP), deals `64/74` base dmg with non-stacking `30% -> 45%` `3.0s` slow. |
| **Phantom Assassin** | [phantom_assassin.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/phantom_assassin.py) | `STR 37`; Ult `45s` CD, `150 MP`, `42 / 47` damage; `Step Back` (`1.5s`, `70%` Slow + shared `slow_group_id` + brief pass-through `stun=(True, 10)`); `Iaido Casualty`/`Iaijutsu` tooltip synced to `1.0s` Freeze. |
