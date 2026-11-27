# Lab automation demo: 3 × Meca500 + planar motor

Workspace for the [Mecademic demo app](../mecademic_demo_app). Three Meca500 robots and a planar motor with four xBots run a lab automation sequence: one robot dispenses into wells and vials, one moves parts between the curing, inspection, buffer and conveyor positions, and one runs a centrifuge change. Between robot phases, the xBots swap lanes and spin.

## Run it

In Docker, from `~/demo_ws` (the compose file already starts this workspace):

```bash
docker compose up -d --build
```

Without Docker:

```bash
python ../mecademic_demo_app/app.py --workspace .
```

Open the UI and press **INITIALIZE**, then **PROD** (Production tab). **Custom view** in the sidebar opens the process view.

## Devices

| Name in code | Device | Address | Was |
|---|---|---|---|
| `dispenser` | Meca500 #1 | 192.168.0.100 | `meca_500_1` |
| `nester` | Meca500 #2 | 192.168.0.101 | `meca_500_2` |
| `changer` | Meca500 #3 | 192.168.0.102 | `meca_500_3` |
| `planar` | Planar motor controller, xBots 1–4 | 192.168.0.200 | `planar_motor_1` |

## Robot programs

The motion lives in programs saved on each controller. The archives in `backups/` hold a copy of every program and variable. Python queues programs with `StartProgram` and waits with `WaitIdle()` where the next phase needs a robot idle. The programs need no checkpoint.

| Robot | Program | Used in | Notes |
|---|---|---|---|
| dispenser | `nest_one_random` | Start robot programs | One well at robot variables `x_pose`, `y_pose` (must exist on the robot). Calls `nest_dispense`. |
| dispenser | `vials` | Dispense vials, both passes | The six vials. Calls `vial_dispense`. |
| nester | `pick_curring`, `drop_inspect`, `pick_buffer`, `drop_curring`, `pick_inspect`, `drop_buffer` | Start robot programs | Curing → inspection → buffer rotation |
| nester | `pick_conv`, `drop_inspect`, `pick_buffer`, `drop_conv` | Dispense vials (pass 1) | Conveyor transfer |
| nester | `pick_inspect`, `drop_buffer` | Dispense vials (pass 2) | |
| changer | `change_A` / `change_B` | Start robot programs | Alternate every cycle (variable `change_set`). Call the `centri_*` and `change_*` programs. |

## Production cycle (`prod.py`)

PROD runs HOME, then this cycle until STOP, then HOME again.

| # | Phase | What happens |
|---|---|---|
| 1 | Start robot programs | Set speeds. Queue `wells_per_cycle` random wells of the 96-well plate, then a move to zero joints, on the dispenser. Start the changer program and the nester's curing rotation. |
| 2 | Dispense into wells | Spin the xBots on lanes 2 and 3 (`first_spin_s`), wait for the dispenser. |
| 3 | Dispense vials (pass 1) | Swap lanes 4/3, start `vials`, swap lanes 2/3, start the nester's conveyor transfer, spin lane 3 (`vial_spin_s`), wait for the dispenser. |
| 4 | Dispense vials (pass 2) | Swap lanes 3/4, start `vials`, spin lane 3, wait for the nester, start its inspection-to-buffer transfer, wait for the dispenser. |
| 5 | Exchange xBot lanes | Swap lanes 1/3 and 2/4 at the same time. |

A swap moves each xBot out of the row (±60 mm in Y), across, and back in. The changer is never waited for within a cycle: its next program queues behind the current one, and HOME waits for it.

- **HOME** (`home.py`): opens the nester and changer grippers, moves the three robots to their start pose, and drives xBot *n* to lane *n*.
- **SHIPMENT** (`shipment.py`): opens the grippers and moves the robots to their transport pose. The xBots stay where they are.
- **CALIBRATION** (`calib.py`): this cell has none; the button only reports it.
- **Manual tab**: no actions yet; `manual_actions.py` explains how to add one.

## Params and variables (`context.yaml`, Variables tab)

| Name | Default | Meaning |
|---|---|---|
| `wells_per_cycle` | 25 | Random wells filled per cycle |
| `first_spin_s` | 12 | Spin of lanes 2 and 3 during the wells, s |
| `vial_spin_s` | 3 | Spin of lane 3 in each vial pass, s |
| `robot_timeout_s` | 180 | Longest wait for a robot's queued programs before the cell faults, s |
| `xbot_timeout_s` | 20 | Longest xBot move (beyond its spin time) before the cell faults, s |
| `change_set` (variable) | A | Changer program of the next cycle; back to A at INITIALIZE |

## Process view (`custom_view/`)

A live page for the operator or a show-floor screen, sized to fit a 1080p display without scrolling:

- **Production cycle**: the five phases as a timeline, each as wide as its average duration, with the live step.
- **Planar motor**: the four xBots at their **measured** position and rotation, with motion trails and a countdown while they spin.
- **Robots**: one card each, with the state (moving, programs sent, idle, paused, error, released), the last programs the cycle sent it and its gripper.
- **Current cycle**: a ring filling against the average cycle time (yellow when slower), throughput, average and last cycle time, run time.
- **Activity**: the latest robot programs, xBot swaps and spins.

Where the data comes from (`custom_view/__init__.py`):

| Source | Rate | Read from |
|---|---|---|
| `xbots` | 20 Hz | The planar motor controller: pose and state of every xBot in one `GetAllXbotInfo` query (read-only, like the app's own fault monitor) |
| `telemetry_<robot>` | 5 Hz | Each robot's cached real-time data; nothing is sent to the robot |
| cycle events | as they happen | What `cell.py` publishes: programs sent, robot idle, xBot commands |

The page plays the xBot samples back 0.35 s behind real time and interpolates between them, so their motion is smooth and matches the hardware. With a simulated planar motor, `custom_view/sim.py` replays the commanded moves instead.

## Files

| File | Purpose |
|---|---|
| `config.yaml` | Devices and step sequences |
| `context.yaml` | Params and variables |
| `cell.py` | Device names, lane geometry, robot and xBot helpers shared by the tasks and the view |
| `prod.py`, `home.py`, `shipment.py`, `calib.py` | The tasks |
| `manual_actions.py` | Manual tab buttons (none yet) |
| `custom_view/` | Process view: `__init__.py` (data sources), `sim.py` (simulated xBots), `index.html`, `view.js` |
| `backups/` | Robot backup archives (tracked in git) |

## Errors and recovery

- An xBot that stops on an obstacle, or a lane found empty before a swap, faults the cell with a message naming the xBot or lane. Clear the planar motor, **CLEAR FAULTS**, then **HOME**.
- After an **ABORT**, the planar motor driver keeps its abort flag until INITIALIZE or CLEAR FAULTS, so HOME right after an abort faults with "Planar motor operation aborted". Press **CLEAR FAULTS** first.
