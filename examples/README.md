# Two-layer example

Run `python -m examples.two_layer --output two_layer.png` from the repository root. The inputs are in [two_layer.py](two_layer.py). The example uses a pressure-release top, 5 m spacing, a 300 m deep flat interface, 1,500 and 2,700 m/s layers, and a 20 Hz source at x = 500 m and depth = 50 m. The receiver row is 30 m deep.

Expected console output:

```text
dt = 0.000833 s | CFL = 0.450 | PPW at 20 Hz = 15.0
Saved two_layer.png
```

The snapshot at 0.433 s shows transmitted and reflected fronts. In the seismogram, the dominant early pulse is the direct and surface-reflected energy. The dashed curve estimates the primary interface reflection time using the path to the image source and adding the Ricker peak delay. At zero horizontal offset this estimate is 0.422 s. Small timing differences are expected from the finite bandwidth, the finite grid, and overlapping arrivals.

[Open the saved reference figure](two_layer_expected.png).
