"""Manual actions — the buttons of the Manual tab. This cell has none yet.

To add one: write a function ``(devices, context)`` here, return it from
:func:`get_manual_actions` under a key, and list that key under
``manual_actions:`` in config.yaml (label, description, confirmation text).
Every key listed in config.yaml must be returned here, or the app refuses to
start the workspace. Reuse the functions of prod.py and cell.py, so testing a
piece by hand tests the code PROD runs.
"""


def get_manual_actions():
    """Keys must match the ``key:`` entries under ``manual_actions:`` in config.yaml."""
    return {}
