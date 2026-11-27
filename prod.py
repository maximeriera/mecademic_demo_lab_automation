"""PROD task — one production cycle of the lab automation demo.

The app calls ``prod_cycle(devices, context)`` in a loop while PROD runs: home()
first, then cycles until STOP, then home() again. ABORT interrupts the cycle
where it is (a robot or xBot wait raises) and skips the exit home.

Who does what
-------------
- dispenser: dispenses into random wells of a 96-well plate (``nest_one_random``),
  then into the vials twice per cycle (``vials``).
- nester: moves parts between the curing, inspection, buffer and conveyor
  positions (``pick_*`` / ``drop_*`` programs).
- changer: runs the centrifuge change, ``change_A`` and ``change_B`` on
  alternate cycles. It is not waited for within the cycle: its next program
  queues behind the current one.
- planar: spins and swaps the four xBots between the robot phases.

Robot programs are queued with ``StartProgram`` and run while the xBots move;
the cycle waits for a robot only where the next phase needs it idle. The
phases (``sequences: prod_cycle`` in config.yaml) are:

  1. Start robot programs     speeds, wells, changer program, nester transfers
  2. Dispense into wells      spin xBots 2 and 3, wait for the dispenser
  3. Dispense vials (pass 1)  swap 4/3, vials, swap 2/3, nester conveyor transfer, spin 3
  4. Dispense vials (pass 2)  swap 3/4, vials, spin 3, nester inspection to buffer
  5. Exchange xBot lanes      swap lanes 1/3 and 2/4 at the same time
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Dict

from core import AppContext
from devices import Device

if TYPE_CHECKING:   # type hints only: importing PlanarMotor loads pmclib, see cell.py
    from devices import MecaRobot, PlanarMotor

from cell import (CHANGER, DISPENSER, NESTER, PLANAR, announce, robot_timeout_s, spin_lanes,
                  start_programs, swap_lanes, wait_idle, wait_xbots, xbot_timeout_s)

# --- Robot programs (saved on the controllers, see README.md) -------------------

WELL_PROGRAM = "nest_one_random"     # dispenser: one well at robot variables x_pose / y_pose
VIALS_PROGRAM = "vials"              # dispenser: the six vials
CHANGE_PROGRAMS = {"A": "change_A", "B": "change_B"}   # changer, alternating every cycle
NESTER_CURING_TRANSFER = ("pick_curring", "drop_inspect", "pick_buffer",
                          "drop_curring", "pick_inspect", "drop_buffer")
NESTER_CONVEYOR_TRANSFER = ("pick_conv", "drop_inspect", "pick_buffer", "drop_conv")
NESTER_INSPECTION_TO_BUFFER = ("pick_inspect", "drop_buffer")

# --- Well plate (dispenser robot variables, mm) ---------------------------------

WELL_COLUMNS, WELL_ROWS = 8, 12      # 96-well plate
WELL_PITCH_MM = 9.0
WELL_X0_MM, WELL_Y0_MM = 0.0, 59.0   # x_pose grows by column, y_pose shrinks by row

# --- Motion parameters set at the start of every cycle --------------------------
# The dispenser and changer programs set their own joint velocity (100 %), so
# these two only apply until their first program starts.

DISPENSER_JOINT_VEL_PCT = 75
CHANGER_JOINT_VEL_PCT = 100
NESTER_JOINT_VEL_PCT = 115
NESTER_CART_LIN_VEL_MM_S = 250

ZERO_JOINTS = (0, 0, 0, 0, 0, 0)


def queue_random_wells(context: AppContext, dispenser: MecaRobot, count: int) -> None:
    """Queue *count* runs of the well program, each on a random well of the plate."""
    for _ in range(count):
        x_pose = WELL_X0_MM + random.randrange(WELL_COLUMNS) * WELL_PITCH_MM
        y_pose = WELL_Y0_MM - random.randrange(WELL_ROWS) * WELL_PITCH_MM
        dispenser.api.SetVariable("x_pose", x_pose)
        dispenser.api.SetVariable("y_pose", y_pose)
        dispenser.api.StartProgram(WELL_PROGRAM)
    announce(context, dispenser, *[WELL_PROGRAM] * count)


def prod_cycle(devices: Dict[str, Device], context: AppContext):
    """One cycle: wells, two vial passes, xBot swaps and spins, nester transfers, one centrifuge change."""
    dispenser: MecaRobot = devices[DISPENSER]
    nester: MecaRobot = devices[NESTER]
    changer: MecaRobot = devices[CHANGER]
    planar: PlanarMotor = devices[PLANAR]

    robot_timeout = robot_timeout_s(context)
    xbot_timeout = xbot_timeout_s(context)
    wells = int(context.get_param("wells_per_cycle", 25))
    first_spin_s = float(context.get_param("first_spin_s", 12.0))
    vial_spin_s = float(context.get_param("vial_spin_s", 3.0))

    with context.step("Start robot programs"):
        dispenser.api.SetJointVel(DISPENSER_JOINT_VEL_PCT)
        changer.api.SetJointVel(CHANGER_JOINT_VEL_PCT)
        nester.api.SetJointVel(NESTER_JOINT_VEL_PCT)
        nester.api.SetCartLinVel(NESTER_CART_LIN_VEL_MM_S)

        queue_random_wells(context, dispenser, wells)
        dispenser.api.MoveJoints(*ZERO_JOINTS)
        announce(context, dispenser, "Move to zero joints")

        change_set = context.get_variable("change_set", "A")
        start_programs(context, changer, CHANGE_PROGRAMS.get(change_set, CHANGE_PROGRAMS["A"]))
        context.set_variable("change_set", "B" if change_set == "A" else "A")

        start_programs(context, nester, *NESTER_CURING_TRANSFER)

    with context.step("Dispense into wells"):
        with context.step("Spin xBots 2 and 3"):
            spin_lanes(context, planar, (3, 2), first_spin_s)
            wait_xbots(planar, first_spin_s + xbot_timeout)
        with context.step("Wait for dispenser"):
            wait_idle(context, [dispenser], robot_timeout)

    with context.step("Dispense vials (pass 1)"):
        with context.step("Swap xBots 3 and 4"):
            swap_lanes(context, planar, [(4, 3)])
            wait_xbots(planar, xbot_timeout)
        start_programs(context, dispenser, VIALS_PROGRAM)
        with context.step("Swap xBots 2 and 3"):
            swap_lanes(context, planar, [(2, 3)])
            wait_xbots(planar, xbot_timeout)
        start_programs(context, nester, *NESTER_CONVEYOR_TRANSFER)
        with context.step("Spin xBot 3"):
            spin_lanes(context, planar, (3,), vial_spin_s)
            wait_xbots(planar, vial_spin_s + xbot_timeout)
        with context.step("Wait for dispenser"):
            wait_idle(context, [dispenser], robot_timeout)

    with context.step("Dispense vials (pass 2)"):
        with context.step("Swap xBots 3 and 4"):
            swap_lanes(context, planar, [(3, 4)])
            wait_xbots(planar, xbot_timeout)
        start_programs(context, dispenser, VIALS_PROGRAM)
        with context.step("Spin xBot 3"):
            spin_lanes(context, planar, (3,), vial_spin_s)
            wait_xbots(planar, vial_spin_s + xbot_timeout)
        with context.step("Wait for nester"):
            wait_idle(context, [nester], robot_timeout)
        start_programs(context, nester, *NESTER_INSPECTION_TO_BUFFER)
        with context.step("Wait for dispenser"):
            wait_idle(context, [dispenser], robot_timeout)

    with context.step("Exchange xBot lanes"):
        swap_lanes(context, planar, [(1, 3), (2, 4)])
        wait_xbots(planar, xbot_timeout)
