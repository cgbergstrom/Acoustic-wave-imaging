const PLOT_LEFT = 76;
const PLOT_TOP = 23;
const PLOT_VERTICAL_MARGIN = 76;

// Convert a pointer to model coordinates using the same bounds as the plot.
export function wavefieldPoint(canvas, event, span) {
  const rect = canvas.getBoundingClientRect();
  const size = canvas.height - PLOT_VERTICAL_MARGIN;
  const px = (event.clientX - rect.left - canvas.clientLeft) * canvas.width / canvas.clientWidth;
  const py = (event.clientY - rect.top - canvas.clientTop) * canvas.height / canvas.clientHeight;
  const x = (px - PLOT_LEFT) / size;
  const y = (py - PLOT_TOP) / size;
  if (x < 0 || x > 1 || y < 0 || y > 1) return null;
  return { x: x * span, y: y * span };
}

// Canvas helper coordinates have depth and time increasing downward.
function beginPlot(canvas, xMax, yMax, xLabel, yLabel, square = false) {
  const ctx = canvas.getContext("2d");
  const left = PLOT_LEFT;
  const top = PLOT_TOP;
  const height = canvas.height - PLOT_VERTICAL_MARGIN;
  const width = square ? height : canvas.width - left - 25;
  const x = value => left + value / xMax * width;
  const y = value => top + value / yMax * height;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#f7fafb";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#edf3f5";
  ctx.fillRect(left, top, width, height);
  ctx.font = "15px system-ui";
  ctx.fillStyle = "#324b58";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  for (let i = 0; i <= 5; i++) {
    const xv = xMax * i / 5;
    const yv = yMax * i / 5;
    ctx.fillText(Math.round(xv), x(xv), top + height + 15);
    ctx.textAlign = "right";
    ctx.fillText(yMax < 10 ? yv.toFixed(2) : Math.round(yv), left - 8, y(yv));
    ctx.textAlign = "center";
  }
  ctx.fillText(xLabel, left + width / 2, canvas.height - 15);
  ctx.save();
  ctx.translate(16, top + height / 2);
  ctx.rotate(-Math.PI / 2);
  ctx.fillText(yLabel, 0, 0);
  ctx.restore();
  return { ctx, x, y, left, top, width, height };
}

function clipPlot({ ctx, left, top, width, height }) {
  ctx.save();
  ctx.beginPath();
  ctx.rect(left, top, width, height);
  ctx.clip();
}

function endPlot({ ctx, left, top, width, height }) {
  ctx.restore();
  ctx.strokeStyle = "#758c97";
  ctx.lineWidth = 1;
  ctx.strokeRect(left, top, width, height);
}

function rasterize(values, offset, n, limit) {
  const scratch = document.createElement("canvas");
  scratch.width = scratch.height = n;
  const ctx = scratch.getContext("2d");
  const pixels = ctx.createImageData(n, n);
  const neutral = [245, 248, 250];
  const negative = [33, 97, 159];
  const positive = [181, 46, 59];
  for (let i = 0; i < n * n; i++) {
    const value = values[offset + i] / limit;
    const weight = Math.min(1, Math.abs(value));
    const color = value < 0 ? negative : positive;
    for (let channel = 0; channel < 3; channel++) {
      pixels.data[i * 4 + channel] = neutral[channel] + weight * (color[channel] - neutral[channel]);
    }
    pixels.data[i * 4 + 3] = 255;
  }
  ctx.putImageData(pixels, 0, 0);
  return scratch;
}

function drawModel(plot, info, receiverX) {
  const { ctx, x, y, width, height } = plot;
  const { span, dip, interfaces, salt, receiverDepth } = info;
  ctx.strokeStyle = "#365363";
  ctx.lineWidth = 1.5;
  ctx.setLineDash([6, 5]);
  const slope = Math.tan(dip * Math.PI / 180);
  for (const depth of interfaces) {
    ctx.beginPath();
    ctx.moveTo(x(0), y(depth - span * slope / 2));
    ctx.lineTo(x(span), y(depth + span * slope / 2));
    ctx.stroke();
  }
  if (salt) {
    ctx.beginPath();
    ctx.ellipse(x(salt.center[0]), y(salt.center[1]),
      width * salt.radii[0] / span, height * salt.radii[1] / span, 0, 0, 2 * Math.PI);
    ctx.stroke();
  }
  ctx.setLineDash([]);
  ctx.fillStyle = "#365363";
  for (const distance of receiverX) {
    ctx.fillRect(x(distance) - 1.5, y(receiverDepth) - 1.5, 3, 3);
  }
}

