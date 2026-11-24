// Pyodide 0.27.7 loads the NumPy wheel from its matching package lock.
const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
let runtime;

async function fetchSource(path) {
  const url = new URL(path, self.location.href);
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.pathname} (HTTP ${response.status}).`);
  return response.text();
}

async function initialize() {
  importScripts(`${PYODIDE_URL}pyodide.js`);
  const python = await loadPyodide({ indexURL: PYODIDE_URL });
  const [, solver, adapter] = await Promise.all([
    python.loadPackage("numpy"),
    fetchSource("../simulation/wave2d.py"),
    fetchSource("./browser_run.py"),
  ]);
  python.FS.writeFile("/home/pyodide/wave2d.py", solver);
  python.FS.writeFile("/home/pyodide/browser_run.py", adapter);
  return python;
}

function copyArray(result, name, TypedArray) {
  const array = result.get(name);
  try {
    // NumPy arrays are contiguous. Copy before releasing the WebAssembly view.
    const view = array.getBuffer();
    try {
      return new TypedArray(view.data);
    } finally {
      view.release();
    }
  } finally {
    array.destroy();
  }
}

async function run(settings) {
  if (!runtime) {
    self.postMessage({ type: "loading" });
    runtime = initialize().catch(error => {
      runtime = undefined;
      throw error;
    });
  }
  const python = await runtime;
  python.globals.set("settings_json", JSON.stringify(settings));
  python.globals.set("report_progress", (done, total) =>
    self.postMessage({ type: "progress", done, total })
  );
  let result;
  try {
    result = python.runPython(`
import json
from browser_run import run_from_settings
run_from_settings(json.loads(settings_json), report_progress)
`);
    const metadata = result.get("metadata");
    let info;
    try {
      info = metadata.toJs({ dict_converter: Object.fromEntries, create_pyproxies: false });
    } finally {
      metadata.destroy();
    }
    const wavefield = copyArray(result, "wavefield", Float32Array);
    const seismogram = copyArray(result, "seismogram", Float32Array);
    const snapshotTimes = copyArray(result, "snapshot_times", Float64Array);
    const receiverX = copyArray(result, "receiver_x", Float64Array);
    self.postMessage(
      { type: "result", info, wavefield, seismogram, snapshotTimes, receiverX },
      [wavefield.buffer, seismogram.buffer, snapshotTimes.buffer, receiverX.buffer],
    );
  } finally {
    result?.destroy();
    python.globals.delete("settings_json");
    python.globals.delete("report_progress");
  }
}

self.onmessage = async ({ data }) => {
  try {
    await run(data);
  } catch (error) {
    self.postMessage({ type: "error", message: String(error.message ?? error) });
  }
};
