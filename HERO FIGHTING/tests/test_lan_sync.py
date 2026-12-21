"""
Real-loopback LAN synchronization & P2 visual verification suite.

Run from D:\\Game\\HERO FIGHTING:
    $env:SDL_VIDEODRIVER='dummy'; $env:SDL_AUDIODRIVER='dummy'; python "D:\\Game\\HERO FIGHTING\\tests\\test_lan_sync.py"
"""

import json
import os
import socket
import sys
import threading
import time
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
elif sys.path[0] != PROJECT_ROOT:
    sys.path.remove(PROJECT_ROOT)
    sys.path.insert(0, PROJECT_ROOT)

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402
import global_vars  # noqa: E402
import heroes  # noqa: E402  (must precede bot_ai and gameloop)
import gameloop  # noqa: E402
import net_server  # noqa: E402
from net_client import NetClient  # noqa: E402
from summon import SummonManager  # noqa: E402
from summons.skeleton import Skeleton  # noqa: E402


ALL_HERO_CLASSES = [
    heroes.Fire_Wizard,
    heroes.Wanderer_Magician,
    heroes.Fire_Knight,
    heroes.Wind_Hashashin,
    heroes.Water_Princess,
    heroes.Forest_Ranger,
    heroes.Yurei,
    heroes.Chthulu,
    heroes.Phantom_Assassin,
]


def wait_until(predicate, timeout=2.5, step=0.01):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return bool(predicate())


def reset_lan_globals():
    SummonManager.clear()
    global_vars.attack_display.empty()
    heroes.hero1_group.empty()
    heroes.hero2_group.empty()
    global_vars.active_net_client = None
    global_vars.LAN_PAUSE_OPEN = False
    global_vars.PAUSED = False
    global_vars.SINGLE_MODE_ACTIVE = False
    global_vars.HERO1_BOT = False
    global_vars.FRAME_COUNTER = 0
    global_vars.PAUSED_TOTAL_DURATION = 0
    gameloop.winner = None
    gameloop.paused = False