function drawSource({ ctx, x, y }, source) {
  ctx.strokeStyle = "#365363";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.arc(x(source.x), y(source.y), 4, 0, 2 * Math.PI);
  ctx.fillStyle = "#d88f21";
  ctx.fill();
  ctx.stroke();
}

export function drawWavefield(canvas, result, frame = 0, setup = null) {
  const span = result?.info.span ?? setup.span;
  const plot = beginPlot(canvas, span, span, "Distance (m)", "Depth (m)", true);
  const { ctx, left, top, width, height } = plot;
  clipPlot(plot);
  if (result) {
    const { n, colorLimit } = result.info;
    const bitmap = rasterize(result.wavefield, frame * n * n, n, colorLimit);
    // The centers of the edge pixels represent the domain endpoints.
    const nodeSize = width / (n - 1);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(bitmap, left - nodeSize / 2, top - nodeSize / 2,
      width + nodeSize, height + nodeSize);
    drawModel(plot, result.info, result.receiverX);
    drawSource(plot, { x: result.info.sourceX, y: result.info.sourceDepth });
  } else if (setup.source) {
    drawSource(plot, setup.source);
  }
  endPlot(plot);
  if (result) {
    ctx.textAlign = "left";
    const legend = left + width + 16;
    ctx.fillText("●  Source", legend, top + 20);
    ctx.fillText("▪  Receivers", legend, top + 45);
    const { scenario, speeds } = result.info;
    const boundaries = {
      layered: "Layer interface", salt: "Salt boundary", marine: "Seafloor / bedrock",
    };
    const materialNames = { salt: ["Background", "Salt"], marine: ["Water", "Sediment", "Bedrock"] };
    ctx.fillText(`– –  ${boundaries[scenario]}`, legend, top + 70);
    speeds.forEach((speed, i) => {
      const name = materialNames[scenario]?.[i] ?? `Layer ${i + 1}`;
      ctx.fillText(`${name}: ${speed} m/s`, legend, top + 110 + i * 23);
    });
  }
}

export function drawGather(canvas, result) {
  const span = result?.info.span ?? 1000;
  const end = result ? result.info.dt * result.info.nt : 1;
  const plot = beginPlot(canvas, span, end, "Receiver position (m)", "Time (s)");
  const { ctx, x, y, left, top, width, height } = plot;
  clipPlot(plot);
  if (result) {
    const { receiverX, seismogram, info } = result;
    let peak = 0;
    for (const sample of seismogram) peak = Math.max(peak, Math.abs(sample));
    const spacing = (receiverX.at(-1) - receiverX[0]) / (receiverX.length - 1);
    const gain = peak > 0 ? 0.85 * spacing / peak : 0;
    ctx.fillStyle = ctx.strokeStyle = "#193544";
    ctx.lineWidth = 0.85;
    receiverX.forEach((distance, receiver) => {
      const amplitude = step => seismogram[step * receiverX.length + receiver] * gain;
      ctx.beginPath();
      ctx.moveTo(x(distance), y(0));
      for (let step = 0; step <= info.nt; step++) {
        ctx.lineTo(x(distance + Math.max(0, amplitude(step))), y(step * info.dt));
      }
      ctx.lineTo(x(distance), y(end));
      ctx.closePath();
      ctx.fill();

      ctx.beginPath();
      ctx.moveTo(x(distance + amplitude(0)), y(0));
      for (let step = 1; step <= info.nt; step++) {
        ctx.lineTo(x(distance + amplitude(step)), y(step * info.dt));
      }
      ctx.stroke();
    });
  } else {
    ctx.fillText("Receiver traces appear here after a run", left + width / 2, top + height / 2);
  }
  endPlot(plot);
}
