const form=document.querySelector('form')
const fields=document.querySelector('#fields')
for(const [key,words] of Object.entries(defaults)){
  const label=document.createElement('label')
  label.textContent=key
  const input=document.createElement('textarea')
  input.defaultValue=words.join(', ')
  input.name=key
  input.readOnly=key==='safety'
  label.append(input)
  fields.append(label)
}
function update(){
  const rules={...defaults}
  for(const field of fields.querySelectorAll('textarea:not([readonly])')){
    rules[field.name]=field.value.split(',').map(s=>mask(s.trim())).filter(Boolean)
  }
  const choice=form.querySelector('select').selectedIndex
  const day='2027-01-03'
  const ticket='SR-'+(80000+choice)
  const examples=['Smoke from oven','Please cancel','Refund required','Book a demo','Visit date?']
  const inbox=[form.querySelector('textarea').value,...examples].map((subject,i)=>({
    subject,id:'example'+i,body:!i && choice?ticket:'',received:day+'T10:0'+i+':00+05:30'
  }))
  const rows=sortInbox({inbox,open_tickets_export:{exported_at:day+'T07:00:00+05:30',
    tickets:choice?[{ticket,status:'scheduled',visit_date:choice===1?day:'2027-01-07',slot:'09:00-11:00'}]:[]}},rules)
  const index=rows.findIndex(r=>r.id===inbox[0].id)
  const r=rows[index]
  document.querySelector('#result').textContent='Position '+(index+1)+' of '+rows.length+' · Pile '+r.pile+' · '+r.winning+' · '+r.triggerWords.join(', ')
  document.querySelector('ol').replaceChildren(...rows.map((row,i)=>{
    const li=document.createElement('li')
    li.textContent=(i===index?'Your email':row.subject)+' — '+row.winning
    if(i===index) li.style.fontWeight='bold'
    return li
  }))
}
form.oninput=update
form.onreset=()=>setTimeout(update,0)
update()
