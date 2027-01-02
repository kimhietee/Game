"""
Automated headless test suite for HERO FIGHTING ML Bot AI & Counter-Itemization.

Verifies:
1. Pure-NumPy neural network forward/backward, Adam step, masked softmax, GAE, PPO-Clip, and BC updates.
2. Exact 94-dim combat observation & 15-action legality masks across all 9 heroes.
3. ML Counter-Itemizer adapts to Player hero & Player items (anti-heal, anti-shield, anti-CC,
   anti-phys, anti-spell, anti-tank), enforces MAX_ITEM and MAX_ABILITY_ITEMS, and learns
   via gradient updates from real match outcomes.
4. Headless real-engine simulation runs cleanly for all 9 heroes and executes real PPO updates.
5. Runtime online learning hook (`notify_single_player_match_end`) updates weights once per match
   and respects `BOT_ONLINE_LEARNING=False` and `DEV_MODE` cheat guards.
6. Model save/load round-trip integrity, Live Opponent Habit Reader, and Human Gameplay Imitation.

Run from D:\\Game\\HERO FIGHTING:
    $env:SDL_VIDEODRIVER='dummy'; $env:SDL_AUDIODRIVER='dummy'; python "D:\\Game\\HERO FIGHTING\\tests\\test_bot_ml.py"
"""

import os
import sys
import tempfile
import unittest

import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import global_vars  # noqa: E402
import heroes  # noqa: E402
import bot_ai  # noqa: E402
from bot_ml.nn import ActorCriticNet, ItemScorerNet, PPOTrainer, compute_gae, masked_log_softmax  # noqa: E402
from bot_ml.hero_profiles import HERO_NAMES, NUM_HEROES, get_hero_name, load_item_catalog  # noqa: E402
from bot_ml.features import ACTION_DIM, OBS_DIM, extract_observation  # noqa: E402
from bot_ml.itemizer import ITEMIZER_FEAT_DIM, MLItemizer  # noqa: E402
from bot_ml.controller import MLBotController, notify_single_player_match_end  # noqa: E402
from bot_ml.sim_env import HERO_CLASS_MAP, run_simulated_match  # noqa: E402


