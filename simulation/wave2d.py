"""Second-order finite differences for a scalar, constant-density acoustic model.

Arrays use v[iy, ix]; x increases rightward and y (depth) increases downward.
Point locations are integer (ix, iy) pairs. Distances are in meters, times in
seconds, velocities in m/s, and source peak frequencies in Hz.
"""

import numpy as np

CFL_LIMIT = 1 / np.sqrt(2)
MIN_PPW = 10


def layered_model(nx, ny, dx, velocities, interface_depths, dip_angle_deg=0):
    """Build parallel layers with interface depths measured at the grid center.

    Positive dip makes each interface deeper to the right. Nodes on an
    interface take the velocity of the deeper layer.
    """
    velocities = np.asarray(velocities, dtype=float)
    depths = np.asarray(interface_depths, dtype=float)
    if depths.ndim != 1 or velocities.shape != (depths.size + 1,):
        raise ValueError("Provide one more velocity than interface depth.")
    if not np.all(np.isfinite(depths)) or np.any(np.diff(depths) <= 0):
        raise ValueError("Interface depths must be finite and strictly increasing.")
    x = (np.arange(nx) - (nx - 1) / 2) * dx
    y = np.arange(ny)[:, None] * dx
    # Subtract the common slope so searchsorted can use fixed interface depths.
    relative_depth = y - x * np.tan(np.deg2rad(dip_angle_deg))
    return velocities[np.searchsorted(depths, relative_depth, side="right")]


def salt_dome_model(nx, ny, dx, background_v, salt_v, center, radius_or_shape):
    """Embed a circular or elliptical salt body in a homogeneous background.

    center is (x, y) in meters. Use a scalar radius or (x_radius, y_radius),
    also in meters.
    """
    cx, cy = center
    rx, ry = np.broadcast_to(np.asarray(radius_or_shape, dtype=float), (2,))
    if not np.all(np.isfinite([cx, cy, rx, ry])) or min(rx, ry) <= 0:
        raise ValueError("Salt geometry must be finite and radii must be positive.")
    x = np.arange(nx) * dx
    y = np.arange(ny)[:, None] * dx
    inside = ((x - cx) / rx)**2 + ((y - cy) / ry)**2 <= 1
    return np.where(inside, salt_v, background_v)


def ricker(t, f_peak, delay=None):
    """Evaluate a unit-peak Ricker wavelet, delayed by 1.5/f_peak by default."""
    if not np.isfinite(f_peak) or f_peak <= 0:
        raise ValueError("Source peak frequency must be positive and finite.")
    if delay is None:
        delay = 1.5 / f_peak
    phase_squared = (np.pi * f_peak * (np.asarray(t) - delay))**2
    return (1 - 2 * phase_squared) * np.exp(-phase_squared)


def sampling_info(v, dx, dt=None, f_peak=None, courant=0.45):
    """Calculate dt if omitted, and report CFL and peak-frequency PPW."""
    v = np.asarray(v, dtype=float)
    if v.ndim != 2 or min(v.shape) < 3 or not np.all(np.isfinite(v) & (v > 0)):
        raise ValueError("v must be a positive, finite 2D grid of at least 3 × 3.")
    if not np.isfinite(dx) or dx <= 0:
        raise ValueError("dx must be positive and finite.")
    vmax = v.max()
    if dt is None:
        dt = courant * dx / vmax
    if not np.isfinite(dt) or dt <= 0:
        raise ValueError("dt must be positive and finite.")
    cfl = float(vmax * dt / dx)
    ppw = None
    if f_peak is not None:
        if not np.isfinite(f_peak) or f_peak <= 0:
            raise ValueError("Source peak frequency must be positive and finite.")
        ppw = float(v.min() / (f_peak * dx))
    return {
        "dt": float(dt),
        "cfl": cfl,
        "cfl_limit": float(CFL_LIMIT),
        "stable": cfl <= CFL_LIMIT,
        "ppw": ppw,
        "ppw_warning": ppw is not None and ppw < MIN_PPW,
    }


def _sponge_rate(shape, width, free_surface):
    """Return the damping rate gamma (1/s) in phi_tt + 2 gamma phi_t."""
    if width == 0:
        return 0.0
    ny, nx = shape
    x = np.arange(nx)
    y = np.arange(ny)[:, None]
    side_distance = np.minimum(x, nx - 1 - x)
    vertical_distance = ny - 1 - y
    if not free_surface:
        vertical_distance = np.minimum(y, vertical_distance)
    distance = np.minimum(side_distance, vertical_distance)
    # Use the nearest edge at corners and a quadratic ramp into the sponge.
    return 100.0 * np.maximum(0, 1 - distance / width)**2


def _points(points, shape):
    """Validate interior (ix, iy) pairs and return NumPy row/column indices."""
    points = np.asarray(points)
    if points.size == 0:
        empty = np.empty(0, dtype=int)
        return empty, empty
    if points.ndim != 2 or points.shape[1] != 2 or points.dtype.kind not in "iu":
        raise ValueError("Use integer (ix, iy) pairs for sources and receivers.")
    ix, iy = points.T
    ny, nx = shape
    if np.any((ix < 1) | (ix >= nx - 1) | (iy < 1) | (iy >= ny - 1)):
        raise ValueError("Sources and receivers must lie inside the outer grid nodes.")
    return iy, ix


