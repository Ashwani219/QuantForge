'use strict';
const byId = id => document.getElementById(id);
const fields = ['fast','slow','factor','capital','lots','multiplier','fee','slip','stop','target'];
const format = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const chart = byId('chart');
const status = byId('status');
const preset = byId('strategy');
const adxSettings = byId('adx-settings');
const crossoverPreset = 'ema_crossover_adx';
function updateStrategy(busy) {
  const crossover = preset.value === crossoverPreset;
  adxSettings.hidden = !crossover;
  for (const control of adxSettings.querySelectorAll('input')) control.disabled = busy || !crossover;
  byId('strategy-help').textContent = crossover
    ? 'Enter on a crossover only if ADX exceeds the threshold. An opposite crossover exits or reverses.'
    : 'Fast EMA above slow: long. Below: short.';
}
preset.addEventListener('change', () => updateStrategy(false));
let csv = '', result = null, end = 0;
const number = v => format.format(v);
const money = v => new Intl.NumberFormat(undefined, {minimumFractionDigits:2, maximumFractionDigits:2}).format(v);
const msg = (s, error = false) => { status.textContent = s; status.classList.toggle('negative', error); };
const lock = busy => {
  for (const control of byId('settings').querySelectorAll('input,button,select')) control.disabled = busy;
  byId('settings').setAttribute('aria-busy', busy);
  updateStrategy(busy);
};
async function loadSource(getText, label) {
  lock(true);
  try {
    const nextCsv = await getText();
    if (!nextCsv.trim()) throw new Error('The file is empty.');
    csv = nextCsv;
    result = null;
    end = 0;
    render();
    byId('source').textContent = label;
    msg('Data loaded. Adjust the settings or run the backtest.');
  } catch (error) {
    msg(error.message || 'Could not load the CSV.', true);
  } finally { lock(false); }
}
byId('csv').addEventListener('change', event => {
  const file = event.target.files[0];
  if (file) void loadSource(() => file.text(), file.name);
  event.target.value = '';
});
byId('sample').addEventListener('click', () => loadSource(async () => {
  const response = await fetch('/api/sample');
  if (!response.ok) throw new Error('Could not load the sample.');
  return response.text();
}, 'Synthetic sample · not market data'));
byId('settings').addEventListener('submit', async event => {
  event.preventDefault();
  if (!csv) return msg('Upload a CSV or load the sample first.', true);
  const data = new FormData(event.currentTarget);
  const params = Object.fromEntries(fields.map(key => [key, data.get(key) === '' ? null : Number(data.get(key))]));
  params.strategy = data.get('strategy');
  if (params.strategy === crossoverPreset) {
    params.adx_period = Number(data.get('adx_period'));
    params.adx_min = Number(data.get('adx_min'));
  }
  if (params.fast >= params.slow) return msg('Fast EMA must be smaller than slow EMA.', true);
  lock(true);
  msg('Running backtest…');
  try {
    const response = await fetch('/api/backtest', {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({csv, ...params})
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok || !payload) throw new Error(payload?.error || 'Backtest failed. Check the CSV and try again.');
    result = payload;
    end = result.bars.length;
    render();
    const label = result.strategy === crossoverPreset ? 'EMA crossover + ADX' : 'EMA trend';
    msg([label + ': ' + number(result.bars.length) + ' candles tested.', ...result.warnings].join(' '));
  } catch (error) {
    msg((error.message || 'Backtest failed.') + (result ? ' Showing the previous result.' : ''), true);
  } finally { lock(false); }
});
function svg(tag, attrs, label, title) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, val] of Object.entries(attrs)) el.setAttribute(key, val);
  if (label !== undefined) el.textContent = label;
  if (title) {
    const tooltip = document.createElementNS('http://www.w3.org/2000/svg', 'title');
    tooltip.textContent = title;
    el.append(tooltip);
  }
  chart.append(el);
}
function renderChart() {
  chart.replaceChildren();
  const bars = result?.bars || [];
  const limit = Number(byId('range').value);
  const from = Math.max(0, end - limit);
  const shown = bars.slice(from, end);
  byId('range').disabled = !bars.length;
  byId('prior').disabled = from <= 0;
  byId('next').disabled = end >= bars.length;
  byId('window').textContent = shown.length ? (from + 1) + '–' + end + ' of ' + bars.length : 'No candles yet';
  if (!shown.length) {
    chart.setAttribute('aria-label', 'Candlestick chart; no data yet');
    svg('text', {x:410,y:182,'text-anchor':'middle',fill:'#a2b5c6','font-size':17}, 'Load prices and run a backtest');
    return;
  }
  const visibleIndex = index => Number.isInteger(index) && index >= from && index < end ? index - from : undefined;
  const markers = [];
  for (const trade of result.trades) {
    const sideIsLong = trade.side === 1;
    const start = visibleIndex(trade.start), finish = visibleIndex(trade.end);
    if (start !== undefined) markers.push({i:start,p:trade.entry,kind:sideIsLong?'long':'short'});
    if (finish !== undefined) markers.push({i:finish,p:trade.exit,kind:'exit'});
  }
  chart.setAttribute('aria-label', 'Candles ' + (from + 1) + ' to ' + end + ' with ' + markers.length + ' trade markers in view');
  const bounds = shown.flatMap(bar => [bar.low,bar.high]).concat(markers.map(mark => mark.p));
  const lo = Math.min(...bounds), hi = Math.max(...bounds);
  const pad = (hi - lo || Math.abs(hi) || 1) * .08;
  const ymin = lo - pad, ymax = hi + pad;
  const dy = p => 328 - (p - ymin) * 300 / (ymax - ymin);
  const step = 725 / shown.length;
  const dx = i => 14 + (i + .5) * step;
  for (let i = 0; i <= 5; i++) {
    const price = ymin + (ymax - ymin) * i / 5, y = dy(price);
    svg('line',{x1:14,x2:740,y1:y,y2:y,stroke:'#253349'});
    svg('text',{x:746,y:y+4,fill:'#a2b5c6','font-size':12},number(price));
  }
  const width = Math.max(1, Math.min(11, step * .65));
  shown.forEach((bar,i) => {
    const x = dx(i), open = dy(bar.open), close = dy(bar.close);
    const fill = bar.close >= bar.open ? '#57e5ca' : '#ff8c9c';
    svg('line',{x1:x,x2:x,y1:dy(bar.high),y2:dy(bar.low),stroke:fill});
    svg('rect',{x:x-width/2,y:Math.min(open,close),width,height:Math.max(1,Math.abs(open-close)),fill},undefined,
      bar.time + '\nO ' + bar.open + ' · H ' + bar.high + ' · L ' + bar.low + ' · C ' + bar.close);
  });
  for (const m of markers) {
    const x = dx(m.i), y = dy(m.p);
    const fill = {long:'#57e5ca',short:'#ff8c9c',exit:'#f4bf6b'}[m.kind];
    let points;
    if (m.kind === 'long') points = [[x,y+1],[x-6,y+12],[x+6,y+12]];
    if (m.kind === 'short') points = [[x,y-1],[x-6,y-12],[x+6,y-12]];
    if (m.kind === 'exit') points = [[x,y-5],[x-5,y],[x,y+5],[x+5,y]];
    svg('polygon',{points:points.map(p=>p.join(',')).join(' '),fill,stroke:'#0d1621','stroke-width':1.5},undefined,
      (m.kind === 'exit' ? 'Exit' : m.kind + ' entry') + ' @ ' + m.p);
  }
  const time = v => String(v).replace('T',' ').replace(/Z$/,'').slice(0,16);
  svg('text',{x:14,y:352,fill:'#a2b5c6','font-size':12},time(shown[0].time));
  if (shown.length > 1) svg('text',{x:740,y:352,'text-anchor':'end',fill:'#a2b5c6','font-size':12},time(shown.at(-1).time));
}
function render() {
  byId('net').textContent = result ? money(result.net) : '—';
  byId('net').className = (result?.net || 0) < 0 ? 'negative' : (result?.net || 0) > 0 ? 'positive' : '';
  byId('drawdown').textContent = result ? result.drawdown.toFixed(2) + '%' : '—';
  byId('count').textContent = result ? number(result.trades.length) : '—';
  const rows = byId('trades');
  rows.replaceChildren();
  const fragment = document.createDocumentFragment();
  if (!result?.trades.length) {
    const cell = fragment.appendChild(document.createElement('tr')).appendChild(document.createElement('td'));
    cell.colSpan = 7;
    cell.textContent = result ? 'No closed trades for these settings.' : 'Run a backtest to see closed trades.';
  } else {
    for (const t of result.trades.slice(-500).reverse()) {
      const row = document.createElement('tr');
      [t.side === 1 ? 'Long' : 'Short',result.bars[t.start]?.time ?? t.start,result.bars[t.end]?.time ?? t.end,number(t.entry),number(t.exit),money(t.pnl),t.reason].forEach((v,i) => {
        const cell = row.appendChild(document.createElement('td'));
        cell.textContent = v;
        if (i === 5 && t.pnl !== 0) cell.className = t.pnl < 0 ? 'negative' : 'positive';
      });
      fragment.append(row);
    }
    if (result.trades.length > 500) {
      const cell = fragment.appendChild(document.createElement('tr')).appendChild(document.createElement('td'));
      cell.colSpan = 7;
      cell.textContent = 'Showing the latest 500 trades.';
    }
  }
  rows.append(fragment);
  renderChart();
}
byId('range').addEventListener('change', renderChart);
byId('prior').addEventListener('click', () => {
  const limit = Number(byId('range').value);
  end = Math.max(limit, end - Math.floor(limit / 2));
  renderChart();
});
byId('next').addEventListener('click', () => {
  end = Math.min(result.bars.length, end + Math.floor(Number(byId('range').value) / 2));
  renderChart();
});
render();
