Object.assign(paths,{Home:'M3 10l9-7 9 7v11h-7v-7h-4v7H3Z',chat:'M3 4h18v13H8l-5 4Z',sun:'M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',flow:'M3 3h8v8H3zM13 13h8v8h-8zM7 11v6h6',arrow:'M4 12h16m-7-7 7 7-7 7',bot:'M4 7h16v13H4zM12 3v4m-3 5v2m6-2v2M1 12h3m16 0h3'})
const brand=()=>btn('<span class="mark"><svg width="30" height="30" viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M24 5H11L4 12v8l7 7h13" stroke="#599eff" stroke-width="3" stroke-linejoin="round"/><path d="M12 16h6l5-5h5" stroke="#c8e0ff" stroke-width="2.4"/><g fill="#81b6ff"><circle cx="25" cy="5" r="3"/><circle cx="25" cy="27" r="3"/><circle cx="12" cy="16" r="3"/></g></svg></span>Circuit Lab',"go('Home')",'plain brand')
const localStatus=()=>'<div class="flex"><span class="local">Local demo</span>'+themeControl()+'</div>'
function landing(){
 topbar.innerHTML=brand()+'<nav>'+['Home','Projects','Design Studio'].map(k=>btn(k,"go('"+k+"')",k==='Home'?'on':'',k)).join('')+'</nav>'+localStatus()
 const examples=[
  ['chip','Two-stage op-amp','Set gain, bandwidth and power targets for a 1.8 V amplifier in 180 nm CMOS.',0],
  ['flow','Differential CTLE','Review a gpdk045 equalizer with switchable peaking and common-mode feedback.',3],
  ['Design Studio','Gain optimisation','Investigate a missed gain target and compare two design revisions.',1]
 ]
 app.innerHTML=`<section class="hero">
 <div><div class="eyebrow">ANALOG IC DESIGN</div>
 <h1>Circuit design<br>workspace</h1>
 <p>Define circuit requirements, inspect the schematic and compare simulation results across revisions.</p>
 <div class="chatStart flex wrap"><button class="primary" onclick="location.assign('chat.html')">${i('chat',18)} ${sessionStorage.viraThread?'Continue chat':'Start chat'}</button>
 ${btn('Resume design '+i('arrow',16),"go('Design Studio')")}</div></div>
 ${chipFlow()}
 </section>
 <div class="row"><h2>Design examples</h2>${btn('Workflow guide '+i('arrow',16),'example(2)','link')}</div>
 <div class="examples">${examples.map(([k,title,desc,j])=>btn('<div class="row">'+i(k,23)+i('arrow',17)+'</div><h3>'+title+'</h3><p>'+desc+'</p>','example('+j+')','tile')).join('')}</div>
 <footer class="row"><span>Projects saved in this browser</span><span>Scripted assistant · Illustrative simulation data</span></footer>`
}
function example(j){
if(j===3)location.assign('chat.html?example=ctle')
if(j===0)location.assign('chat.html?example=opamp')
if(j===1){p=seed();p.name='Gain check · Example';projects.unshift(p);save();go('Simulation')}
if(j===2)popup('How the agents work together','<h3>1 · Define the circuit</h3><p>The Copilot collects your brief. Confirm the targets and review the architecture proposal.</p><h3>2 · Inspect the schematic</h3><p>The design agent prepares the schematic and netlist. Select a transistor to change its width.</p><h3>3 · Review and optimise</h3><p>Compare sample results with your targets. Approve a change to create a revision, then compare the two runs.</p>'+btn('Open Design Studio',"go(\'Design Studio\')",'primary'))
}
function parseDesign(text){
 const num='(\\d*\\.?\\d+)\\s*'
 function read(pattern){let m=text.match(new RegExp(pattern,'i'));return m&&Number(m[1])>0&&Number.isFinite(+m[1])?+m[1]:null}
 const value=unit=>read(num+unit+'\\b')
 const cap='(?:cc\\b|miller(?: compensation)? capacitor|compensation capacitance|compensation capacitor)'
 const named=(label,unit)=>read(label+'[^0-9,;\\n]{0,25}'+num+unit+'\\b')||read(num+unit+'\\s+'+label)
 const cc=named(cap,'pf')
 const load=named('(?:cl\\b|load(?: capacitance)?)','pf')||(!cc?value('pf'):null)
 const spec=[value('v'),load,value('db'),value('mhz'),read(num+'(?:°|deg)'),value('mw')]
 const sizes=Array.from({length:7},(_,j)=>named('\\bM'+(j+1)+'\\b','[µμu]m'))
 const length=named('(?:channel length|length|\\bL\\b)','[µμu]m')
 return {spec,sizes,length,cc}
}
function compose(d){
 const [supply,load,gain,bw,phase,power]=d.spec
 return `Design a two-stage op-amp in 180 nm CMOS with a ${supply} V supply. Use a load capacitor CL of ${load} pF and a Miller capacitor Cc of ${d.cc} pF.

Target at least ${gain} dB DC gain, ${bw} MHz unity-gain bandwidth and ${phase}° phase margin. Limit power to ${power} mW.

Set the channel length to ${d.length||0.5} µm for all transistors. Use these widths:
Input pair (NMOS) — M1 = ${d.sizes[0]} µm, M2 = ${d.sizes[1]} µm.
Current mirror (PMOS) — M3 = ${d.sizes[2]} µm, M4 = ${d.sizes[3]} µm.
Tail current source (NMOS) — M5 = ${d.sizes[4]} µm.
Output stage — M6 (PMOS) = ${d.sizes[5]} µm, M7 (NMOS) = ${d.sizes[6]} µm.`
}
function reviewBrief(){
 const str=sessionStorage.viraBrief
 if(!str){location.replace('./');return}
 topbar.innerHTML=brand()+localStatus()
 topbar.querySelector('.brand').onclick=()=>location.assign('./')
 if(isEqualizer(str))return eqReview(str)
 const parsed=sessionStorage.viraValues?JSON.parse(sessionStorage.viraValues):parseDesign(str),base=seed(),d={...base,spec:base.spec.map((v,j)=>parsed.spec[j]||v),sizes:base.sizes.map((v,j)=>parsed.sizes[j]||v),cc:parsed.cc||base.cc,length:parsed.length||0.5}
 const promptText=compose(d)
 app.innerHTML=`<a href="chat.html" class="back">← Back to chat</a>
 <h1>Review your design prompt</h1>
 <p class="muted">Edit the values directly in the prompt. Keep the component names and units so the studio can read them.</p>
 <section class="card promptCard">
 <div class="row"><label for="designText" class="eyebrow">CIRCUIT PROMPT</label><button class="link" id="resetPrompt">Reset prompt</button></div>
 <textarea id="designText" spellcheck="false" aria-describedby="feedback"></textarea>
 <div id="feedback" aria-live="polite"></div>
 <div class="row"><details><summary>Original brief</summary><p class="quote"></p></details>
 <button class="primary" id="continueDesign">Continue to Design Studio →</button></div>
 </section>`
 $('.quote').textContent=str
 const box=$('#designText'),feedback=$('#feedback')
 box.value=sessionStorage.viraDraft||promptText
 function check(){
  const design=parseDesign(box.value)
  const names=['supply','CL','gain','bandwidth','phase margin','power','Cc','channel length',...base.sizes.map((_,j)=>'M'+(j+1))]
  const values=x=>[...x.spec,x.cc,x.length,...x.sizes]
  const missing=names.filter((_,j)=>!values(design)[j])
  const defaults=names.filter((_,j)=>!values(parsed)[j]&&values(design)[j]===values(d)[j])
  if(!/180\s*nm\b/i.test(box.value))missing.push('180 nm process (fixed for this demo)')
  feedback.className=missing.length?'fail':'muted'
  feedback.textContent=missing.length?'Check the value and unit for '+missing.join(', ')+'.':defaults.length?'Demo defaults used for '+defaults.join(', ')+'.':'All component values and targets detected.'
  $('#continueDesign').disabled=!!missing.length
  return missing.length?null:design
 }
 box.oninput=()=>{sessionStorage.viraDraft=box.value;check()}
 $('#resetPrompt').onclick=()=>{box.value=promptText;box.oninput()}
 check()
 $('#continueDesign').onclick=()=>{
  const design=check();if(!design)return
  projects=JSON.parse(localStorage.viraDemo||'null')||projects
  p={...base,...design,name:'Two-stage op-amp '+(projects.length+1),originalBrief:str,brief:box.value,data:null,approved:false}
  projects.unshift(p);save();localStorage.viraCurrent='0'
  sessionStorage.removeItem('viraBrief');sessionStorage.removeItem('viraDraft');sessionStorage.removeItem('viraValues');sessionStorage.removeItem('viraThread')
  location.replace('./#studio')
 }
}

p=projects[Number(localStorage.viraCurrent)]||projects[0]
if($('#conversation'))chatPage()
else if($('.review'))reviewBrief()
else {
page=location.hash==='#studio'?'Design Studio':'Home'
if(page==='Design Studio')history.replaceState(null,'',location.pathname)
render()

}
