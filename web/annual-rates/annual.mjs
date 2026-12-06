const form = document.getElementById('annual-form');
const yearSelect = document.getElementById('annual-year');
const currencySelect = document.getElementById('annual-currency');
const amountInput = document.getElementById('annual-amount');
const result = document.getElementById('annual-total');
const explanation = document.getElementById('annual-detail');
const rates = new Map();
for (const table of document.querySelectorAll('details[data-year]')) {
  const cells = Array.from(table.querySelectorAll('tbody tr'), row =>
    [row.cells[0].textContent, row.cells[1].textContent]);
  rates.set(table.dataset.year, new Map(cells));
  yearSelect.add(new Option(table.dataset.year, table.dataset.year));
}
const codes = new Set(Array.from(rates.values()).flatMap(year => [...year.keys()]));
const names = new Intl.DisplayNames('en-CA', {type:'currency'});
for (const code of [...codes].sort()) currencySelect.add(new Option(code + ' · ' + names.of(code), code));
const query = new URLSearchParams(location.search);
if (rates.has(query.get('year'))) yearSelect.value = query.get('year');
currencySelect.value = codes.has(query.get('currency')) ? query.get('currency') : 'USD';

const link = document.getElementById('annual-link');
const download = document.getElementById('download-history');
let lastSelection;
function historyFor(currency,year) {
  if (lastSelection === currency + year) return;
  lastSelection = currency + year;
  link.href = '?' + new URLSearchParams({currency, year});
  const csv = ['year,currency,CAD_per_unit', ...Array.from(rates, ([y, values]) => [y,currency,values.get(currency) || ''].join(','))];
  download.href = 'data:text/csv;charset=utf-8,' + encodeURIComponent(csv.join('\r\n') + '\r\n');
  download.download = currency + '-annual-CAD-rates.csv';
  document.getElementById('annual-actions').hidden = false;
  const max = Math.max(...Array.from(rates.values(), values => Number(values.get(currency) || 0)));
  const trend = document.getElementById('trend');
  trend.querySelector('summary').textContent = 'Compare ' + currency + ' across years';
  const body = trend.querySelector('tbody');
  body.replaceChildren();
  for (const [y, observations] of rates) {
    const row = body.insertRow();
    const value = observations.get(currency);
    const label = document.createElement('th');
    label.scope = 'row';
    row.append(label);
    const cell = row.insertCell();
    if (!value) {
      label.textContent = y;
      cell.textContent = 'No published rate';
      continue;
    }
    const choose = document.createElement('button');
    choose.type = 'button';
    choose.textContent = y;
    choose.setAttribute('aria-pressed', String(y === year));
    choose.addEventListener('click', () => {
      yearSelect.value = y;
      render();
      yearSelect.focus();
    });
    label.append(choose);
    const bar = document.createElement('span');
    bar.className = 'rate-bar';
    bar.style.width = (100 * Number(value) / max) + '%';
    cell.append(value, bar);
  }
  trend.hidden = false;
}

function render() {
  const currency = currencySelect.value;
  const year = yearSelect.value;
  const rate = rates.get(year).get(currency);
  const reverse = document.getElementById('annual-direction').value === 'from';
  document.getElementById('amount-label').textContent = 'Amount in ' + (reverse ? 'CAD' : currency);
  historyFor(currency, year);
  if (!rate) {
    result.textContent = 'No annual rate published';
    explanation.textContent = 'The Bank’s annual group contains no ' + currency + ' observation for ' + year + '. Choose another year or currency.';
    return;
  }
  explanation.textContent = '1 ' + currency + ' = ' + rate + ' CAD · ' + year + ' calendar-year average.' +
    (reverse ? ' The reverse conversion divides your CAD amount by this published average.' : '');
  const amount = amountInput.valueAsNumber;
  const value = reverse ? amount / Number(rate) : amount * Number(rate);
  if (!Number.isFinite(value) || amount < 0) {
    result.textContent = 'Enter a valid non-negative amount.';
    return;
  }
  const format = (number, code) => new Intl.NumberFormat('en-CA', {style:'currency', currency:code, currencyDisplay:'code'}).format(number);
  result.textContent = format(amount, reverse ? 'CAD' : currency) + ' = ' + format(value, reverse ? currency : 'CAD');
}
form.addEventListener('submit', event => event.preventDefault());
form.addEventListener('input', render);
form.hidden = false;
render();
