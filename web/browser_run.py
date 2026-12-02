"""Translate browser settings into inputs for the shared NumPy solver."""

import numpy as np

from wave2d import layered_model, run_simulation, salt_dome_model


def run_from_settings(settings, progress):
    """Return plot arrays and metadata for one browser run."""
    n = settings["n"]
    dx = settings["dx"]
    span = (n - 1) * dx
    speeds = settings["speeds"]

    scenario = settings["scenario"]
    dip = 0
    salt = None
    if scenario == "layered":
        interfaces = [span * (0.3 + 0.18 * i) for i in range(len(speeds) - 1)]
        dip = settings["dip"]
        velocity = layered_model(n, n, dx, speeds, interfaces, dip)
    elif scenario == "marine":
        # Flat water–sediment and sediment–bedrock contacts.
        interfaces = [0.32 * span, 0.58 * span]
        velocity = layered_model(n, n, dx, speeds, interfaces)
    elif scenario == "salt":
        interfaces = []
        salt = {"center": [0.56 * span, 0.55 * span], "radii": [0.19 * span, 0.23 * span]}
        velocity = salt_dome_model(n, n, dx, *speeds, salt["center"], salt["radii"])

    else:
        raise ValueError(f"Unknown subsurface model: {scenario}")

    sponge_width = settings["spongeWidth"]
    free_surface = settings["freeSurface"]
    # Keep receivers outside the side sponges and below any top sponge.
    receiver_y = 6 if free_surface else sponge_width + 2
    receiver_columns = np.linspace(sponge_width + 2, n - sponge_width - 3, 31).round().astype(int)
    receivers = [(int(ix), receiver_y) for ix in receiver_columns]
    source = {"ix": settings["sx"], "iy": settings["sy"], "f_peak": settings["frequency"]}

    # Target about 1.4 domain crossings at the slowest speed, at most 1,800
    # steps. Keep around 76 frames regardless of time step or grid size.
    dt = settings["courant"] * dx / velocity.max()
    nt = min(1800, int(np.ceil(1.4 * span / (velocity.min() * dt))))
    result = run_simulation(
        velocity, dx, dt, nt, source=source, receivers=receivers,
        sponge_width=sponge_width, free_surface=free_surface,
        snapshot_every=max(1, int(np.ceil(nt / 75))), progress=progress,
    )
    snapshots = result["snapshots"]
    # A single color scale across time makes amplitude changes visible.
    color_limit = np.percentile(np.abs(snapshots[1:, ::3, ::3]), 99.5)
    return {
        "wavefield": snapshots.astype(np.float32),
        "seismogram": result["seismogram"].astype(np.float32),
        "snapshot_times": result["snapshot_times"],
        "receiver_x": receiver_columns * dx,
        "metadata": {
            "n": n, "span": span, "dt": result["dt"], "nt": nt,
            "frames": snapshots.shape[0], "colorLimit": float(max(color_limit, 1e-30)),
            "receiverDepth": receiver_y * dx, "sourceX": source["ix"] * dx,
            "sourceDepth": source["iy"] * dx, "interfaces": interfaces,
            "dip": dip, "salt": salt, "speeds": speeds, "scenario": scenario,
            "frequency": source["f_peak"], "freeSurface": free_surface,
        },
    }
