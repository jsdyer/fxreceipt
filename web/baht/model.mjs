const states = {
  ok:'Rates checked', pending:'The first check is pending', missing:'Source credential missing',
  rejected:'Access rejected by the source', quota:'Source request limit reached',
  upstream:'Source temporarily unavailable', invalid:'The latest response failed validation'
};
const valid = condition => { if (!condition) throw new Error('Invalid rate table'); };
const stamp = value => {
  valid(typeof value === 'string' && Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().replace('.000Z','Z') === value);
  return Date.parse(value);
};
export function read(data, now = Date.now()) {
  const {sample,status,checkedAt,lastSuccessAt} = data;
  valid(Object.hasOwn(states,status));
  if (status === 'pending') {
    valid(sample === null && checkedAt === null && lastSuccessAt === null);
    return {warning:true, message:states.pending+'.'};
  }
  const checked = stamp(checkedAt);
  valid(checked <= now+300000 && (status === 'ok') === (lastSuccessAt===checkedAt));
  const overdue = now-checked > 96*3600000;
  const warning = overdue || status !== 'ok';
  const check = checkedAt.slice(0,16).replace('T',' ')+' UTC';
  const message = (overdue ? 'Check overdue. ' : '') + states[status]+' · '+check+'.';
  if (!sample) {
    valid(lastSuccessAt===null);
    return {warning:true,message:message+' No previous sample is available.'};
  }
  const saved = stamp(lastSuccessAt);
  valid(saved <= checked && Array.isArray(sample.observations) &&
    sample.observations.length > 0 && sample.observations.length <= 3000);
  const series = new Map();
  const bangkok = Math.floor((saved + 7*3600000)/86400000);
  for (const {currency,date,buy,sell} of sample.observations) {
    const day = Date.parse(date+'T00:00:00Z');
    valid(Number.isFinite(day) && new Date(day).toISOString().slice(0,10)===date &&
      day/86400000 <= bangkok && bangkok-day/86400000 < 30 &&
      /^[A-Z]{3}$/.test(currency) && [buy,sell].every(n=>typeof n==='string' && /^\d{1,3}(?:\.\d{1,8})?$/.test(n)) &&
      Number(buy) >= 1 && Number(buy)<=Number(sell) && Number(sell)<200 && Number(sell)<=1.2*Number(buy));
    if (!series.has(currency)) series.set(currency,[]);
    const points = series.get(currency);
    valid(!points.length || points.at(-1).date < date);
    points.push({date,buy:Number(buy),sell:Number(sell)});
  }
  valid(series.has('CAD'));
  for (const points of series.values()) valid(points.at(-1).date===sample.through && points.length>=8);
  return {series,warning,message:message + (status==='ok'?'':' Using the previous sample.') +
    ' Rates through '+sample.through+'.'};
}

export function convert(value, {buy,sell}) {
  const amount = Number(value);
  if (!Number.isFinite(amount) || amount<0.01 || amount>1e9 ||
      Math.abs(amount*100-Math.round(amount*100))>0.00002) return null;
  const baht = amount*buy;
  const back = baht/sell;
  return {baht,back,gap:amount-back,percent:100*(sell-buy)/sell};
}

export function chart(points) {
  const min = Math.min(...points.map(r=>r.buy)), max = Math.max(...points.map(r=>r.sell));
  const x = i=>8+584*i/(points.length-1);
  const y = value=>max===min ? 96 : 178-(value-min)/(max-min)*164;
  const line = field=>points.map((r,i)=>(i?'L':'M')+x(i).toFixed(2)+' '+y(r[field]).toFixed(2)).join(' ');
  return {min,max,x,buy:line('buy'),sell:line('sell')};
}
