"""Shared pieces of the cell: device names, the xBot lanes, and the robot/xBot helpers.

Used by home.py, prod.py, shipment.py and custom_view/.

Synchronisation
---------------
The robot programs saved on the controllers (README.md, "Robot programs") do
not end with a checkpoint, so the cycle syncs on ``WaitIdle()``: it returns
once the robot has run everything queued before it. ``StartProgram`` only
*sends* the program (the app drives the robots in mecademicpy's asynchronous
mode), so several robots and the xBots run at the same time from one thread.

ABORT sends ``ClearMotion()`` to the robots, which makes a pending
``WaitIdle()`` raise, and makes the planar motor waits raise
``InterruptedError``. Nothing here checks for ABORT itself.

Process view
------------
Each helper also publishes what it commanded (programs sent, robot idle, xBot
moves and spins) to the custom view in custom_view/, for its activity log and
for its simulated xBots. Publishing is an in-memory append. The view draws the
real xBots from the planar motor's measured positions, not from these.

Simulation
----------
On a ``type: "simulated"`` device every ``.api`` call returns ``None``. The
helpers accept that (a simulated planar motor's xBots are where the commands
put them), so the same code runs on the hardware and in a simulated smoke test.
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Sequence, Tuple

from core import AppContext
from devices import Device

# --- Device names in config.yaml ----------------------------------------------

DISPENSER = "dispenser"
NESTER = "nester"
CHANGER = "changer"
PLANAR = "planar"
ROBOTS = (DISPENSER, NESTER, CHANGER)

# --- Planar motor layout (metres, planar motor frame) ---------------------------

#: The four xBots. At HOME, xBot n parks on lane n.
XBOT_IDS = (1, 2, 3, 4)
#: Lanes are the xBot parking spots along X, one per 240 mm flyway.
LANES = (1, 2, 3, 4)
LANE_X0_M = 0.120
LANE_PITCH_M = 0.240
LANE_Y_M = 0.120
#: How far an xBot steps out of the row to pass another one during a swap.
SWAP_OFFSET_Y_M = 0.060
#: An xBot within this distance of a lane is on it (PlanarMotorApi.get_xbot_at_pos default).
LANE_TOLERANCE_M = 0.005
#: Speed and acceleration of every linear move (PlanarMotorApi.send_single_linear_command defaults).
XBOT_VEL_M_S = 1.0
XBOT_ACC_M_S2 = 10.0

Position = Tuple[float, float]


def lane_x(lane: int) -> float:
    """X of a lane's parking spot."""
    return LANE_X0_M + (lane - 1) * LANE_PITCH_M


#: Where HOME parks the xBots: xBot n on lane n.
HOME_POSITIONS: Dict[int, Position] = {bot: (lane_x(lane), LANE_Y_M) for bot, lane in zip(XBOT_IDS, LANES)}


# --- Context params ---------------------------------------------------------------

def robot_timeout_s(context: AppContext) -> float:
    return float(context.get_param("robot_timeout_s", 180.0))


def xbot_timeout_s(context: AppContext) -> float:
    return float(context.get_param("xbot_timeout_s", 20.0))


# --- Robots -----------------------------------------------------------------------

def announce(context: AppContext, robot: Device, *tasks: str) -> None:
    """Tell the process view what *robot* was just asked to do (program names or move labels)."""
    context.publish("robot_tasks", {"robot": robot.device_id, "tasks": list(tasks)})


def start_programs(context: AppContext, robot: Device, *programs: str) -> None:
    """Queue robot programs, in order, without waiting for them."""
    for program in programs:
        robot.api.StartProgram(program)
    announce(context, robot, *programs)


def wait_idle(context: AppContext, robots: Iterable[Device], timeout_s: float) -> None:
    """Wait, robot after robot, until each has run everything queued on it."""
    for robot in robots:
        robot.api.WaitIdle(timeout=timeout_s)
        context.publish("robot_idle", robot.device_id)


# --- xBots ------------------------------------------------------------------------

#: Where the commands put the xBots. Read only when the planar motor is
#: simulated (it reports no positions); HOME resets it to the home layout.
_commanded_positions: Dict[int, Position] = dict(HOME_POSITIONS)


def xbot_positions(planar: Device) -> Dict[int, Position]:
    """Where each xBot is now: measured, or as commanded when the planar motor is simulated."""
    positions = planar.api.get_xbots_pos()
    return dict(_commanded_positions) if positions is None else positions