class MLBotTests(unittest.TestCase):
    def setUp(self):
        global_vars.SINGLE_MODE_ACTIVE = True
        global_vars.active_net_client = None
        global_vars.DEV_MODE = False
        global_vars.DEV_GOD_MODE = False
        global_vars.DEV_NO_COOLDOWN = False
        global_vars.DEV_FREEZE_ENEMIES = False
        global_vars.all_items = False
        global_vars.BOT_AI_MODE = "ml"
        global_vars.BOT_ONLINE_LEARNING = True
        global_vars.ACTIVE_CUBES = []
        global_vars.attack_display.empty()

    def test_01_actor_critic_and_ppo_math(self):
        rng = np.random.default_rng(123)
        net = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=64, hidden2=64, seed=123)
        trainer = PPOTrainer(net, lr=1e-3)

        obs = rng.standard_normal((64, OBS_DIM)).astype(np.float32)
        masks = np.zeros((64, ACTION_DIM), dtype=np.float32)
        masks[:, :6] = 1.0
        masks[:, 7] = 1.0

        # Masked softmax puts 0 probability on masked actions
        logits, values, _ = net.forward(obs)
        probs, log_probs = masked_log_softmax(logits, masks)
        self.assertTrue(np.allclose(np.sum(probs, axis=1), 1.0, atol=1e-5))
        self.assertTrue(np.all(probs[:, 6] == 0.0))
        self.assertTrue(np.all(probs[:, 8:] == 0.0))

        # BC update reduces cross-entropy loss and changes weights
        w_before = net.params["W_pi"].copy()
        target_actions = np.full((64,), 7, dtype=np.int64)
        st1 = trainer.bc_update(obs, target_actions, masks, epochs=3, batch_size=32, rng=rng)
        st2 = trainer.bc_update(obs, target_actions, masks, epochs=5, batch_size=32, rng=rng)
        self.assertFalse(np.allclose(w_before, net.params["W_pi"]))
        self.assertLess(st2["bc_loss"], st1["bc_loss"])

        # GAE + PPO-Clip update runs cleanly and stays finite
        rewards = rng.uniform(-1.0, 1.0, size=64).astype(np.float32)
        dones = np.zeros((64,), dtype=np.float32)
        dones[-1] = 1.0
        adv, ret = compute_gae(rewards, values, dones)
        old_lp = log_probs[np.arange(64), target_actions]
        ppo_stats = trainer.ppo_update(obs, target_actions, old_lp, ret, adv, masks, epochs=3, batch_size=32, rng=rng)
        for k, v in ppo_stats.items():
            self.assertTrue(np.isfinite(v), f"Non-finite PPO metric {k}={v}")

        # Save / Load round-trip
        with tempfile.TemporaryDirectory() as tmpdir:
            p = os.path.join(tmpdir, "test_net.npz")
            net.save(p)
            loaded = ActorCriticNet.load(p, expected_obs_dim=OBS_DIM, expected_action_dim=ACTION_DIM)
            for k in net.params:
                self.assertTrue(np.allclose(net.params[k], loaded.params[k]))

    def test_02_all_9_heroes_observations_and_masks(self):
        self.assertEqual(NUM_HEROES, 9)
        for hname in HERO_NAMES:
            cls = HERO_CLASS_MAP[hname]
            bcls = bot_ai.create_bot(cls, 2, [])
            bot = bcls(2, [])
            opp = heroes.Fire_Wizard(1, [bot])
            bot.enemy = [opp]
            bot.target = opp

            self.assertEqual(get_hero_name(bot), hname)
            obs, mask, aux = extract_observation(bot, opp, hero_name=hname)
            self.assertEqual(obs.shape, (OBS_DIM,))
            self.assertEqual(mask.shape, (ACTION_DIM,))
            self.assertTrue(np.all(np.isfinite(obs)), f"Non-finite obs for {hname}")
            self.assertGreater(float(np.sum(mask)), 0.0, f"Empty mask for {hname}")

            # When silenced, skill & special actions must be masked OFF
            bot.silenced = True
            _, mask_sil, _ = extract_observation(bot, opp, hero_name=hname)
            self.assertTrue(np.all(mask_sil[7:14] == 0.0), f"Silence leak in {hname}")
            bot.silenced = False

    def test_03_ml_itemizer_counter_adaptation_and_learning(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mpath = os.path.join(tmpdir, "item_model.npz")
            spath = os.path.join(tmpdir, "item_stats.json")
            itemizer = MLItemizer(model_path=mpath, stats_path=spath)
            self.assertEqual(len(load_item_catalog()), 43)

            # 1. Counter heavy healing (Water Princess + lifesteal/Elixir/Last Breath) -> Venom Vial
            picks_heal, reason_heal = itemizer.select_items(
                "Forest_Ranger",
                "Water_Princess",
                ["Undead Marrow", "Elixir", "Enchanted Bracelet", "Last Breath"],
            )
            self.assertEqual(len(picks_heal), global_vars.MAX_ITEM)
            self.assertEqual(len(set(picks_heal)), global_vars.MAX_ITEM)
            ab_cnt = sum(1 for n in picks_heal if n in itemizer.ability_items)
            self.assertLessEqual(ab_cnt, global_vars.MAX_ABILITY_ITEMS)
            self.assertIn("Venom Vial", picks_heal, f"Expected Venom Vial vs heavy heal, got {picks_heal}")

            # 2. Counter heavy shields/DR (Banner + Wrench + Tough Stone + Crimson Orb) -> Siegebreaker
            picks_shield, _ = itemizer.select_items(
                "Phantom_Assassin",
                "Fire_Knight",
                ["Unwavering Banner", "Wrench of Protection", "Tough Stone", "Crimson Orb"],
            )
            self.assertEqual(len(picks_shield), global_vars.MAX_ITEM)
            self.assertIn("Siegebreaker", picks_shield, f"Expected Siegebreaker vs shield/DR stack, got {picks_shield}")

            # 3. Build changes dynamically based on player's hero & items
            picks_spell, _ = itemizer.select_items(
                "Chthulu",
                "Fire_Wizard",
                ["Crimson Crystal", "Mysterious Mushroom", "Azure Myststone", "Ruby"],
            )
            picks_phys, _ = itemizer.select_items(
                "Chthulu",
                "Phantom_Assassin",
                ["Machete", "Spirit Feather", "Old Axe", "Mercy Flintlock"],
            )
            self.assertNotEqual(picks_spell, picks_phys, "Itemizer must adapt to opponent hero & items")

            # 4. Online gradient learning updates neural weights & persists cleanly
            w_before = itemizer.net.params["W3"].copy()
            loss = itemizer.record_match_outcome(
                bot_hero="Fire_Wizard",
                player_hero="Water_Princess",
                player_item_names=["Elixir", "Enchanted Bracelet"],
                bot_item_names=picks_heal,
                bot_won=True,
                hp_margin=0.45,
                save=True,
            )
            self.assertTrue(np.isfinite(loss))
            self.assertFalse(np.allclose(w_before, itemizer.net.params["W3"]))
            self.assertTrue(os.path.isfile(mpath))
            self.assertTrue(os.path.isfile(spath))

    def test_04_headless_sim_and_online_learning_guards(self):
        # Short headless match executes cleanly with ML bot vs legacy bot and collects rollout
        res = run_simulated_match(
            hero1_name="Fire_Wizard",
            hero2_name="Wind_Hashashin",
            p1_mode="ml",
            p2_mode="legacy",
            p1_items=["Crimson Crystal", "Azure Myststone", "Mana Essence", "Arcane Orb"],
            p2_items=["Spirit Feather", "Old Axe", "Machete", "Undead Marrow"],
            record_p1=True,
            max_frames=360,
            seed=99,
        )
        self.assertIn(res["winner"], ("p1", "p2", "draw"))
        self.assertGreater(res["frames"], 0)
        self.assertIsNotNone(res["p1_rollout"])
        self.assertGreater(len(res["p1_rollout"]["actions"]), 10)

        # Online learning guard: Dev Mode God Mode must prevent weight mutation
        bcls = bot_ai.create_bot(heroes.Fire_Knight, 2, [])
        bot = bcls(2, [])
        opp = heroes.Fire_Wizard(1, [bot])
        bot.enemy = [opp]
        bot.target = opp
        ctrl = bot.ml_controller
        self.assertIsNotNone(ctrl)

        global_vars.DEV_MODE = True
        global_vars.DEV_GOD_MODE = True
        for f in range(1, 20):
            global_vars.FRAME_COUNTER = f
            bot.bot_logic()
        w_before = ctrl.net.params["W_pi"].copy()
        out = ctrl.on_match_end(bot_won=False, opponent_hero=opp, save=False)
        self.assertIsNone(out)
        self.assertTrue(np.allclose(w_before, ctrl.net.params["W_pi"]))

        # Clean match without Dev Mode runs bounded online PPO update cleanly
        global_vars.DEV_MODE = False
        global_vars.DEV_GOD_MODE = False
        ctrl.reset_episode()
        for f in range(100, 180):
            global_vars.FRAME_COUNTER = f
            bot.bot_logic()
        w_before2 = ctrl.net.params["W_pi"].copy()
        out2 = ctrl.on_match_end(bot_won=True, opponent_hero=opp, save=False)
        self.assertIsNotNone(out2)
        self.assertFalse(np.allclose(w_before2, ctrl.net.params["W_pi"]))

    def test_05_pa_step_back_damage_clamping_and_idle_filter(self):
        from bot_ml.sim_env import headless_fast_context, _reset_world_state

        # 1. Verify Phantom_Assassin S2 (Step Back) deals ~19.0 Base / ~25.0 Special (not 2x)
        for is_sp, expected_dmg in ((False, 19.0), (True, 25.0)):
            clock_ms = [10000.0]
            _reset_world_state()
            prev_h = global_vars.DISABLE_HEAL_REGEN
            global_vars.DISABLE_HEAL_REGEN = True
            try:
                with headless_fast_context(clock_ms):
                    pa = heroes.Phantom_Assassin(1, [])
                    dummy = heroes.Fire_Knight(2, [])
                    pa.enemy = [dummy]
                    dummy.enemy = [pa]
                    pa.target = dummy
                    pa.x_pos = 350.0
                    dummy.x_pos = 420.0
                    pa.facing_right = False
                    pa._sync_rect_to_pos()
                    dummy._sync_rect_to_pos()
                    dummy.max_health = 1000.0
                    dummy.health = 1000.0
                    if is_sp:
                        pa.special_active = True
                        pa.special = 200.0
                    pa.mana = pa.max_mana
                    fired = [False]
                    def _inp(fired=fired, pa=pa):
                        h2 = not fired[0]
                        fired[0] = True
                        pa.input(False, h2, False, False, False, False, False, False, False)
                    pa.inputs = _inp
                    dummy.inputs = lambda: dummy.input(False, False, False, False, False, False, False, False, False)
                    for _ in range(180):
                        clock_ms[0] += 1000.0 / 60.0
                        pa.update()
                        dummy.update()
                        global_vars.attack_display.update()
                    dmg = 1000.0 - float(dummy.health)
                    self.assertGreaterEqual(dmg, expected_dmg - 2.0)
                    self.assertLessEqual(dmg, expected_dmg + 2.0)
            finally:
                global_vars.DISABLE_HEAL_REGEN = prev_h
                _reset_world_state()

        # 2. Verify headless sim_env clamps health/mana <= 100% even with heavy healing items
        res = run_simulated_match(
            hero1_name="Water_Princess",
            hero2_name="Wanderer_Magician",
            p1_mode="teacher",
            p2_mode="legacy",
            p1_items=["Elixir", "Vitality Booster", "Enrichment Booster", "Crimson Hearthstone"],
            p2_items=["Elixir", "Vitality Booster", "Enrichment Booster", "Crimson Hearthstone"],
            max_frames=360,
            seed=77,
        )
        self.assertLessEqual(res["p1_hp_pct"], 1.0 + 1e-5)
        self.assertLessEqual(res["p2_hp_pct"], 1.0 + 1e-5)

        # 3. Verify MLBotController skips forced-IDLE transitions when stunned
        bcls = bot_ai.create_bot(heroes.Fire_Knight, 2, [])
        bot = bcls(2, [])
        opp = heroes.Fire_Wizard(1, [bot])
        bot.enemy = [opp]
        bot.target = opp
        ctrl = bot.ml_controller
        ctrl.reset_episode()
        bot.stunned = True
        for f in range(500, 520):
            global_vars.FRAME_COUNTER = f
            bot.bot_logic()
        self.assertEqual(len(ctrl.traj_actions), 0)
        bot.stunned = False

    def test_06_opponent_habit_reader_and_human_imitation(self):
        from bot_ml.controller import get_combat_model
        from bot_ml.player_profiler import (
            OpponentBehaviorTracker,
            load_player_profile,
            update_player_profile,
        )

        self.assertEqual(OBS_DIM, 94)

        bcls = bot_ai.create_bot(heroes.Fire_Knight, 2, [])
        bot = bcls(2, [])
        opp = heroes.Fire_Wizard(1, [bot])
        bot.enemy = [opp]
        bot.target = opp
        bot.x_pos = 900.0

        # 1. Rolling habit tracker distinguishes rushing from retreating + jumping
        rush_tracker = OpponentBehaviorTracker(use_saved_profile=False)
        for i in range(25):
            opp.x_pos = 300.0 + i * 15.0
            opp.jumping = False
            opp.basic_attacking = (i % 2 == 0)
            v_rush = rush_tracker.observe(bot, opp, arena_w=1280.0)
        self.assertGreater(float(v_rush[0]), float(v_rush[1]))  # approach_rate > retreat_rate
        self.assertGreater(float(v_rush[9]), 0.5)

        retreat_tracker = OpponentBehaviorTracker(use_saved_profile=False)
        for i in range(25):
            opp.x_pos = 650.0 - i * 15.0
            opp.jumping = True
            opp.basic_attacking = False
            v_ret = retreat_tracker.observe(bot, opp, arena_w=1280.0)
        self.assertGreater(float(v_ret[1]), float(v_ret[0]))  # retreat_rate > approach_rate
        self.assertGreater(float(v_ret[2]), 0.2)  # jump_rate elevated
        self.assertGreater(float(v_ret[9]), 0.5)

        with tempfile.TemporaryDirectory() as tmpdir:
            ppath = os.path.join(tmpdir, "player_profile.json")
            empty_vec, empty_cnt = load_player_profile("Fire_Wizard", profile_path=ppath)
            self.assertIsNone(empty_vec)
            self.assertEqual(empty_cnt, 0)

            update_player_profile("Fire_Wizard", v_rush, samples=25, save=True, profile_path=ppath)
            self.assertTrue(os.path.isfile(ppath))
            loaded_vec, matches = load_player_profile("Fire_Wizard", profile_path=ppath)
            self.assertIsNotNone(loaded_vec)
            self.assertEqual(matches, 1)
            self.assertEqual(loaded_vec.shape, (9,))
            self.assertGreater(float(loaded_vec[0]), float(loaded_vec[1]))

            # 2. HumanGameplayRecorder + guards (BOT_ONLINE_LEARNING=False & DEV_MODE) + online BC update
            ppath_live = os.path.join(tmpdir, "live_profile.json")
            ctrl = MLBotController(bot, is_simulated=False, profile_path=ppath_live)
            bot.ml_controller = ctrl

            def _drive_human_steps(start_frame: int, n_decisions: int = 36):
                opp.mana = opp.max_mana
                opp.health = opp.max_health
                opp.x_pos = 760.0
                for d in range(n_decisions):
                    for atk in opp.attacks:
                        atk.last_used_time = -999999
                    opp.jumping = False
                    opp.basic_attacking = False
                    opp.attacking1 = False
                    opp.attacking2 = False
                    opp.last_basic_attack_time = -999999
                    mode = d % 6
                    if mode == 0:
                        opp.x_pos = min(float(bot.x_pos) - 70.0, float(opp.x_pos) + 16.0)
                    elif mode == 1:
                        opp.basic_attacking = True
                    elif mode == 2:
                        opp.x_pos = max(120.0, float(opp.x_pos) - 12.0)
                    elif mode == 3:
                        if d < 6:
                            opp.attacking1 = True
                        else:
                            opp.basic_attacking = True
                    elif mode == 4:
                        opp.x_pos = min(float(bot.x_pos) - 70.0, float(opp.x_pos) + 12.0)
                    else:
                        opp.jumping = True
                    # Step 4 game frames per decision so MLBotController ACTION_REPEAT=4 ticks once cleanly
                    for sub in range(4):
                        global_vars.FRAME_COUNTER = start_frame + d * 4 + sub
                        ctrl.step()

            # Guard A: BOT_ONLINE_LEARNING=False skips recording, imitation, and profile writes
            global_vars.BOT_ONLINE_LEARNING = False
            global_vars.DEV_MODE = False
            global_vars.DEV_GOD_MODE = False
            ctrl.reset_episode()
            _drive_human_steps(2000, n_decisions=20)
            self.assertEqual(len(ctrl.human_recorder.actions), 0)
            opp_net, _ = get_combat_model("Fire_Wizard")
            w_guard = opp_net.params["W1"].copy()
            im_before = int(opp_net.metadata.get("human_imitation_matches", 0))
            self.assertIsNone(ctrl.on_match_end(bot_won=False, opponent_hero=opp, save=True))
            self.assertFalse(os.path.isfile(ppath_live))
            self.assertTrue(np.allclose(w_guard, opp_net.params["W1"]))

            # Guard B: DEV_MODE cheat active prevents persistence & updates
            global_vars.BOT_ONLINE_LEARNING = True
            global_vars.DEV_MODE = True
            global_vars.DEV_GOD_MODE = True
            ctrl.reset_episode()
            _drive_human_steps(2400, n_decisions=20)
            self.assertIsNone(ctrl.on_match_end(bot_won=False, opponent_hero=opp, save=True))
            self.assertFalse(os.path.isfile(ppath_live))
            self.assertTrue(np.allclose(w_guard, opp_net.params["W1"]))

            # Normal match: captures legal human actions and applies gentle imitation BC update
            global_vars.DEV_MODE = False
            global_vars.DEV_GOD_MODE = False
            global_vars.HERO1_BOT = False
            ctrl.reset_episode()
            _drive_human_steps(3000, n_decisions=36)

            ds = ctrl.human_recorder.get_dataset(min_samples=16)
            self.assertIsNotNone(ds)
            self.assertEqual(ds["obs"].shape[1], OBS_DIM)
            for i, a in enumerate(ds["actions"]):
                self.assertGreater(float(ds["masks"][i, int(a)]), 0.5)

            out = ctrl.on_match_end(bot_won=False, opponent_hero=opp, save=False)
            self.assertIsNotNone(out)
            self.assertIn("human_bc_loss", out)
            self.assertGreaterEqual(int(opp_net.metadata.get("human_imitation_matches", 0)), im_before + 1)
            self.assertFalse(np.allclose(w_guard, opp_net.params["W1"]))

    def test_07_range_mask_class_bc_and_ai_counter_hero(self):
        from bot_ml.features import (
            ACTION_ADVANCE,
            ACTION_BASIC_ATTACK,
            ACTION_SKILL1,
            ACTION_SKILL2,
            ACTION_SKILL3,
            ACTION_SKILL4,
            build_action_mask,
        )
        from bot_ml.itemizer import select_counter_hero

        # 1. Range-aware action mask: Fire_Wizard out-of-range vs in-range
        fw = heroes.Fire_Wizard(2, [])
        opp = heroes.Phantom_Assassin(1, [fw])
        fw.enemy = [opp]
        fw.target = opp
        fw.mana = fw.max_mana
        fw.x_pos = 800.0
        opp.x_pos = 200.0  # dx = 600 -> beyond Fire_Wizard basic (108+45) and max skill (280+60)
        mask_far = build_action_mask(fw, opp, hero_name="Fire_Wizard")
        self.assertEqual(mask_far[ACTION_BASIC_ATTACK], 0.0)
        self.assertEqual(mask_far[ACTION_SKILL1], 0.0)
        self.assertEqual(mask_far[ACTION_SKILL2], 0.0)
        self.assertEqual(mask_far[ACTION_SKILL3], 0.0)
        self.assertEqual(mask_far[ACTION_SKILL4], 0.0)

        opp.x_pos = 720.0  # dx = 80 -> inside basic & all 4 skills
        mask_near = build_action_mask(fw, opp, hero_name="Fire_Wizard")
        self.assertEqual(mask_near[ACTION_BASIC_ATTACK], 1.0)
        self.assertEqual(mask_near[ACTION_SKILL1], 1.0)
        self.assertEqual(mask_near[ACTION_SKILL2], 1.0)
        self.assertEqual(mask_near[ACTION_SKILL3], 1.0)
        self.assertEqual(mask_near[ACTION_SKILL4], 1.0)

        # Buff/heal/stealth/dash never range-blocked at dx = 900
        for cls, slot in (
            (heroes.Forest_Ranger, ACTION_SKILL1),
            (heroes.Chthulu, ACTION_SKILL1),
            (heroes.Water_Princess, ACTION_SKILL3),
            (heroes.Yurei, ACTION_SKILL4),
            (heroes.Wind_Hashashin, ACTION_SKILL1),
        ):
            h = cls(2, [])
            h.mana = h.max_mana
            h.x_pos = 1050.0
            opp.x_pos = 150.0
            m = build_action_mask(h, opp)
            self.assertEqual(m[slot], 1.0, f"{cls.__name__} non-offensive skill blocked at far range")

        # PA S4 (min_r=150) deadzone at dx=40 vs valid at dx=220
        pa = heroes.Phantom_Assassin(2, [])
        pa.mana = pa.max_mana
        pa.x_pos = 500.0
        opp.x_pos = 460.0  # dx = 40 < 150 - 45
        self.assertEqual(build_action_mask(pa, opp, hero_name="Phantom_Assassin")[ACTION_SKILL4], 0.0)
        opp.x_pos = 280.0  # dx = 220 in [105, 405]
        self.assertEqual(build_action_mask(pa, opp, hero_name="Phantom_Assassin")[ACTION_SKILL4], 1.0)

        # 2. Class-balanced BC learns minority BASIC_ATTACK even when ADVANCE dominates 90% of samples
        rng = np.random.default_rng(7)
        net = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=64, hidden2=64, seed=7)
        trainer = PPOTrainer(net, lr=5e-3)
        n_adv, n_bas = 90, 10
        obs_bc = np.zeros((n_adv + n_bas, OBS_DIM), dtype=np.float32)
        obs_bc[:n_adv, 0] = -1.0
        obs_bc[n_adv:, 0] = 1.0
        act_bc = np.array([ACTION_ADVANCE] * n_adv + [ACTION_BASIC_ATTACK] * n_bas, dtype=np.int64)
        mask_bc = np.zeros((n_adv + n_bas, ACTION_DIM), dtype=np.float32)
        mask_bc[:, ACTION_ADVANCE] = 1.0
        mask_bc[:, ACTION_BASIC_ATTACK] = 1.0
        trainer.bc_update(obs_bc, act_bc, mask_bc, epochs=12, batch_size=32, class_balance=True, rng=rng)
        logits_bas, _, _ = net.forward(obs_bc[n_adv:])
        probs_bas, _ = masked_log_softmax(logits_bas, mask_bc[n_adv:])
        self.assertGreater(float(np.mean(probs_bas[:, ACTION_BASIC_ATTACK])), 0.70)

        # 3. AI Hero counterpicker across all 9 heroes
        for hname in HERO_NAMES:
            pick, reason = select_counter_hero(hname, player_item_names=["Elixir"], rng=rng)
            self.assertIn(pick, HERO_NAMES)
            self.assertNotEqual(pick, hname)
            self.assertIn("AI Counterpick:", reason)

        pa_cnt, _ = select_counter_hero("Phantom_Assassin", deterministic=False, rng=rng)
        self.assertIn(pa_cnt, ("Fire_Knight", "Chthulu", "Water_Princess"))
        fk_cnt, _ = select_counter_hero("Fire_Knight", deterministic=False, rng=rng)
        self.assertIn(fk_cnt, ("Forest_Ranger", "Water_Princess", "Yurei", "Wanderer_Magician"))

    def test_08_official_ai_sync_persistence_and_federated_merge(self):
        import functools
        import http.server
        import json
        import shutil
        import threading
        from bot_ml.ai_sync import (
            check_and_update_official_ai,
            export_trainer_patch,
            load_ai_settings,
            merge_trainer_patches,
            publish_manifest,
            read_local_manifest,
            save_ai_settings,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Persistent AI settings save/load round-trip (default bot_online_learning=True)
            cfg_dir = os.path.join(tmpdir, "settings_test")
            default_loaded = load_ai_settings(models_dir=cfg_dir)
            self.assertTrue(default_loaded["bot_online_learning"])
            self.assertTrue(default_loaded["auto_update_ai"])
            save_ai_settings(
                {
                    "bot_ai_mode": "legacy",
                    "bot_online_learning": False,
                    "auto_update_ai": False,
                    "update_base_url": "https://example.invalid/ai_models/",
                },
                models_dir=cfg_dir,
            )
            loaded = load_ai_settings(models_dir=cfg_dir)
            self.assertEqual(loaded["bot_ai_mode"], "legacy")
            self.assertFalse(loaded["bot_online_learning"])
            self.assertFalse(loaded["auto_update_ai"])
            self.assertEqual(loaded["update_base_url"], "https://example.invalid/ai_models")

            # Prepare base local models dir with 1 combat net + itemizer net + stats
            local_dir = os.path.join(tmpdir, "local_models")
            os.makedirs(os.path.join(local_dir, "combat"), exist_ok=True)
            os.makedirs(os.path.join(local_dir, "itemizer"), exist_ok=True)

            base_fw = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=128, hidden2=128, seed=10)
            base_fw.metadata["ppo_updates"] = 100
            base_fw.save(os.path.join(local_dir, "combat", "Fire_Wizard.npz"))

            base_item = ItemScorerNet(ITEMIZER_FEAT_DIM, seed=11)
            base_item.metadata["real_matches_learned"] = 10
            base_item.save(os.path.join(local_dir, "itemizer", "itemizer_model.npz"))

            base_stats = {"Fire_Wizard|Phantom_Assassin|Crimson Crystal": [5.0, 10.0]}
            with open(os.path.join(local_dir, "itemizer", "itemizer_stats.json"), "w", encoding="utf-8") as fh:
                json.dump(base_stats, fh)

            _, man_v1 = publish_manifest(models_dir=local_dir, version=1, notes="v1")
            self.assertEqual(man_v1["version"], 1)
            self.assertIn("combat/Fire_Wizard.npz", man_v1["files"])

            # 2. Trusted trainer patch export + federated merge (2 trainers, no overwriting / no double counting)
            t1_dir = os.path.join(tmpdir, "trainer1")
            t2_dir = os.path.join(tmpdir, "trainer2")
            shutil.copytree(local_dir, t1_dir)
            shutil.copytree(local_dir, t2_dir)

            fw1 = ActorCriticNet.load(os.path.join(t1_dir, "combat", "Fire_Wizard.npz"))
            fw1.params["W_pi"] = fw1.params["W_pi"] + 0.04
            fw1.metadata["online_matches"] = 5
            fw1.save(os.path.join(t1_dir, "combat", "Fire_Wizard.npz"))
            with open(os.path.join(t1_dir, "itemizer", "itemizer_stats.json"), "w", encoding="utf-8") as fh:
                json.dump({"Fire_Wizard|Phantom_Assassin|Crimson Crystal": [8.0, 14.0]}, fh)  # +3 wins / +4 games

            fw2 = ActorCriticNet.load(os.path.join(t2_dir, "combat", "Fire_Wizard.npz"))
            fw2.params["W_pi"] = fw2.params["W_pi"] + 0.08
            fw2.metadata["online_matches"] = 5
            fw2.save(os.path.join(t2_dir, "combat", "Fire_Wizard.npz"))
            with open(os.path.join(t2_dir, "itemizer", "itemizer_stats.json"), "w", encoding="utf-8") as fh:
                json.dump({"Fire_Wizard|Phantom_Assassin|Crimson Crystal": [7.0, 13.0]}, fh)  # +2 wins / +3 games

            p1_zip = os.path.join(tmpdir, "patch1.zip")
            p2_zip = os.path.join(tmpdir, "patch2.zip")
            # Put trainer 2's Fire_Wizard inside gitignored `local/` overlay to verify export_trainer_patch prefers local/
            os.makedirs(os.path.join(t2_dir, "local", "combat"), exist_ok=True)
            shutil.move(
                os.path.join(t2_dir, "combat", "Fire_Wizard.npz"),
                os.path.join(t2_dir, "local", "combat", "Fire_Wizard.npz"),
            )
            shutil.copy2(
                os.path.join(local_dir, "combat", "Fire_Wizard.npz"),
                os.path.join(t2_dir, "combat", "Fire_Wizard.npz"),
            )
            export_trainer_patch(p1_zip, trainer_name="PC", models_dir=t1_dir)
            export_trainer_patch(p2_zip, trainer_name="Friend", models_dir=t2_dir)

            w_base_orig = base_fw.params["W_pi"].copy()
            msum = merge_trainer_patches([p1_zip, p2_zip], models_dir=local_dir, base_retention=0.25, backup=True)
            self.assertEqual(msum["combat_heroes_updated"], 1)
            self.assertEqual(msum["itemizer_stats_keys_updated"], 2)
            self.assertTrue(os.path.isdir(msum["backup_dir"]))

            merged_fw = ActorCriticNet.load(os.path.join(local_dir, "combat", "Fire_Wizard.npz"))
            # Expected delta = (1 - 0.25) * avg(0.04, 0.08) = 0.75 * 0.06 = +0.045
            self.assertTrue(np.allclose(merged_fw.params["W_pi"] - w_base_orig, 0.045, atol=1e-4))
            with open(os.path.join(local_dir, "itemizer", "itemizer_stats.json"), "r", encoding="utf-8") as fh:
                mstats = json.load(fh)
            # Base [5, 10] + T1 delta [3, 4] + T2 delta [2, 3] = [10.0, 17.0]
            self.assertEqual(mstats["Fire_Wizard|Phantom_Assassin|Crimson Crystal"], [10.0, 17.0])

            # 3. Official AI HTTPS/HTTP update from a local test server (v1 -> v2)
            remote_dir = os.path.join(tmpdir, "remote_server")
            shutil.copytree(local_dir, remote_dir)
            publish_manifest(models_dir=remote_dir, version=2, notes="Official v2")

            client_dir = os.path.join(tmpdir, "client_models")
            shutil.copytree(t1_dir, client_dir)  # client is at v1 with older weights
            # Place a stale local overlay to verify Official AI update clears it cleanly
            stale_local_fw = os.path.join(client_dir, "local", "combat", "Fire_Wizard.npz")
            os.makedirs(os.path.dirname(stale_local_fw), exist_ok=True)
            shutil.copy2(os.path.join(client_dir, "combat", "Fire_Wizard.npz"), stale_local_fw)

            handler_cls = functools.partial(http.server.SimpleHTTPRequestHandler, directory=remote_dir)
            class _QuietHandler(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=remote_dir, **kwargs)
                def log_message(self, fmt, *args):
                    pass

            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                url = f"http://127.0.0.1:{port}"
                st = check_and_update_official_ai(base_url=url, models_dir=client_dir, reload_caches=False)
                self.assertEqual(st["state"], "updated")
                self.assertEqual(st["local_version"], 2)
                self.assertEqual(st["files_updated"], 2)  # Fire_Wizard.npz + itemizer_stats.json (itemizer_model unchanged!)
                self.assertEqual(read_local_manifest(client_dir)["version"], 2)
                self.assertFalse(os.path.isfile(stale_local_fw))

                # Re-running check is immediately up-to-date with 0 downloads
                st2 = check_and_update_official_ai(base_url=url, models_dir=client_dir, reload_caches=False)
                self.assertEqual(st2["state"], "up_to_date")
                self.assertEqual(st2["files_updated"], 0)

                # Balance version mismatch safely refuses download
                publish_manifest(models_dir=remote_dir, version=3, balance_version="9.9-future")
                st3 = check_and_update_official_ai(base_url=url, models_dir=client_dir, reload_caches=False)
                self.assertEqual(st3["state"], "incompatible")
                self.assertEqual(read_local_manifest(client_dir)["version"], 2)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_09_replay_buffer_habit_counter_reflexes_and_shadow_spar(self):
        from bot_ml.features import (
            ACTION_ADVANCE,
            ACTION_BASIC_ATTACK,
            ACTION_IDLE,
            ACTION_JUMP_UP,
            ACTION_RETREAT,
            ACTION_SKILL1,
            ACTION_SKILL2,
            ACTION_SKILL4,
        )
        from bot_ml.player_profiler import OpponentBehaviorTracker, update_player_profile
        from bot_ml.replay_buffer import HumanBCReplayBuffer, OnlineReplayBuffer
        from bot_ml.shadow_sparring import run_shadow_sparring
        from bot_ml.tactical_reflex import compute_habit_counter_bias, maybe_trigger_utility_reflexes

        rng = np.random.default_rng(2026)

        # 1. OnlineReplayBuffer & HumanBCReplayBuffer persistence + log-prob refresh
        with tempfile.TemporaryDirectory() as tmpdir:
            net = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=64, hidden2=64, seed=19)
            buf = OnlineReplayBuffer("Chthulu", max_episodes=3, max_steps=500, replay_dir=tmpdir)
            for ep_i in range(4):
                n = 24
                obs = rng.standard_normal((n, OBS_DIM)).astype(np.float32)
                masks = np.ones((n, ACTION_DIM), dtype=np.float32)
                acts = rng.integers(0, ACTION_DIM, size=n, dtype=np.int64)
                lps = net.action_log_probs(obs, acts, masks)
                buf.add_episode(
                    {
                        "obs": obs,
                        "actions": acts,
                        "log_probs": lps,
                        "returns": np.ones((n,), dtype=np.float32),
                        "advantages": np.full((n,), 1.0, dtype=np.float32),
                        "masks": masks,
                    }
                )
            buf.save()
            buf2 = OnlineReplayBuffer("Chthulu", max_episodes=3, max_steps=500, replay_dir=tmpdir).load()
            self.assertEqual(len(buf2.episodes), 3)  # Capped at max_episodes=3
            batch = buf2.build_training_batch(net=net, recency_decay=0.85)
            self.assertEqual(batch["num_episodes"], 3)
            self.assertEqual(len(batch["actions"]), 72)
            # Oldest episode advantage decayed by 0.85^2, newest stays 1.0
            self.assertAlmostEqual(float(batch["advantages"][0]), 0.85 ** 2, places=4)
            self.assertAlmostEqual(float(batch["advantages"][-1]), 1.0, places=4)

            bc_buf = HumanBCReplayBuffer("Wind_Hashashin", max_episodes=2, replay_dir=tmpdir)
            for _ in range(3):
                n = 20
                bc_buf.add_episode(
                    {
                        "obs": rng.standard_normal((n, OBS_DIM)).astype(np.float32),
                        "actions": rng.integers(0, ACTION_DIM, size=n, dtype=np.int64),
                        "masks": np.ones((n, ACTION_DIM), dtype=np.float32),
                    }
                )
            bc_buf.save()
            bc_loaded = HumanBCReplayBuffer("Wind_Hashashin", max_episodes=2, replay_dir=tmpdir).load()
            ds = bc_loaded.build_dataset()
            self.assertIsNotNone(ds)
            self.assertEqual(ds["num_episodes"], 2)
            self.assertEqual(len(ds["actions"]), 40)

            # 2. Ramped saved-profile trust & confidence in OpponentBehaviorTracker
            ppath = os.path.join(tmpdir, "prof.json")
            rush_vec = np.array([0.85, 0.05, 0.10, 0.70, 0.40, 0.12, 0.80, 0.85, 0.10, 1.0], dtype=np.float32)
            for _ in range(4):
                update_player_profile("Wind_Hashashin", rush_vec, samples=30, save=True, profile_path=ppath)
            tracker = OpponentBehaviorTracker(
                use_saved_profile=True, player_hero="Wind_Hashashin", profile_path=ppath
            )
            self.assertGreaterEqual(float(tracker.vec[9]), 0.70)  # High prior confidence after 4 matches
            self.assertGreater(float(tracker.vec[0]), 0.72)  # Strong blend toward saved approach_rate

            # 3. Habit-counter logit bias adapts cleanly to immune / rush / kiter / threat
            bcls = bot_ai.create_bot(heroes.Fire_Knight, 2, [])
            bot = bcls(2, [])
            opp = heroes.Wind_Hashashin(1, [bot])
            bot.enemy = [opp]
            bot.target = opp
            bot.x_pos = 700.0
            opp.x_pos = 580.0
            full_mask = np.ones((ACTION_DIM,), dtype=np.float32)

            # Immune target penalizes offensive skill dump
            b_imm = compute_habit_counter_bias(
                bot, opp, full_mask, {"abs_dx": 120.0, "hp_pct": 0.9, "opp_hp_pct": 0.5, "opp_immune": True},
                habit_vec=rush_vec, hero_name="Fire_Knight",
            )
            self.assertLess(float(b_imm[ACTION_SKILL4]), -0.5)
            self.assertLess(float(b_imm[ACTION_BASIC_ATTACK]), -0.3)

            # High close-aggro rusher boosts CC skill (Fire_Knight S2 = stun) and penalizes IDLE
            b_rush = compute_habit_counter_bias(
                bot, opp, full_mask, {"abs_dx": 140.0, "hp_pct": 0.8, "opp_hp_pct": 0.8, "opp_immune": False},
                habit_vec=rush_vec, hero_name="Fire_Knight",
            )
            self.assertGreater(float(b_rush[ACTION_SKILL2]), 0.3)
            self.assertLess(float(b_rush[ACTION_IDLE]), 0.0)

            # High retreat kiter boosts advance & penalizes retreat
            kite_vec = np.array([0.05, 0.80, 0.10, 0.30, 0.30, 0.65, 0.20, 0.10, 0.10, 0.90], dtype=np.float32)
            b_kite = compute_habit_counter_bias(
                bot, opp, full_mask, {"abs_dx": 320.0, "hp_pct": 0.8, "opp_hp_pct": 0.8, "opp_immune": False},
                habit_vec=kite_vec, hero_name="Fire_Knight",
            )
            self.assertGreater(float(b_kite[ACTION_ADVANCE]), 0.2)
            self.assertLess(float(b_kite[ACTION_RETREAT]), -0.2)

            # Imminent threat boosts jump dodge; illegal masked actions always stay 0.0
            part_mask = full_mask.copy()
            part_mask[ACTION_SKILL1] = 0.0
            b_thr = compute_habit_counter_bias(
                bot, opp, part_mask,
                {"abs_dx": 220.0, "hp_pct": 0.7, "opp_hp_pct": 0.8, "threat": {"imminent": 0.85, "is_zone": 0.0}},
                habit_vec=rush_vec, hero_name="Fire_Knight",
            )
            self.assertGreater(float(b_thr[ACTION_JUMP_UP]), 0.4)
            self.assertEqual(float(b_thr[ACTION_SKILL1]), 0.0)
            self.assertTrue(np.all(np.abs(b_thr) <= 1.35 + 1e-5))

            # 4. Universal Dash & Active Item reflexes respect global feature flags
            prev_dash = getattr(global_vars, "ENABLE_UNIVERSAL_DASH", False)
            prev_act = getattr(global_vars, "ENABLE_ACTIVE_ITEMS", False)
            try:
                class _DummyActiveItem:
                    category = "active"
                    name = "Test Shield"
                    bonus_type = ("temp_hp_increase",)
                    cooldown = 10.0
                    last_used = -100.0
                    def __init__(self):
                        self.used = 0
                    def activate(self, hero):
                        self.used += 1
                        return True

                dummy_item = _DummyActiveItem()
                bot.items = [dummy_item]
                bot.last_universal_dash_time = -999999

                # Disabled -> neither triggers
                global_vars.ENABLE_UNIVERSAL_DASH = False
                global_vars.ENABLE_ACTIVE_ITEMS = False
                trig_off = maybe_trigger_utility_reflexes(
                    bot, opp, {"abs_dx": 200.0, "hp_pct": 0.35, "opp_hp_pct": 0.8, "threat": {"imminent": 0.90, "is_zone": 0.0}},
                    habit_vec=rush_vec, hero_name="Fire_Knight",
                )
                self.assertFalse(trig_off["dash"])
                self.assertFalse(trig_off["active_0"])
                self.assertEqual(dummy_item.used, 0)

                # Enabled -> both dash (dodge imminent threat) and defensive active item (low HP) trigger
                global_vars.ENABLE_UNIVERSAL_DASH = True
                global_vars.ENABLE_ACTIVE_ITEMS = True
                x_before = float(bot.x_pos)
                trig_on = maybe_trigger_utility_reflexes(
                    bot, opp, {"abs_dx": 200.0, "hp_pct": 0.35, "opp_hp_pct": 0.8, "threat": {"imminent": 0.90, "is_zone": 0.0}},
                    habit_vec=rush_vec, hero_name="Fire_Knight",
                )
                self.assertTrue(trig_on["dash"])
                self.assertNotEqual(float(bot.x_pos), x_before)
                self.assertTrue(trig_on["active_0"])
                self.assertEqual(dummy_item.used, 1)
            finally:
                global_vars.ENABLE_UNIVERSAL_DASH = prev_dash
                global_vars.ENABLE_ACTIVE_ITEMS = prev_act

            # 5. Controller multi-match replay buffer integration in isolated temp replay_dir
            ctrl = MLBotController(
                bot,
                net=net,
                is_simulated=False,
                profile_path=ppath,
                replay_dir=tmpdir,
            )
            self.assertAlmostEqual(ctrl.temperature, 0.18, places=4)
            self.assertTrue(ctrl.use_habit_bias)
            for match_idx in range(2):
                ctrl.reset_episode()
                for f in range(match_idx * 100 + 1, match_idx * 100 + 80):
                    global_vars.FRAME_COUNTER = f
                    ctrl.step()
                # Explicitly exercise replay accumulation without saving over real ai_models/
                roll = ctrl.finalize_trajectory(5.0 if match_idx == 1 else -5.0)
                self.assertGreaterEqual(len(roll["actions"]), 12)
                rb = OnlineReplayBuffer(ctrl.hero_name, replay_dir=tmpdir).load()
                rb.add_episode(roll)
                rb.save()
            rb_check = OnlineReplayBuffer(ctrl.hero_name, replay_dir=tmpdir).load()
            self.assertEqual(len(rb_check.episodes), 2)

            # 6. Shadow sparring dry-run executes cleanly without touching disk checkpoints
            sp_bot = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=64, hidden2=64, seed=5)
            sp_hum = ActorCriticNet(OBS_DIM, ACTION_DIM, hidden1=64, hidden2=64, seed=6)
            w_sp_before = sp_bot.params["W_pi"].copy()
            sp_res = run_shadow_sparring(
                bot_hero="Chthulu",
                human_hero="Wind_Hashashin",
                matches=1,
                batch_matches=1,
                max_frames=180,
                seed=77,
                save_local=False,
                bot_net=sp_bot,
                human_net=sp_hum,
                profile_path=ppath,
                verbose=False,
            )
            self.assertEqual(sp_res["bot_hero"], "Chthulu")
            self.assertEqual(sp_res["human_hero"], "Wind_Hashashin")
            self.assertEqual(sp_res["matches"], 1.0)
            self.assertFalse(np.allclose(w_sp_before, sp_bot.params["W_pi"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
