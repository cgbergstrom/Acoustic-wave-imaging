import { drawWavefield, drawGather, wavefieldPoint } from "./plots.js";

const $ = id => document.getElementById(id);
const DX = 5;
const SPONGE_WIDTH = 24;
const DEFAULT_LAYER_SPEEDS = [1500, 2700, 3200, 3900];
const DEFAULT_SALT_SPEEDS = [1800, 4500];
const modelSpeeds = {
  layered: [...DEFAULT_LAYER_SPEEDS],
  salt: [...DEFAULT_SALT_SPEEDS],
  marine: [1500, 2100, 2900],
};
const modelNames = {
  layered: "Layered model", salt: "Salt dome", marine: "Marine layers",
};
let worker;
let result;
let running = false;

function renderVelocityControls() {
  const scenario = $("scenario").value;
  const layered = scenario === "layered";
  $("layer-controls").hidden = !layered;
  const labels = layered
    ? modelSpeeds.layered.slice(0, Number($("layers").value)).map((_, i) => `Layer ${i + 1}`)
    : scenario === "salt" ? ["Background", "Salt"] : ["Water", "Sediment", "Bedrock"];
  $("velocity-controls").replaceChildren(...labels.map((name, i) => {
    const container = document.createElement("div");
    const label = document.createElement("label");
    const input = document.createElement("input");
    const value = document.createElement("output");

    input.id = `speed-${i}`;
    input.type = "range";
    input.min = "1200";
    input.max = "5000";
    input.step = "50";
    input.value = modelSpeeds[scenario][i];
    label.htmlFor = input.id;
    label.append(name, value);
    value.textContent = `${input.value} m/s`;
    input.addEventListener("input", () => {
      modelSpeeds[scenario][i] = Number(input.value);
      value.textContent = `${input.value} m/s`;
    });
    container.append(label, input);
    return container;
  }));
}

function readSettings() {
  const scenario = $("scenario").value;
  const layerCount = Number($("layers").value);
  return {
    scenario,
    speeds: scenario === "layered" ? modelSpeeds.layered.slice(0, layerCount) : modelSpeeds[scenario],
    n: Number($("grid").value),
    dip: Number($("dip").value),
    frequency: Number($("frequency").value),
    sx: $("source-x").valueAsNumber / DX,
    sy: $("source-y").valueAsNumber / DX,
    freeSurface: $("top").value === "free",
    dx: DX,
    courant: 0.45,
    spongeWidth: SPONGE_WIDTH,
  };
}

function updateControls() {
  const settings = readSettings();
  const { n, speeds, frequency, freeSurface, courant } = settings;
  const span = (n - 1) * DX;
  $("layers-value").textContent = $("layers").value;
  $("dip-value").textContent = `${settings.dip}°`;
  $("grid-value").textContent = `${n} · ${span} m`;
  $("frequency-value").textContent = `${frequency} Hz`;

  // Keep the point source in the physical model, outside the sponge.
  const bounds = [
    [$("source-x"), SPONGE_WIDTH * DX, span - SPONGE_WIDTH * DX],
    [$("source-y"), freeSurface ? DX : SPONGE_WIDTH * DX, span - SPONGE_WIDTH * DX],
  ];
  for (const [input, min, max] of bounds) {
    input.min = min;
    input.max = max;
  }

  // The worker independently checks the actual velocity grid in Python.
  const dt = courant * DX / Math.max(...speeds);
  const ppw = Math.min(...speeds) / (frequency * DX);
  const stable = courant <= 1 / Math.sqrt(2);
  $("cfl").textContent = `${courant.toFixed(3)} · ${stable ? "Stable" : "Unstable"}`;
  $("cfl").className = stable ? "good" : "poor";
  $("ppw").textContent = `${ppw.toFixed(1)} PPW · ${ppw >= 10 ? "Good" : "Poor"}`;
  $("ppw").className = ppw >= 10 ? "good" : "poor";
  $("ppw").title = "Points per peak wavelength. Fewer than 10 can yield visible dispersion.";
  $("dt").textContent = `${dt.toFixed(6)} s`;
  return { settings, stable };
}