def xbot_at_lane(positions: Dict[int, Position], lane: int) -> int:
    """The xBot parked on *lane*. Raises when the lane is empty."""
    x, y = lane_x(lane), LANE_Y_M
    for bot, (bx, by) in positions.items():
        if math.hypot(bx - x, by - y) <= LANE_TOLERANCE_M:
            return bot
    raise RuntimeError(
        f"No xBot on lane {lane} (x={x:.3f} m, y={y:.3f} m). "
        "Press HOME to line the xBots up, then start again."
    )


def _send_legs(context: AppContext, planar: Device, legs: List[List[Tuple[int, float, float]]],
               lanes: List[Tuple[int, int, int]]) -> None:
    """Send each leg's moves back to back (the PMC queues them per xBot).

    *lanes* lists ``(xbot, from lane, to lane)`` for the process view.
    """
    context.publish("xbot_moves", {"legs": [[[bot, x, y] for bot, x, y in leg] for leg in legs],
                                   "lanes": [list(move) for move in lanes]})
    for leg in legs:
        for bot, x, y in leg:
            planar.api.send_single_linear_command(bot, x, y, vel=XBOT_VEL_M_S, acc=XBOT_ACC_M_S2)
            _commanded_positions[bot] = (x, y)


def swap_lanes(context: AppContext, planar: Device, pairs: Sequence[Tuple[int, int]]) -> None:
    """Swap the xBots of each lane pair ``(a, b)`` in three legs: step out of the row, cross, step back in.

    The xBot of lane *a* passes on the +Y side, the one of lane *b* on the -Y side.
    Returns once the moves are sent; call :func:`wait_xbots` to wait for them.
    """
    positions = xbot_positions(planar)
    movers = ([(xbot_at_lane(positions, a), a, b, +SWAP_OFFSET_Y_M) for a, b in pairs]
              + [(xbot_at_lane(positions, b), b, a, -SWAP_OFFSET_Y_M) for a, b in pairs])
    _send_legs(context, planar, [
        [(bot, lane_x(src), LANE_Y_M + dy) for bot, src, dst, dy in movers],   # step out of the row
        [(bot, lane_x(dst), LANE_Y_M + dy) for bot, src, dst, dy in movers],   # cross
        [(bot, lane_x(dst), LANE_Y_M) for bot, src, dst, dy in movers],        # step back in
    ], [(bot, src, dst) for bot, src, dst, _ in movers])


def spin_lanes(context: AppContext, planar: Device, lanes: Sequence[int], duration_s: float) -> None:
    """Spin the xBots of *lanes* on the spot for *duration_s*, ending at 0 rad. Returns once sent."""
    positions = xbot_positions(planar)
    bots = [xbot_at_lane(positions, lane) for lane in lanes]
    context.publish("xbot_spin", {"xbots": bots, "duration_s": duration_s})
    for bot in bots:
        planar.api.send_rotation(bot, duration_s, target_angle=0)


def line_up_xbots(context: AppContext, planar: Device) -> None:
    """Drive xBot n to lane n (the PMC plans the paths). Returns once sent."""
    targets = [HOME_POSITIONS[bot] for bot in XBOT_IDS]
    context.publish("xbot_moves", {"legs": [[[bot, x, y] for bot, (x, y) in zip(XBOT_IDS, targets)]],
                                   "line_up": True})
    planar.api.send_auto_move_command(
        num_bot=len(XBOT_IDS),
        xbot_ids=list(XBOT_IDS),
        x_pos=[x for x, _ in targets],
        y_pos=[y for _, y in targets],
    )
    _commanded_positions.update(HOME_POSITIONS)


def wait_xbots(planar: Device, timeout_s: float) -> None:
    """Wait for every xBot to finish its moves. Raises if one stopped on an obstacle."""
    states = planar.api.wait_multiple_move_done(list(XBOT_IDS), timeout=timeout_s)
    blocked = sorted(bot for bot, state in (states or {}).items()
                     if getattr(state, "name", "") == "XBOT_OBSTACLE_DETECTED")
    if blocked:
        raise RuntimeError(
            f"xBot {', '.join(map(str, blocked))} stopped on an obstacle. "
            "Clear the planar motor, then CLEAR FAULTS and HOME."
        )
