import sys
import os

# Ensure mecademic_demo_app is in the Python path for standalone execution
app_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'mecademic_demo_app'))
if app_path not in sys.path:
    sys.path.insert(0, app_path)
    
from devices.MecaRobot import MecaRobot
from devices import Device
from typing import Dict


def shipment(devices: Dict[str, Device]) -> None:
    """Logic for SHIPMENT task."""
    dispenser: MecaRobot = devices["meca_500_1"]
    nester: MecaRobot = devices["meca_500_2"]
    changer: MecaRobot = devices["meca_500_3"]

    # Park robots in shipment-ready poses and leave grippers open where needed.
    dispenser.api.MoveJoints(0, -60, 40, 0, 20, 0)

    nester.api.GripperOpen()
    nester.api.MoveJoints(90, -20, 60, 0, 30, 0)

    changer.api.GripperOpen()
    changer.api.MoveJoints(0, -40, 40, 0, 40, 0)

    changer.api.WaitIdle()
    nester.api.WaitIdle()
    dispenser.api.WaitIdle()

    return


if __name__ == '__main__':
    import logging
    from core.ApplicationController import ApplicationController

    logging.basicConfig(level=logging.INFO)
    print("Running standalone test for shipment...")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    config_path = os.path.join(script_dir, "config.yaml")

    # Load actual device configurations
    app_ctrl = ApplicationController(config_path=config_path)

    try:
        # Optional: uncomment to actually communicate with hardware
        app_ctrl.initialize()

        shipment(app_ctrl.devices)
    finally:
        app_ctrl.shutdown()

    print("Test completed successfully.")
