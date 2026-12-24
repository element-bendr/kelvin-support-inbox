const fs = require('node:fs')
const {sortInbox,piles} = require('./sorter')
const rules = require('./rules.json')
const demo = process.argv.includes('--demo')
const outputRoot = demo ? fs.mkdtempSync('/tmp/kelvin-demo-') : 'docs'
const source = demo ? {inbox:[
  ['Safety','Microwave is sparking'],['Visit due today','Where is my technician? SR-50002'],
  ['Serious complaint','Third failed repair and legal threat'],['Act before a visit','Please reschedule my visit'],
  ['Needs a look','Merry Xmas to the whole team'],['Visit status','When will my visit happen? SR-50006'],
  ['Refunds, documents, installation','Where is my refund?'],['Vendors and sales','Book a demo for our platform']
].map(([_,subject],i)=>({id:'demo-'+(i+1),subject,body:'Example message',received:'2026-12-11T'+String(8+i).padStart(2,'0')+':00:00+05:30'})),open_tickets_export:{exported_at:'2026-12-11T07:00:00+05:30',tickets:[{ticket:'SR-50002',status:'scheduled',visit_date:'2026-12-11',slot:'10:00-13:00'},{ticket:'SR-50006',status:'scheduled',visit_date:'2026-12-12',slot:'10:00-13:00'}]}} : require('./data/client-inbox.json')
const rows = sortInbox(source,rules)
fs.mkdirSync(outputRoot,{recursive:true})
const save = (name,text)=>fs.writeFileSync(outputRoot+'/'+name,text.replace(/ +$/gm,''))
if (!demo) save('results.json',JSON.stringify(rows,null,2))
const esc = s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;')
const read = file=>fs.readFileSync(__dirname+'/'+file,'utf8')
function page(title,content,script) {
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title} · Kelvin</title><style>${read('style.css')}</style>
<header><strong>❄ Kelvin</strong> Customer operations <nav><a href="index.html">Inbox</a> <a href="playground.html">Playground</a></nav></header>
<main><h1>${title}</h1>${content}</main><script>${script}</script></html>`
}
function card(r) {
  const d=r.draft
  return `<details ${r.pile===1?'open':''}><summary><small>${r.id} · ${r.received.slice(11,16)}</small>
  <b>${esc(r.subject)}</b> ${r.ticket||''}
  ${d?'<mark>Draft'+(d.followUp?' · follow up':'')+'</mark>':''}
  <div>${r.winning} · ${esc(r.triggerWords.join(', '))} ${r.reason?' — '+r.reason:''}</div></summary>
  <p>${esc(r.body)}</p>
  ${r.matches.slice(1).map(m=>'<div>Also matched '+piles[m.pile]+' · '+esc(m.words.join(', '))+'</div>').join('')}
  ${d?`<aside><b>Draft for review</b><p>${esc(d.body)}</p>
  ${d.checks.map(c=>'<label><input type="checkbox"> '+c+'</label>').join('')}</aside>`:''}</details>`
}
const groups=piles.map((name,i)=>{
  if (!i) return ''
  const group=rows.filter(r=>r.pile===i)
  return `<section id="p${i}"><h2>0${i} &nbsp; ${name} <small>${group.length}</small></h2>${group.map(card).join('') || 'No messages'}</section>`
})
save('index.html',page(demo?'Kelvin filter demo':'Priority inbox',`
<p>11 December 2026 · IST &nbsp; / &nbsp; ${rows.length} messages &nbsp; / &nbsp; ${rows.filter(r=>r.draft).length} drafts for review</p>
<aside>Proposed order · Awaiting client approval. Nothing is sent. Checks reset on reload.</aside>
<p>${demo?'Demo only. Use made-up emails. Nothing is saved or sent.':'Friday’s inbox was described as Thursday’s. The 07:00 export includes closed tickets. Verify details before replying.'}</p>
<button id="toggle">Expand all</button> <a href="#p6">Visit status ↓</a>
${groups.join('')}`,`
document.querySelector('#toggle').onclick=function(){
  const expand=this.textContent==='Expand all'
  document.querySelectorAll('details').forEach(el=>el.open=expand)
  this.textContent=expand?'Collapse all':'Expand all'
}`))
save('playground.html',page(demo?'Try the filters':'Rule playground',`
<aside>Demo only. Don't paste real customer emails.</aside>
<form autocomplete="off"><label>Your email<textarea rows="3">When will my technician arrive?</textarea></label>
<label>Example ticket<select><option value="">No ticket</option><option>Scheduled today</option><option>Scheduled later</option></select></label>
<aside id="result" aria-live="polite"></aside>
<h2>Example queue</h2><ol></ol>
<h2>Filter words</h2>Separate phrases with commas. Safety words are locked.
<div id="fields"></div><button type="reset">Reset</button></form>
<p>Ticket facts and dates are invented. Nothing is saved or sent.</p>`,
read('sorter.js')+'\nconst defaults='+JSON.stringify(rules).replaceAll('<','\\u003c')+';\n'+read('playground.js')))
if (demo) console.log(outputRoot)
