"""Simulated xBot poses, for a planar motor of ``type: "simulated"``.

A simulated planar motor reports nothing, so :class:`SimulatedXbots` stands in
for the PMC's feedback: it replays the moves and spins the cycle publishes
(``xbot_moves`` / ``xbot_spin``, see cell.py) with the same speed and
acceleration, and returns poses in the shape the real source does.
"""

import math
from collections import deque

from cell import HOME_POSITIONS, XBOT_ACC_M_S2, XBOT_VEL_M_S

#: How fast a simulated xBot turns while it spins (display only), rad/s.
SPIN_RATE_RAD_S = 2 * math.pi


def _move_time_s(distance: float) -> float:
    """Trapezoidal profile at the commanded speed and acceleration."""
    v, a = XBOT_VEL_M_S, XBOT_ACC_M_S2
    return distance / v + v / a if distance >= v * v / a else 2 * math.sqrt(distance / a)


class SimulatedXbots:
    """``read()`` → ``{id: [x_m, y_m, rz_rad, state]}``, like the planar motor source."""

    def __init__(self, hub):
        self.hub = hub
        self.cursor = None
        self.bots = {bot: {"x": x, "y": y, "queue": deque(), "seg": None, "spin": (0.0, 0.0)}
                     for bot, (x, y) in HOME_POSITIONS.items()}

    def read(self):
        now = self.hub.now()
        self.cursor, data = self.hub.read(["xbot_moves", "xbot_spin"], self.cursor)
        for _t, value in data["xbot_moves"]:
            for leg in value.get("legs", []):
                for bot, x, y in leg:
                    if bot in self.bots:
                        self.bots[bot]["queue"].append((x, y))
        for t, value in data["xbot_spin"]:
            for bot in value.get("xbots", []):
                if bot in self.bots:
                    self.bots[bot]["spin"] = (t, t + float(value.get("duration_s", 0)))

        poses = {}
        for bot, b in self.bots.items():
            moving = self._advance(b, now)
            spin_start, spin_end = b["spin"]
            spinning = spin_start <= now < spin_end
            rz = ((now - spin_start) * SPIN_RATE_RAD_S) % (2 * math.pi) if spinning else 0.0
            state = "XBOT_MOTION" if moving or spinning else "XBOT_IDLE"
            poses[str(bot)] = [round(b["x"], 5), round(b["y"], 5), round(rz, 4), state]
        return poses

    @staticmethod
    def _advance(b, now) -> bool:
        """Move *b* along its queue up to *now*. True while it moves."""
        start = now
        while True:
            if b["seg"] is None:
                if not b["queue"]:
                    return False
                x1, y1 = b["queue"].popleft()
                b["seg"] = (b["x"], b["y"], x1, y1, start, _move_time_s(math.hypot(x1 - b["x"], y1 - b["y"])))
            x0, y0, x1, y1, t0, duration = b["seg"]
            f = (now - t0) / duration if duration > 0 else 1.0
            if f < 1:
                e = f * f * (3 - 2 * f)   # smoothstep: accelerate, then brake
                b["x"], b["y"] = x0 + (x1 - x0) * e, y0 + (y1 - y0) * e
                return True
            b["x"], b["y"] = x1, y1
            start = t0 + duration
            b["seg"] = None
