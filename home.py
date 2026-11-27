"""HOME task — bring the cell to its start layout.

Runs from the HOME button, before the first PROD cycle and after a graceful
STOP. INITIALIZE already activated and homed the robots, so this only moves
them to the cell's start pose and lines the xBots up (xBot n on lane n).
An exception here faults the cell.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict

from core import AppContext
from devices import Device

if TYPE_CHECKING:   # type hints only: importing PlanarMotor loads pmclib, see cell.py
    from devices import MecaRobot, PlanarMotor

from cell import (CHANGER, DISPENSER, NESTER, PLANAR, announce, line_up_xbots, robot_timeout_s,
                  wait_idle, wait_xbots, xbot_timeout_s)

# Start poses, joint angles in degrees.
DISPENSER_START_JOINTS = (0, 0, 0, 0, 0, 0)
NESTER_START_JOINTS = (90, -20, 65, 0, -45, 0)
CHANGER_START_JOINTS = (0, 0, 0, 0, 0, 0)


def home(devices: Dict[str, Device], context: AppContext):
    """Open the nester and changer grippers, move the robots to their start pose, line up the xBots."""
    dispenser: MecaRobot = devices[DISPENSER]
    nester: MecaRobot = devices[NESTER]
    changer: MecaRobot = devices[CHANGER]
    planar: PlanarMotor = devices[PLANAR]

    with context.step("Move robots to start pose"):
        dispenser.api.MoveJoints(*DISPENSER_START_JOINTS)
        announce(context, dispenser, "Move to start pose")

        nester.api.GripperOpen()
        nester.api.MoveJoints(*NESTER_START_JOINTS)
        announce(context, nester, "Open gripper", "Move to start pose")

        changer.api.GripperOpen()
        changer.api.MoveJoints(*CHANGER_START_JOINTS)
        announce(context, changer, "Open gripper", "Move to start pose")

        wait_idle(context, [changer, nester, dispenser], robot_timeout_s(context))

    with context.step("Line up xBots"):
        line_up_xbots(context, planar)
        wait_xbots(planar, xbot_timeout_s(context))
