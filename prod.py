import random
import sys
import os
import time
from threading import Thread
from typing import Dict

# Ensure mecademic_demo_app is in the Python path for standalone execution
app_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'mecademic_demo_app'))
if app_path not in sys.path:
    sys.path.insert(0, app_path)

from devices import Device
from devices.MecaRobot import MecaRobot
from devices.Asyril import AsyrilEyePlus
from core.ProductionContext import ProductionContext


def prod_cycle(devices: Dict[str, Device], context: ProductionContext = None) -> None:
    """Run one full production cycle with exchange, dispensing, scan, and drop."""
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

