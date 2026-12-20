import {read,convert,chart} from './model.mjs';
const $ = id=>document.getElementById(id);
const text = (id,value)=>{$(id).textContent=value;};
const money = n=>n.toLocaleString('en-CA',{minimumFractionDigits:2,maximumFractionDigits:2});
const rate = n=>n.toLocaleString('en-CA',{minimumFractionDigits:4,maximumFractionDigits:7});
const names = new Intl.DisplayNames('en-CA',{type:'currency'});
function svg(name,attrs) {
  const el=document.createElementNS('http://www.w3.org/2000/svg',name);
  for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value);
  return el;
}
function line(x,y,x2,y2,cls='') {
  return svg('line',{x1:x,y1:y,x2,y2,class:cls});
}
function table(points,code) {
  const rows=points.map(({date,buy,sell})=>{
    const row=document.createElement('tr');
    const heading=document.createElement('th');
    heading.scope='row';
    heading.textContent=date;
    row.append(heading);
    for (const v of [buy,sell,sell-buy]) row.insertCell().textContent=rate(v);
    return row;
  });
  text('caption','Baht per '+code+' · Newest first. The gap is selling minus buying.');
  $('history').replaceChildren(...[...rows].reverse());
  return rows;
}
function show(series) {
  const currency=$('currency'),day=$('day'),pick=$('pick'),amount=$('amount');
  const codes=Array.from(series.keys()).sort();
  for (const c of codes) currency.add(new Option(c+' · '+names.of(c),c));
  currency.value='CAD';
  function draw() {
    const code=currency.value;
    const points=series.get(code);
    const rows=table(points,code);
    const old=day.value;
    day.replaceChildren(...[...points].reverse().map(r=>new Option(r.date,r.date)));
    if (points.some(r=>r.date===old)) day.value=old;
    pick.max=String(points.length-1);
    text('first',points[0].date);
    text('last',points.at(-1).date);
    text('units','Baht per 1 '+code);
    const {min,max,buy,sell,x}=chart(points);
    text('coverage',points.length+' published dates, evenly spaced. Both lines share a scale from '+rate(min)+' to '+rate(max)+' THB. Missing days are skipped.');
    const pointer=line(0,0,0,192,'pointer');
    $('plot').replaceChildren(...[14,55,96,137,178].map(y=>line(0,y,600,y)),
      svg('path',{class:'line',d:buy}),svg('path',{class:'line sale',d:sell}),pointer);
    function calculate() {
      const point=points[Number(pick.value)];
      const comparison=convert(amount.value,point);
      $('invalid').hidden=Boolean(comparison);
      $('valid').hidden=!comparison;
      if (!comparison) return;
      text('baht',money(comparison.baht)+' THB');
      text('buy','Bank buys 1 '+code+' for '+rate(point.buy)+' THB');
      text('back',money(comparison.back)+' '+code);
      text('sell','Bank sells 1 '+code+' for '+rate(point.sell)+' THB');
      text('cost','Round-trip difference · '+money(comparison.gap)+' '+code+' ('+comparison.percent.toFixed(2)+'%)');
    }
    function select(i) {
      const point=points[i];
      pick.value=i;
      pick.setAttribute('aria-valuetext',point.date);
      day.value=point.date;
      rows.forEach((r,index)=>r.classList.toggle('active',i===index));
      pointer.setAttribute('x1',x(i));
      pointer.setAttribute('x2',x(i));
      text('selected',point.date);
      calculate();
    }
    day.onchange=()=>select(points.findIndex(r=>r.date===day.value));
    pick.oninput=()=>select(Number(pick.value));
    amount.oninput=calculate;
    day.onchange();
  }
  currency.onchange=draw;
  draw();
  $('calculator').hidden=false;
}
async function load() {
  try {
    const response=await fetch('/bankrates/baht.json',{cache:'no-cache',credentials:'omit'});
    if (!response.ok) throw new Error();
    const {series,message,warning}=read(await response.json());
    if (series) show(series);
    text('status',message);
    $('status').classList.toggle('warn',warning);
  } catch {
    $('calculator').hidden=true;
    text('status','The rate table could not be loaded or verified. Check the Bank of Thailand link below.');
    $('status').classList.add('warn');
  }
}
load();
