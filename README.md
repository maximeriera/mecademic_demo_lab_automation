# Mecademic Demo Lab Automation

This workspace contains task scripts and runtime configuration for a Mecademic + Planar Motor demo cell.

It is intended to run with a host application that provides:
- `core.ApplicationController`
- `core.ProductionContext`
- device drivers under `devices`

## Tasks Exposed

- `home`: park robots and xBots in the default start layout
- `calib`: calibration hook (currently a placeholder)
- `prod_cycle`: execute one full production cycle
- `shipment`: move robots to shipment poses

Exports are defined in `__init__.py`.

## Repository Contents

- `config.yaml`: device declarations and production context file path
- `production_context.yaml`: typed runtime params and variables
- `home.py`: HOME task logic
- `calib.py`: calibration task hook
- `prod.py`: production cycle logic
- `shipment.py`: SHIPMENT task logic
- `backups/`: archived robot project backups

## Device Configuration

`config.yaml` currently defines these device IDs:

- `meca_500_1` (Mecademic robot, dispenser role)
- `meca_500_2` (Mecademic robot, nester role)
- `meca_500_3` (Mecademic robot, changer role)
- `planar_motor_1` (Planar Motor controller)

The file also points to:

```yaml
production_context_file: "production_context.yaml"
```

Update IP addresses to match your lab network.

## Production Context

`production_context.yaml` defines:

- `settings`: storage and persistence behavior
- `params`: editable runtime inputs
- `variables`: state values used across cycles

Variables used by `prod_cycle` include:

- `change_id`: toggles between change program A/B
- `part_count`: defined for runtime tracking (not incremented in current script)

## Task Behavior

### HOME (`home.py`)

- Moves all 3 robots to known-safe home/start poses
- Opens required grippers before parking
- Sends all four xBots to default lineup coordinates
- Waits for robot and planar motor completion

### CALIB (`calib.py`)

- Placeholder function maintained for API consistency
- No active calibration sequence is implemented in this repo

### PROD CYCLE (`prod.py`)

One call to `prod_cycle(devices, context)`:

- Validates that a production context is provided
- Sets robot speeds for dispenser/changer/nester
- Runs randomized dispenser nest program calls (`nest_one_random`)
- Executes changer program `change_A`/`change_B` based on `change_id`
- Updates `change_id` in context for next cycle
- Runs nester pick/drop program sequence
- Performs planar motor swaps/spins to exchange lanes and positions
- Runs dispenser `vials` program at two points in the sequence
- Waits for relevant robot/xBot motion completion between phases

### SHIPMENT (`shipment.py`)

- Moves robots into shipment poses
- Opens grippers on nester/changer before positioning
- Waits for all robot motion completion

## Running Scripts

Each task file has a standalone `__main__` block that:

- builds `ApplicationController` with local YAML config
- initializes hardware
- runs the task
- shuts down cleanly in `finally`

Examples:

```bash
python home.py
python calib.py
python prod.py
python shipment.py
```

## Prerequisites

1. The parent app providing `core` and `devices` must be importable.
2. The sibling path `../mecademic_demo_app` should exist (or equivalent `PYTHONPATH` setup).
3. Controllers must be reachable at IPs defined in `config.yaml`.
4. Robot-side programs referenced in scripts must exist with exact names.

## Safety Notes

- These scripts command real hardware motion; validate fixtures and safe zones first.
- Several waits are blocking and can stall if controllers/programs are not in expected states.
- Verify all program names and coordinate assumptions before running in production mode.

## Troubleshooting

- Import errors for `core` or `devices`:
  - Confirm `../mecademic_demo_app` exists.
  - Or add the host application path to `PYTHONPATH`.
- Device key errors:
  - Ensure `config.yaml` keys match what task scripts request.
- Program-not-found errors on robots:
  - Confirm program names are loaded and case matches exactly.
