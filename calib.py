"""CALIBRATION task — this cell has no calibration routine.

The file must exist anyway: without it the app would run the demo calib()
shipped in mecademic_demo_app/app_logic/, written for other devices.
"""

from __future__ import annotations

from typing import Dict

from core import AppContext
from devices import Device


def calib(devices: Dict[str, Device], context: AppContext):
    """Report that there is nothing to calibrate; moves nothing."""
    with context.step("No calibration for this cell"):
        pass
