import {liveHistory, savedHistory, seriesFor} from './boc.mjs';
import {money} from './model.mjs';

const el = id => document.getElementById(id);
const today = new Date().toLocaleDateString('en-CA', {timeZone:'America/Toronto', year:'numeric', month:'2-digit', day:'2-digit'});
const rateLabel = new Intl.NumberFormat('en-CA', {maximumSignificantDigits:7});
let rows = [], loadedDate = '', source = '', retained = false, refreshing = false, controller;
const params = document.body.dataset;
el('quick-base').value = params.base || 'USD';
el('quick-quote').value = params.quote || 'CAD';
el('quick-date').value = today;
el('quick-date').max = today;

// Inspection uses the displayed rate series and never changes the transaction
// or requests another date until the user explicitly applies the observation.
const slider = el('reading');
let inspection = null;

function inspect(index) {
  const {points, quote, base, amount, coordinates} = inspection;
  const point = points[index];
  slider.value = index;
  inspection.date = point.date;
  const amountText = Number.isFinite(amount * point.rate) ? ' · Total ' + money(amount * point.rate, quote) : '';
  const label = point.date + ' · 1 ' + base + ' = ' + rateLabel.format(point.rate) + ' ' + quote + amountText;
  slider.setAttribute('aria-valuetext',label);
  el('reading-value').textContent = label;
  const [x, y] = coordinates[index];
  el('guide').style.left = (x / 3) + '%';
  el('guide').style.setProperty('--height', (y * 100 / 70) + '%');
  for (const key of ['lowest','highest','last']) {
    el(key).setAttribute('aria-pressed', String(inspection[key] === index));
  }
  el('apply-day').disabled = point.date === el('quick-date').value || point.date < el('quick-date').min;
}
slider.addEventListener('input', () => inspect(slider.valueAsNumber));
for (const key of ['lowest','highest','last']) el(key).addEventListener('click', () => inspect(inspection[key]));
el('apply-day').addEventListener('click', () => {
  el('quick-date').value = inspection.date;
  el('quick-date').focus();
  loadDate();
});

function reset(message) {
  inspection = null;
  el('quick-total').textContent = '—';
  el('quick-detail').textContent = message;
  el('quick-history').hidden = true;
  el('quick-transfer').disabled = true;
  el('quick-source').href = 'https://www.bankofcanada.ca/rates/exchange/daily-exchange-rates/';
  el('quick-source').textContent = 'Bank of Canada daily rates';
}

