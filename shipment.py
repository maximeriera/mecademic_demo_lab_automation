"""SHIPMENT task — fold the robots into their transport pose.

Runs from the SHIPMENT button only. The xBots are not moved.
An exception here faults the cell.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict

from core import AppContext
from devices import Device

if TYPE_CHECKING:
    from devices import MecaRobot

from cell import CHANGER, DISPENSER, NESTER, announce, robot_timeout_s, wait_idle

# Shipment poses, joint angles in degrees.
DISPENSER_SHIPMENT_JOINTS = (0, -60, 40, 0, 20, 0)
NESTER_SHIPMENT_JOINTS = (90, -20, 60, 0, 30, 0)
CHANGER_SHIPMENT_JOINTS = (0, -40, 40, 0, 40, 0)


def shipment(devices: Dict[str, Device], context: AppContext):
    """Open the nester and changer grippers and move the three robots to their shipment pose."""
    dispenser: MecaRobot = devices[DISPENSER]
    nester: MecaRobot = devices[NESTER]
    changer: MecaRobot = devices[CHANGER]

    with context.step("Move robots to shipment pose"):
        dispenser.api.MoveJoints(*DISPENSER_SHIPMENT_JOINTS)
        announce(context, dispenser, "Move to shipment pose")

        nester.api.GripperOpen()
        nester.api.MoveJoints(*NESTER_SHIPMENT_JOINTS)
        announce(context, nester, "Open gripper", "Move to shipment pose")

        changer.api.GripperOpen()
        changer.api.MoveJoints(*CHANGER_SHIPMENT_JOINTS)
        announce(context, changer, "Open gripper", "Move to shipment pose")

        wait_idle(context, [changer, nester, dispenser], robot_timeout_s(context))
