const piles = ['', 'Safety', 'Visit due today', 'Serious complaint', 'Act before a visit',
  'Needs a look', 'Visit status', 'Refunds, documents, installation', 'Vendors and sales']

function mask(text) {
  return text.replace(/\b(?:SR|KH)[ -]?\d+\b|\+?\d(?:[ ().-]*\d){9,}/gi,
    value => /^(SR|KH)/i.test(value) ? value : '[masked]')
}

function classify({id, received, subject, body}, tickets, rules) {
  subject = mask(subject)
  body = mask(body)
  const text = subject + ' ' + body
  const refs = [...new Set(Array.from(text.matchAll(/\bSR[ -]?(\d+)\b/gi), m=>'SR-'+m[1]))]
  const ticket = refs[0]
  const record = tickets.get(ticket)
  const day = received.slice(0,10)
  const hits = {}
  for (const [key, words] of Object.entries(rules)) {
    const found = words.filter(word => {
      const literal = word.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')
      return word && new RegExp('(?<!\\w)'+literal+'(?!\\w)','i').test(text)
    })
    if (found.length) hits[key] = found
  }
  const matches = []
  function add(pile, words) {
    if (words) matches.push({pile, words})
  }
  add(1,hits.safety)
  for (const ref of refs) {
    const t = tickets.get(ref)
    if (t?.status === 'scheduled' && t.visit_date === day) add(2,[ref, day])
  }
  add(3,hits.complaint)
  add(4,hits.action)
  if (refs.length > 1) add(5,['Multiple tickets'])
  const salesConflict = hits.sales && (ticket || /\bKH[ -]?\d+\b/i.test(text))
  if (salesConflict) add(5,['Sales with reference', ...hits.sales])
  if (hits.status && !hits.service) {
    if (record && !['unassigned','awaiting_part'].includes(record.status) &&
        !(record.status==='scheduled' && record.visit_date >= day && record.slot))
      add(5,['Check ticket',record.status])
    add(6,hits.status)
  }
  add(7,hits.service)
  if (!salesConflict) add(8,hits.sales)
  if (!matches.length) add(5,['No rule matched'])
  const {pile,words} = matches[0]
  return {id, received, subject, body, ticket, refs, pile, winning:piles[pile],
    triggerWords:words, matches, hits, draft:null}
}

const dateLabel = day => new Date(day).toLocaleDateString('en-GB',
  {day:'numeric', month:'long', timeZone:'UTC'})

function draft(t, hindi, stamp) {
  const hour = Number(stamp.slice(11,13))
  const time = (hour%12 || 12)+stamp.slice(13,16)+(hour<12?' am':' pm')+', '+dateLabel(stamp.slice(0,10))
  let body = hindi ? 'Namaste! '+time+' ke records ke hisaab se, ' : 'Hello! Our records as of '+time+' show that '
  const followUp = t.status !== 'scheduled'
  if (!followUp) {
    const slot = dateLabel(t.visit_date)+', '+t.slot
    body += hindi ? 'aapka visit '+slot+' ke liye scheduled hai.' : 'your visit is scheduled for '+slot+'.'
  } else {
    const part = t.status === 'awaiting_part'
    body += hindi ? (part?'part ka intezaar hai.':'abhi technician assign nahi hua hai.')+' Visit ki date abhi confirm nahi hai.'
      : (part?'a part is still pending.':'no technician has been assigned.')+' There is no confirmed visit date yet.'
  }
  return {body, followUp, checks:['Confirm the sender owns this ticket',"Check the ticket hasn't changed"]}
}

function sortInbox({inbox, open_tickets_export: snapshot}, rules) {
  const tickets = new Map(snapshot.tickets.map(t=>[t.ticket,t]))
  const rows = inbox.map(e=>classify(e,tickets,rules))
  const chronological = (a,b)=>Date.parse(a.received)-Date.parse(b.received)||a.id.localeCompare(b.id)
  rows.sort(chronological)
  const blocked = new Set(rows.filter(r=>r.pile<=4).flatMap(r=>r.refs))
  const first = new Map()
  for (const r of rows) {
    if (r.pile===2 && !first.has(r.ticket)) first.set(r.ticket,r)
    if (r.pile!==6) continue
    const t = tickets.get(r.ticket)
    if (!t) r.reason='look up ticket'
    else if (blocked.has(r.ticket)) r.reason='Higher priority email on this ticket'
    else r.draft=draft(t,r.hits.hinglish,snapshot.exported_at)
  }
  function key(r) {
    const day = tickets.get(r.ticket)?.visit_date
    return day ? day+r.ticket : '~'
  }
  return rows.sort((a,b)=>a.pile-b.pile ||
    (a.pile===2 && chronological(first.get(a.ticket),first.get(b.ticket))) ||
    (a.pile===6 && (key(a)<key(b)?-1:key(a)>key(b)?1:0)) || chronological(a,b))
}
if (typeof module !== 'undefined') module.exports={sortInbox,piles,mask}