def _initial_field(field, shape):
    """Copy an initial time level and impose zero values on the outer nodes."""
    if field is None:
        return np.zeros(shape)
    field = np.array(field, dtype=float, copy=True)
    if field.shape != shape or not np.all(np.isfinite(field)):
        raise ValueError("Initial fields must be finite and match v.shape.")
    field[[0, -1], :] = 0
    field[:, [0, -1]] = 0
    return field


def run_simulation(v, dx, dt, nt, source=None, receivers=None,
                   phi0=None, phi_prev0=None, sponge_width=0,
                   free_surface=False, snapshot_every=10, *, courant=0.45,
                   progress=None):
    """Advance nt steps from t=0, with samples at steps 0 through nt.

    Pass dt=None to compute dt from courant. source is a dict with ix, iy,
    and f_peak, plus optional amplitude (field units/s²) and delay (s).
    With a pressure-release free surface, place receivers below row 0.
    With sponge_width=0, all four edges use homogeneous Dirichlet conditions.

    Supply both phi0 at t=0 and phi_prev0 at t=-dt for prescribed initial
    motion. If only phi0 is supplied, use a second-order zero-velocity start.
    Returns snapshots in (frame, y, x) order and seismogram in (time, receiver)
    order. Both include t=0; snapshots also always include the final step.
    If supplied, progress(completed, total) is called at each saved frame.
    """
    if not isinstance(nt, (int, np.integer)) or nt < 0:
        raise ValueError("nt must be a nonnegative integer.")
    if not isinstance(snapshot_every, (int, np.integer)) or snapshot_every < 1:
        raise ValueError("snapshot_every must be a positive integer.")
    v = np.asarray(v, dtype=float)
    f_peak = source["f_peak"] if source is not None else None
    info = sampling_info(v, dx, dt, f_peak, courant)
    dt = info["dt"]
    if not info["stable"]:
        raise ValueError(f"CFL {info['cfl']:.4g} exceeds the 2D limit {CFL_LIMIT:.4g}.")
    if (not isinstance(sponge_width, (int, np.integer))
            or not 0 <= sponge_width <= (min(v.shape) - 1) // 2):
        raise ValueError("sponge_width must be a nonnegative integer up to half the grid span.")

    times = dt * np.arange(nt + 1)
    snapshot_steps = np.arange(0, nt + 1, snapshot_every)
    if snapshot_steps[-1] != nt:
        snapshot_steps = np.append(snapshot_steps, nt)
    snapshots = np.empty((snapshot_steps.size, *v.shape))
    receiver_indices = _points([] if receivers is None else receivers, v.shape)
    seismogram = np.empty((nt + 1, receiver_indices[0].size))
    if source is not None:
        iy, ix = _points([(source["ix"], source["iy"])], v.shape)
        source_index = (iy.item(), ix.item())
        source_values = source.get("amplitude", 1.0) * ricker(
            times, f_peak, source.get("delay")
        )
        if not np.all(np.isfinite(source_values)):
            raise ValueError("Source samples must be finite.")

    interior = np.s_[1:-1, 1:-1]
    # The Laplacian carries 1/dx². The multiplier here is (v dt)².
    velocity_factor = (dt * v[interior])**2
    rate = _sponge_rate(v.shape, sponge_width, free_surface)
    damping = rate[interior] * dt if sponge_width else 0.0

    current = _initial_field(phi0, v.shape)
    previous = _initial_field(phi_prev0, v.shape)
    following = np.zeros_like(current)
    snapshots[0] = current
    seismogram[0] = current[receiver_indices]
    next_snapshot = 1
    if progress is not None:
        progress(0, nt)

    for step in range(nt):
        center = current[interior]
        # Each slice supplies one neighbor for every interior grid node.
        dxx = (current[1:-1, :-2] - 2 * center + current[1:-1, 2:]) / dx**2
        dyy = (current[:-2, 1:-1] - 2 * center + current[2:, 1:-1]) / dx**2
        acceleration_step = velocity_factor * (dxx + dyy)
        if source is not None:
            sy, sx = source_index
            acceleration_step[sy - 1, sx - 1] += dt**2 * source_values[step]

        if step == 0 and phi_prev0 is None:
            # With phi_t(0) = 0 the damping term vanishes in Taylor's formula.
            previous[interior] = center + 0.5 * acceleration_step

        # Centering 2 gamma phi_t gives gamma*(following - previous)/dt.
        # Collect the following time level on the left, then divide by 1 + gamma*dt.
        following[interior] = (
            2 * center - (1 - damping) * previous[interior] + acceleration_step
        ) / (1 + damping)
        # All three buffers already have zero edges. Reuse the oldest buffer.
        previous, current, following = current, following, previous

        seismogram[step + 1] = current[receiver_indices]
        if next_snapshot < snapshot_steps.size and step + 1 == snapshot_steps[next_snapshot]:
            snapshots[next_snapshot] = current
            next_snapshot += 1
            if progress is not None:
                progress(step + 1, nt)

    return {
        **info,
        "times": times,
        "snapshot_times": times[snapshot_steps],
        "snapshots": snapshots,
        "seismogram": seismogram,
    }
