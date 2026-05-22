import sys
import os
from typing import Dict
from random import randint

# Ensure mecademic_demo_app is in the Python path for standalone execution
app_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'mecademic_demo_app'))
if app_path not in sys.path:
    sys.path.insert(0, app_path)

from devices import Device

from core.ProductionContext import ProductionContext

from devices.MecaRobot import MecaRobot
from devices.PlanarMotor import PlanarMotor

from devices.api import PlanarMotorApi as pmp

NEST_REPEAT = 25
X_ORI = 0
NEST_X_NUM = 8
NEST_X_OFFSET = 9
Y_ORI = 59
NEST_Y_NUM = 12
NEST_Y_OFFSET = 9
XBOT_IDS = [1, 2, 3, 4]
XBOT_BASE_X = 0.120
XBOT_PITCH_X = 0.240
XBOT_BASE_Y = 0.120
SWAP_Y_OFFSET = 0.060


def _xbot_grid_x(pose_id: int) -> float:
    """Map a 1-based pose index to the planar motor X coordinate."""
    return XBOT_BASE_X + (pose_id - 1) * XBOT_PITCH_X


def swap_nearest_2_positions(planar_motor: PlanarMotor, pose_id_list: list[int]) -> None:
    """Swap two neighboring xBots using an up/down offset to avoid collisions."""
    if len(pose_id_list) != 2:
        raise ValueError("pose_id_list must contain exactly two pose IDs")

    xlist = [_xbot_grid_x(i) for i in pose_id_list]
    ylist = [XBOT_BASE_Y for _ in pose_id_list]

    pos1_bot = planar_motor.api.get_xbot_at_pos(xlist[0], ylist[0])
    pos2_bot = planar_motor.api.get_xbot_at_pos(xlist[1], ylist[1])

    planar_motor.api.send_multi_linear_commands(
        [
            pmp.PlanarMotorMove(pos1_bot, xlist[0], ylist[0] + SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos2_bot, xlist[1], ylist[1] - SWAP_Y_OFFSET),
        ]
    )

    planar_motor.api.send_multi_linear_commands(
        [
            pmp.PlanarMotorMove(pos1_bot, xlist[1], ylist[0] + SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos2_bot, xlist[0], ylist[1] - SWAP_Y_OFFSET),
        ]
    )
    planar_motor.api.send_multi_linear_commands(
        [pmp.PlanarMotorMove(pos1_bot, xlist[1], ylist[1]), pmp.PlanarMotorMove(pos2_bot, xlist[0], ylist[0])]
    )


def swap_4_parallel(planar_motor: PlanarMotor) -> None:
    """Swap lanes 1<->3 and 2<->4 in one synchronized multi-step move."""

    xlist = [_xbot_grid_x(i) for i in XBOT_IDS]
    ylist = [XBOT_BASE_Y for _ in XBOT_IDS]

    pos1_bot = planar_motor.api.get_xbot_at_pos(xlist[0], ylist[0])
    pos2_bot = planar_motor.api.get_xbot_at_pos(xlist[1], ylist[1])
    pos3_bot = planar_motor.api.get_xbot_at_pos(xlist[2], ylist[2])
    pos4_bot = planar_motor.api.get_xbot_at_pos(xlist[3], ylist[3])

    planar_motor.api.send_multi_linear_commands(
        [
            pmp.PlanarMotorMove(pos1_bot, xlist[0], ylist[0] + SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos2_bot, xlist[1], ylist[1] + SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos3_bot, xlist[2], ylist[2] - SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos4_bot, xlist[3], ylist[3] - SWAP_Y_OFFSET),
        ]
    )

    planar_motor.api.send_multi_linear_commands(
        [
            pmp.PlanarMotorMove(pos1_bot, xlist[2], ylist[0] + SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos2_bot, xlist[3], ylist[1] + SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos3_bot, xlist[0], ylist[2] - SWAP_Y_OFFSET),
            pmp.PlanarMotorMove(pos4_bot, xlist[1], ylist[3] - SWAP_Y_OFFSET),
        ]
    )
    planar_motor.api.send_multi_linear_commands(
        [
            pmp.PlanarMotorMove(pos1_bot, xlist[2], ylist[2]),
            pmp.PlanarMotorMove(pos2_bot, xlist[3], ylist[3]),
            pmp.PlanarMotorMove(pos3_bot, xlist[0], ylist[0]),
            pmp.PlanarMotorMove(pos4_bot, xlist[1], ylist[1]),
        ]
    )


