import collections
import socket
import threading
import time
from network import send_msg, recv_msg

class NetClient:
    """
    Manages the socket connection for one player.
    The game loop calls send_input() every frame.
    The latest inputs for both players are always available
    in self.p1_keys and self.p2_keys.
    """
    def __init__(self, host, port=5555):
        self.host = host
        self.port = port
        self.sock = None
        self.my_player_type = None
        self.phase = 'connecting'   # connecting -> lobby -> playing -> disconnected
        self.p1_keys = {}
        self.p2_keys = {}
        self._lock = threading.Lock()
        self._send_lock = threading.Lock()
        self._send_queue = collections.deque()
        self._send_cond = threading.Condition()
        self._send_thread = None
        self._pressed_acc = {}  # rising-edge accumulator for skill keys
        self._running = False
        # ── Phase 2: lobby state ──
        self.map_selected = None
        self.p1_hero = None
        self.p2_hero = None
        self.p1_items = [] # item equipped
        self.p2_items = []
        self.p1_hero_ready = False
        self.p2_hero_ready = False
        self.both_ready = False
        self.opponent_ready = False
        self.ready_to_battle = False
        self.opponent_draft_hero = None
        self.opponent_draft_random = False
        self.p1_draft_ready = False
        self.p2_draft_ready = False
        self.both_draft_ready = False
        # ── Phase 2: cube sync ──
        self.cube_updates = []   # list of pending cube updates: {'index':i,'fall':f,'x':x}
        self._cube_lock = threading.Lock()
        self.opponent_left = False
        self.cube_seed = None   # shared seed for deterministic initial cube X positions
        self.declared_winner = None  # set by server in LAN mode

        self.my_rematch_sent = False
        self.opponent_rematch_sent = False
        self.rematch_confirmed = False

        # ── Phase D: host-authoritative state sync (with adaptive Wi-Fi interpolation) ──
        # Keep up to 16 recent snapshots (~533ms at 30Hz) so interpolation stays smooth
        # across Wi-Fi latency/jitter spikes without clamping on bunched arrivals.
        self._state_lock = threading.Lock()
        self.prev_state = None
        self.latest_state = None
        self.prev_time = 0.0
        self.latest_time = 0.0
        self._state_history = collections.deque(maxlen=16)
        self.rtt_ms = 0.0
        self.jitter_ms = 0.0
        self._last_state_arrival = 0.0
        self._clock_offset_s = None

        # ── Skill-fired events (lossless visual trigger for P2) ──
        # The host emits one event the instant a hero actually casts a skill.
        # Unlike the sampled state snapshot (which can miss a brief
        # False->True->False attacking-flag edge under jitter), every event is
        # queued and consumed exactly once by P2, so the Attack_Display visual
        # always spawns regardless of snapshot timing.
        self._skill_event_lock = threading.Lock()
        self.skill_events = []   # list of {'hero': 1|2, 'skill': 1..6, ...}

        # ── Lossless host -> P2 item/trait VFX event queue ──
        self._vfx_event_lock = threading.Lock()
        self.vfx_events = []

    def _safe_send(self, msg: dict) -> bool:
        """Enqueue JSON packet non-blockingly for the dedicated sender thread.
        Coalesces queued 'state' packets in-place so Wi-Fi stalls never build a stale
        snapshot backlog while keeping all discrete events lossless."""
        if not self.sock or not self._running:
            return False
        with self._send_cond:
            if not self.sock or not self._running:
                return False
            if msg.get('type') == 'state':
                replaced = False
                for i in range(len(self._send_queue) - 1, -1, -1):
                    if self._send_queue[i].get('type') == 'state':
                        self._send_queue[i] = msg
                        replaced = True
                        break
                if not replaced:
                    self._send_queue.append(msg)
            else:
                self._send_queue.append(msg)
            self._send_cond.notify()
            return True

    def _send_loop(self):
        while True:
            with self._send_cond:
                while self._running and not self._send_queue:
                    self._send_cond.wait(timeout=0.5)
                if not self._running:
                    self._send_queue.clear()
                    break
                msg = self._send_queue.popleft()
            sock = self.sock
            if sock is None:
                break
            with self._send_lock:
                sock = self.sock
                if sock is None:
                    break
                try:
                    send_msg(sock, msg)
                except Exception:
                    self._running = False
                    self.phase = 'disconnected'
                    with self._send_cond:
                        self._send_queue.clear()
                        self._send_cond.notify_all()
                    break

    def reset_match_state(self):
        """Clear transient combat/interpolation/input/rematch state between LAN matches."""
        with self._state_lock:
            self.prev_state = None
            self.latest_state = None
            self.prev_time = 0.0
            self.latest_time = 0.0
            self._state_history.clear()
            self._last_state_arrival = 0.0
            self._clock_offset_s = None
        with self._skill_event_lock:
            self.skill_events.clear()
        with self._vfx_event_lock:
            self.vfx_events.clear()
        with self._cube_lock:
            self.cube_updates.clear()
        with self._lock:
            self.p1_keys.clear()
            self.p2_keys.clear()
            self._pressed_acc.clear()
        self.declared_winner = None
        self.my_rematch_sent = False
        self.opponent_rematch_sent = False
        self.rematch_confirmed = False
        self.opponent_draft_hero = None
        self.opponent_draft_random = False
        self.p1_draft_ready = False
        self.p2_draft_ready = False
        self.both_draft_ready = False

    def connect(self, timeout=5.0):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # Disable Nagle so the stream of tiny input/state packets is sent
        # immediately instead of being batched (a major source of stutter).
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock.settimeout(timeout)
        try:
            self.sock.connect((self.host, self.port))
            welcome = recv_msg(self.sock)
        finally:
            if self.sock is not None:
                try:
                    self.sock.settimeout(None)
                except OSError:
                    pass
        if welcome is None:
            raise ConnectionError("No welcome message from server.")
        self.my_player_type = welcome['your_player_type']
        self._running = True
        self._send_thread = threading.Thread(target=self._send_loop, daemon=True)
        self._send_thread.start()
        thread = threading.Thread(target=self._recv_loop, daemon=True)
        thread.start()
        print(f"[CLIENT] Connected as Player {self.my_player_type}")

    def send_input(self, keys: dict):
        """Call every frame with a dict of booleans for this player's keys."""
        self._safe_send({'type': 'input', 'keys': keys})

    def get_inputs(self):
        """Returns (p1_keys, p2_keys) -- latest known inputs for both players."""
        with self._lock:
            return dict(self.p1_keys), dict(self.p2_keys)

    def get_opponent_keys(self):
        """Return opponent's keys with any latched rising-edges merged in.
        Quick key taps that were overwritten between game-loop frames are
        preserved here so the rising-edge detector never misses them."""
        with self._lock:
            keys = (self.p2_keys if self.my_player_type == 1 else self.p1_keys).copy()
            for k, v in self._pressed_acc.items():
                if v:
                    keys[k] = True
            return keys

    def consume_opponent_presses(self):
        """Clear latched presses after the game loop has read them."""
        with self._lock:
            self._pressed_acc.clear()


    # ── Phase 2: lobby send methods ──
    def send_map(self, map_name):
        self._safe_send({'type': 'set_map', 'map': map_name})

    def send_draft_pick(self, hero_name=None, is_random=False):
        self._safe_send({'type': 'draft_pick', 'hero': hero_name, 'random': bool(is_random)})

    def send_draft_ready(self, ready=True):
        self._safe_send({'type': 'draft_ready', 'ready': bool(ready)})

    def send_hero_ready(self, hero_name, item_names=None):
        self._safe_send({'type': 'hero_ready', 'hero': hero_name, 'items': item_names or []})

    def send_load_opponent_hero_ready(self, hero_name):
        self._safe_send({'type': 'load_opponent_hero', 'hero': hero_name})

    def send_cube_reset(self, index, fall, x, hero_hit=None, bonus_type=None, bonus_amount=None):
        self._safe_send({
            'type': 'cube_reset', 'index': index, 'fall': fall, 'x': x,
            'hero_hit': hero_hit, 'bonus_type': bonus_type, 'bonus_amount': bonus_amount
        })

    def send_report_hp(self, p1_hp, p2_hp):
        self._safe_send({'type': 'report_hp', 'p1_hp': p1_hp, 'p2_hp': p2_hp})

    def send_state(self, heroes_state):
        """Host (P1) or Client (P2): broadcast movement/authoritative state with monotonic timestamp."""
        self._safe_send({'type': 'state', 'heroes': heroes_state, 't': time.monotonic()})

    def send_ping(self):
        """Send lightweight RTT probe to the peer."""
        self._safe_send({'type': 'ping', 't': time.monotonic()})

    def send_vfx_event(self, kind, target_hero=1, source_hero=1, x=None, y=None, extra=None):
        """Host (P1) only: lossless item/trait VFX event for P2 rendering."""
        payload = {
            'type': 'vfx_event',
            'kind': kind,
            'target_hero': int(target_hero) if target_hero in (1, 2) else 1,
            'source_hero': int(source_hero) if source_hero in (1, 2) else 1,
            'x': x,
            'y': y,
        }
        if extra:
            payload['extra'] = extra
        self._safe_send(payload)

    def pop_vfx_events(self):
        """P2 only: return and clear all pending host item/trait VFX events."""
        with self._vfx_event_lock:
            events = list(self.vfx_events)
            self.vfx_events.clear()
            return events

    def get_interp_delay_s(self) -> float:
        """Adaptive interpolation delay (50ms..160ms) expanding smoothly with Wi-Fi jitter."""
        return min(0.16, max(0.050, 0.045 + (float(self.jitter_ms) * 2.0) / 1000.0))

    def get_cd_protect_ms(self) -> int:
        """Adaptive P2 local cooldown protection window covering round-trip delay."""
        return max(350, int(float(self.rtt_ms) * 1.6 + 140))

    def send_skill_event(
        self,
        hero,
        skill,
        special_active=False,
        x=None,
        y=None,
        facing_right=None,
        jumping=None,
        flying=False,
        invisible=False,
    ):
        """Host (P1) only: announce that hero (1 or 2) just fired skill id
        (1=atk1, 2=atk2, 3=atk3, 4=sp, 5=basic, 6=special_activate). Fire-once
        lossless visual trigger carrying cast-moment spatial/state context."""
        self._safe_send({
            'type': 'skill_event',
            'hero': hero,
            'skill': skill,
            'special_active': bool(special_active),
            'x': x,
            'y': y,
            'facing_right': facing_right,
            'jumping': jumping,
            'flying': bool(flying),
            'invisible': bool(invisible),
        })

    def pop_skill_events(self):
        """P2 only: return and clear all pending skill-fired events."""
        with self._skill_event_lock:
            events = list(self.skill_events)
            self.skill_events.clear()
            return events

    def get_states_for_render(self):
        """P2 only: returns (prev_state, latest_state, prev_time, latest_time)
        for time-based interpolation. Times are time.monotonic() seconds."""
        with self._state_lock:
            return self.prev_state, self.latest_state, self.prev_time, self.latest_time

    def get_state_history(self):
        """Return ([(timestamp_s, state_dict), ...], latest_state) snapshot copy for smooth interpolation."""
        with self._state_lock:
            return list(self._state_history), self.latest_state

    def send_rematch_request(self):
        self.my_rematch_sent = True
        self._safe_send({'type': 'rematch_request'})

    def pop_cube_updates(self):
        """Returns and clears pending cube updates."""
        with self._cube_lock:
            updates = list(self.cube_updates)
            self.cube_updates.clear()
            return updates

    def _recv_loop(self):
        while self._running:
            msg = recv_msg(self.sock)
            if msg is None:
                self.phase = 'disconnected'
                self._running = False
                self.opponent_left = True  # signal game loop to exit cleanly
                with self._send_cond:
                    self._send_queue.clear()
                    self._send_cond.notify_all()
                break
            message_type = msg.get('type')
            # print(message_type)

            if message_type == 'start':
                self.phase = 'lobby'
            elif message_type == 'ping':
                self._safe_send({'type': 'pong', 't': msg.get('t')})
            elif message_type == 'pong':
                t0 = msg.get('t')
                if t0 is not None:
                    try:
                        sample_ms = max(0.0, (time.monotonic() - float(t0)) * 1000.0)
                        if self.rtt_ms <= 0.0:
                            self.rtt_ms = sample_ms
                        else:
                            diff = abs(sample_ms - self.rtt_ms)
                            self.jitter_ms = 0.80 * self.jitter_ms + 0.20 * diff
                            self.rtt_ms = 0.75 * self.rtt_ms + 0.25 * sample_ms
                    except (TypeError, ValueError):
                        pass
            elif message_type == 'inputs':
                with self._lock:
                    new_p1 = msg.get('p1', {})
                    new_p2 = msg.get('p2', {})
                    # Determine which keys are the opponent's
                    old_opp = self.p2_keys if self.my_player_type == 1 else self.p1_keys
                    new_opp = new_p2 if self.my_player_type == 1 else new_p1
                    # Latch rising edges for instantaneous keys so quick taps aren't lost under Wi-Fi jitter
                    for k in ('skill1', 'skill2', 'skill3', 'skill4', 'special', 'basic', 'up', 'dash', 'active1', 'active2'):
                        if new_opp.get(k) and not old_opp.get(k):
                            self._pressed_acc[k] = True
                    self.p1_keys = new_p1
                    self.p2_keys = new_p2
            elif message_type == 'opponent_left':
                if self._running:
                    self.phase = 'lobby'
                    self.reset_match_state()
                    self.opponent_left = True
            # ── Phase 2: lobby messages ──
            elif message_type == 'map_set':
                self.map_selected = msg['map']
            elif message_type == 'opponent_draft_pick':
                if msg.get('player') != self.my_player_type:
                    self.opponent_draft_hero = msg.get('hero')
                    self.opponent_draft_random = bool(msg.get('random', False))
            elif message_type == 'draft_ready_state':
                self.p1_draft_ready = bool(msg.get('p1_ready', False))
                self.p2_draft_ready = bool(msg.get('p2_ready', False))
                if msg.get('both_draft_ready', False):
                    self.both_draft_ready = True
            elif message_type == 'hero_confirmed': # not used????
                if msg['player'] != self.my_player_type:
                    self.opponent_ready = True
                    # print('opponent ready :)')

            elif message_type == 'both_ready':
                self.p1_hero = msg['p1_hero']
                self.p2_hero = msg['p2_hero']
                self.p1_items = msg.get('p1_items', [])
                self.p2_items = msg.get('p2_items', [])
                self.map_selected = msg['map']
                # print('both ready :)')
                self.both_ready = True

            # elif message_type == 'not_ready':
            #     self.both_ready = False
            #     print('not ready :)')

            elif message_type == 'ready_to_battle':
                # print('ready to battle!!!')
                self.cube_seed = msg.get('cube_seed')  # store shared seed for cube sync
                self.ready_to_battle = True

            elif message_type == 'cube_update':
                with self._cube_lock:
                    self.cube_updates.append({
                        'index': msg['index'],
                        'fall': msg['fall'],
                        'x': msg['x'],
                        'hero_hit': msg.get('hero_hit'),
                        'bonus_type': msg.get('bonus_type'),
                        'bonus_amount': msg.get('bonus_amount'),
                    })

            elif message_type == 'state':
                _now = time.monotonic()
                _heroes = msg.get('heroes')
                _host_ts = msg.get('t')
                with self._state_lock:
                    if self._last_state_arrival > 0.0:
                        _dt_ms = (_now - self._last_state_arrival) * 1000.0
                        if 5.0 <= _dt_ms <= 500.0:
                            _dev_ms = abs(_dt_ms - 33.333)
                            self.jitter_ms = _dev_ms if self.jitter_ms <= 0.0 else (0.85 * self.jitter_ms + 0.15 * _dev_ms)
                    self._last_state_arrival = _now

                    if _host_ts is not None:
                        try:
                            _hts = float(_host_ts)
                            _raw_off = _now - _hts
                            if self._clock_offset_s is None or abs(_raw_off - self._clock_offset_s) > 0.35:
                                self._clock_offset_s = _raw_off
                            elif _raw_off < self._clock_offset_s:
                                self._clock_offset_s = 0.70 * self._clock_offset_s + 0.30 * _raw_off
                            else:
                                self._clock_offset_s += 0.02 * (_raw_off - self._clock_offset_s)
                            _eff_ts = min(_now + 0.02, _hts + self._clock_offset_s)
                        except (TypeError, ValueError):
                            _eff_ts = _now
                    else:
                        _eff_ts = _now

                    if self._state_history and _eff_ts <= self._state_history[-1][0]:
                        _eff_ts = self._state_history[-1][0] + 0.001

                    self.prev_state = self.latest_state
                    self.prev_time = self.latest_time
                    self.latest_state = _heroes
                    self.latest_time = _eff_ts
                    if _heroes is not None:
                        self._state_history.append((_eff_ts, _heroes))

            elif message_type == 'skill_event':
                with self._skill_event_lock:
                    self.skill_events.append({
                        'hero': msg.get('hero'),
                        'skill': msg.get('skill'),
                        'special_active': msg.get('special_active', False),
                        'x': msg.get('x'),
                        'y': msg.get('y'),
                        'facing_right': msg.get('facing_right'),
                        'jumping': msg.get('jumping'),
                        'flying': msg.get('flying', False),
                        'invisible': msg.get('invisible', False),
                    })

            elif message_type == 'vfx_event':
                with self._vfx_event_lock:
                    self.vfx_events.append({
                        'kind': msg.get('kind'),
                        'target_hero': msg.get('target_hero', 1),
                        'source_hero': msg.get('source_hero', 1),
                        'x': msg.get('x'),
                        'y': msg.get('y'),
                        'extra': msg.get('extra') or {},
                    })

            elif message_type == 'winner_declared':
                self.declared_winner = msg['winner']

            elif message_type == 'rematch_request_received':
                if msg['player'] != self.my_player_type:
                    self.opponent_rematch_sent = True

            elif message_type == 'rematch_confirmed':
                self.rematch_confirmed = True

    def send_disconnect(self, hero_name=None):
        self._safe_send({'type': 'disconnected'})

    def disconnect(self):
        self._running = False
        with self._send_cond:
            self._send_queue.clear()
            self._send_cond.notify_all()
        sock = self.sock
        self.sock = None
        if sock:
            try:
                sock.close()
            except Exception:
                pass


