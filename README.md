# Mecademic Medical Device Demo Workspace

This workspace contains task scripts and runtime configuration for a multi-robot demo flow using Mecademic robots and an Asyril feeder.

It is designed to be loaded by an application that provides:
- `core.ApplicationController`
- `core.ProductionContext`
- device drivers under `devices`

The scripts in this folder implement four high-level tasks:
- `home`: move robots to validated home poses
- `calib`: run 4-point camera-to-robot calibration
- `prod_cycle`: run one production cycle
- `shipment`: move robots to shipment poses

## Workspace Contents

- `config.yaml`: device declarations and production context file path
- `production_context.yaml`: runtime params and variables used by production logic
- `home.py`: HOME routine
- `calib.py`: calibration routine
- `prod.py`: production cycle logic
- `shipment.py`: SHIPMENT routine
- `__init__.py`: exports task functions
- `backups/`: archived robot project backups (`.zip`)

## Prerequisites

Before running this demo:

1. You must have access to the parent application codebase that contains `core` and `devices` modules.
2. The folder `../mecademic_demo_app` must exist relative to this workspace, or the modules must be available in your Python environment.
3. Robot controllers and feeder must be reachable at the IP addresses configured in `config.yaml`.
4. Robot programs referenced by this code (for example `pick_place_1`, `scan`, `Dispense`, etc.) must already exist on the controllers.

## Configuration

### 1) Devices (`config.yaml`)

`config.yaml` declares the devices used by this demo.

Current active devices are:
- `scara` (Mecademic)
- `meca_tray` (Mecademic)
- `meca_dispenser` (Mecademic)
- `asyril_1` (Asyril Eye+)

The file also points to the runtime context file:

```yaml
production_context_file: "production_context.yaml"
```

Adjust device IPs, COM ports, or recipe IDs to match your lab setup.

### 2) Production Context (`production_context.yaml`)

This file defines typed runtime data in three sections:
- `settings`: persistence and default reset behavior
- `params`: editable production inputs (for example `cycle_wait_s`)
- `variables`: cycle/runtime values (for example `part_count`, `tray_id`, inspection and pick coordinates)

Important behavior:
- `storage_scope: memory` keeps context values in memory for the process lifetime
- `auto_persist: true` enables automatic persistence according to scope
- variables can define their own `reset_on` events (for example `prod_start`)

## How Tasks Behave

### HOME (`home.py`)

- Sets joint velocity for all three robots
- Sets tray and dispenser gripper ranges
- Closes then reopens the dispenser gripper for known start state
- Moves each robot to its configured home joint pose
- Waits for all robots to reach idle

### CALIB (`calib.py`)

- Stops Asyril production and starts calibration mode
- Runs a 4-point calibration pattern using predefined XY points
- For each point: place, capture image, and pick (except after last image)
- Triggers Asyril calibration solve and returns feeder to production mode

### PROD CYCLE (`prod.py`)

One call to `prod_cycle(...)` performs one cycle:

- Exchanges tray based on `tray_id` toggle (1/2)
- Starts SCARA vision-pick-and-place thread (`scara_tray`)
- Runs tray/dispenser change and dispense sequence
- Runs scan program with 6 checkpoints and triggers capture pulses from SCARA I/O
- Randomly assigns inspection result (`OK`/`NOK`) for demo behavior
- Waits for vision pick completion and performs dump/drop sequence

Context updates done by production logic include:
- `tray_id`
- `part_count`
- `pick_position_x`
- `pick_position_y`
- `inspection_result`

### SHIPMENT (`shipment.py`)

- Sets joint velocity for all robots
- Ensures dispenser gripper starts closed
- Moves robots to shipment poses
- Waits for all robots to reach idle

## Running The Demo

### Option A: Run through your main app/controller (recommended)

Use your host application entrypoint and pass this workspace path if needed. Example:

```bash
python app.py --workspace ./mecademic_demo_medical_device
```

### Option B: Run scripts standalone (for integration tests)

Each task script has a `__main__` block that:
- creates `ApplicationController`
- initializes hardware
- runs the task
- shuts down cleanly

Examples:

```bash
python home.py
python calib.py
python prod.py
python shipment.py
```

## Notes And Safety

- These scripts command real robot motion. Validate tool paths, fixtures, and safety perimeter before execution.
- Confirm all expected robot programs are loaded and named exactly as referenced in code.
- The production cycle currently uses a random inspection result for demo purposes.
- Several waits are intentionally blocking with no timeout (`WaitIdle`, `WaitForAnyCheckpoint`), so controller/program issues can stall execution.

## Troubleshooting

- `ModuleNotFoundError: core` or `devices`:
	- Verify the sibling folder `../mecademic_demo_app` exists.
	- Or add your host app to `PYTHONPATH`.
- Device key errors (for example missing `scara`):
	- Confirm device names in `config.yaml` match what scripts expect.
- Program not found on controller:
	- Verify robot-side program names are loaded and match exact case.
- Feeder not returning part poses:
	- Check Asyril connectivity and recipe configuration in `config.yaml`.

## Quick Start Checklist

1. Update IP addresses and recipe in `config.yaml`.
2. Verify `production_context.yaml` defaults and reset policies.
3. Ensure required robot programs are present on all controllers.
4. Run `python home.py`.
5. Run `python calib.py` if calibration is needed.
6. Run `python prod.py` for one production cycle test.
