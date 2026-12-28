function chatPage(){
 document.body.classList.add('chatPage')
 topbar.innerHTML=brand()+'<div class="flex">'+btn('New chat','clearThread()','plain','chat')+themeControl()+'</div>'
 topbar.querySelector('.brand').onclick=()=>location.assign('./')
 app.innerHTML=`<div class="threadTitle row"><div><a href="./" class="back">← Home</a><h1>Design chat</h1></div><span class="sub">Analog IC design</span></div>
 <section id="dialogue" role="log" aria-label="Circuit conversation"></section>
 <div class="chatDock"><div id="actions" class="row"></div>
 <form class="in flex" id="write"><textarea id="message" placeholder="Describe your circuit or change a value…" aria-label="Message design assistant" rows="2" maxlength="3000" required></textarea><button aria-label="Send message" class="circle primary">${i('send')}</button></form>
 <div class="row sub"><span>Scripted demo · Check values before simulation</span><span>Shift + Enter for a new line</span></div></div>`
 const thread=JSON.parse(sessionStorage.viraThread||'[]')
 const box=$('#message'),log=$('#dialogue')
 const example='Design a two-stage op-amp with a 1.8 V supply, 2 pF load, 60 dB gain, 10 MHz bandwidth, 60° phase margin and 1 mW maximum power.'
 function draw(){
  const values={spec:Array(6).fill(null),sizes:Array(7).fill(null),cc:null,length:null}
  const names=['Supply','Load CL','DC gain','Bandwidth','Phase margin','Power limit','Cc','Channel length',...seed().sizes.map((_,j)=>'M'+(j+1))]
  const suffix=['V','pF','dB','MHz','°','mW','pF',...Array(8).fill('µm')]
  const flat=d=>[...d.spec,d.cc,d.length,...d.sizes]
  const fmt=(v,j)=>names[j]+' '+v+' '+suffix[j]
  const reply=msg=>'<article><span class="mark">'+i('spark')+'</span><div><b>Circuit Lab</b><p>'+esc(msg)+'</p></div></article>'
  let html=reply('What would you like to design? Describe your op-amp or differential CTLE. Include the process, operating point and verification goals.')
  let transcript=''
  for(const msg of thread){
   if(isEqualizer(msg)&&/gpdk/i.test(msg))transcript=''
   transcript+=msg+'\n'
   html+='<article class="mine"><p>'+esc(msg)+'</p></article>'
   if(isEqualizer(transcript)){html+=reply(eqAnswer(transcript));continue}
   const parsed=parseDesign(msg),changes=flat(parsed).map((v,j)=>v?fmt(v,j):'').filter(Boolean)
   for(const k of ['spec','sizes'])values[k]=values[k].map((v,j)=>parsed[k][j]??v)
   for(const k of ['cc','length'])if(parsed[k])values[k]=parsed[k]
   const next=values.spec.findIndex(v=>!v)
   const hint=['What supply voltage should I use? Try “1.8 V”.','What load should I use? Try “CL = 2 pF”.','What gain do you need in dB?','What unity-gain bandwidth do you need in MHz?','What phase margin do you need in degrees?','What power limit do you need in mW?'][next]
   let answer=changes.length?'Updated '+changes.join(' · ')+'.\n'+(hint||'All six targets are set. Add transistor widths or a Miller capacitor value, or review the full prompt.'):'I couldn’t find a supported value. Include the unit, for example “gain 65 dB”, “M1 = 22 µm” or “Cc = 1.5 pF”.'
   if(!changes.length&&/summary|summari|targets|values/i.test(msg))answer=flat(values).map((v,j)=>v?fmt(v,j):'').filter(Boolean).join(' · ')||'No values yet. Start with a supply voltage or a gain target.'
   html+=reply(answer)
  }
  log.innerHTML=html
  const count=values.spec.filter(Boolean).length
  $('#actions').innerHTML=!thread.length?'<button id="sample" class="chip">Try an op-amp example</button>':'<small>'+count+' of 6 targets specified · Missing values use demo defaults</small><button id="reviewChat" class="link">Review design prompt →</button>'
  if(isEqualizer(transcript))$('#actions').innerHTML='<small>Differential CTLE · Architecture preview</small><button id="reviewChat" class="link">Review design prompt →</button>'
  if(!thread.length){
   $('#actions').insertAdjacentHTML('beforeend','<button id="eqSample" class="chip">Try a CTLE example</button>')
   $('#eqSample').onclick=()=>{box.value=ctleExample;box.focus()}
  }
  if($('#sample'))$('#sample').onclick=()=>{box.value=example;box.focus()}
  if($('#reviewChat'))$('#reviewChat').onclick=()=>{
   let brief=transcript.trim()
   if(sessionStorage.viraBrief!==brief)sessionStorage.removeItem('viraDraft')
   sessionStorage.viraBrief=brief;sessionStorage.viraValues=JSON.stringify(values)
   location.assign('requirements.html')
  }
  log.scrollTop=log.scrollHeight
 }
 box.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('#write').requestSubmit()}}
 $('#write').onsubmit=e=>{e.preventDefault();if(!box.value.trim())return;thread.push(box.value.trim());sessionStorage.viraThread=JSON.stringify(thread);box.value='';draw();box.focus()}
 draw()
 if(location.search==='?example=ctle'){box.value=ctleExample;history.replaceState(null,'',location.pathname)}
 if(location.search==='?example=opamp'){box.value=example;history.replaceState(null,'',location.pathname)}
 box.focus()
}
function clearThread(){
 if(sessionStorage.viraThread&&!confirm('Start a new chat and clear this conversation?'))return
 for(const k of ['viraThread','viraBrief','viraValues','viraDraft'])sessionStorage.removeItem(k)
 chatPage()
}