_udp_listener_thread = None
_udp_listener_running = False
discovered_servers = {}
discovered_servers_lock = threading.Lock()
UDP_PORT = 5556

def _udp_listen_loop():
    global _udp_listener_running
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(('', UDP_PORT))
    except Exception as e:
        print(f"[CLIENT UDP] Failed to bind to UDP port {UDP_PORT}: {e}")
        sock.close()
        return

    sock.settimeout(1.0)
    try:
        while _udp_listener_running:
            try:
                data, addr = sock.recvfrom(1024)
                msg = data.decode('utf-8')
                if msg.startswith("HERO_FIGHTING_LOBBY:"):
                    parts = msg.split(':')
                    if len(parts) >= 3:
                        ip = parts[1]
                        try:
                            port = int(parts[2])
                        except (ValueError, IndexError):
                            port = 5555
                        # Optional 4th field: a percent-encoded human-readable room
                        # name. Older hosts omit it, so fall back to a blank name.
                        room_name = ''
                        if len(parts) >= 4 and parts[3]:
                            from urllib.parse import unquote
                            room_name = unquote(parts[3])
                        # Key by ip:port so two hosts on the same machine (different
                        # ports) show up as two distinct rooms instead of colliding.
                        key = f"{ip}:{port}"
                        server_name = room_name if room_name else f"My Room"
                        with discovered_servers_lock:
                            discovered_servers[key] = (server_name, ip, port, time.time())
            except socket.timeout:
                pass
            except Exception:
                break
    finally:
        _udp_listener_running = False
        sock.close()

