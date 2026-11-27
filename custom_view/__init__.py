"""Process view — a live picture of the cell at /view/ ("Custom view" in the sidebar).

The controller calls :func:`setup` at every INITIALIZE. Two sources sample the
hardware on their own threads, concurrently with the cycle:

- ``telemetry_<robot>`` (5 Hz): ``robot.telemetry()``, i.e. mecademicpy's
  cached real-time data (status, gripper, target joints: a robot whose
  joints change is shown MOVING). Never sends anything to the robot.
- ``xbots`` (20 Hz): the planar motor's measured pose and state of every
  xBot, ``{id: [x_m, y_m, rz_rad, state]}``, in one ``GetAllXbotInfo`` query.
  That is a read-only status query, like the ``get_pmc_status()`` the app's
  fault monitor already sends from its own thread every 200 ms. Set
  ``XBOT_RATE_HZ`` lower if the PMC link is ever busy.

The page plays the xBot samples back ~0.35 s behind, interpolated, so the
deck shows what the hardware did. It also reads what the cycle publishes
(cell.py: programs sent, robot idle, xBot commands) for its activity log, the
live step and the cycle metrics.

With a simulated planar motor there is nothing to measure: sim.py replays the
commanded moves instead, so the page works the same in simulation.
"""

from devices.SimulatedDevice import SimulatedDevice

from cell import (CHANGER, DISPENSER, HOME_POSITIONS, LANE_PITCH_M, LANE_Y_M, LANES, NESTER, PLANAR,
                  SWAP_OFFSET_Y_M, XBOT_IDS, lane_x)

from .sim import SimulatedXbots

#: Shown on each robot's card.
ROBOTS = (
    (DISPENSER, "Dispenser", "Wells and vials"),
    (NESTER, "Nester", "Curing · inspection · buffer · conveyor"),
    (CHANGER, "Changer", "Centrifuge change A / B"),
)
TELEMETRY_RATE_HZ = 5
XBOT_RATE_HZ = 20
#: The page plays samples back this far behind; 10 s of history is plenty.
HISTORY_S = 10.0


def setup(hub, devices):
    """Register the robot and xBot sources and publish the cell layout for the page."""
    for name, _label, _role in ROBOTS:
        robot = devices[name]
        if hasattr(robot, "telemetry"):
            hub.add_source(f"telemetry_{name}", robot.telemetry, rate_hz=TELEMETRY_RATE_HZ,
                           history_s=HISTORY_S, device=name)

    planar = devices[PLANAR]
    if isinstance(planar, SimulatedDevice):
        hub.add_source("xbots", SimulatedXbots(hub).read, rate_hz=XBOT_RATE_HZ, history_s=HISTORY_S)
    else:
        hub.add_source("xbots", _xbot_reader(planar), rate_hz=XBOT_RATE_HZ, history_s=HISTORY_S,
                       device=PLANAR)

    hub.publish("layout", {
        "robots": [{"id": name, "label": label, "role": role} for name, label, role in ROBOTS],
        "lanes": [{"lane": lane, "x": lane_x(lane)} for lane in LANES],
        "lane_y": LANE_Y_M,
        "flyway": LANE_PITCH_M,
        "swap_offset": SWAP_OFFSET_Y_M,
        "xbots": list(XBOT_IDS),
        "home": {str(bot): list(pos) for bot, pos in HOME_POSITIONS.items()},
        "simulated_xbots": isinstance(planar, SimulatedDevice),
    })


def _xbot_reader(planar):
    """Measured pose and state of every xBot, in one query to the PMC."""
    from pmclib import pmc_types   # loaded already by the planar motor driver

    position = pmc_types.ALLXBOTSFEEDBACKOPTION.POSITION

    def read():
        if not planar.connected:
            return None
        return {
            str(info.xbot_id): [round(info.x_pos, 5), round(info.y_pos, 5), round(info.rz_pos, 4),
                                info.xbot_state.name]
            for info in planar.api.bot.get_all_xbot_info(position)
        }

    return read