class LanSyncLoopbackTests(unittest.TestCase):
    def setUp(self):
        reset_lan_globals()
        self.clients_to_close = []

    def tearDown(self):
        reset_lan_globals()
        for c in self.clients_to_close:
            try:
                c.disconnect()
            except Exception:
                pass
        try:
            net_server.stop_server()
        except Exception:
            pass
        time.sleep(0.05)

    def _start_loopback_pair(self):
        _, bound_port = net_server.start_background_server(
            host="127.0.0.1",
            port=15655,
            max_port=15725,
            room_name="LoopbackSuite",
        )
        self.assertIsNotNone(bound_port, "Failed to bind local test server port")
        p1 = NetClient("127.0.0.1", bound_port)
        p2 = NetClient("127.0.0.1", bound_port)
        self.clients_to_close.extend([p1, p2])
        p1.connect(timeout=3.0)
        p2.connect(timeout=3.0)
        ok = wait_until(lambda: p1.phase == "lobby" and p2.phase == "lobby", timeout=3.0)
        self.assertTrue(ok, f"Loopback pair failed to enter lobby: p1={p1.phase}, p2={p2.phase}")
        self.assertEqual(p1.my_player_type, 1)
        self.assertEqual(p2.my_player_type, 2)
        return p1, p2

    def test_01_transport_nodelay_concurrency_and_winner_once(self):
        p1, p2 = self._start_loopback_pair()

        # Verify TCP_NODELAY enabled on both clients and accepted server sockets
        self.assertNotEqual(p1.sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 0)
        self.assertNotEqual(p2.sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 0)
        with net_server.lock:
            self.assertIn(1, net_server.clients)
            self.assertIn(2, net_server.clients)
            self.assertNotEqual(net_server.clients[1].getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 0)
            self.assertNotEqual(net_server.clients[2].getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 0)

        # Concurrent multi-thread writes (150 messages across input/state/skill_event)
        def spam_inputs():
            for i in range(50):
                p2.send_input({
                    "left": (i % 2 == 0), "right": False, "up": False,
                    "basic": False, "skill1": (i % 5 == 0),
                    "skill2": False, "skill3": False, "skill4": False, "special": False,
                })
                time.sleep(0.001)

        def spam_states():
            for i in range(50):
                p1.send_state({"h1": {"x": 100 + i, "y": 574}, "h2": {"x": 800, "y": 574}})
                time.sleep(0.001)

        def spam_skills():
            for i in range(50):
                p1.send_skill_event(hero=1, skill=(i % 4) + 1, x=300 + i, y=574)
                time.sleep(0.001)

        threads = [
            threading.Thread(target=spam_inputs),
            threading.Thread(target=spam_states),
            threading.Thread(target=spam_skills),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)

        got_all_skills = wait_until(lambda: len(p2.skill_events) >= 50, timeout=3.0)
        self.assertTrue(got_all_skills, f"Expected 50 skill_events on P2, got {len(p2.skill_events)}")
        self.assertNotEqual(p1.phase, "disconnected")
        self.assertNotEqual(p2.phase, "disconnected")

        # Single winner_declared per match despite repeated 60Hz HP reports
        p1.send_report_hp(0, 100)
        self.assertTrue(wait_until(lambda: p2.declared_winner == "hero2", timeout=2.0))
        p2.declared_winner = None
        for _ in range(4):
            p1.send_report_hp(0, 100)
        time.sleep(0.1)
        self.assertIsNone(p2.declared_winner, "winner_declared must broadcast only once per match")

        # Clean match state reset
        p1.declared_winner = "hero1"
        p1.my_rematch_sent = True
        p1.reset_match_state()
        self.assertIsNone(p1.latest_state)
        self.assertIsNone(p1.prev_state)
        self.assertEqual(len(p1._state_history), 0)
        self.assertEqual(len(p1.skill_events), 0)
        self.assertIsNone(p1.declared_winner)
        self.assertFalse(p1.my_rematch_sent)

        # Safe send after disconnect (never crashes)
        p2.disconnect()
        p2.send_report_hp(10, 10)
        p2.send_rematch_request()

    def test_02_all_9_heroes_lossless_skill_event_replay_on_p2(self):
        p1, p2 = self._start_loopback_pair()
        p1.phase = "playing"
        p2.phase = "playing"

        for cls in ALL_HERO_CLASSES:
            hero_name = cls.__name__
            reset_lan_globals()

            h1_host = cls(1, None)
            h2_host = heroes.Fire_Knight(2, None)
            h1_host.enemy = [h2_host]
            h2_host.enemy = [h1_host]

            h1_p2 = cls(1, None)
            h2_p2 = heroes.Fire_Knight(2, None)
            h1_p2.enemy = [h2_p2]
            h2_p2.enemy = [h1_p2]

            p2.pop_skill_events()

            def _prep_host_hero():
                h1_host.attacking1 = h1_host.attacking2 = h1_host.attacking3 = False
                h1_host.sp_attacking = h1_host.basic_attacking = False
                h1_host.jumping = False
                h1_host.frozen = h1_host.silenced = h1_host.stunned = False
                h1_host.x_pos = 400.0
                h1_host.y_pos = float(global_vars.DEFAULT_Y_POS)
                h2_host.x_pos = 470.0
                h2_host.y_pos = float(global_vars.DEFAULT_Y_POS)
                h1_host._sync_rect_to_pos()
                h2_host._sync_rect_to_pos()
                h1_host.mana = max(h1_host.max_mana, 9999)
                h1_host.last_basic_attack_time = -999999
                for atk in list(h1_host.attacks) + list(h1_host.attacks_special):
                    atk.last_used_time = -999999

            global_vars.active_net_client = p1
            h1_host._host_prev_special_active = False

            # Cast Basic Skills 1-4 and Basic Attack on P1
            for s_idx in range(4):
                _prep_host_hero()
                args = [False] * 9
                args[s_idx] = True
                h1_host.input(*args)
                # Forest Ranger Basic S3 (Arrow Volley) triggers delayed spawn + cooldown on update()
                if s_idx == 2 and hasattr(h1_host, "arrow_volley_offset") and getattr(h1_host, "jump_attack_pending", False):
                    h1_host.jump_attack_time = 0
                    h1_host.update()

            _prep_host_hero()
            h1_host.input(False, False, False, False, False, False, False, True, False)

            # Activate Special mode
            _prep_host_hero()
            h1_host.special = getattr(h1_host, "max_special", 100)
            h1_host.input(False, False, False, False, False, False, False, False, True)
            gameloop.emit_skill_events_for_host(p1, h1_host)

            # Cast Special Skills 1-4 on P1
            if h1_host.special_active:
                for s_idx in range(4):
                    _prep_host_hero()
                    h1_host.special_active = True
                    args = [False] * 9
                    args[s_idx] = True
                    h1_host.input(*args)

            got_ev = wait_until(lambda: len(p2.skill_events) >= 7, timeout=2.0)
            self.assertTrue(got_ev, f"{hero_name} sent fewer than 7 skill_events ({len(p2.skill_events)})")

            # Simulate the C1 race on P2: host snapshot already set attacking1=True and synced cooldowns
            global_vars.active_net_client = p2
            host_snap = gameloop.serialize_hero(h1_host)
            host_snap["attacking1"] = True
            gameloop.apply_hero_state(h1_p2, host_snap, x=400.0, y=float(global_vars.DEFAULT_Y_POS))
            global_vars.attack_display.empty()

            gameloop.consume_skill_events_for_p2(p2, h1_p2, h2_p2)
            h1_p2.update()

            self.assertGreater(
                len(global_vars.attack_display),
                0,
                f"{hero_name} P2 skill_event replay produced no Attack_Display visuals",
            )
            if cls is heroes.Yurei:
                self.assertTrue(h1_p2.invisible, "Yurei P2 replay did not activate invisibility")
            if cls is heroes.Chthulu:
                self.assertTrue(h1_p2.flying, "Chthulu P2 replay did not activate flight")
            if cls is heroes.Wind_Hashashin:
                self.assertIsNotNone(h1_p2.target, "Wind_Hashashin P2 replay lacked target")

    def test_03_serialization_relative_timers_interp_and_game_state(self):
        # Empty partial-dict safety
        h_empty = heroes.Fire_Wizard(1, None)
        gameloop.apply_hero_state(h_empty, {})
        gameloop.apply_hero_game_state(h_empty, {})

        # Pre-instantiate host/P2 pairs so asset load time does not eat relative countdowns
        yurei_host = heroes.Yurei(1, None)
        yurei_p2 = heroes.Yurei(1, None)
        t_y = pygame.time.get_ticks()
        yurei_host.immortality_activated = True
        yurei_host.immortality_duration = t_y + 5000
        yurei_host.invisible = True
        yurei_host.casting_invisible = True
        yurei_host.invisible_duration = t_y + 4000
        yurei_host.last_basic_attack_time = t_y
        snap_y = json.loads(json.dumps(gameloop.serialize_hero(yurei_host)))
        gameloop.apply_hero_state(yurei_p2, snap_y)
        self.assertGreater(yurei_p2.immortality_duration, pygame.time.get_ticks() + 2000)
        self.assertGreater(yurei_p2.invisible_duration, pygame.time.get_ticks() + 1500)
        self.assertTrue(yurei_p2.casting_invisible)

        chthulu_host = heroes.Chthulu(1, None)
        chthulu_p2 = heroes.Chthulu(1, None)
        t_c = pygame.time.get_ticks()
        chthulu_host.flying = True
        chthulu_host.flying_duration = t_c + 6000
        snap_c = json.loads(json.dumps(gameloop.serialize_hero(chthulu_host)))
        gameloop.apply_hero_state(chthulu_p2, snap_c)
        self.assertTrue(chthulu_p2.flying)
        self.assertGreater(chthulu_p2.flying_duration, pygame.time.get_ticks() + 3000)

        fr_host = heroes.Forest_Ranger(1, None)
        fr_p2 = heroes.Forest_Ranger(1, None)
        t_f = pygame.time.get_ticks()
        fr_host.atk_hasted = True
        fr_host.atk_haste_duration = t_f + 4500
        snap_f = json.loads(json.dumps(gameloop.serialize_hero(fr_host)))
        gameloop.apply_hero_state(fr_p2, snap_f)
        self.assertTrue(fr_p2.atk_hasted)
        self.assertGreater(fr_p2.atk_haste_duration, pygame.time.get_ticks() + 2000)

        # apply_hero_game_state: special_active, sustained airborne stun while jumping, basic CD
        h2_local = heroes.Water_Princess(2, None)
        host_h2 = heroes.Water_Princess(2, None)
        now_ticks = pygame.time.get_ticks()
        h2_local.jumping = True
        h2_local.special_active = False
        h2_local._local_special_activate_time = now_ticks - 1000
        host_h2.special_active = True
        host_h2.stunned = True
        host_h2.x_pos = 410.0
        host_h2.y_pos = 320.0
        host_h2.y_velocity = -4.0
        host_h2.last_basic_attack_time = now_ticks
        snap_h2 = gameloop.serialize_hero(host_h2)
        gameloop.apply_hero_game_state(h2_local, snap_h2)
        self.assertTrue(h2_local.special_active)
        self.assertTrue(h2_local.stunned and h2_local.jumping)
        self.assertEqual(h2_local.x_pos, 410.0)
        self.assertEqual(h2_local.y_pos, 320.0)

        # 6-slot interp_xy brackets cleanly without zero-clamping
        t0 = 100.0
        history = [
            (t0 + 0.000, {"h1": {"x": 100.0, "y": 500.0}}),
            (t0 + 0.033, {"h1": {"x": 133.0, "y": 500.0}}),
            (t0 + 0.066, {"h1": {"x": 166.0, "y": 500.0}}),
            (t0 + 0.099, {"h1": {"x": 199.0, "y": 500.0}}),
        ]
        ix, iy = gameloop.interp_xy(history, history[-1][1], "h1", t0 + 0.050)
        self.assertIsNotNone(ix)
        self.assertGreater(ix, 133.0)
        self.assertLess(ix, 166.0)
        self.assertEqual(iy, 500.0)

    def test_04_p2_host_authority_attack_display_and_items(self):
        class StubP2:
            my_player_type = 2
            phase = "playing"

        global_vars.active_net_client = StubP2()

        caster = heroes.Water_Princess(1, None)
        victim = heroes.Fire_Knight(2, None)
        caster.enemy = [victim]
        victim.enemy = [caster]
        caster.mana = 50.0
        victim.health = 100.0
        victim.mana = 80.0
        victim.stunned = False
        victim.frozen = False

        surf = pygame.Surface((80, 80), pygame.SRCALPHA)
        atk = heroes.Attack_Display(
            x=victim.rect.centerx,
            y=victim.rect.centery,
            frames=[surf, surf],
            frame_duration=1,
            repeat_animation=2,
            speed=0,
            dmg=30,
            final_dmg=0,
            who_attacks=caster,
            who_attacked=[victim],
            moving=False,
            heal=False,
            stun=(True, 15),
            consume_mana=(True, 20),
            stop_movement=(True, 1, 2, 0.5),
        )
        heal_atk = heroes.Attack_Display(
            x=victim.rect.centerx,
            y=victim.rect.centery,
            frames=[surf, surf],
            frame_duration=1,
            repeat_animation=2,
            speed=0,
            dmg=25,
            final_dmg=0,
            who_attacks=caster,
            who_attacked=[victim],
            moving=False,
            heal=True,
            heal_enemy=True,
        )
        for _ in range(4):
            time.sleep(0.01)
            atk.update()
            heal_atk.update()

        self.assertEqual(victim.health, 100.0)
        self.assertEqual(victim.mana, 80.0)
        self.assertFalse(victim.stunned)
        self.assertFalse(victim.frozen)
        self.assertEqual(caster.mana, 50.0)

        # Item activations on P2 never mutate HP/temp_hp/immortality locally
        item_names = [
            it.name for it in heroes.items
            if "heal_when_low" in it.bonus_type or "temp_hp_increase" in it.bonus_type
        ]
        self.assertGreater(len(item_names), 0, "Expected Last Breath / Wrench items in catalog")
        victim.items = heroes.get_items_by_names(item_names[:2])
        victim.health = victim.max_health * 0.05
        victim.temp_hp = 0.0
        victim.immortality_activated = True
        victim.immortality_duration = 0
        victim.last_health_regen = 0.1
        victim.health_regen = 0.2
        for it in victim.items:
            it.last_used = -9999.0

        victim.item_activation(victim.rect)
        self.assertAlmostEqual(victim.health, victim.max_health * 0.05, places=5)
        self.assertEqual(victim.temp_hp, 0.0)
        self.assertTrue(victim.immortality_activated)

    def test_05_real_loopback_lan_summon_sync(self):
        p1, p2 = self._start_loopback_pair()
        p1.phase = "playing"
        p2.phase = "playing"

        h1_host = heroes.Fire_Wizard(1, None)
        h2_host = heroes.Fire_Knight(2, None)
        h1_host.enemy = [h2_host]
        h2_host.enemy = [h1_host]

        h1_p2 = heroes.Fire_Wizard(1, None)
        h2_p2 = heroes.Fire_Knight(2, None)
        h1_p2.enemy = [h2_p2]
        h2_p2.enemy = [h1_p2]

        # Spawn host Skeleton and send initial snapshot
        global_vars.active_net_client = p1
        s = SummonManager.spawn(Skeleton, h1_host, enemy_list=[h2_host], x=420.0)
        self.assertGreater(s.net_id, 0)
        p1.send_state({
            "h1": gameloop.serialize_hero(h1_host),
            "h2": gameloop.serialize_hero(h2_host),
            "summons": [gameloop.serialize_summon(s)],
        })
        self.assertTrue(wait_until(lambda: p2.latest_state is not None, timeout=2.0))

        # Simulate P2 process receiving summon snapshot
        SummonManager.clear()
        global_vars.active_net_client = p2
        _, latest = p2.get_state_history()
        gameloop.apply_summons_state(latest["summons"], h1_p2, h2_p2)
        self.assertEqual(len(global_vars.summon_display), 1)
        mirror = list(global_vars.summon_display)[0]
        self.assertEqual(mirror.net_id, s.net_id)
        self.assertEqual(mirror.x_pos, 420.0)

        # Host damages summon + increments attack sequence -> send to P2
        p2.prev_state = p2.latest_state = None
        global_vars.attack_display.empty()
        s.health = 25.0
        s._net_attack_seq = 1
        p1.send_state({
            "h1": gameloop.serialize_hero(h1_host),
            "h2": gameloop.serialize_hero(h2_host),
            "summons": [gameloop.serialize_summon(s)],
        })
        self.assertTrue(wait_until(lambda: p2.latest_state is not None, timeout=2.0))
        _, latest2 = p2.get_state_history()
        gameloop.apply_summons_state(latest2["summons"], h1_p2, h2_p2)
        self.assertEqual(mirror.health, 25.0)
        self.assertTrue(mirror.attacking)
        self.assertGreater(len(global_vars.attack_display), 0)

        # Host clears summon -> P2 despawns mirror
        p2.latest_state = None
        p1.send_state({
            "h1": gameloop.serialize_hero(h1_host),
            "h2": gameloop.serialize_hero(h2_host),
            "summons": [],
        })
        self.assertTrue(wait_until(lambda: p2.latest_state is not None, timeout=2.0))
        _, latest3 = p2.get_state_history()
        gameloop.apply_summons_state(latest3["summons"], h1_p2, h2_p2)
        self.assertEqual(len(global_vars.summon_display), 0)

    def test_06_reset_all_pause_block_and_level_triggered_remote_input(self):
        fr = heroes.Forest_Ranger(1, None)
        ch = heroes.Chthulu(2, None)
        wm = heroes.Wanderer_Magician(1, None)
        wp = heroes.Water_Princess(2, None)
        heroes.hero1_group.add(fr, wm)
        heroes.hero2_group.add(ch, wp)

        fr.last_health = 1.0
        fr.last_basic_attack_time = 12345
        fr.immortality_activated = True
        fr.immortality_duration = 99999
        fr._host_attacking1 = True
        fr.jump_attack_pending = True
        fr.jump_done = False
        fr.get_jump_pos = 300
        fr.bonus_attack_speed_flat += fr.haste_value
        fr.atk_hasted = True
        fr.was_hasted = True

        ch.using_sp = True
        ch.lifesteal -= ch.hp_cost
        wm.max_mana = 999
        wp.player_atk1_2nd_index = 5
        wp.player_surf_index = 4

        orig_hp_cost_ls = ch.lifesteal + ch.hp_cost
        gameloop.reset_all()

        self.assertEqual(fr.last_health, fr.max_health)
        self.assertEqual(fr.last_basic_attack_time, -999999)
        self.assertFalse(fr.immortality_activated)
        self.assertEqual(fr.immortality_duration, 0)
        self.assertFalse(fr._host_attacking1)
        self.assertFalse(fr.jump_attack_pending)
        self.assertTrue(fr.jump_done)
        self.assertFalse(fr.atk_hasted)
        self.assertFalse(fr.was_hasted)
        self.assertFalse(ch.using_sp)
        self.assertAlmostEqual(ch.lifesteal, orig_hp_cost_ls, places=5)
        self.assertEqual(wm.max_mana, wm.base_max_mana)
        self.assertEqual(wp.player_atk1_2nd_index, 0)
        self.assertEqual(wp.player_surf_index, 0)

        # LAN_PAUSE_OPEN blocks mouse skill clicks
        global_vars.LAN_PAUSE_OPEN = True
        self.assertFalse(fr.can_accept_mouse_skills())
        global_vars.LAN_PAUSE_OPEN = False

        # Level-triggered remote input on P1 accepts held skill keys across consecutive frames
        class StubP1:
            my_player_type = 1
            phase = "playing"

        seen_calls = []
        p2_remote = heroes.Fire_Wizard(2, None)
        p2_remote.input = lambda *args: seen_calls.append(args)
        global_vars.active_net_client = StubP1()
        p2_remote._net_keys = {"skill1": True, "right": False, "left": False, "up": False}
        p2_remote.inputs()
        p2_remote.inputs()
        self.assertEqual(len(seen_calls), 2)
        self.assertTrue(seen_calls[0][0] and seen_calls[1][0], "P1 remote input should be level-triggered")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(LanSyncLoopbackTests)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
