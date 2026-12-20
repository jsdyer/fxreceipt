import test from 'node:test';
import assert from 'node:assert/strict';
import {read,convert,chart} from '../web/baht/model.mjs';

const checkedAt='2026-12-16T12:23:00Z';
const now=Date.parse(checkedAt);
const observations=Array.from({length:10},(_,i)=>['CAD','GBP','USD'].map(currency=>({
  date:'2026-12-'+String(i+6).padStart(2,'0'),currency,buy:'24.40',sell:'25.00'
}))).flat();
const report=()=>({status:'ok',checkedAt,lastSuccessAt:checkedAt,
  sample:{through:'2026-12-15',observations:structuredClone(observations)}});

test('buy transfers into baht, then divide by selling rate with no intermediate rounding',()=>{
  const r=convert('1000',{buy:24.4,sell:25});
  assert.deepEqual([r.baht,r.back,r.gap],[24400,976,24]);
  assert.equal(r.percent.toFixed(2),'2.40');
  assert.equal(convert('1.23',{buy:22.133567,sell:23}).back,1.23*22.133567/23);
  for(const value of ['','-1','0','1.001','NaN','1000000001']) assert.equal(convert(value,{buy:20,sell:23}),null);
});

test('derive options from actual observations and handle flat charts',()=>{
  const {series,message,warning}=read(report(),now);
  assert.equal(series.size,3);
  assert.equal(series.get('GBP').length,10);
  assert.equal(warning,false);
  assert.match(message,/through 2026-12-15/);
  const flat=chart([{buy:20,sell:20},{buy:20,sell:20}]);
  assert.equal(flat.buy,flat.sell);
  assert.ok(!flat.buy.includes('NaN'));
});

test('overdue status, failed source, pending first sample and invalid tables stay distinct',()=>{
  assert.equal(read(report(),now+42*3600000).warning,false);
  assert.ok(read(report(),now+42*3600000+1000).warning);
  const data=report();data.status='rejected';data.checkedAt='2026-12-17T12:23:00Z';
  assert.match(read(data,now+86400000).message,/rejected.*previous/);
  assert.ok(read({status:'pending',checkedAt:null,lastSuccessAt:null,sample:null},now).warning);
  for (const edit of [r=>r[0].buy='10000',r=>r[0].sell='9',r=>r[0].date='2026-12-17',
      r=>r.push(r[0]),r=>r[0].currency='?',r=>r[0].date='2025-12-09',r=>r.pop()]) {
    const doc=report();edit(doc.sample.observations);
    assert.throws(()=>read(doc,now));
  }
});
