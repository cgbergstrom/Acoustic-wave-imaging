import numpy as np
import pytest

from simulation.wave2d import run_simulation, sampling_info


def test_courant_limit_and_dispersion_flag():
    velocity = np.full((9, 11), 1500.0)
    dx = 5.0
    info = sampling_info(velocity, dx, f_peak=40.0)
    assert info["dt"] == pytest.approx(0.45 * dx / 1500)
    assert info["cfl"] == pytest.approx(0.45)
    assert info["stable"]
    assert info["ppw"] == pytest.approx(7.5)
    assert info["ppw_warning"]

    unstable_dt = 0.72 * dx / 1500
    assert not sampling_info(velocity, dx, dt=unstable_dt)["stable"]
    with pytest.raises(ValueError, match="CFL"):
        run_simulation(velocity, dx, unstable_dt, nt=1)


def test_standing_wave_refines_at_second_order():
    errors = []
    for intervals in (32, 64):
        length = 960.0
        speed = 1500.0
        dx = length / intervals
        dt = 0.45 * dx / speed
        nt = intervals
        x = np.linspace(0, length, intervals + 1)
        mode = np.sin(np.pi * x / length)
        initial = mode[:, None] * mode[None, :]
        omega = speed * np.sqrt(2) * np.pi / length

        result = run_simulation(
            np.full_like(initial, speed), dx, dt, nt,
            phi0=initial, phi_prev0=initial * np.cos(omega * dt),
            snapshot_every=13,
        )
        assert result["snapshot_times"][-1] == pytest.approx(nt * dt)
        final = result["snapshots"][-1]
        assert np.all(final[[0, -1], :] == 0)
        assert np.all(final[:, [0, -1]] == 0)
        exact = initial * np.cos(omega * nt * dt)
        errors.append(np.max(np.abs(final - exact)))

    assert errors[0] < 1e-3
    assert 3.8 < errors[0] / errors[1] < 4.2


def test_single_node_source_and_receiver_sample_times():
    dx = 5.0
    dt = 0.001
    result = run_simulation(
        np.full((9, 11), 1500.0), dx, dt, nt=1,
        source={"ix": 5, "iy": 4, "f_peak": 20.0, "delay": 0.0},
        receivers=[(5, 4), (6, 4)], phi_prev0=np.zeros((9, 11)),
    )
    # Both initial levels are zero, so the first step contains only dt² F(0).
    np.testing.assert_allclose(result["times"], [0.0, dt])
    np.testing.assert_allclose(result["seismogram"], [[0.0, 0.0], [dt**2, 0.0]])
    assert np.count_nonzero(result["snapshots"][-1]) == 1
