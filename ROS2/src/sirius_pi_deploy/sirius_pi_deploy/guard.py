"""Short manual command lease. The clock and actuator are injected for tests."""
from collections import OrderedDict
from dataclasses import dataclass
import math
import re
import threading
import time

CLIENT = re.compile(r"[a-f0-9]{32,64}")
LEASE = 0.250
DEADBAND = 0.06


@dataclass(frozen=True)
class Frame:
    left: int = 0
    right: int = 0
    state: str = 'locked'
    armed: bool = False
    latched: bool = False


def axis(value):
    if type(value) not in (int, float) or not -1 <= value <= 1 or not math.isfinite(value):
        raise ValueError('axes must be numbers in [-1,1]')
    return value


def command(payload):
    if not isinstance(payload, dict) or set(payload) != {'action', 'client', 'seq', 'throttle', 'turn', 'deadman'}:
        raise ValueError('malformed control packet')
    action, client, seq, deadman = (payload[k] for k in ('action','client','seq','deadman'))
    if action not in ('arm','sample','release','estop','reset'):
        raise ValueError('unknown control action')
    if not isinstance(client, str) or not CLIENT.fullmatch(client):
        raise ValueError('invalid client id')
    if type(seq) is not int or not 0 < seq < 2**53 or type(deadman) is not bool:
        raise ValueError('invalid control sequence')
    f, w = (axis(payload[k]) for k in ('throttle','turn'))
    if action != 'sample' and (f or w or deadman):
        raise ValueError('non-sample actions require neutral')
    return action, client, seq, f, w, deadman


class DriveGuard:
    def __init__(self, mode='preview', limit=150, clock=time.monotonic):
        if mode not in ('preview','lifted_bench') or type(limit) is not int or not 1 <= limit <= 150:
            raise ValueError('invalid local safety profile')
        self.mode, self.limit, self.clock = mode, limit, clock
        self.mu = threading.Lock()
        self.owner = None
        self.seq = 0
        self.seen = OrderedDict()
        self.deadline = 0.0
        self.frame = Frame(state='startup')
        self.nav_ready = False
        self.hw_ready = (mode == 'preview')
        self.started_hold = False

    def _disarm(self, state, latch=None):
        self.owner = None
        self.deadline = 0.0
        self.started_hold = False
        self.frame = Frame(state=state, latched=self.frame.latched if latch is None else bool(latch))

    def _expire(self, now):
        if self.frame.armed and now >= self.deadline:
            self._disarm('deadman_timeout')

    def nav(self, ready):
        with self.mu:
            self.nav_ready = bool(ready)
            # Manual preview stays usable without a device. Actual bench actuation
            # never uses stale camera/visual state as a green light.
            if self.mode == 'lifted_bench' and not self.nav_ready and self.frame.armed:
                self._disarm('nav_not_ready')

    def hardware(self, ready, reason='hardware_fault'):
        with self.mu:
            self.hw_ready = bool(ready)
            if not ready:
                self._disarm(reason, latch=True)

    def _mark(self,client,seq):
        self.seen[client]=seq
        self.seen.move_to_end(client)
        if len(self.seen)>64:
            self.seen.popitem(last=False)

    def handle(self, req):
        action, client, seq, f, w, hold = command(req)
        with self.mu:
            now = self.clock()
            self._expire(now)
            if action == 'estop':
                if seq>self.seen.get(client,0):
                    self._mark(client,seq)
                self._disarm('estop', latch=True)
                return True
            if seq <= self.seen.get(client, 0):
                return False
            self._mark(client,seq)
            if action == 'reset':
                if self.frame.latched and self.hw_ready:
                    self._disarm('reset_rearm_required', latch=False)
                    return True
                return False
            if action == 'arm':
                if self.frame.latched or not self.hw_ready or (self.mode == 'lifted_bench' and not self.nav_ready):
                    return False
                if self.owner is None:
                    self.owner, self.seq, self.deadline = client, seq, now + 2.0
                    self.started_hold = False
                    self.frame = Frame(state='armed_neutral', armed=True)
                    return True
                return False
            if client != self.owner or seq <= self.seq or not self.frame.armed:
                return False
            self.seq = seq
            if action == 'release' or not hold:
                self._disarm('released')
                return True
            if not self.started_hold:
                # First sample while the deadman is held must be neutral.
                if abs(f) > DEADBAND or abs(w) > DEADBAND:
                    self._disarm('neutral_required')
                    return False
                self.started_hold = True
            self.deadline = now + LEASE
            f = f if abs(f) > DEADBAND else 0.
            w = w if abs(w) > DEADBAND else 0.
            l, r = f+w, f-w
            norm = max(1., abs(l), abs(r))
            self.frame = Frame(round(self.limit*l/norm), round(self.limit*r/norm), 'held', True)
            return True

    def step(self):
        with self.mu:
            self._expire(self.clock())
            return self.frame

    def status(self):
        with self.mu:
            self._expire(self.clock())
            f = self.frame
            return dict(state=f.state,mode=self.mode,armed=f.armed,stop_latched=f.latched,
                        left=f.left,right=f.right,nav_ready=self.nav_ready,hardware_ready=self.hw_ready)

    def timer_gap(self):
        with self.mu:
            if self.frame.armed:
                self._disarm('control_timer_gap')

    def shutdown(self):
        with self.mu:
            self._disarm('shutdown', latch=True)
