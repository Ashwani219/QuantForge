"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("builder");
const selector = byId("preset");
const chart = byId("chart");
const spot = byId("spot");
const fromZero = byId("from-zero");
const error = byId("error");
const ns = "http://www.w3.org/2000/svg";
const number = new Intl.NumberFormat(undefined, {maximumFractionDigits: 4});
const compact = new Intl.NumberFormat(undefined, {notation: "compact", maximumFractionDigits: 2});
const presets = new Map();
let latest = null, scale = null, cursor = null, request = 0;

function format(value) {
  return value !== 0 && Math.abs(value) < 0.0001 ? value.toExponential(2) : number.format(value);
}

function fieldList(id, values, labels, limit) {
  byId(id).replaceChildren(...values.map((value, i) => {
    const label = document.createElement("label");
    const input = document.createElement("input");
    label.textContent = labels[i];
    Object.assign(input, {type: "number", step: "any", min: limit, max: 1e12, required: true, value});
    label.append(input);
    return label;
  }));
}

function applyPreset() {
  const p = presets.get(selector.value);
  fieldList("strikes", p.strikes, p.strike_labels, "0");
  fieldList("premiums", p.premiums, p.premium_labels, "0");
  spot.value = 500;
  calculate();
}

function fields(id) {
  return Array.from(byId(id).querySelectorAll("input"), (input) => input.valueAsNumber);
}

async function calculate() {
  const token = ++request;
  error.textContent = "";
  try {
    const response = await fetch("/api/payoff", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        preset: selector.value, strikes: fields("strikes"), premiums: fields("premiums"),
        lot_size: byId("lot-size").valueAsNumber, lots: byId("lots").valueAsNumber
      })
    });
    const result = await response.json();
    if (token !== request) return;
    if (!response.ok) throw new Error(result.error);
    latest = result;
    // Profit/loss cards report positive amounts on their respective side of zero.
    byId("maximum").textContent = result.maximum === null ? "Unlimited" : format(Math.max(0, result.maximum));
    byId("minimum").textContent = result.minimum === null ? "Unlimited" : format(Math.max(0, -result.minimum));
    byId("breakeven").textContent = result.break_evens.map(([lo, hi]) => {
      if (hi === null) return format(lo) + " and above";
      return lo === hi ? format(lo) : format(lo) + "–" + format(hi);
    }).join(" · ") || "None";
    byId("plot-area").hidden = false;
    draw();
  } catch (err) {
    if (token !== request) return;
    latest = null;
    byId("plot-area").hidden = true;
    for (const id of ["maximum", "minimum", "breakeven"]) byId(id).textContent = "—";
    error.textContent = err.message || "The payoff could not be calculated.";
  }
}

function element(kind, attrs, label) {
  const node = document.createElementNS(ns, kind);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (label !== undefined) node.textContent = label;
  chart.append(node);
  return node;
}

