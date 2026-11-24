"""Run from the repository root with python -m examples.two_layer."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from simulation.wave2d import layered_model, run_simulation


def plot_example(result, dx, source, receivers, interface_depth, upper_velocity):
    """Plot one wavefield frame and a near-surface common-shot gather."""
    # Pick the saved frame nearest the time of the first returning reflection.
    frame = np.argmin(np.abs(result["snapshot_times"] - 0.44))
    wavefield = result["snapshots"][frame]
    ny, nx = wavefield.shape
    receiver_x = receivers[:, 0] * dx
    receiver_depth = receivers[0, 1] * dx
    source_x, source_depth = source["ix"] * dx, source["iy"] * dx

    fig, (field_ax, gather_ax) = plt.subplots(
        1, 2, figsize=(13, 6), layout="constrained"
    )
    # A percentile clips the very large amplitudes near the source, so the
    # weaker wavefronts remain visible. Pixel centers coincide with grid nodes.
    limit = np.percentile(np.abs(wavefield), 99.5)
    image = field_ax.imshow(
        wavefield, cmap="RdBu_r", vmin=-limit, vmax=limit, interpolation="nearest",
        extent=(-dx / 2, (nx - 0.5) * dx, (ny - 0.5) * dx, -dx / 2),
    )
    field_ax.axhline(interface_depth, color="0.3", linestyle="--", label="Interface")
    field_ax.scatter(source_x, source_depth, marker="*", color="black", s=75, label="Source")
    field_ax.scatter(receiver_x, receivers[:, 1] * dx, marker="v", color="0.35",
                     s=10, label="Receivers")
    field_ax.set(xlabel="Distance (m)", ylabel="Depth (m)",
                 title=f"Wavefield at {result['snapshot_times'][frame]:.3f} s")
    field_ax.legend(loc="lower right")
    fig.colorbar(image, ax=field_ax, shrink=0.78, extend="both", label="Field (arb. units)")

    times = result["times"]
    traces = result["seismogram"]
    spacing = receiver_x[1] - receiver_x[0]
    # Use one gain across all traces to preserve relative amplitudes.
    gain = 0.9 * spacing / np.max(np.abs(traces))
    for x, trace in zip(receiver_x, traces.T):
        wiggle = x + gain * trace
        gather_ax.plot(wiggle, times, color="black", linewidth=0.65)
        gather_ax.fill_betweenx(times, x, wiggle, where=trace >= 0,
                                color="black", interpolate=True)

    # Mirror the source across the interface to estimate the reflected path.
    # Add the Ricker peak delay to compare with the center of the arriving pulse.
    reflected_vertical = 2 * interface_depth - source_depth - receiver_depth
    reflection_time = 1.5 / source["f_peak"] + np.hypot(
        receiver_x - source_x, reflected_vertical
    ) / upper_velocity
    gather_ax.plot(receiver_x, reflection_time, "--", color="#ba332b",
                   label="Estimated reflected arrival")
    gather_ax.set(xlabel="Receiver position (m)", ylabel="Time (s)",
                  title="Synthetic seismogram",
                  xlim=(receiver_x[0] - spacing, receiver_x[-1] + spacing),
                  ylim=(times[-1], 0))
    gather_ax.legend(loc="lower right")
    return fig


def main():
    """Build the model, run the shared solver, and save the figure."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("two_layer.png"))
    parser.add_argument("--show", action="store_true", help="Also open the plot window.")
    args = parser.parse_args()

    nx = ny = 201
    dx = 5.0
    upper_velocity, lower_velocity = 1500.0, 2700.0
    interface_depth = 300.0
    velocity = layered_model(nx, ny, dx, [upper_velocity, lower_velocity],
                             [interface_depth])
    source = {"ix": nx // 2, "iy": 10, "f_peak": 20.0}
    receiver_columns = np.arange(24, nx - 24, 4)
    receivers = np.column_stack((receiver_columns, np.full_like(receiver_columns, 6)))

    result = run_simulation(
        velocity, dx, dt=None, nt=1000, source=source, receivers=receivers,
        sponge_width=24, free_surface=True, snapshot_every=20,
    )
    print(f"dt = {result['dt']:.6f} s | CFL = {result['cfl']:.3f} | "
          f"PPW at {source['f_peak']:.0f} Hz = {result['ppw']:.1f}")
    if result["ppw_warning"]:
        print("Warning: fewer than 10 points per peak wavelength.")
    fig = plot_example(result, dx, source, receivers, interface_depth, upper_velocity)
    fig.savefig(args.output, dpi=160)
    print(f"Saved {args.output}")
    if args.show:
        plt.show()
    plt.close(fig)


if __name__ == "__main__":
    main()