function render() {
  const amount = el('quick-amount').valueAsNumber;
  const base = el('quick-base').value, quote = el('quick-quote').value;
  try {
    if (!Number.isFinite(amount) || amount <= 0) throw new Error('Enter an amount greater than zero.');
    for (const id of ['quick-base', 'quick-quote']) {
      const option = el(id).selectedOptions[0];
      if (option.dataset.last && el('quick-date').value > option.dataset.last) {
        throw new Error('The Bank last published ' + option.value + ' on ' + option.dataset.last + '. Choose that date or an earlier one.');
      }
    }
    if (!rows.length && retained) {
      throw new Error(refreshing ? 'Checking the Bank of Canada for this date…'
        : 'The live rate is unavailable and the saved edition has no observations in this date range.');
    }
    const points = seriesFor(rows,base,quote,el('quick-date').value);
    const last = points.at(-1);
    if (!Number.isFinite(last.rate * amount)) throw new Error('Enter a smaller amount.');
    el('quick-total').textContent = money(amount,base) + ' = ' + money(amount * last.rate,quote);
    const note = retained ? (refreshing ? 'Saved edition. Checking for a live rate. '
      : 'Live rate unavailable. Using the saved edition. ') : '';
    el('quick-detail').textContent = note + '1 ' + base + ' = ' + rateLabel.format(last.rate) + ' ' + quote + ' on ' + last.date + '.' +
      (base !== 'CAD' && quote !== 'CAD' ? ' Calculated from both CAD rates on that day.' : '');
    el('quick-source').href = source;
    el('quick-source').textContent = 'Inspect Bank of Canada observations';
    el('quick-transfer').disabled = false;
    el('quick-transfer').onclick = () => {
      el('amount').value = String(amount);
      el('base').value = base;
      el('quote').value = quote;
      el('date').value = el('quick-date').value;
      el('mode').value = 'boc';
      // Clear any previous receipt based on a different amount, pair or date.
      el('mode').dispatchEvent(new Event('input', {bubbles:true}));
      el('mode').dispatchEvent(new Event('change', {bubbles:true}));
      el('charged').focus();
    };
    const values = points.map(point => point.rate);
    const min = Math.min(...values), max = Math.max(...values);
    const coordinates = values.map((v,i) => [
      values.length === 1 ? 150 : 2 + 296 * i / (values.length - 1),
      max === min ? 35 : 68 - 65 * (v - min) / (max - min)
    ]);
    const path = coordinates.map(([x,y]) => x.toFixed(2) + ',' + y.toFixed(2)).join(' ');
    el('quick-line').setAttribute('points', path);
    el('curve-fill').setAttribute('points',values.length > 1 ? '2,70 ' + path + ' 298,70' : '');
    const previous = inspection && inspection.base === base && inspection.quote === quote &&
      inspection.date !== inspection.points.at(-1).date ? inspection.date : null;
    inspection = {points, base, quote, amount, coordinates,
      lowest:values.indexOf(min), highest:values.indexOf(max), last:values.length-1};
    slider.max = inspection.last;
    slider.disabled = points.length === 1;
    const selected = points.findIndex(point => point.date === previous);
    inspect(selected === -1 ? inspection.last : selected);
    el('quick-period').textContent = points[0].date + ' to ' + last.date + ' · ' + points.length +
      (points.length === 1 ? ' observation · low ' : ' observations · low ') + rateLabel.format(min) + ' / high ' + rateLabel.format(max) + ' ' + quote + ' per ' + base;
    el('quick-history').hidden = false;
  } catch (error) { reset(error.message); }
}

async function loadDate(firstView = false) {
  const date = el('quick-date').value;
  controller?.abort();
  const request = new AbortController();
  controller = request;
  if (!date || date > today) { reset('Choose today or an earlier date.'); return; }
  if (loadedDate === date && rows.length && !retained) { render(); return; }
  if (!firstView && loadedDate !== date) reset('Loading Bank of Canada observations…');

  function display(history, checking = false) {
    if (request !== controller || el('quick-date').value !== date) return;
    ({rows, source, retained} = history);
    loadedDate = date;
    refreshing = checking;
    render();
  }

  let liveReady = false;
  const saved = savedHistory(date).then(history => {
    if (!liveReady) display(history, true);
    return history;
  }, () => null);
  const timer = setTimeout(() => request.abort(), 20000);
  try {
    const live = await liveHistory(date, request.signal);
    liveReady = true;
    display(live);
  } catch {
    const fallback = await saved;
    if (fallback) display(fallback);
    else if (request === controller) {
      loadedDate = ''; rows = [];
      reset('Live and saved Bank of Canada observations are unavailable.');
    }
  } finally { clearTimeout(timer); }
}

function updateInputs() {
  if (loadedDate === el('quick-date').value && loadedDate) render();
  else if (!loadedDate && el('quick-date').value === today) reset('Loading Bank of Canada observations…');
}

el('quick-form').addEventListener('submit', event => {event.preventDefault();loadDate();});
el('quick-date').addEventListener('input', () => {
  controller?.abort();
  controller = null;
  loadedDate = '';
  rows = [];
  reset('Choose a date to update the conversion.');
});
el('quick-date').addEventListener('change', () => loadDate());
for (const id of ['quick-base','quick-quote','quick-amount']) el(id).addEventListener('input', updateInputs);
el('quick-swap').addEventListener('click', () => {
  const from = el('quick-base').value;
  el('quick-base').value = el('quick-quote').value;
  el('quick-quote').value = from;
  updateInputs();
});
loadDate(true);
