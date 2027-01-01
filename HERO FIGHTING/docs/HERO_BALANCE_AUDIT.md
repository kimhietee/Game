# Hero Fighting — Full 9-Hero Balance Audit & Comparison Reference

> **Purpose:** Side-by-side balance reference covering all 9 heroes and extreme PvP item builds so you can review, compare, and tune hero stats/skills yourself before locking final numbers and retraining the Official ML Bot.
>
> **Baselines Compared:**
> 1. **`master` (`7bbcb55`)** — Original pre-branch game values
> 2. **`c485ace`** — First full 9-hero AI rebalance pass
> 3. **Current `HEAD` (`de5aaf9`)** — Latest branch state (your PC edits + recent hero reworks + distinct 40% DR / Armor / Magic Resistance PvP caps)
>
> **PvP Reference Benchmarks Used in Tables:**
> - **Average Hero Base HP:** `~185 HP` (`% of 185 HP` column shows how much of an average hero's health bar a single unmitigated skill deals)
> - **DMG / MP:** Base skill damage (or heal) divided by real mana cost
> - **DMG / s (CD):** Base skill damage divided by cooldown in seconds (sustained skill throughput)
> - **Basic DPS / Special DPS:** Unbuffed auto-attack DPS (`+20%` Special attack damage bonus + hero-specific Special basic passives like Forest Ranger's `+30%` splinter arrow or Fire Knight's `+1.0` burn)

> [!NOTE]
> **Global Chassis Change Since `master` (`7bbcb55`):** `base_health_regen` was dropped across **every hero** from `0.60–0.90` down to **`0.00`** (except Fire Knight `0.15` and Chthulu `0.05`). All current passive HP regen now comes almost entirely from `Strength × 0.05` (`1.70–1.90 HP/s` base). Keep this in mind when comparing sustain skills and healing items against original `master` feel.

---

## 1. Cross-Hero Chassis Comparison (Current `HEAD` — All 9 Heroes)

| Group | Hero | STR / INT / AGI | Max HP | Max MP | HP/s | MP/s | Move Speed | Basic DMG (Note) | Atk Interval | Basic DPS | Special DPS | Skill I-Frames | Trait |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Caster** | **Fire Wizard** | 36 / 46 / 22 | 180.0 | 230 | 1.80 | 7.75 | 2.20 | 5.2 (2× slash = 10.4) | 1.43s | 7.25 | 8.70 | S4 | +10% Spell Power & Slow Burn (+20% extra dmg over 5s) |
| **Caster** | **Wanderer Magician** | 37 / 36 / 35 | 185.0 | 180 | 1.85 | **9.12** *(9.88 Sp)* | 2.20 | 7.6 *(Sp: 3×33%)* | 1.19s | 6.41 | 7.69 | S4 | +20% → +30% Mana Regen |
| **Caster** | **Water Princess** | 37 / 48 / 20 | 185.0 | 240 | 1.85 | 8.75 | 2.04 | 4.0 *(3-hit = 14.4)* | 2.45s | 5.87 | 7.04 | S4 | Delayed Mana Cost + 20% / 25% Mana Reduction |
| **Assassin** | **Wind Hashashin** | 36 / 40 / 32 | 180.0 | 200 | 1.80 | 7.50 | **2.64** | 8.2 *(2×0.5 = 1.0x)* | 1.06s | 7.75 | 9.30 | S4 | 15% Mana Cost Reduction |
| **Assassin** | **Phantom Assassin** | 37 / 40 / 34 | 185.0 | 200 | 1.85 | 7.70 | 2.42 | **8.6** *(+18% crit +85%)* | **1.01s** | **9.85** | **11.82** | S4 | 18% Crit Chance, +85% Crit Damage |
| **Assassin** | **Yurei** | 37 / 40 / 33 | 185.0 | 200 | 1.85 | 7.70 | 2.31 | 8.4 | 1.13s | 7.45 | 8.94 | S4 *(stealth)* | 15% Cooldown Reduction |
| **Ranged** | **Forest Ranger** | 34 / 52 / 30 | **170.0** | **260** | **1.70** | 7.80 | 2.53 | 6.5 *(Sp: +30% splinter)* | 1.13s *(0.57s Haste)* | 5.74 *(11.5 Haste)* | 8.95 *(16.4 Haste)* | S1, S4 | 10% Lifesteal, +20% Base AS, 200% Mana as Damage *(25% vs non-heroes)* |
| **Bruiser** | **Fire Knight** | 35 *(+5 HP)* / 36 / 33 | 180.0 | 180 | 1.90 | **6.85** | 1.94 | 8.2 *(Sp: +1.0 burn)* | 1.94s | **4.24** | **5.60** | S4 | +15% Base Health Regen |
| **Tank** | **Chthulu** | 37 *(5.5×)* / 40 *(5.5×)* / 25 | **203.5** | 220 | 1.90 | 7.20 | **1.54** *(3.08 Flight)* | 8.75 | 1.52s | 5.76 | 6.91 | S4 *(windup)* | +10% STR/INT Scaling (`5.5×`), +5% AGI Scaling (`0.25×`) |

### Quick Base-Kit Ultimate & Burst Snapshot (No Items)

| Hero | Basic S4 DMG (CD / Real MP) | Special S4 DMG (CD / Real MP) | % of 185 HP (Basic / Sp) | Hard CC in Kit | Sustain / Defensive Tool |
| :--- | :---: | :---: | :---: | :--- | :--- |
| **Fire Wizard** | 50.6 *(60.7 w/ Burn)* — 48s / 200 | 56.1 *(67.3 w/ Burn)* — 54s / 200 | 32.8% / 36.4% | None *(pure raw damage)* | S4 I-frames only |
| **Wanderer Magician** | 46.0 *(+aura)* — 44s / 155 | **74.0** *(14s DoT)* — 44s / 155 | 24.9% / **40.0%** | 20%–40% Slows | **28 / 35 AoE Heal** (20s CD) |
| **Water Princess** | 60.7 — 52s / 192 | **70.7** — 52s / 180 | 32.8% / 38.2% | Sp S1 2.5s Freeze, S4 3.5s Freeze, Sp S2 50% Slow | **26 / 30 Self-Heal** (26s CD) + S1 +20% Heal/Regen aura |
| **Wind Hashashin** | **66.0** — 48s / 170 | **74.0** — 48s / 170 | **35.7%** / **40.0%** | S2 50% Slow (1.4s), Sp S3 1.8s Airborne | Fastest MS (2.64), Air Dash S1, S4 I-frames |
| **Phantom Assassin** | 56.0 — **35s** / 150 | 64.0 — **35s** / 150 | 30.3% / 34.6% | S2 70% Slow + micro-stun, S3 1.0s Freeze, S4 1.3s Airborne | High mobility dashes, S4 I-frames |
| **Yurei** | 0.0 *(5s Stealth)* — **20.4s** / 120 | 24.9 *(5s Stealth + Ghost)* — **20.4s** / 120 | 0% / 13.5% | S1 2.0/2.5s Root, S2 1.5s Freeze (×2 Sp), S3 2.0/2.4s Freeze | **5.0s Invuln Stealth every 20.4s** |
| **Forest Ranger** | 43.2 — **34s** / 220 *(+86.4 MP refund)* | **70.0** — 52s / 250 *(+140 MP refund)* | 23.4% / 37.8% | S2 1.5s Root, S3 2.0s Root, Sp S2 80%/50% Slow | S1 Dodge Roll I-frames + 10% Lifesteal |
| **Fire Knight** | 50.0 — 50s / 180 | 64.0 *(+10 burn)* — 50s / 180 | 27.0% / 34.6% | S2 1.6s / 2.2s Airborne, Sp S3 2.0s Airborne | S4 I-frames, +15% Base HP Regen |
| **Chthulu** | 58.0 *(costs 10 HP)* — 50s / 200 | 66.0 *(costs 15 HP)* — 50s / 200 | 31.4% / 35.7% | S2 70% Slow (4s/5.5s), S3 **5.0s Silence**, S4 30%/45% Slow | Highest Base HP (203.5), Flight MS (3.08), S4 windup I-frames |

---

## 2. Prioritized OP / Weak Watchlist

### 🔴 High-Priority Outliers (Strongest Candidates to Nerf or Retune)

1. **Wind Hashashin — Over-Buffed Chassis + `119–134` Glass-Cannon S4 (Confirmed from Your Playtest!)**
   - Between `c485ace` and `HEAD`, Wind Hashashin received simultaneous buffs to almost every stat: `AGI 24 → 32`, `base_atk 0.0 → 1.8`, `BAT 1.70s → 1.45s` (`basic_dps` jumped to `7.75` / `9.30` Special), `S1 10 → 16` (`Sp 12 → 20`), `S3 CD 26s → 17s` (`Sp S3 30s → 19s`), and `S4 Omnislash 52 → 66` / `Mark of Death 64 → 74` while cutting S4 CD from `60s → 48s`.
   - Because `Mysterious Mushroom` (`+25%`) + `Corrupted Booster` (`+12%`) = **`1.37×` Outgoing Damage** multiplies **multiplicatively** with Spell Power (`Crimson Crystal +20%` + `Princess Necklace +12%` = **`1.32×`**) for **`1.8084×` skill damage**, his **invulnerable** S4 hits **`119.4` Basic / `133.8` Special** (`65%–72%` of a hero's entire HP bar) while his basic attacks also hit for **`11.2` every `1.06s` (`10.6` DPS)** at the fastest base move speed (`2.64`) in the game.
2. **Phantom Assassin — Best Basic DPS + Fastest High-Damage Invulnerable Ult**
   - Buffed since `c485ace`: `AGI 30 → 34`, `base_atk 0.3 → 1.8`, `BAT 1.60s → 1.45s` → **`9.85` Basic DPS / `11.82` Special DPS** (highest in the game by a wide margin, before items).
   - Simultaneously, `S1 Void Slash` jumped `12 → 18` (**`30.6` in Special for `40 MP` on `5.5s` CD = `0.77 DMG/MP`**, highest mana efficiency in the game) and `S4 Thousand Cuts` jumped `42/47 → 56/64` while its cooldown was cut `45s → 35s` (`1.60 / 1.83 DMG/s` CD efficiency, invulnerable + 1.3s airborne).
3. **Fire Wizard — Effective `+20%` Slow Burn Push + Surprisingly High Melee DPS**
   - After changing Slow Burn from `80/20` split to **`100%` instant + `+20%` extra DoT over 5s**, his real base damage is **`S1 14.5 / S2 21.1 / S3 39.6 / S4 60.7`** (`Sp S4 67.3`). With glass-cannon items (`1.81×`), Special S4 deals `101.4` instant + `20.3` Burn = **`121.7` total** (down a whole lane!).
   - Also check his basic attack: `base_atk` was bumped `0.1 → 0.8`, making his double-slash deal `5.2 × 2 = 10.4` every `1.43s` = **`7.25` DPS** — out-DPSing Wanderer Magician, Water Princess, un-hasted Forest Ranger, Fire Knight, and Chthulu as a "pure spellcaster."
4. **Yurei — ~50% Skill Damage Buffs on Top of Heavy CC Chain & `20.4s` Stealth**
   - Between `c485ace` and `HEAD`, `S1 12 → 19` (`Sp 20 → 29`), `S2 15 → 20` (`×2` ghosts in Special), `S3 20 → 30` (`Sp 30 → 42`), `base_atk 0.5 → 1.8`, and `S4` CD dropped `25.5s → 20.4s` (5.0s stealth invulnerability). Combined with her `15%` CDR trait and `Root → Freeze → Freeze` lockdown, she hits like an assassin while locking targets down like a control mage.
5. **Wanderer Magician — `74.0` Guaranteed Curse & `57.0` Avg Special S1**
   - Highest base mana regen (`9.12/s` Basic, `9.88/s` Special), strong `28/35` AoE heal on `20s` CD, `S1 Starlight` buffed `7.5 → 9.5` (meaning `19.0` avg Basic / up to **`57.0` avg Special** if all 3 stars land, for `55 MP` every `6s`!), and `Special S4 Curse of Affliction` (`74.0` over 14s, `44s` CD, scales to **`133.8`** with glass-cannon items).

### 🟡 Watchpoints (Strong or Polarized, Worth Testing Closely)

- **Water Princess:** Her Basic kit is well-balanced (`S1` aura rework is healthy), **except** `Special S1 Glacial Surge` (`21 dmg + 2.5s Freeze/Stun` on **`8.5s` CD for `60` real MP**) and `Special S4` (`70.7 dmg + 3.5s Freeze/Stun + i-frames` on `52s` CD) give massive lockdown uptime when Special is active.
- **Forest Ranger:** Lowest HP (`170`) keeps him fragile, **but** `Haste` CD dropped back `28s → 22s` (`8s` duration = `36%` uptime of `11.5–16.4` auto DPS + dodge roll i-frames) and `Death Beam` CD dropped `70s → 52s` (`70 dmg` + `140 MP` refunded in PvP).
- **Chthulu:** Highest base HP (`203.5`), devastating `5.0s` Silence (`S3`) and `70%` Slow (`S2`), balanced by painfully slow grounded speed (`1.54`) and `10/15 HP` self-cost on S4 (note: self-cost scales with Spell Power!).

### 🔵 Noticeably Undertuned (Strongest Candidate for Buffs)

- **Fire Knight — Lost His Tank Identity & Has the Lowest Basic DPS in the Game**
  - Compare `master` (`7bbcb55`) to `HEAD` (`de5aaf9`):
    - **HP dropped by 50:** `STR 42 (+20 bonus HP) = 230 HP` → `STR 35 (+5 bonus HP) = 180 HP` — he now has the **exact same base HP as glass-cannon Fire Wizard & Wind Hashashin**, and **less HP** than Wanderer Magician, Water Princess, PA, and Yurei (`185 HP`)!
    - **Basic attack gutted:** `base_atk 3.4 → 1.6` (`10.0 → 8.2` dmg) on a glacial `1.94s` interval = **`4.24` Basic DPS / `5.60` Special DPS** — dead last in the roster (less than half of PA, barely over half of Wind Hashashin & Fire Wizard).
    - **Skills trimmed:** `S2 28 → 24`, `S3 42 → 30`, `S4 65 → 50` (`Sp S4 80 → 64`), `S1 CD 5.0s → 6.5s`.
  - **Bottom Line:** As a slow (`1.94` MS), melee-only bruiser with the lowest MP regen (`6.85/s`) and lowest basic DPS (`4.24`), Fire Knight needs either his **bruiser HP pool back (`205–220 HP`)**, **better basic attack speed/damage (`BAT 1.60s` or `base_as 80–90` or `base_atk 2.8–3.2`)**, or **higher melee skill payoff**.

---

## 3. Item Synergy & Scaling Extremes (PvP 4-Item Builds)

These live-engine simulations reflect the **exact builds you playtested on PC** (`item_data.json` at `de5aaf9`):

| Extreme 4-Item Build | Max HP (+Shield) | Effective Mitigation | Outgoing / SP / Multi | Basic DMG (Int) | S1 DMG | Basic S4 DMG | Special S4 DMG | S4 CD / MP |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Wind Hashashin — Glass-Cannon** *(Mushroom + Corrupted + Crimson Crystal + Princess Necklace)* | **153.0** | **-20%** *(takes 1.2×)* | +37% Out / +32% SP (**1.81×** skill) | **11.2** *(1.06s)* | 28.9 | **119.4** | **133.8** | 48.0s / 170 |
| **Fire Wizard — Max Spell Burst** *(Mushroom + Corrupted + Crimson Crystal + Princess Necklace)* | **153.0** | **-20%** *(takes 1.2×)* | +37% Out / +32% SP (**1.81×** + 1.1× trait + 20% burn) | 7.1 *(×2 = 14.2 / 1.43s)* | 21.9 *(26.3 w/ Burn)* | 91.5 *(**109.8** w/ Burn)* | 101.4 *(**121.7** w/ Burn)* | 48.0s / 200 |
| **Fire Wizard — Uncapped CDR/MCR Spam** *(Ruby + Ruby + Red Crystal + Mana Essence)* | 180.0 | 0% | 40% CDR / 20% MCR / 36% MP Refund | 5.2 *(×2 / 1.43s)* | 12.1 *(4.2s CD)* | 50.6 *(60.7 w/ Burn)* | 56.1 *(67.3 w/ Burn)* | **28.8s** / **160** |
| **Fire Knight — Max HP / STR Tank** *(War Helmet + Vitality Booster + Crimson Hearthstone + Unwavering Banner)* | **299.4** *(+30 Temp)* | 7% DR, 8% Armor *(~354 EHP)* | 0% | 8.2 *(1.94s)* | 12.0 | 50.0 | 64.0 | 50.0s / 180 |
| **Fire Knight — Max DR Wall** *(Tough Stone + Crimson Hearthstone + Iron Bulwark + Wrench of Protection)* | 221.0 *(+10/10s Temp, cap 30)* | **32% DR** *(**40% cap** while CC'd)* | 0% | 8.2 *(1.94s)* | 12.0 | 50.0 | 64.0 | 50.0s / 180 |
| **Phantom Assassin — Crit + Flintlock Carry** *(Machete + Mercy Flintlock + Old Axe + Undead Marrow)* | 193.0 | 25% Lifesteal | 38% Crit (+175% dmg), +40%→-20% Flintlock | **12.6** *(0.92s; **17.6** at 100% HP, **48.5** crit!)* | 18.0 | 56.0 | 64.0 | **35.0s** / 150 |

### Key Systemic Insights From Your PC Playtests

1. **Why Glass-Cannon Ults Explode Past `100–134` Damage:**
   - Currently, **Outgoing Damage (`1 + 0.25 + 0.12 = 1.37×`)** and **Spell Power (`1 + 0.20 + 0.12 = 1.32×`)** multiply **multiplicatively** (`1.37 × 1.32 = 1.8084×`).
   - Because `Mysterious Mushroom` and `Corrupted Booster` boost **both** basic attacks (`1.37×`) AND skills (`1.81×` with SP), mobile assassins with high-base-damage invulnerable ults (Wind Hashashin `66/74`, PA `56/64`) get the best of both worlds.
   - **Trade-off check:** They drop to `153 HP` and take `+20%` extra damage (`127.5` effective HP — meaning a single counter-ult also nearly one-shots *them*).
   - **3 Clean Levers if You Want to Cap One-Shot Bursts:**
     - *Lever A (Hero-side — recommended first):* Keep base S4 damages in the **`45–58` Basic / `54–66` Special** band (pulling Wind Hashashin `66/74`, PA `56/64` CD `35s`, Wanderer `74`, Water Princess `70.7` slightly down).
     - *Lever B (Formula-side):* Make `outgoing_damage_per` and `spell_power` stack **additively** (`1 + 0.37 + 0.32 = 1.69×` instead of `1.81×`) — shaves ~7–9 dmg off the top of every 4-item glass-cannon ult without hurting normal 1–2 item builds.
     - *Lever C (Item-side):* Tone `Mysterious Mushroom` from `+25% / +20%` to `+20% / +20%` (cuts peak combo from `1.81×` to `1.74×`).

2. **All-HP/STR vs. All-DR / Armor / Magic Resistance Stacking:**
   - **All-HP/STR** pushes Fire Knight from `180 HP` → **`299.4 HP + 30 Temp HP`** (~`354 EHP` with 7% DR) — roughly **2× survivability**, cleanly countered by `Titan's Fang` (`1.5%` Max HP = `+4.5` on-hit dmg vs 300 HP) and `Siegebreaker` (`+40%` vs Temp HP shield).
   - **All-DR + Armor / MR Stacking (Important after `de5aaf9`!):**
     - General DR caps at **40%** (`0.60×` taken).
     - Armor (basic attacks) and Magic Resistance (spells) each have **separate 40% caps** that multiply on top of DR!
     - Example: `Tough Stone` (20% DR) + `Crimson Hearthstone` (7% DR) + `Iron Bulwark` (up to 20% DR while CC'd → hits 40% DR cap) + `Spellward Ring` (22% MR) = **`1 - (0.60 × 0.78) = 53.2%` spell mitigation** (and a pure 2-stat stack at `40% DR + 40% Armor/MR` reaches **`64%` mitigation** against that damage type).
     - Counterplay exists (`Siegebreaker` pierces `35%` of DR), **but watch pure Armor/MR + DR hybrids in playtests** — if a tank stacking `Tough Stone + Scale Mail + Spellward Ring + Crimson Hearthstone` feels unkillable again, you can lower the Armor/MR PvP cap from `40%` to `30%` (in `player.py`).

3. **Uncapped CDR / MCR (`Ruby` / `Red Crystal`):**
   - Stacking two `Ruby` items hits `40% CDR` (bringing Fire Wizard's `48s` S4 down to **`28.8s`**, PA's `35s` S4 to **`21.0s`**, and Yurei's `20.4s` Stealth to **`12.2s`** — a 5s invulnerability every 12.2s = **41% invulnerability uptime!**). Worth keeping an eye on Yurei + double Ruby!

---

## 4. Group 1 — Casters

### 4.1 Fire Wizard

- **File:** [fire_wizard.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/fire_wizard.py)
- **Quick-Edit Lines:** Stats `L44` · Mana Costs `L68` · Cooldowns `L78` · Skill Damages & Slow Burn Config `L120`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 40 / 40 / 26 | 36 / 46 / 22 | **36 / 46 / 22** |
| **Max HP / Max MP** | 200 / 200 | 180 / 230 | **180 / 230** |
| **Base HP Regen / MP Regen** | 0.80 / 5.45 | 0.80 / 5.45 | **0.00** *(1.80 total)* / **5.45** *(7.75 total)* |
| **Base Atk / AS / BAT** | 0.1 / 100 / 1750ms | 0.1 / 100 / 1750ms | **0.8** / 100 / 1750ms *(5.2 × 2 = 10.4 / 1.43s = **7.25 DPS**)* |
| **Move Speed** | 2.20 | 2.20 | **2.20** |
| **Trait** | +10% Spell Power | +14% SP + 80/20 Slow Burn (1.5s) | **+10% SP + +20% Extra Slow Burn (5.0s, 0.5s ticks)** |

#### Skills Comparison (Note: Current effective damage = Instant × `1.20` with Slow Burn)

| Slot | Skill Name | `master` DMG | `c485ace` DMG | **Current Instant *(w/ +20% Burn)*** | MP *(Hist)* | CD *(Hist)* | DMG/MP *(w/ Burn)* | DMG/s *(w/ Burn)* | % of 185 HP *(w/ Burn)* | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Fireball | 14.3 | 14.8 | **12.1** *(14.5)* | 50 *(50)* | 7.0s *(7s)* | 0.29 | 2.07 | 7.8% | Short projectile (378u) |
| **S2** | Inferno Flames | 22.0 | 22.8 | **17.6** *(21.1)* | 75 *(75)* | 11.5s *(10s)* | 0.28 | 1.84 | 11.4% | 3 ground flames, non-stacking, 20s zone |
| **S3** | Incineration | 44.0 | 45.6 | **33.0** *(39.6)* | 100 *(100)* | 20.0s *(26s)* | 0.40 | 1.98 | 21.4% | Delayed burst AoE |
| **S4** | Fire Blast | 66.0 | 68.4 | **50.6** *(60.7)* | 200 *(200)* | 48.0s *(60s)* | 0.30 | 1.26 | 32.8% | **I-Frames**; massive vicinity blast |
| **Sp S1** | Fireball Barrage | 18.9 | 19.6 | **16.0** *(19.2)* | 50 *(50)* | 7.0s *(7s)* | 0.38 | 2.74 | 10.4% | 4 fireballs (33% each, 438u) |
| **Sp S2** | Inferno Flames Lv2 | 11.0 | 11.4 | **8.8** *(10.6)* | 80 *(80)* | 15.0s *(18s)* | 0.13 | 0.70 | 5.7% | 11 wide ground flames (half dmg, non-stacking) |
| **Sp S3** | Flame Spire | 30.8 | 31.9 | **26.2** *(31.4)* | 80 *(80)* | 20.0s *(26s)* | 0.39 | 1.57 | 17.0% | Moving spire, repeats 2× (280u) |
| **Sp S4** | Fireblast *(Giant Ball)* | 59.4 *(Arena)* | 75.2 *(70s)* | **56.1** *(67.3)* | 200 *(160→200)* | 54.0s *(60→70s)* | 0.34 | 1.25 | **36.4%** | **I-Frames**; giant forward ball + 4 non-stacking trailing blasts (~620u) |

- **Changes & Balance Notes:**
  - *Yours + Rework:* Lowered STR/AGI (`40/26 → 36/22`) and raised INT (`40 → 46`) to sharpen glass-cannon caster identity; reworked Sp S4 from full-arena burst into a directional giant fireball + 4 non-stacking blasts; recently updated trait to `+10%` SP + full `100%` instant + `+20%` Slow Burn over 5s.
  - *Watchpoints:* Base `S1–S4` tooltips show `12.1 / 17.6 / 33.0 / 50.6` (instant only), so remember the true effective damage is **20% higher** (`14.5 / 21.1 / 39.6 / 60.7`, Sp S4 `67.3`). Also his `base_attack_damage` (`0.8`) gives `7.25` basic DPS due to double-slash — consider lowering `base_atk` back toward `0.2–0.4` if you want melee attacks to be a weaker fallback than spells.

---

### 4.2 Wanderer Magician

- **File:** [wanderer_magician.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/wanderer_magician.py)
- **Quick-Edit Lines:** Stats `L71` · Mana Costs `L87` · Cooldowns `L97` · Skill Damages `L141`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 40 / 36 / 35 | 40 / 36 / 35 | **37 / 36 / 35** |
| **Max HP / Max MP** | 200 / 180 | 200 / 180 | **185 / 180** |
| **Base HP Regen / MP Regen** | 0.60 / 6.75 | 0.60 / 5.80 | **0.00** *(1.85)* / **5.80** *(**9.12** Basic / **9.88** Sp)* |
| **Base Atk / AS / BAT** | 0.2 / 100 / 1600ms | 0.2 / 100 / 1600ms | **0.6** / 100 / 1600ms *(7.6 / 1.19s = **6.41 DPS**)* |
| **Move Speed** | 2.20 | 2.20 | **2.20** |
| **Trait** | +20% → +30% Mana Regen | +20% → +30% Mana Regen | **+20% → +30% Mana Regen** |

#### Skills Comparison

| Slot | Skill Name | `master` DMG/Heal | `c485ace` DMG/Heal | **Current DMG/Heal** | MP *(Hist)* | CD *(Hist)* | Eff/MP | Eff/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Starlight | 7.5 *(avg 15.8)* | 7.5 *(avg 15.0)* | **9.5** *(avg **19.0**)* | 55 *(65)* | 6.0s *(8s)* | 0.35 *(avg)* | 3.17 *(avg)* | 10.3% *(avg)* | RNG 1.4×–2.6× (avg 2.0×), 852u |
| **S2** | Healing Wind | 40.0 Heal | 40.0 Heal | **28.0 Heal** | 125 *(150)* | 20.0s *(24s)* | 0.22 | 1.40 | 15.1% Heal | AoE heal for self & allies |
| **S3** | Energy Blast | 34.0 *(26+8)* | 34.0 *(26+8)* | **37.0** *(29+8)* | 110 *(125)* | 13.0s *(17s)* | 0.34 | 2.85 | 20.0% | 0.8s delay at enemy pos, 20% Slow |
| **S4** | Arcane Orb | 40.0 | 40.0 | **46.0** | 155 *(175)* | 44.0s *(60s)* | 0.30 | 1.05 | 24.9% | **I-Frames**; 2.7s channel (3.0s cast), 1176u + 3% aura ticks |
| **Sp S1** | Starlight Lv2 | 7.5 ×3 | 7.5 ×3 *(45 avg)* | **9.5 ×3** *(avg **57.0**)* | 55 *(65)* | 6.0s *(8s)* | **1.04** *(all 3)* | **9.50** *(all 3)* | **30.8%** *(all 3)* | 3 stars, 1.4×–2.6× each! |
| **Sp S2** | Healing Wind Lv2 | 50.0 Heal | 50.0 Heal | **35.0 Heal** | 125 *(150)* | 20.0s *(24s)* | 0.28 | 1.75 | 18.9% Heal | Faster AoE heal rate |
| **Sp S3** | Energy Blast Lv2 | 42.0 *(34+8)* | 42.0 *(34+8)* | **45.0** *(37+8)* | 110 *(125)* | 13.0s *(17s)* | 0.41 | 3.46 | 24.3% | 0.8s delay at enemy pos, 40% Slow |
| **Sp S4** | Curse of Affliction | 80.0 *(20s)* | 80.0 *(20s)* | **74.0** *(14s)* | 155 *(175)* | 44.0s *(60s)* | **0.48** | **1.68** | **40.0%** | **I-Frames**; guaranteed 14s DoT + 20% Slow |

- **Changes & Balance Notes:**
  - *Rebalance + PC edits:* Smoothed Starlight RNG (`1×–4×` → `1.4×–2.6×`), tuned MP regen to `9.12/9.88` (highest in game), shortened Arcane Orb cast to 3s, trimmed S2 heal (`40/50 → 28/35`), shortened ALL cooldowns (`8/24/17/60s → 6/20/13/44s`) and lowered all mana costs while bumping S1/S3/S4 damage (`7.5→9.5`, `34/42→37/45`, `40→46`).
  - *Watchpoints:* Check **`Special S1` (3 stars × 19 avg = `57` damage on a `6s` CD for `55 MP`)** and **`Special S4 Curse of Affliction` (`74.0` damage over `14s` on `44s` CD)** — with Spell Power items, Curse alone can tick for `100–134` guaranteed damage. Check if `special_starlight_damage_mult` needs a reduction (e.g., `0.60–0.70×` per star in Special) or if `Curse` should sit around `60–64`.

---

### 4.3 Water Princess

- **File:** [water_princess.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/water_princess.py)
- **Quick-Edit Lines:** Stats `L61` · Mana Costs `L82` · Cooldowns `L87` · Skill Damages `L101`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 38 / 48 / 20 | 38 / 48 / 20 | **37 / 48 / 20** |
| **Max HP / Max MP** | 190 / 240 | 190 / 240 | **185 / 240** |
| **Base HP Regen / MP Regen** | 0.80 / 6.35 | 0.80 / 6.35 | **0.00** *(1.85)* / **6.35** *(8.75 total)* |
| **Base Atk / AS / BAT** | 0.0 / 60 / 3700ms *(3.57s!)* | 0.0 / 90 / 2700ms | **0.0 / 90 / 2700ms** *(3-hit = 14.4 / 2.45s = **5.87 DPS**)* |
| **Move Speed** | 2.04 | 2.04 | **2.04** |
| **Trait** | Delayed Mana (-20% / -25%) | Delayed Mana (-20% / -25%) | **Delayed Mana (-20% Basic / -25% Special)** |

#### Skills Comparison *(Real MP = 80% Basic / 75% Special of displayed cost)*

| Slot | Skill Name | `master` DMG/Heal | `c485ace` DMG/Heal | **Current DMG/Heal** | Disp → **Real MP** | CD *(Hist)* | Eff/Real MP | Eff/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Aqua Mend | 20 *(+10 enemy heal)* | 15 *(+8 self-heal)* | **16.0** *(+aura)* | 80 → **64** | 8.5s *(10s)* | 0.25 | 1.88 | 8.6% | 3.0s rain: standing still gives +20% Heal Resto & +20% HP Regen |
| **S2** | Monsoon Torrent | ~20.5 *(tooltip 85.8!)* | 34.0 *(160 real MP)* | **34.0** | 160 → **128** | 20.0s *(26s)* | 0.27 | 1.70 | 18.4% | 2 rains (24) + 5 vortices (10), non-stacking |
| **S3** | Tidal Blessing | 35.0 Heal | 35.0 Heal | **26.0 Heal** | 200 → **160** | 26.0s *(40→32s)* | 0.16 | 1.00 | 14.1% Heal | 14 instant + 12 HoT over 2.5s (self-only) |
| **S4** | Leviathan's Vortex | 60.7 | 60.0 | **60.7** | 240 → **192** | 52.0s *(65s)* | 0.32 | 1.17 | 32.8% | **I-Frames**; Freeze/Stun vortex |
| **Sp S1** | Glacial Surge | 25.0 | 20.0 | **21.0** | 80 → **60** | 8.5s *(10s)* | 0.35 | 2.47 | 11.4% | **2.5s Freeze/Stun** (5 surge + 16 burst) |
| **Sp S2** | Abyssal Deluge | ~26 *(tooltip 187!)* | 48.0 *(150 real MP)* | **48.0** | 160 → **120** | 20.0s *(26s)* | **0.40** | 2.40 | 25.9% | Rains 28 + Vortex 9 + Shot 11 (non-stacking), **50% Slow** |
| **Sp S3** | Oceanic Renewal | 40.0 Heal | 40.0 Heal | **30.0 Heal** | 200 → **150** | 26.0s *(40→32s)* | 0.20 | 1.15 | 16.2% Heal | 7 instant + 23 Twin Tides over 4.8s (self-only) |
| **Sp S4** | Maelstrom Surge | 70.7 *(tooltip 115)* | 65.0 | **70.7** | 240 → **180** | 52.0s *(65s)* | **0.39** | 1.36 | **38.2%** | **I-Frames**; Freeze/Stun across lane |

- **Changes & Balance Notes:**
  - *Rebalance + Yours:* Fixed the sluggish `3.57s` basic attack (`2.45s` now), fixed inflated S2/Sp S2 tooltips & enforced non-stacking waves, converted Sp S2 from Freeze to 50% Slow, recently reworked S1 to `16` burst + `+20%` Healing/Regen aura (`80` disp / `64` real MP), reverted S4 freeze duration to original, and trimmed S3 heal (`35/40 → 26/30`) + lowered CDs (`10/26/40/65s → 8.5/20/26/52s`).
  - *Watchpoints:* **`Special S1 Glacial Surge` (`8.5s` CD, `60` real MP, `2.5s` hard Freeze/Stun)** is one of the highest-value CC buttons in the game — watch whether chaining `Sp S1 → Sp S2 → Sp S4` feels oppressive in 1v1 PvP.

---

## 5. Group 2 — Assassins & Ranged

### 5.1 Wind Hashashin

- **File:** [wind_hashashin.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/wind_hashashin.py)
- **Quick-Edit Lines:** Stats `L143` · Mana Costs `L167` · Cooldowns `L174` · Skill Damages `L198`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 38 / 40 / 24 | 38 / 40 / 24 | **36 / 40 / 32** *(+8 AGI!)* |
| **Max HP / Max MP** | 190 / 200 | 190 / 200 | **180 / 200** |
| **Base HP Regen / MP Regen** | 0.82 / 5.50 | 0.82 / 5.50 | **0.00** *(1.80)* / **5.50** *(7.50 total)* |
| **Base Atk / AS / BAT** | 0.0 / 105 / 1700ms | 0.0 / 105 / 1700ms | **1.8 / 105 / 1450ms** *(8.2 / 1.06s = **7.75 DPS**)* |
| **Move Speed** | 2.64 | 2.64 | **2.64** *(fastest base MS)* |
| **Trait** | 15% Mana Reduction | 15% Mana Reduction | **15% Mana Reduction** *(pre-baked into costs)* |

#### Skills Comparison

| Slot | Skill Name | `master` DMG | `c485ace` DMG | **Current DMG** | Real MP | CD *(Hist)* | DMG/MP | DMG/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Wind Dash | 10.0 | 10.0 | **16.0** | 42 | 6.0s *(7s)* | 0.38 | 2.67 | 8.6% | 500u dash, castable in air |
| **S2** | Tornado Slash | 23.0 | 23.0 | **23.0** | 59 | 8.5s *(10s)* | 0.39 | 2.71 | 12.4% | 915u tornado, 50% Slow (1.4s) |
| **S3** | Enslice | 33.0 | 33.0 | **33.0** | 110 | 17.0s *(26s)* | 0.30 | 1.94 | 17.8% | Instant catch & slice |
| **S4** | Omnislash | 60.0 | 52.0 | **66.0** | 170 | 48.0s *(60s)* | 0.39 | 1.38 | **35.7%** | **I-Frames**; 450u dash lock-on (`16.5 × 4`), jumps targets on kill |
| **Sp S1** | Wind Dash Lv2 | 10.0 | 12.0 | **20.0** | 42 | 6.0s *(7s)* | **0.48** | **3.33** | 10.8% | 700u dash + 6 wind gusts (slow, 1 hit/cast), air-castable |
| **Sp S2** | Enslice *(Slot swap)* | 33.0 | 33.0 | **33.0** | 85 | 12.0s *(15s)* | 0.39 | 2.75 | 17.8% | Instant catch & slice |
| **Sp S3** | Tornado Slash Lv3 | 50.0 | 50.0 | **50.0** | 127 | 19.0s *(30s)* | 0.39 | **2.63** | 27.0% | 943u flaming tornado, **1.8s Airborne** |
| **Sp S4** | Mark of Death | 76.0 | 64.0 | **74.0** | 170 | 48.0s *(60s)* | **0.44** | **1.54** | **40.0%** | **I-Frames**; 550u dash, spawns up to 5 clones + 3 hero clones (`11×4 + 2.5×4×3`) |

- **Changes & Balance Notes:**
  - *Rebalance:* Reworked S4/Sp S4 into the directional dash lock-on (`450u`/`550u`) with clone spawns; `c485ace` had trimmed S4 down to `52 / 64` at `60s` CD.
  - *Post-`c485ace` buffs (the cause of your `100+` S4 playtest!):* AGI jumped `24 → 32`, `base_atk 0.0 → 1.8`, `BAT 1700 → 1450ms`, S1 `10/12 → 16/20`, S3 CD `26/30s → 17/19s`, and S4 jumped back up to **`66 / 74` on a `48s` CD**.
  - *Suggested Tuning Targets:* If you want Wind Hashashin to stay fast and stylish without one-shotting at 4 items, consider trimming `raw_atk4_dmg` (`16.5 → 13.5–14.5`, giving `54–58` Basic S4), `raw_sp_atk4_dmg` (`11.0 → 9.0–9.5`, giving `66–68` Sp S4), and/or pulling `base_attack_damage` from `1.8 → 0.8–1.0` so basic attacks don't match pure AA carries while he also owns top-tier spell burst.

---

### 5.2 Phantom Assassin

- **File:** [phantom_assassin.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/phantom_assassin.py)
- **Quick-Edit Lines:** Stats `L62` · Mana Costs `L81` · Cooldowns `L86` · Skill Damages `L130`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 40 / 40 / 30 | 37 / 40 / 30 | **37 / 40 / 34** *(+4 AGI)* |
| **Max HP / Max MP** | 200 / 200 | 185 / 200 | **185 / 200** |
| **Base HP Regen / MP Regen** | 0.80 / 5.70 | 0.80 / 5.70 | **0.00** *(1.85)* / **5.70** *(7.70 total)* |
| **Base Atk / AS / BAT** | 0.3 / 110 / 1600ms | 0.3 / 110 / 1600ms | **1.8 / 110 / 1450ms** *(8.6 / 1.01s = **9.85 DPS w/ crit!**)* |
| **Move Speed** | 2.42 | 2.42 | **2.42** |
| **Trait** | *(None)* | 18% Crit / +85% Crit DMG | **18% Crit Chance, +85% Crit Damage** |

#### Skills Comparison

| Slot | Skill Name | `master` DMG | `c485ace` DMG | **Current DMG** | MP *(Hist)* | CD *(Hist)* | DMG/MP | DMG/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Void Slash | 12.0 | 12.0 | **18.0** | 40 *(40)* | **5.5s** *(8s)* | **0.45** | **3.27** | 9.7% | 387u slash projectile |
| **S2** | Step Back | 19.0 | 19.0 | **19.0** | 70 *(70)* | 12.0s *(15s)* | 0.27 | 1.58 | 10.3% | 200u back-dash, 70% Slow (1.5s) + micro-stun |
| **S3** | Iaido Casualty | 25.0 | 25.0 | **25.0** | 90 *(90)* | 16.0s *(20s)* | 0.28 | 1.56 | 13.5% | 400u dash-through, 1.0s Freeze (0.5s delay) |
| **S4** | Thousand Cuts | 40.0 | 42.0 | **56.0** | 150 *(125→150)* | **35.0s** *(32→45s)* | 0.37 | **1.60** | 30.3% | **I-Frames**; 500u dash, **1.3s Airborne** |
| **Sp S1** | Void Slash Lv2 | 20.4 | 20.4 | **30.6** | 40 *(40)* | **5.5s** *(8s)* | **0.77** | **5.56** | 16.5% | 18.0 + delayed 12.6 (70%) slash! |
| **Sp S2** | Step Back Lv2 | 25.0 | 25.0 | **25.0** | 70 *(70)* | 10.0s *(12s)* | 0.36 | 2.50 | 13.5% | 200u back-dash, 70% Slow (1.5s) + micro-stun |
| **Sp S3** | Iaijutsu | 30.0 | 30.0 | **30.0** | 90 *(90)* | 14.0s *(18s)* | 0.33 | 2.14 | 16.2% | 400u dash-through, 1.0s Freeze (0.5s delay) |
| **Sp S4** | Thousand Cuts Lv2 | 45.0 | 47.0 | **64.0** | 150 *(125→150)* | **35.0s** *(30→45s)* | **0.43** | **1.83** | 34.6% | **I-Frames**; 500u dash, **1.3s Airborne** |

- **Changes & Balance Notes:**
  - *Rebalance (`c485ace`):* Added the `18% / +85%` Crit trait, trimmed STR `40 → 37`, set S4 to `42 / 47` at `45s` CD / `150 MP`.
  - *Post-`c485ace` buffs:* Huge buffs across both AA and skills (`AGI 30 → 34`, `base_atk 0.3 → 1.8`, `BAT 1600 → 1450ms`, `S1 12 → 18` at `5.5s` CD, `S4 42/47 → 56/64` at `35s` CD).
  - *Watchpoints:* Right now PA is **#1 in Basic DPS (`9.85` / `11.82` Special)** AND has the **fastest high-damage invulnerable S4 (`35s` CD)** AND **`30.6` Special S1 every `5.5s` for `40 MP`**. Decide whether PA's identity is a **crit auto-attack assassin** (if so, trim `S1` back to `13–14` and `S4` back to `44–48 / 52–56` or `42–45s` CD) or a **skill-burst assassin** (if so, tone `base_atk`/`BAT` down).

---

### 5.3 Yurei

- **File:** [yurei.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/yurei.py)
- **Quick-Edit Lines:** Stats `L274` · Mana Costs `L290` · Cooldowns `L297` · Skill Damages `L313`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 36 / 40 / 37 | 36 / 40 / 33 | **37 / 40 / 33** |
| **Max HP / Max MP** | 180 / 200 | 180 / 200 | **185 / 200** |
| **Base HP Regen / MP Regen** | 0.75 / 5.70 | 0.75 / 5.70 | **0.00** *(1.85)* / **5.70** *(7.70 total)* |
| **Base Atk / AS / BAT** | 0.5 / 100 / 1500ms | 0.5 / 100 / 1500ms | **1.8** / 100 / 1500ms *(8.4 / 1.13s = **7.45 DPS**)* |
| **Move Speed** | 2.31 | 2.31 | **2.31** |
| **Trait** | 15% Cooldown Reduction | 15% Cooldown Reduction | **15% Cooldown Reduction** *(pre-baked into CDs)* |

#### Skills Comparison

| Slot | Skill Name | `master` DMG | `c485ace` DMG | **Current DMG** | MP *(Hist)* | Real CD *(Hist)* | DMG/MP | DMG/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Cursed Seal | 12.0 | 12.0 | **19.0** | 50 *(50)* | 9.35s *(9.35s)* | 0.38 | 2.03 | 10.3% | **2.0s Root** |
| **S2** | Phantom Apparition | 15.0 | 15.0 | **20.0** *(14+6)* | 70 *(70)* | 11.9s *(11.9s)* | 0.29 | 1.68 | 10.8% | 7.0s hunting ghost (reverses 1s if passed), explodes for **1.5s Freeze** |
| **S3** | Banshee's Wail | 20.0 | 20.0 | **30.0** | 110 *(110)* | 19.55s *(19.55s)* | 0.27 | 1.53 | 16.2% | Fast lane spirit line, **2.0s Freeze** |
| **S4** | Spectral Veil | 0.0 *(5s)* | 0.0 *(6s)* | **0.0** *(5.0s)* | 120 *(80→120)* | **20.4s** *(21.3→25.5s)* | — | — | — | **5.0s Stealth + Invuln** (attacks expose briefly; skill/dmg breaks) |
| **Sp S1** | Abyssal Seal | 20.0 | 20.0 | **29.0** | 80 *(80)* | 14.45s *(17→14.45s)* | 0.36 | 2.01 | 15.7% | Enlarged seal, **2.5s Root** |
| **Sp S2** | Twin Apparitions | 15.0 ×2 | 15.0 ×2 | **20.0** ×2 | 70 *(70)* | 11.9s *(11.9s)* | 0.29 *(0.57 ×2)* | 1.68 | 10.8% *(21.6% ×2)* | Forward + backward 7.0s ghosts, **1.5s Freeze** each |
| **Sp S3** | Soul Shatter | 30.0 | 30.0 | **42.0** | 110 *(110)* | 19.55s *(19.55s)* | 0.38 | 2.15 | 22.7% | 1.4× spirit line, **2.4s Freeze** |
| **Sp S4** | Haunting Vanish | 17.5 *(5s)* | 17.5 *(6s)* | **24.9** *(5.0s)* | 120 *(80→120)* | **20.4s** *(21.3→25.5s)* | 0.21 | 1.22 | 13.5% | **5.0s Stealth + Invuln** + spawns 1.5s Freeze ghost |

- **Changes & Balance Notes:**
  - *Rebalance (`c485ace`):* Reworked S2 ghosts (7s hunt, reverse, explode on expiry), S3 sweeping spirit line, and S4 stealth counterplay (vulnerable during basic attacks).
  - *Post-`c485ace` buffs:* `base_atk 0.5 → 1.8`, `S1 12/20 → 19/29`, `S2 15 → 20`, `S3 20/30 → 30/42`, `Sp S4 17.5 → 24.9`, and `S4` base CD dropped `30s → 24s` (`20.4s` after trait).
  - *Watchpoints:* Because she has **no burst S4** in Basic mode, higher S1–S3 damage makes sense, **but** test `S3 (30/42, 2.0–2.4s Freeze) → S1 (19/29, 2.0–2.5s Root) → S2 (20, 1.5s Freeze)` + `8.4` basic attacks (`69–91` combo damage while the enemy is locked down for ~5s!) AND test **double `Ruby` (`12.2s` CD on 5s Stealth)**.

---

### 5.4 Forest Ranger

- **File:** [forest_ranger.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/forest_ranger.py)
- **Quick-Edit Lines:** Stats `L49` · Mana Costs `L65` · Cooldowns `L77` · Skill Damages `L113`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 32 / 52 / 30 | 32 / 52 / 30 | **34 / 52 / 30** |
| **Max HP / Max MP** | 160 / 260 | 160 / 260 | **170 / 260** *(lowest HP, highest MP)* |
| **Base HP Regen / MP Regen** | 0.80 / 5.20 | 0.80 / 5.20 | **0.00** *(1.70)* / **5.20** *(7.80 total)* |
| **Base Atk / AS / BAT** | 0.1 / 100 / 1800ms | 0.1 / 120 / 1800ms | **0.5 / 120 / 1700ms** *(6.5 / 1.13s = **5.74 DPS**, **11.5–16.4 Hasted**)* |
| **Move Speed** | 2.53 | 2.53 | **2.53** |
| **Trait** | 10% Lifesteal, 200% Mana as Dmg | +20% Base AS added | **10% Lifesteal, +20% Base AS, 200% Mana as Damage** *(25% vs non-heroes)* |

#### Skills Comparison *(Note: PvP Mana as Damage refunds `200%` of skill damage dealt)*

| Slot | Skill Name | `master` DMG | `c485ace` DMG | **Current DMG** | MP *(Net PvP MP)* | CD *(Hist)* | DMG/MP | DMG/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Haste | +300 AS / 1.5× MS (6s) | +150 AS / 1.4× MS (8s) | **+150 AS / +40% MS (8s)** | 125 | **22.0s** *(22→28s)* | — | — | — | **Dodge Roll I-Frames**; interval drops `1.13s → 0.57s`! |
| **S2** | Magic Arrow | 10.0 | 10.0 | **12.0** | 100 *(Net 76)* | 7.5s *(7s)* | 0.12 *(0.16 net)* | 1.60 | 6.5% | Counts as basic attack (procs on-hit/crit!), **1.5s Root** |
| **S3** | Arrow Volley | 15.0 | 15.0 | **20.0** | 170 *(Net 130)* | 13.0s *(12s)* | 0.12 *(0.15 net)* | 1.54 | 10.8% | 3 spiky arrows (400u), **2.0s Root** |
| **S4** | Powershot | 48.0 *(40×1.2)* | 38.4 *(32×1.2)* | **43.2** *(36×1.2)* | 220 *(Net 133.6)* | 34.0s *(30s)* | 0.20 *(0.32 net)* | 1.27 | 23.4% | **Short I-Frames**; fast piercing beam |
| **Sp S1** | Haste Lv2 | +350 AS / 1.5× MS (6s) | +180 AS / 1.5× MS (8s) | **+180 AS / +50% MS (8s)** | 125 | **22.0s** *(22→28s)* | — | — | — | **Dodge Roll I-Frames**; interval drops `1.13s → 0.52s`! |
| **Sp S2** | Magic Arrow Lv2 | 15.0 | 15.0 | **15.0** | 100 *(Net 70)* | 7.5s *(7s)* | 0.15 *(0.21 net)* | 2.00 | 8.1% | Counts as basic attack, Poison Slow **80%/50%** (1s/2s) |
| **Sp S3** | Raining Arrow | 25.0 | 25.0 | **25.0** | 200 *(Net 150)* | 20.0s *(25s)* | 0.13 *(0.17 net)* | 1.25 | 13.5% | Single-target barrage on closest enemy, **2.0s Root** |
| **Sp S4** | Death Beam | 70.0 | 70.0 | **70.0** | 250 *(Net 110)* | **52.0s** *(90→70s)* | 0.28 *(0.64 net)* | 1.35 | **37.8%** | **I-Frames**; massive lane laser (+140 MP refund in PvP) |

- **Changes & Balance Notes:**
  - *Rebalance + Yours:* Trimmed Haste from `+300/+350 AS` to `+150/+180 AS` for `8s`, nerfed non-hero Mana as Damage to `25%`, bumped STR `32 → 34` (`170 HP`), shortened Powershot charge i-frames.
  - *Post-`c485ace` buffs:* `BAT 1800 → 1700ms`, `base_atk 0.1 → 0.5`, `Haste CD 28s → 22s`, `S2/S3/S4` bumped (`10→12`, `15→20`, `38.4→43.2`), and **`Sp S4 Death Beam CD 70s → 52s`**.
  - *Watchpoints:* Check **`S2 Magic Arrow`** (counts as a basic attack, so `Mercy Flintlock` / `Machete` / `Titan's Fang` / `Mana Leech` all proc on it!) and whether **`52s` Death Beam** (`70` near-undodgeable dmg + `140` MP refund) feels too frequent compared to `60–65s`.

---

## 6. Group 3 — Bruisers & Tanks

### 6.1 Fire Knight

- **File:** [fire_knight.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/fire_knight.py)
- **Quick-Edit Lines:** Stats `L60` · Mana Costs `L76` · Cooldowns `L86` · Skill Damages `L116`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | **42** *(+20 HP)* / 36 / 33 | **42** *(+20 HP)* / 36 / 33 | **35** *(+5 HP)* / 36 / 33 *(**-50 HP!**)* |
| **Max HP / Max MP** | **230** / 180 | **230** / 180 | **180** / 180 |
| **Base HP Regen / MP Regen** | 0.85 / 5.05 | 0.85 / 5.05 | **0.15** *(1.90)* / **5.05** *(**6.85** — lowest)* |
| **Base Atk / AS / BAT** | **3.4** / 60 / 1800ms *(10.0 dmg)* | **3.4** / 60 / 1800ms | **1.6** / 60 / 1800ms *(8.2 / 1.94s = **4.24 DPS** — lowest!)* |
| **Move Speed** | 1.76 | 1.94 | **1.94** |
| **Trait** | +15% Base Health Regen | +15% Base Health Regen | **+15% Base Health Regen** |

#### Skills Comparison

| Slot | Skill Name | `master` DMG | `c485ace` DMG | **Current DMG** | MP | CD *(Hist)* | DMG/MP | DMG/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Scorching Slash | 12.0 | 12.0 | **12.0** | 30 | 6.5s *(5s)* | 0.40 | 1.85 | 6.5% | Counts as basic attack (procs on-hit/crit!) |
| **S2** | Eruption | 28.0 | 28.0 | **24.0** | 80 | 17.0s *(20s)* | 0.30 | 1.41 | 13.0% | **1.6s Airborne** |
| **S3** | Incendiary | 42.0 | 42.0 | **30.0** | 150 | 22.0s *(27s)* | 0.20 | 1.36 | 16.2% | Delayed explosion AoE |
| **S4** | Fire of Destruction | 65.0 | 65.0 | **50.0** | 180 | 50.0s *(60s)* | 0.28 | 1.00 | 27.0% | **I-Frames**; flame stream + final blast |
| **Sp S1** | Scorching Slash Lv2 | 14.0 *(+2 burn)* | 14.0 *(+2 burn)* | **14.0** *(+2 burn)* | 21 | 3.5s *(2.5→3.5s)* | **0.67** | **4.00** | 7.6% | Counts as basic attack, +2 burn (10s) |
| **Sp S2** | Eruption Lv2 | 12.4 ×3 *(37.2 max)* | 12.4 ×3 *(37.2 max)* | **10.8 ×3** *(32.4 max + 4 burn)* | 80 | 17.0s *(20s)* | 0.41 *(all 3)* | 1.91 | 17.5% *(all 3)* | 3 cascading stationary pillars, **2.2s max chained Airborne** |
| **Sp S3** | Scorching Tornado | 40.0 *(+10 burn)* | 40.0 *(+10 burn)* | **40.0** *(+10 burn)* | 150 | 22.0s *(27s)* | 0.27 *(0.33 w/ burn)* | 1.82 | 21.6% *(27% w/ burn)* | **2.0s Airborne**, +10 burn (10s) |
| **Sp S4** | Hellfire Blast | 80.0 *(+10 burn)* | 80.0 *(+10 burn)* | **64.0** *(+10 burn)* | 180 | 50.0s *(60s)* | 0.36 *(0.41 w/ burn)* | 1.28 | 34.6% *(40% w/ burn)* | **I-Frames**; wave + huge blast + 10 burn (10s) |

- **Changes & Balance Notes:**
  - *Rebalance (`c485ace`):* Improved MS (`1.76 → 1.94`), tuned Sp S1 CD (`2.5s → 3.5s`), reworked Sp S2 into 3 stationary cascading eruptions (`2.2s` max airborne).
  - *Post-`c485ace` nerfs (Why he currently feels weak!):* Lost **50 base HP** (`230 → 180`), lost `1.8` `base_atk` (`3.4 → 1.6`, dropping basic DPS to **4.24 — dead last**), and lost damage on `S2 (28→24)`, `S3 (42→30)`, `S4 (65→50)`, `Sp S4 (80→64)` while only getting modest CD trims (`20/27/60s → 17/22/50s`).
  - *Suggested Buff Levers:* Restore his bruiser HP pool (`STR 40–42` + `bonus_hp 10–15` = **`210–225 HP`**), bump basic attack threat (`base_as 60 → 80` or `base_atk 1.6 → 2.6–3.0` so basic DPS reaches `~5.8–6.8`), and restore `S3` to `34–36` / `S4` to `54–58` so he feels like a real frontline juggernaut again.

---

### 6.2 Chthulu

- **File:** [chthulu.py](file:///d:/Game/HERO%20FIGHTING/hero_codes/chthulu.py)
- **Quick-Edit Lines:** Stats `L48` · Mana Costs `L67` · Cooldowns `L74` · Skill Damages `L80`

#### Chassis History

| Stat | `master` (`7bbcb55`) | `c485ace` | Current (`de5aaf9`) |
| :--- | :---: | :---: | :---: |
| **STR / INT / AGI** | 40 / 40 / 25 | 40 / 40 / 25 | **37 / 40 / 25** *(5.5× STR/INT, 0.25× AGI)* |
| **Max HP / Max MP** | 220 / 220 | 220 / 220 | **203.5 / 220** *(highest base HP)* |
| **Base HP Regen / MP Regen** | 0.90 / 5.20 | 0.90 / 5.20 | **0.05** *(1.90)* / **5.20** *(7.20 total)* |
| **Base Atk / AS / BAT** | 2.5 / 100 / 1900ms | 2.5 / 100 / 1900ms | **2.5 / 100 / 1900ms** *(8.75 / 1.52s = **5.76 DPS**)* |
| **Move Speed** | 1.10 *(0.50×)* | 1.54 *(0.70×)* | **1.54** *(**3.08** during Flight!)* |
| **Trait** | +10% STR/INT, +5% AGI Scaling | +10% STR/INT, +5% AGI Scaling | **+10% STR/INT (`5.5×`), +5% AGI (`0.25×`)** |

#### Skills Comparison

| Slot | Skill Name | `master` DMG | `c485ace` DMG | **Current DMG** | MP | CD *(Hist)* | DMG/MP | DMG/s | % of 185 HP | Notes / CC / I-Frames |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **S1** | Eldritch Flight | 0 *(10s?)* | 0 *(8s)* | **0** *(+100% MS, 8.0s)* | 50 | 18.0s *(20s)* | — | — | — | Speed surges `1.54 → 3.08` (fastest hero while flying!) |
| **S2** | Abyssal Mire | 15.0 | 15.0 | **15.0** | 80 | 17.0s *(20s)* | 0.19 | 0.88 | 8.1% | **70% Slow for 4.0s** |
| **S3** | Void Miasma | 20.0 | 20.0 | **20.0** | 100 | 24.0s *(30s)* | 0.20 | 0.83 | 10.8% | **5.0s Silence** fog + 10 toxic clouds around self |
| **S4** | Cataclysmic Burst | 60.0 | 64.0 | **58.0** *(costs **10 HP**)* | 200 | 50.0s *(75→60s)* | 0.29 | 1.16 | 31.4% | **Windup I-Frames**; 30% windup slow → 3-stage blast + 45% slow (3.0s) |
| **Sp S1** | Eldritch Flight Lv2 | 0 | 0 *(11s)* | **0** *(+100% MS, 11.0s)* | 50 | 18.0s *(20s)* | — | — | — | `61%` uptime of `3.08` flight speed! |
| **Sp S2** | Tide of Dread | 10.0 | 22.0 | **22.0** | 80 | 17.0s *(20s)* | 0.28 | 1.29 | 11.9% | Up to 10 non-stacking static mires, **70% Slow for 5.5s** |
| **Sp S3** | Plague of Silence | 20.0 | 20.0 | **20.0** | 100 | 24.0s *(30s)* | 0.20 | 0.83 | 10.8% | **5.0s Silence** fog + 20 denser clouds |
| **Sp S4** | Eldritch Cataclysm | 72.0 | 74.0 | **66.0** *(costs **15 HP**)* | 200 | 50.0s *(75→60s)* | 0.33 | 1.32 | 35.7% | **Windup I-Frames**; self-cost scales with Spell Power! |

- **Changes & Balance Notes:**
  - *Rebalance + Yours:* Grounded MS improved `1.10 → 1.54` with `+100%` Flight (`3.08`), capped Tide of Dread at 10 non-stacking mires, added S4 windup i-frames + 30%/45% tiered slow + `10/15 HP` self-cost, shortened CDs (`20/20/30/75s → 18/17/24/50s`), trimmed STR `40 → 37` (`203.5 HP`) and S4 `64/74 → 58/66`.
  - *Watchpoints:* Overall one of the **best-balanced heroes** right now — high base HP (`203.5`), strong control (70% Slow + 5s Silence), clear weaknesses (slow when Flight is down, low basic DPS `5.76`, self-HP tax on S4). Just double-check that `10/15 HP` self-damage scaling with Spell Power doesn't punish Spell Power builds too harshly (at `+32%` SP, Sp S4 costs `19.8 HP`!).

---

## 7. Recommended Rebalance Workflow (Focused Pass Plan)

To avoid long, messy sessions and keep every change testable on your PC:

1. **Read this doc on your PC** and jot down your desired edits per group using the exact Quick-Edit line numbers above (or send me your list per group!).
2. **Work in 3 Focused Passes:**
   - **Pass 1 — Group 1 (Casters):** Fire Wizard (`base_atk`, Slow Burn ceiling), Wanderer Magician (`Sp S1` & `Curse`), Water Princess (`Sp S1` Freeze & `Sp S4`).
   - **Pass 2 — Group 2 (Assassins & Ranged):** Wind Hashashin (chassis + S4 scaling), Phantom Assassin (AA vs. skill budget + S4 CD), Yurei (`S1–S3` combo + Stealth CDR), Forest Ranger (`Haste` CD + `Death Beam` CD).
   - **Pass 3 — Group 3 (Bruisers & Tanks) + Item Ceiling Check:** Buff Fire Knight back into a true frontline bruiser, sanity-check Chthulu, and decide if `Outgoing × Spell Power` stacking or `Armor / MR` PvP caps need a tweak.
3. **Final Step — Official ML Bot Retrain:** Wait until **all** hero + item numbers are locked before running the final Official ML Bot retrain (`ai_models/`) so we only train once on the final balance!
