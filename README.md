# Subsurface Horizon & Reservoir Imaging via 2D Acoustic Wave Modeling

Subsurface Wave Lab is a forward-modeling demo for GPGN 436/536. It shows how a seismic pulse reflects and transmits at velocity contrasts and how those events appear in a near-surface receiver gather. Choose dipping layers, a buried salt body, or marine layers, run the model, and scrub through the pressure field.

## Open the browser app

After GitHub Pages deployment, open the [Subsurface Wave Lab](https://cgbergstrom.github.io/Acoustic-wave-imaging/). Choose a model, click the wavefield to place the yellow source marker or enter its coordinates, then click **Simulate**. Each run opens at 0 s. Move the snapshot slider to see later frames. The first run downloads Pyodide and NumPy from jsDelivr, so it takes longer than later runs. The Web Worker runs the same Python solver as the notebook. The app runs in the browser without a Python installation or backend.

The default layered run uses 201 × 201 nodes at 5 m spacing, velocities of 1,500 and 2,700 m/s, and a 20 Hz source. It displays a Courant number of 0.450, 15.0 points per peak wavelength, and a time step of 0.000833 s. Expect 76 saved snapshots and 31 receiver traces. The dashed line marks the interface and the later curved arrival in the gather is a reflection.

The **Marine layers** preset places water above sediment and bedrock. At the default grid size the seafloor is 320 m deep, and the sediment–bedrock interface is at 580 m. The same constant-density solver models reflections produced by velocity contrasts. This preset does not model water–sediment density contrasts or elastic shear waves.

## Run locally

With Python 3.12, open a terminal in the repository folder. Install the local dependencies and run the standalone example and tests.

```sh
python -m pip install -r requirements.txt
python -m examples.two_layer --output two_layer.png
python -m pytest -q
```

See the [example and expected output](examples/README.md). To open or rerun the [executed verification notebook](notebooks/verification.ipynb), launch `python -m jupyterlab` from the repository root and open the notebook in the file browser.

To try the browser app locally, run `python -m http.server 8000` from the repository root and open [the local app](http://localhost:8000/web/). This server serves static files. The solver runs in the browser worker.

## Numerical method

The constant-density scalar acoustic model solves `φ_tt = v²(φ_xx + φ_yy) + F` in the physical interior with an explicit, second-order centered time and space scheme. The two spatial derivatives include the grid-spacing divisor, and the update multiplies their sum by `(v dt)²`. A delayed Ricker pulse is injected at one node. The time step uses a Courant number of 0.45, below the square-grid limit of `1/sqrt(2)`. The shortest peak-frequency wavelength is estimated from the minimum velocity. Fewer than 10 points per peak wavelength can cause visible dispersion, and higher frequencies in the pulse are resolved less well.

A quadratic damping ramp absorbs outgoing energy near the sides and bottom. The top can use a pressure-release boundary or a sponge. In the free-surface case receivers sit 30 m below the surface because pressure is zero at the surface node. With a top sponge they move to 130 m to stay outside the damping zone. The sponge can leave residual reflections. The source amplitude is in arbitrary units, the model assumes constant density, and this demo produces synthetic data for interpreting reflectors. It models wave propagation and does not perform migration or inversion.

## Code map and verification

- [simulation/wave2d.py](simulation/wave2d.py) contains the NumPy solver and velocity builders.
- [notebooks/verification.ipynb](notebooks/verification.ipynb) imports that solver and measures observed orders of 2.011 in spatial L₂ and 2.009 in maximum nodal error for a standing wave in a homogeneous box.
- [web/](web/) contains the UI, Pyodide worker, and Python input/output adapter. Browser versions are pinned to Pyodide 0.27.7 and NumPy 2.0.2. See [web/versions.txt](web/versions.txt).
- [tests/test_wave2d.py](tests/test_wave2d.py) checks CFL and PPW, standing-wave convergence, and point-source and receiver timing.

## GitHub Pages

Under **Settings → Pages**, set **Source** to **GitHub Actions**. The [deployment workflow](.github/workflows/deploy.yml) stages the static page and shared solver, then publishes on a push to `main`. You can also run it from the **Actions** tab. Pages availability for a private repository depends on the GitHub plan. The repository and the deployed site must both be accessible to the instructor.

See [references](docs/REFERENCES.md) and the [AI-use statement](docs/AI_USE.md).
