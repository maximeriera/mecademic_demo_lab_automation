import sys
import os

# Ensure mecademic_demo_app is in the Python path for standalone execution
app_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'mecademic_demo_app'))
if app_path not in sys.path:
    sys.path.insert(0, app_path)

from devices import Device
from devices.MecaRobot import MecaRobot
from devices.PlanarMotor import PlanarMotor

from devices.api import PlanarMotorApi as pmp

from typing import Dict


def home(devices: Dict[str, Device]) -> None:
    """Logic for HOME task."""
    dispenser: MecaRobot = devices["meca_500_1"]
    nester: MecaRobot = devices["meca_500_2"]
    changer: MecaRobot = devices["meca_500_3"]
    planar_motor: PlanarMotor = devices["planar_motor_1"]

    # Move each robot to a known-safe start pose for the demo.
    dispenser.api.MoveJoints(0, 0, 0, 0, 0, 0)

    nester.api.GripperOpen()
    nester.api.MoveJoints(90, -20, 65, 0, -45, 0)

    changer.api.GripperOpen()
    changer.api.MoveJoints(0, 0, 0, 0, 0, 0)

    changer.api.WaitIdle()
    nester.api.WaitIdle()
    dispenser.api.WaitIdle()

    # Line up all four xBots on their default conveyor-side docking positions.
    num_bot = 4
    xbot_ids = [1, 2, 3, 4]
    planar_motor.api.send_auto_move_command(
        num_bot=num_bot,
        xbot_ids=xbot_ids,
        y_pos=[0.120] * num_bot,
        x_pos=[0.120 + i * 0.240 for i in range(num_bot)],
    )
    planar_motor.api.wait_multiple_move_done(xbot_ids)

    return

if __name__ == '__main__':
    import logging
    from core.ApplicationController import ApplicationController

    logging.basicConfig(level=logging.INFO)
    print("Running standalone test for home...")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.yaml")

    # Load actual device configurations
    app_ctrl = ApplicationController(config_path=config_path)

    try:
        # Optional: uncomment to actually communicate with hardware
        app_ctrl.initialize()

        home(app_ctrl.devices)
    finally:
        app_ctrl.shutdown()

    print("Test completed successfully.")
