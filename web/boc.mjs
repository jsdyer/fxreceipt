// Bank of Canada publishes Canadian dollars per one unit of foreign currency.
export const SOURCE = 'https://www.bankofcanada.ca/valet/observations/group/FX_RATES_DAILY/json';

export function historyURL(date) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error('Choose a valid comparison date.');
  const start = new Date(date + 'T00:00:00Z');
  if (start.toISOString().slice(0, 10) !== date) throw new Error('Choose a valid comparison date.');
  start.setUTCDate(start.getUTCDate() - 90);
  return SOURCE + '?' + new URLSearchParams({start_date:start.toISOString().slice(0, 10), end_date:date});
}

export function observations(payload) {
  if (!Array.isArray(payload?.observations)) throw new Error('Bank of Canada returned an unreadable series.');
  const dates = new Map();
  for (const data of payload.observations) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(data.d)) continue;
    const row = {date:data.d};
    for (const code of Object.keys(data)) {
      const match = /^FX([A-Z]{3})CAD$/.exec(code);
      if (!match || match[1] === 'CAD') continue;
      const currency = match[1];
      const value = Number(data[code]?.v);
      if (Number.isFinite(value) && value > 0) row[currency] = value;
    }
    if (Object.keys(row).length > 1) dates.set(row.date, row);
  }
  return [...dates.values()].sort((a,b) => a.date.localeCompare(b.date));
}

export function seriesFor(rows, base, quote, date) {
  if (base === quote) throw new Error('Choose two different currencies.');
  const points = [];
  for (const row of rows) {
    if (row.date > date) continue;
    const x = base === 'CAD' ? 1 : row[base];
    const y = quote === 'CAD' ? 1 : row[quote];
    if (x > 0 && y > 0) points.push({date:row.date, rate:x / y});
  }
  if (!points.length) throw new Error('No shared Bank of Canada rate in the preceding 90 days or on this date. Historical currencies need an earlier date. You can also try another provider in the receipt form.');
  return points;
}

export async function liveHistory(date, signal) {
  const source = historyURL(date);
  const response = await fetch(source, {signal, credentials:'omit', referrerPolicy:'no-referrer'});
  if (!response.ok) throw new Error('Bank of Canada is unavailable.');
  const start = new URL(source).searchParams.get('start_date');
  const rows = observations(await response.json()).filter(row => row.date >= start && row.date <= date);
  if (!rows.length) throw new Error('No daily rates returned for this period.');
  return {rows, source, retained:false, retrievedAt:new Date().toISOString()};
}

export async function savedHistory(date) {
  const start = new URL(historyURL(date)).searchParams.get('start_date');
  const response = await fetch(new URL('./boc-snapshot.json', import.meta.url));
  if (!response.ok) throw new Error('Saved Bank of Canada observations are unavailable.');
  const snapshot = await response.json();
  const rows = snapshot.rows.filter(row => row.date >= start && row.date <= date);
  return {rows, source:snapshot.source, retained:true, retrievedAt:snapshot.retrieved};
}

export async function bankHistory(date, signal) {
  try {
    return await liveHistory(date, signal);
  } catch {
    return savedHistory(date);
  }
}