def spin_position(planar_motor: PlanarMotor, pose_id_list: list[int], time: float = 1) -> None:
    """Rotate one or more xBots identified by pose indexes."""
    xlist = [_xbot_grid_x(i) for i in pose_id_list]
    ylist = [XBOT_BASE_Y for _ in pose_id_list]
    planar_motor.logger.info(f"spinnin bots at pose {pose_id_list} [{xlist}, {ylist}]")
    bot_list = [planar_motor.api.get_xbot_at_pos(xlist[i], ylist[i]) for i in range(len(xlist))]
    planar_motor.logger.info(f"spinnin bots {bot_list} for bot at pos {planar_motor.api.get_xbots_pos()}")
    for bot_id in bot_list:
        planar_motor.api.send_rotation(bot_id, time, target_angle=0)

def prod_cycle(devices: Dict[str, Device], context: ProductionContext = None) -> None:
    """Logic for PROD task."""
    if context is None:
        raise ValueError("context must be provided for prod_cycle")

    dispenser: MecaRobot = devices["meca_500_1"]
    nester: MecaRobot = devices["meca_500_2"]
    changer: MecaRobot = devices["meca_500_3"]
    planar_motor: PlanarMotor = devices["planar_motor_1"]


    dispenser.api.SetJointVel(75)

    changer.api.SetJointVel(100)

    nester.api.SetJointVel(115)
    nester.api.SetCartLinVel(250)

    # Feed randomized nest targets to the dispenser for demo variability.
    for _ in range(NEST_REPEAT):
        x_pose = X_ORI + randint(0, NEST_X_NUM - 1) * NEST_X_OFFSET
        y_pose = Y_ORI - (randint(0, NEST_Y_NUM - 1) * NEST_Y_OFFSET)
        dispenser.api.SetVariable("x_pose", x_pose)
        dispenser.api.SetVariable("y_pose", y_pose)
        dispenser.api.StartProgram('nest_one_random')

    dispenser.api.MoveJoints(0, 0, 0, 0, 0, 0)

    change_id = context.get_variable(name="change_id")

    if change_id == 1:
        changer.api.StartProgram('change_A')
    else:
        changer.api.StartProgram('change_B')

    change_id = 1 + (change_id%2)
    context.set_variable(name="change_id", value=change_id, force=True)

    # The nester executes this fixed sequence while robots/xBots exchange parts.
    nester.api.StartProgram('pick_curring')
    nester.api.StartProgram('drop_inspect')
    nester.api.StartProgram('pick_buffer')
    nester.api.StartProgram('drop_curring')
    nester.api.StartProgram('pick_inspect')
    nester.api.StartProgram('drop_buffer')
    
    spin_position(planar_motor, [3], time=12)
    spin_position(planar_motor, [2], time=12)
    planar_motor.api.wait_multiple_move_done(XBOT_IDS)

    dispenser.api.WaitIdle()

    swap_nearest_2_positions(planar_motor, [4, 3])
    planar_motor.api.wait_multiple_move_done(XBOT_IDS)

    dispenser.api.StartProgram('vials')

    swap_nearest_2_positions(planar_motor, [2, 3])
    planar_motor.api.wait_multiple_move_done(XBOT_IDS)
    
    nester.api.StartProgram('pick_conv')
    nester.api.StartProgram('drop_inspect')
    nester.api.StartProgram('pick_buffer')
    nester.api.StartProgram('drop_conv')

    
    spin_position(planar_motor, [3], time=3)
    planar_motor.api.wait_multiple_move_done(XBOT_IDS)
    

    dispenser.api.WaitIdle()

    
    swap_nearest_2_positions(planar_motor, [3, 4])
    planar_motor.api.wait_multiple_move_done(XBOT_IDS)
    

    dispenser.api.StartProgram('vials')
    
    
    spin_position(planar_motor, [3], time=3)
    planar_motor.api.wait_multiple_move_done(XBOT_IDS)
    

    nester.api.WaitIdle()

    nester.api.StartProgram('pick_inspect')
    nester.api.StartProgram('drop_buffer')

    dispenser.api.WaitIdle()

    
    swap_4_parallel(planar_motor)
    planar_motor.api.wait_multiple_move_done(XBOT_IDS)
    
    return

if __name__ == '__main__':
    from core.ApplicationController import ApplicationController

    print("Running standalone test for prod_cycle...")
    
    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.yaml")
    context_path = os.path.join(script_dir, "production_context.yaml")

    # 1. Initialize ApplicationController to parse real configs and create device objects
    app_ctrl = ApplicationController(
        config_path=config_path,
        production_context_path=context_path
    )

    try:
        # Optional: uncomment to actually communicate with hardware
        app_ctrl.initialize()

        # Execute the cycle using the loaded devices and production context
        prod_cycle(app_ctrl.devices, context=app_ctrl.production_context)
    
    except Exception as e:
        print(f"Exception: {e}")
    finally:
        # Ensure to cleanly shut down any background thread created by the controller
        app_ctrl.shutdown()

    print("prod_cycle executed successfully.")