function draw() {
  if (!latest) return;
  chart.replaceChildren();
  const start = fromZero.checked ? 0 : latest.start;
  const end = latest.end;
  const points = latest.points.filter(([x]) => x >= start);
  const allY = points.map(([, y]) => y);
  const low = Math.min(0, ...allY), high = Math.max(0, ...allY);
  const pad = (high - low || 1) * 0.12;
  const x = (price) => 78 + (price - start) / (end - start) * 574;
  const y = (pnl) => 289 - (pnl - low + pad) / (high - low + 2 * pad) * 255;
  scale = {start, end, points, x, y};

  for (let i = 0; i <= 4; i++) {
    const pnl = low - pad + (high - low + 2 * pad) * i / 4;
    element("line", {x1:78, x2:652, y1:y(pnl), y2:y(pnl), stroke:"#304058"});
    element("text", {x:69, y:y(pnl)+4, fill:"#b9c6db", "text-anchor":"end", "font-size":15}, compact.format(pnl));
    const price = start + (end - start) * i / 4;
    element("text", {x:x(price), y:312, fill:"#b9c6db", "text-anchor":"middle", "font-size":15}, compact.format(price));
  }
  element("text", {x:78, y:21, fill:"#b9c6db", "font-size":14}, "Total P&L");
  element("text", {x:365, y:337, fill:"#b9c6db", "text-anchor":"middle", "font-size":14}, "Underlying price at expiry");
  element("line", {x1:78, x2:652, y1:y(0), y2:y(0), stroke:"#b9c6db", "stroke-dasharray":"5 5"});

  function segment([a, u], [b, v]) {
    const color = (u + v < 0) ? "#ff969d" : "#67e1bd";
    element("polygon", {points:[[x(a),y(0)], [x(a),y(u)], [x(b),y(v)], [x(b),y(0)]].map(p=>p.join(",")).join(" "), fill:color, opacity:0.16});
    element("line", {x1:x(a), x2:x(b), y1:y(u), y2:y(v), stroke:color, "stroke-width":3});
  }
  for (let i = 1; i < points.length; i++) {
    let left = points[i - 1], right = points[i];
    if ((left[1] < 0 && right[1] > 0) || (left[1] > 0 && right[1] < 0)) {
      const cross = [left[0] - left[1] * (right[0] - left[0]) / (right[1] - left[1]), 0];
      segment(left, cross);
      segment(cross, right);
    } else {
      segment(left, right);
    }
  }
  const extremes = [[latest.maximum, "#67e1bd"], [latest.minimum, "#ff969d"]];
  for (const [pnl, color] of extremes) {
    if (pnl !== null && pnl !== 0 && pnl >= low && pnl <= high) {
      element("line", {x1:78, x2:652, y1:y(pnl), y2:y(pnl), stroke:color, "stroke-dasharray":"2 6", opacity:0.65});
    }
  }
  for (const [lo, hi] of latest.break_evens) {
    if (x(lo) < 78 || x(lo) > 652) continue;
    if (lo === hi) element("circle", {cx:x(lo), cy:y(0), r:5, fill:"#f2c580"});
    else element("line", {x1:x(lo), x2:x(Math.min(hi ?? end, end)), y1:y(0), y2:y(0), stroke:"#f2c580", "stroke-width":5});
  }
  cursor = [
    element("line", {y1:34, y2:289, stroke:"#f2c580", opacity:0.8}),
    element("circle", {r:5, fill:"#f2c580", stroke:"#141e2b", "stroke-width":1.5})
  ];
  chart.setAttribute("aria-label", "Expiry payoff. Maximum profit: " + byId("maximum").textContent
    + ". Maximum loss: " + byId("minimum").textContent + ". Break-even: " + byId("breakeven").textContent);
  inspect();
}

function inspect() {
  if (!scale || !cursor) return;
  const {start, end, points, x, y} = scale;
  const price = start + (end - start) * Number(spot.value) / 1000;
  const i = points.findIndex(([value]) => value >= price);
  const [b, v] = points[i < 0 ? points.length - 1 : i];
  const [a, u] = points[Math.max(0, i < 0 ? points.length - 2 : i - 1)];
  const pnl = a === b ? v : u + (v - u) * (price - a) / (b - a);
  cursor[0].setAttribute("x1", x(price));
  cursor[0].setAttribute("x2", x(price));
  cursor[1].setAttribute("cx", x(price));
  cursor[1].setAttribute("cy", y(pnl));
  const readout = "Spot " + format(price) + " · P&L " + format(pnl);
  byId("spot-readout").textContent = readout;
  spot.setAttribute("aria-valuetext", readout);
}

chart.addEventListener("pointermove", (event) => {
  if (!scale) return;
  const box = chart.getBoundingClientRect();
  const viewX = (event.clientX - box.left) * 680 / box.width;
  spot.value = Math.round(Math.min(1, Math.max(0, (viewX - 78) / 574)) * 1000);
  inspect();
});
spot.addEventListener("input", inspect);
fromZero.addEventListener("change", draw);
selector.addEventListener("change", applyPreset);
form.addEventListener("submit", (event) => {
  event.preventDefault();
  calculate();
});
byId("update").disabled = true;
fetch("/api/presets").then((response) => {
  if (!response.ok) throw new Error("The preset list is unavailable.");
  return response.json();
}).then((data) => {
  for (const p of data) {
    presets.set(p.id, p);
    selector.add(new Option(p.label, p.id));
  }
  selector.value = "bull_call_spread";
  byId("update").disabled = false;
  applyPreset();
}).catch((e) => { error.textContent = e.message || "The preset list could not be loaded."; });
