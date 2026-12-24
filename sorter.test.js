const test=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const data=require('./data/client-inbox.json')
const rules=require('./rules.json')
const {sortInbox}=require('./sorter')
const sort=inbox=>sortInbox({...data,inbox},rules)
const rows=sort(data.inbox)
const messages=(...subjects)=>sort(subjects.map((subject,i)=>({
  id:String(i),subject,body:'',received:data.inbox[0].received
})))
test('every pile and position',()=>{
  const expected=[[11],[1,7,15],[3,20],[13],[],[5,12,22,17,19,24,9,4,10,14,21],[2,8,18,23],[6,16]]
  assert.deepEqual(rows.map(r=>[r.pile,r.id]),expected.flatMap((ids,i)=>ids.map(n=>[i+1,'m'+String(n).padStart(2,'0')])))
})
test('50 shuffles',()=>{
  for(let i=0;i<50;i++){
    const a=data.inbox.slice()
    for(let j=a.length-1;j>0;j--){
      const k=Math.floor(Math.random()*(j+1))
      ;[a[j],a[k]]=[a[k],a[j]]
    }
    assert.deepEqual(sort(a),rows)
  }
})
test('exact drafts, language, snapshot, checks and slot',()=>{
  const drafts=rows.filter(r=>r.draft)
  assert.deepEqual(drafts.map(r=>r.id),['m05','m12','m22','m17','m19','m24','m09','m04','m10'])
  for(const r of drafts){
    const t=data.open_tickets_export.tickets.find(t=>t.ticket===r.ticket)
    assert.equal(r.pile,6)
    assert.equal(r.draft.checks.length,2)
    assert.match(r.draft.body,/7:00 am, 11 December/)
    assert.equal(r.draft.body.startsWith('Namaste'),['m04','m24'].includes(r.id))
    assert.equal(r.draft.followUp,!t.visit_date)
    if(t.visit_date) assert.ok(r.draft.body.includes(Number(t.visit_date.slice(-2))+' December, '+t.slot))
    else assert.match(r.draft.body,/date abhi confirm nahi|no confirmed visit date/)
  }
  assert.equal(rows.find(r=>r.id==='m14').reason,'look up ticket')
})
test('precedence, greetings, ticket conflicts and lookup',()=>{
  for(const [text,pile] of [
    ['Merry Xmas! Spread some cheer: 50% off Codex training, book a demo',8],
    ['URGENT!!! Our platform will cut your ticket volume by 60%',8],
    ['Merry Xmas to the whole team',5],['Merry Xmas, my geyser is sparking',1],
    ['Burning through your support budget? Book a demo',1],
    ['status burning smell',1],['status SR40112',2],['Please reschedule my visit SR-40126',4],
    ['book a demo KH-12345',5],['status SR-39877',5],['status SR-40141',5]
  ]) assert.equal(messages(text)[0].pile,pile,text)
  assert.ok(messages('status SR40133','cancel sr 40133').every(r=>!r.draft))
})
test('generated files mask personal numbers and match sorted results',()=>{
  require('./run')
  for(const file of ['index.html','playground.html','results.json']){
    const text=fs.readFileSync('docs/'+file,'utf8')
    assert.doesNotMatch(text.replace(/\D/g,''),/452188901234|9000011223/)
  }
  assert.deepEqual(JSON.parse(fs.readFileSync('docs/results.json')),JSON.parse(JSON.stringify(rows)))
})
