# serialize_hero — Complete Player & Summon Network Sync Guide

> [!NOTE]
> Updated for `prototype/v1.1-all-in-one` covering all 9 hero subclasses (`Fire_Wizard`, `Wanderer_Magician`, `Fire_Knight`, `Wind_Hashashin`, `Water_Princess`, `Forest_Ranger`, `Yurei`, `Chthulu`, `Phantom_Assassin`) and `Summon` entities.

---

## 1. Host-Authoritative Model

- **P1 (Host)** is authoritative for HP damage, heals, temp HP, status effects, item triggers, summons, cube spawns, and match winners (`declared_winner`, sent once per match).
- **P2 (Client)** drives its own movement & animations locally (`hero2`) while receiving:
  1. **Lossless `skill_event` packets** (`emit_skill_events_for_host` + `Player.reset_skill_cooldown` -> `consume_skill_events_for_p2`) so every skill cast, projectile, buff, and SFX on `hero1` triggers on P2 even across 30Hz snapshot jitter.
  2. **30Hz `state` snapshots** (`NET_STATE_TICK_HZ = 30`) interpolated over a 6-slot history deque (`NET_INTERP_DELAY_S = 0.045`) via `interp_xy()`.
  3. **Summon mirror snapshots** (`state['summons']` -> `apply_summons_state()`).
- P2 reports slim movement-only updates (`serialize_hero_movement(hero2)`) back to P1 (`x`, `y`, `yv`, `jump`, `running`, `facing_right`, `dashing`).

---

## 2. Synchronized Fields Breakdown (`serialize_hero`)

### Core Resources
- `health`, `mana`, `special`, `temp_hp`, `max_health`, `max_mana`, `max_temp_hp`, `dead`

### Movement & Position
- `x`, `y`, `yv`, `jump`, `running`, `facing_right`, `dashing`, `speed`, `speed_multiplier`
  - **Note on `dashing`**: `dashing` controls `i_frames()`. On P2, `trigger_dash()` leaves `x_pos` and termination flags under P1 authority so dashes never overshoot or double-cast.

### Status Effects & Relative Hero Timers
Never send raw host `pygame.time.get_ticks()` timestamps across processes — always serialize remaining durations (`*_remaining_ms`) and reconstruct deadlines against P2's local clock (`_reconstruct_relative_timers()`):
- `frozen`, `rooted`, `slowed`, `slow_speed`, `silenced`, `stunned`
- `hasted` (kept for compatibility), `atk_hasted`, `atk_haste_remaining_ms` (`Forest_Ranger` haste)
- `flying`, `flying_remaining_ms` (`Chthulu` flight)
- `invisible`, `invisible_remaining_ms`, `casting_invisible` (`Yurei` stealth)
- `immortality_activated`, `immortality_remaining_ms` (Ancient Elixir)
- `basic_cd_remaining_ms` (`last_basic_attack_time` gating)
- `items_cd` (per-item remaining cooldown in seconds)

### Attack Flags & Skill States
- `attacking1`, `attacking2`, `attacking3`, `attacking4` (`sp_attacking`), `basic_attacking`, `special_active`
- `jump_attack_pending`, `jump_done` (`Forest_Ranger` Arrow Volley airborne state)
- `skills_cd`, `special_skills_cd` (relative ms lists)

> [!CAUTION]
> **Never serialize** `h.enemy`, `h.image`, `h.rect`, `pygame.Surface`, `pygame.Sound`, raw `player_*_index`, or `_freeze_sources` / `_root_sources` object lists.

---

## 3. P2 Own-Hero Rules (`apply_hero_game_state`)

Used for P2's own hero (`hero2`) so movement stays responsive while P1 enforces combat outcomes:
- Syncs resources, status flags, relative timers, `special_active` (with a 300ms local-toggle guard `_local_special_activate_time`), and `basic_cd_remaining_ms` (with a 250ms local-input guard).
- Pins sustained airborne stuns (`stunned == True` syncs `x`, `y`, `yv`, `jumping = True`) so airborne ults cannot snap to the ground mid-stun.

---

## 4. Summon Replication (`serialize_summon` & `apply_summons_state`)

Host summons are serialized in `state['summons']` with deterministic `net_id`:
- `id`, `type`, `player_type`, `name`, `x`, `y`, `facing_right`, `running`, `attacking`, `atk_seq`, `health`, `max_health`, `temp_hp`, `frozen`, `rooted`, `slowed`, `stunned`, `silenced`.
- On P2, `Summon.update()` runs in mirror mode (animation, rect sync, floating damage numbers only) while `apply_summons_state()` spawns/updates/despawns mirror units and triggers `trigger_mirror_attack_visual()` whenever `atk_seq` increments.
