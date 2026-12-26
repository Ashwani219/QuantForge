'use strict';
const byId = id => document.getElementById(id);
const fields = ['fast','slow','factor','capital','lots','multiplier','fee','slip','stop','target','trail','breakeven'];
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
let csv = '', result = null, end = 0, instruments = {}, previewed = false;
const market = byId('market');
const instrument = byId('instrument');
fetch('/api/india/instruments').then(r => r.json()).then(value => {
  instruments = value;
  if (market.value) updateMarket();
}).catch(() => { /* Custom instruments still work. */ });
function resetPreview() {
  previewed = false;
  byId('india-preview').hidden = true;
  if (market.value) byId('run').disabled = true;
}
function updateMarket() {
  byId('india-settings').hidden = !market.value;
  instrument.replaceChildren();
  for (const symbol of instruments[market.value] || []) instrument.add(new Option(symbol, symbol));
  instrument.add(new Option('Custom instrument', ''));
  byId('custom-label').hidden = Boolean(instrument.value);
  byId('session-open').value = market.value === 'MCX' ? '09:00' : '09:15';
  byId('session-close').value = market.value === 'MCX' ? '23:30' : '15:30';
  resetPreview();
  if (!market.value) byId('run').disabled = false;
}
market.addEventListener('change', updateMarket);
instrument.addEventListener('change', () => { byId('custom-label').hidden = Boolean(instrument.value); });
byId('india-settings').addEventListener('input', resetPreview);
function indiaConfig() {
  const val = id => byId(id).value;
  const config = {
    exchange: market.value, instrument: instrument.value || val('custom'),
    timezone: val('csv-zone'), day_mode: val('day-mode'),
    session: [val('session-open'), val('session-close')],
    entry_start: val('entry-start'), entry_end: val('entry-end'), square_off: val('square-off'),
    expiry: val('expiry')
  };
  if (val('candle-minutes')) config.minutes = Number(val('candle-minutes'));
  try {
    config.calendar = JSON.parse(val('calendar') || '{}');
    config.contracts = JSON.parse(val('contracts') || '[]');
  } catch {
    throw new Error('Calendar and contract history must be valid JSON.');
  }
  const effective = val('contract-effective');
  const lot_size = val('contract-lot');
  const tick_size = val('contract-tick');
  const multiplier = val('contract-multiplier');
  if (effective || lot_size || tick_size || multiplier) {
    if (!Array.isArray(config.contracts)) throw new Error('Contract history must be a JSON list.');
    config.contracts.unshift({effective, lot_size:Number(lot_size), tick_size:Number(tick_size), multiplier:Number(multiplier)});
  }
  return config;
}
byId('preview').onclick = async () => {
  if (!csv) return msg('Upload your CSV first.', true);
  resetPreview();
  lock(true);
  try {
    const response = await fetch('/api/india/preview', {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({csv, india:indiaConfig()})
    });
    const p = await response.json();
    if (!response.ok) throw new Error(p.error || 'Could not preview CSV.');
    byId('preview-summary').textContent = p.exchange + ' · ' + p.instrument + ' · ' +
      p.count + ' candles · ' + (p.timeframe_minutes ?? '?') + ' min · ' +
      (p.missing ?? 'unknown') + ' missing · ' + p.first + ' to ' + p.last;
    const warnings = byId('preview-warnings'), body = byId('preview-rows');
    warnings.replaceChildren();
    body.replaceChildren();
    for (const warning of p.warnings) {
      const li = document.createElement('li');
      li.textContent = warning;
      warnings.append(li);
    }
    for (const [label, rows] of [['First', p.first_rows], ['Last', p.last_rows]]) {
      for (const r of rows) {
        const tr = body.insertRow();
        for (const v of [label,r.time,r.open,r.high,r.low,r.close,r.volume,r.open_interest,r.symbol,r.expiry])
          tr.insertCell().textContent = v ?? '—';
      }
    }
    previewed = true;
    byId('india-preview').hidden = false;
    msg('CSV preview ready. Review warnings before running.');
  } catch (error) { msg(error.message, true); }
  finally { lock(false); }
};
const number = v => format.format(v);
const money = v => result?.currency === 'INR' ? new Intl.NumberFormat('en-IN', {style:'currency',currency:'INR'}).format(v) : new Intl.NumberFormat(undefined, {minimumFractionDigits:2, maximumFractionDigits:2}).format(v);
const msg = (s, error = false) => { status.textContent = s; status.classList.toggle('negative', error); };
const lock = busy => {
  for (const control of byId('settings').querySelectorAll('input,button,select')) control.disabled = busy;
  byId('settings').setAttribute('aria-busy', busy);
  for (const control of byId('settings').querySelectorAll('textarea')) control.disabled = busy;
  byId('run').disabled = busy || (Boolean(market.value) && !previewed);
  updateStrategy(busy);
};
async function loadSource(getText, label) {
  lock(true);
  try {
    const nextCsv = await getText();
    if (!nextCsv.trim()) throw new Error('The file is empty.');
    csv = nextCsv;
    resetPreview();
    result = null;
    end = 0;
    render();
    byId('source').textContent = label;
    msg(market.value ? 'Data loaded. Preview the CSV before running.' : 'Data loaded. Adjust the settings or run the backtest.');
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
  if (market.value && !previewed) return msg('Preview the CSV before running.', true);
  const data = new FormData(event.currentTarget);
  const params = Object.fromEntries(fields.map(key => [key, data.get(key) === '' ? null : Number(data.get(key))]));
  params.confirm = data.get('confirm');
  params.strategy = data.get('strategy');
  if (params.strategy === crossoverPreset) {
    params.adx_period = Number(data.get('adx_period'));
    params.adx_min = Number(data.get('adx_min'));
  }
  if (params.fast >= params.slow) return msg('Fast EMA must be smaller than slow EMA.', true);
  lock(true);
  msg('Running backtest…');
  try {
    if (market.value) params.india = indiaConfig();
    const response = await fetch('/api/backtest', {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({csv, ...params})
    });
    const payload = await response.json().catch(() => null);
    if (!response.ok || !payload) throw new Error(payload?.error || 'Backtest failed. Check the CSV and try again.');
    result = payload;
    result.settings = params;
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
  chart.onpointermove=null;
  byId('probe').textContent='';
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
  if (byId('overlay').checked) {
    for (const line of result.overlays) bounds.push(...line.slice(from,end).filter(v=>v!==null));
  }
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
  if (byId('overlay').checked) result.overlays.forEach((line,k)=>{
    const points = line.slice(from,end).map((v,i)=>v===null?'':dx(i)+','+dy(v)).join(' ');
    svg('polyline',{points,fill:'none',stroke:k?'#da8c26':'#749cff','stroke-width':2});
  });
  svg('path',{id:'hair',stroke:'var(--mute)','stroke-dasharray':'4 3'});
  chart.onpointermove = e => {
    const pt = new DOMPoint(e.clientX,e.clientY).matrixTransform(chart.getScreenCTM().inverse());
    const i = Math.max(0,Math.min(shown.length-1,Math.floor((pt.x-14)/step)));
    const b=shown[i], y=Math.max(28,Math.min(pt.y,328));
    byId('hair').setAttribute('d','M'+dx(i)+' 28V328 M14 '+y+'H739');
    byId('probe').textContent=b.time+'  O '+b.open+'  H '+b.high+'  L '+b.low+'  C '+b.close;
  };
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
      row.tabIndex=0;
      row.onclick=()=>{
        end=Math.min(result.bars.length,t.end+5);
        renderChart();
        byId('detail').textContent=(t.side===1?'Long':'Short')+' · '+(t.end-t.start+1)+' bars · '+t.reason+' · Net '+money(t.pnl);
        chart.scrollIntoView({block:'center'});
      };
      row.onkeydown=e=>{if(e.key==='Enter')row.click()};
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
  byId('detail').textContent='Select a trade to inspect its candles.';
  byId('download').disabled=!result?.trades.length;
  byId('analysis').hidden=!result;
  if(result) analytics();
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

function analytics(){
  byId('runInfo').textContent=Object.entries(result.settings).filter(([,v])=>v!==null)
    .map(([k,v])=>k+' '+v).join(' · ');
  byId('numbers').replaceChildren();
  for(const [label,value] of Object.entries(result.metrics)){
    const card=document.createElement('div'), amount=document.createElement('strong');
    amount.textContent=value===null?'—':number(value);
    card.append(label,amount);
    byId('numbers').append(card);
  }
  byId('heat').replaceChildren();
  const monthlyTotals = {};
  for(const [date,value] of Object.entries(result.daily)){
    const key=date.slice(0,7);
    monthlyTotals[key]=(monthlyTotals[key]||0)+value;
  }
  for(const [month,r] of Object.entries(result.monthly)){
    const tile=document.createElement('span');
    tile.className=r>0?'positive':r<0?'negative':'';
    tile.textContent=month+'  '+(r===null?'—':money(r)+'%');
    tile.title='Monthly P&L '+money(monthlyTotals[month]);
    if(r)tile.classList.add(Math.abs(r)>=5?'hot':Math.abs(r)>=1?'warm':'mild');
    byId('heat').append(tile);
  }
  drawCurve();
}

function drawCurve(){
  if(!result)return;
  const canvas=byId('curve'), ctx=canvas.getContext('2d'), mode=byId('view').selectedIndex;
  const w=Math.max(100,canvas.clientWidth), scale=window.devicePixelRatio||1;
  canvas.width=w*scale;canvas.height=195*scale;ctx.scale(scale,scale);
  let peak=result.capital;
  const series=mode===3?['Loss','Flat','Win'].map((label,i)=>
    [label,result.trades.filter(t=>Math.sign(t.pnl)===i-1).length]):
    mode===2?Object.entries(result.daily):result.equity.map((v,i)=>{
      peak=Math.max(v,peak);
      return [result.bars[i].time,mode===1?(v/peak-1)*100:v];
    });
  const ys=series.map(pair=>pair[1]);
  if(mode)ys.push(0);
  const lo=Math.min(...ys),hi=Math.max(...ys);
  const y=v=>165-137*(v-lo)/(hi-lo||1);
  const step=(w-12)/series.length, x=i=>6+step*(i+.5);
  const colors=getComputedStyle(document.documentElement);
  const color=k=>colors.getPropertyValue('--'+k).trim();
  ctx.fillStyle=color('mute');ctx.font='12px system-ui';
  ctx.fillText(money(hi),5,16);ctx.fillText(money(lo),5,188);
  ctx.fillRect(0,y(mode?0:lo),w,1);
  ctx.beginPath();
  series.forEach(([,v],i)=>{
    if(mode<2)ctx.lineTo(x(i),y(v));
    else{
      ctx.fillStyle=color((mode===3?i===0:v<0)?'red':'teal');
      ctx.fillRect(x(i)-step*.36,y(0),step*.72,y(v)-y(0));
      if(mode===3){
        ctx.fillStyle=color('text');ctx.textAlign='center';
        ctx.fillText(series[i][0]+' '+v,x(i),184);
      }
    }
  });
  ctx.strokeStyle=color(mode?'red':'teal');ctx.lineWidth=2;ctx.stroke();
  function read(i){
    const [date,value]=series[i];
    byId('reading').textContent=date+' · '+money(value)+(mode===1?'%':'');
  }
  read(series.length-1);
  canvas.onpointermove=e=>read(Math.max(0,Math.min(series.length-1,Math.floor((e.offsetX-6)/step))));
}
byId('theme').onclick=e=>{
  e.target.textContent=document.documentElement.classList.toggle('light')?'Dark mode':'Light mode';
  drawCurve();
};
byId('overlay').onchange=renderChart;
byId('view').onchange=drawCurve;
window.addEventListener('resize',drawCurve);

function download(name,type,text){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([text],{type}));
  a.download=name;a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
function tradeRows(){
  return [['entry_bar','exit_bar','side','entry','exit','pnl','reason'],
    ...result.trades.map(t=>[result.bars[t.start].time,result.bars[t.end].time,t.side,t.entry,t.exit,t.pnl,t.reason])];
}
function csvField(value){
  const s=String(value);
  return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s;
}
byId('download').onclick=()=>{
  if(result?.trades.length)download('quantora-trades.csv','text/csv;charset=utf-8',
    tradeRows().map(row=>row.map(csvField).join(',')).join('\r\n')+'\r\n');
};
byId('excel').onclick=()=>{
  const sheets={Summary:[['Metric','Value'],['Net P&L',result.net],['Max drawdown (%)',result.drawdown],
    ['Trades',result.trades.length],...Object.entries(result.metrics)],
    Settings:Object.entries(result.settings),Trades:tradeRows(),Daily:[['Date','P&L'],...Object.entries(result.daily)]};
  function cell(v){
    const type=typeof v==='number'?'Number':'String';
    const text=String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
    return '<Cell><Data ss:Type="'+type+'">'+text+'</Data></Cell>';
  }
  const ns='urn:schemas-microsoft-com:office:spreadsheet';
  const xml='<?xml version="1.0"?><?mso-application progid="Excel.Sheet"?><Workbook xmlns="'+ns+'" xmlns:ss="'+ns+'">'+
    Object.entries(sheets).map(([name,rows])=>'<Worksheet ss:Name="'+name+'"><Table>'+
      rows.map(row=>'<Row>'+row.map(cell).join('')+'</Row>').join('')+'</Table></Worksheet>').join('')+'</Workbook>';
  download('quantora-workbook.xml','application/xml',xml);
};
byId('pdf').onclick=()=>window.print();
const configKeys=[...fields,'strategy','confirm','adx_min','adx_period'];
const form=byId('settings');
byId('save').onclick=()=>{
  if(!form.reportValidity())return;
  const settings=Object.fromEntries(configKeys.map(k=>[k,form.elements.namedItem(k).value]));
  download('quantora-settings.json','application/json',JSON.stringify({version:1,settings},null,2));
};
byId('restore').onchange=async e=>{
  const file=e.target.files[0];
  if(!file)return;
  try{
    if(file.size>16384)throw Error();
    const {version,settings}=JSON.parse(await file.text());
    if(version!==1||Object.keys(settings).length!==configKeys.length)throw Error();
    for(const key of configKeys){
      const input=form.elements.namedItem(key).cloneNode(true);
      input.disabled=false;
      input.value=settings[key];
      if(typeof settings[key]!=='string'||input.value!==settings[key]||!input.checkValidity()||
         (input.tagName==='SELECT'&&!input.value))throw Error();
    }
    if(Number(settings.fast)>=Number(settings.slow))throw Error();
    for(const k of configKeys)form.elements.namedItem(k).value=settings[k];
    updateStrategy(false);
    msg('Settings loaded. Run the backtest to update results.');
  }catch{msg('Invalid settings. Select a Quantora version 1 JSON file.',true)}
  finally{e.target.value=''}
};