def start_lan_scanning():
    global _udp_listener_thread, _udp_listener_running, discovered_servers
    with discovered_servers_lock:
        discovered_servers.clear()
    if _udp_listener_running:
        return
    _udp_listener_running = True
    _udp_listener_thread = threading.Thread(target=_udp_listen_loop, daemon=True)
    _udp_listener_thread.start()

def refresh_lan_scanning():
    """Clear discovered server cache and ensure scanning thread is actively running."""
    global _udp_listener_thread, _udp_listener_running, discovered_servers
    with discovered_servers_lock:
        discovered_servers.clear()
    if not _udp_listener_running or _udp_listener_thread is None or not _udp_listener_thread.is_alive():
        _udp_listener_running = True
        _udp_listener_thread = threading.Thread(target=_udp_listen_loop, daemon=True)
        _udp_listener_thread.start()

def stop_lan_scanning():
    global _udp_listener_running, _udp_listener_thread
    _udp_listener_running = False
    _udp_listener_thread = None

def get_active_servers():
    """Return {key: (server_name, ip, port)} for hosts seen in the last 5s,
    where key is 'ip:port'."""
    now = time.time()
    with discovered_servers_lock:
        for key in list(discovered_servers.keys()):
            name, ip, port, last_seen = discovered_servers[key]
            if now - last_seen > 5.0:
                discovered_servers.pop(key)
        return {key: (name, ip, port) for key, (name, ip, port, _ts) in discovered_servers.items()}