function setRunning(value) {
  running = value;
  for (const input of $("controls").querySelectorAll("input, select, button")) {
    input.disabled = value;
  }
}

function finish(message) {
  setRunning(false);
  $("status").textContent = message;
}

function showFrame() {
  const frame = Number($("frame").value);
  $("frame-time").textContent = `${result.snapshotTimes[frame].toFixed(3)} s`;
  drawWavefield($("wavefield"), result, frame);
}

function handleWorkerMessage({ data }) {
  if (data.type === "loading") {
    $("status").textContent = "Loading Python and NumPy…";
    $("progress").removeAttribute("value");
  } else if (data.type === "progress") {
    $("status").textContent = "Simulating…";
    $("progress").value = data.done / data.total;
  } else if (data.type === "result") {
    result = data;
    $("progress").value = 1;
    $("frame").disabled = false;
    $("frame").max = result.snapshotTimes.length - 1;
    $("frame").value = 0;
    showFrame();
    drawGather($("gather"), result);
    const { n, frequency, receiverDepth, scenario } = result.info;
    const name = modelNames[scenario];
    $("wave-note").textContent = `${name} · ${frequency} Hz · Receivers at ${receiverDepth} m depth · Field in arbitrary units`;
    finish(`Finished · ${n} × ${n} nodes · ${result.snapshotTimes.length} snapshots`);
  } else if (data.type === "error") {
    $("progress").value = 0;
    finish(data.message.trim().split("\n").filter(Boolean).at(-1));
  }
}

function showSetup() {
  const { settings } = updateControls();
  const span = (settings.n - 1) * DX;
  const sourceValid = $("source-x").validity.valid && $("source-y").validity.valid;
  const source = sourceValid ? { x: settings.sx * DX, y: settings.sy * DX } : null;
  result = null;
  $("frame").disabled = true;
  $("frame").max = 0;
  $("frame").value = 0;
  $("frame-time").textContent = "0.000 s";
  $("progress").value = 0;
  $("status").textContent = "Ready to run.";
  $("wave-note").textContent = "Click inside the model to place the source, then click Simulate.";
  drawWavefield($("wavefield"), null, 0, { span, source });
  drawGather($("gather"), null);
}

$("scenario").addEventListener("input", renderVelocityControls);
$("layers").addEventListener("input", renderVelocityControls);
$("controls").addEventListener("input", event => {
  if (event.target === $("grid") || event.target === $("top")) {
    updateControls();
    for (const id of ["source-x", "source-y"]) {
      const field = $(id);
      if (Number.isFinite(field.valueAsNumber)) {
        field.value = Math.min(Number(field.max), Math.max(Number(field.min), field.valueAsNumber));
      }
    }
  }
  showSetup();
});

$("wavefield").addEventListener("click", event => {
  if (running) return;
  const span = (Number($("grid").value) - 1) * DX;
  const point = wavefieldPoint($("wavefield"), event, span);
  if (!point) return;
  const x = Math.round(point.x / DX) * DX;
  const y = Math.round(point.y / DX) * DX;
  const sourceX = $("source-x");
  const sourceY = $("source-y");
  if (x < Number(sourceX.min) || x > Number(sourceX.max) ||
      y < Number(sourceY.min) || y > Number(sourceY.max)) {
    $("status").textContent = "Choose a point away from the outer boundary and sponge.";
    return;
  }
  sourceX.value = x;
  sourceY.value = y;
  showSetup();
  $("status").textContent = `Source set to x = ${x} m, depth = ${y} m.`;
});

$("frame").addEventListener("input", showFrame);

$("controls").addEventListener("submit", event => {
  event.preventDefault();
  const { settings, stable } = updateControls();
  if (running || !stable || !$("controls").reportValidity()) return;
  setRunning(true);
  $("status").textContent = "Starting simulation…";
  $("progress").value = 0;

  if (!worker) {
    worker = new Worker("./worker.js");
    worker.addEventListener("message", handleWorkerMessage);
    worker.addEventListener("error", event => {
      worker.terminate();
      worker = undefined;
      $("progress").value = 0;
      finish(event.message || "The simulation worker could not start.");
    });
  }
  worker.postMessage(settings);
});

renderVelocityControls();
showSetup();
