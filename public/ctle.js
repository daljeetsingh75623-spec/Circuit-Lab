const ctleExample=`Create a 2V I/O Differential CTLE in gpdk045 with sub-cells transmission gate and CMFB OTA, GBWP=100k
Architecture: PMOS input pair with resistive source degeneration and eqON-switchable degeneration caps for peaking, resistive output loads, and a CMFB loop regulating output common-mode to vCM
Key operating point: supply 1.1 V, common-mode 0.55 V
Verification: Schematic testbench with differential AC drive, plus an ADE Maestro setup running AC and transient tests`
function isEqualizer(s){return /\bCTLE\b|continuous[- ]time linear equalizer/i.test(s)}
function readEQ(s){
 const last=re=>[...s.matchAll(re)].at(-1)?.[1]
 const volt=label=>{
 let found=[...s.matchAll(new RegExp('(?:'+label+')\\b(?:\\s+(?:voltage|rating|to|of|is|at|=|:))*[ \\t:=]*(\\d*\\.?\\d+)\\s*V\\b','gi'))]
 return found.at(-1)?.[1]||last(new RegExp('(\\d*\\.?\\d+)\\s*V\\s*(?:'+label+')\\b','gi'))
 }
 const gb=[...s.matchAll(/\b(?:gbwp?|gain[- ]bandwidth product)\s*(?:is|of|to|=|:)?\s*(\d*\.?\d+)\s*([kmg]?)\s*(?:hz)?\b/gi)].at(-1)
 const resistance=last(/(?:rload|rl|output loads?|load resistance)\s*(?:of|is|to|=|:)?\s*(\d*\.?\d+\s*[km]?\s*(?:ohms?|Ω|k\b))/gi)
 return {process:last(/\b(gpdk\d+)\b/gi),io:volt('I\\s*\\/?\\s*O'),supply:volt('supply|VDD'),cm:volt('common[- ]mode|vCM'),gb:gb?gb[1]+' '+({'k':'k','m':'M','g':'G','':''}[gb[2].toLowerCase()])+'Hz':null,resistance}
}
function eqFields(d){return [['Process',d.process],['I/O rating',d.io&&d.io+' V'],['Supply',d.supply&&d.supply+' V'],['vCM',d.cm&&d.cm+' V'],['GBWP',d.gb],['Output load',d.resistance||'Resistive · TBD']]}
function eqSummary(d){return eqFields(d).map(([k,v])=>k+' '+(v||'unspecified')).join(' · ')}
function eqAnswer(text){
 const d=readEQ(text)
 const scope=text.split('\n').slice(1).filter(t=>/^(?:the )?(?:cmfb(?: ota)?|ctle(?: signal path)?)[. ]*$/i.test(t.trim())).at(-1)
 return 'Differential CTLE · '+eqSummary(d)+'\n\n'+
 (d.supply?'':'What is the supply voltage (VDD)? ')+
 (d.resistance?'':'The output resistors are unsized. You can leave them open for design review. ')+
 (scope?'GBWP scope recorded as '+scope+'.':d.gb&&!/gbwp?\s+(?:for|applies to)\s+(?:the )?(?:cmfb|ctle)/i.test(text)?'Does the '+d.gb+' GBWP target apply to the CMFB OTA or the CTLE signal path?':'Review the design prompt to continue.')
}
function eqReview(str){
 app.innerHTML=`<a href="chat.html" class="back">← Back to chat</a><h1>Review your CTLE prompt</h1>
 <p class="muted">Check the I/O rating, operating voltages and bandwidth target before continuing.</p>
 <section class="card promptCard"><div class="row"><label for="designText" class="eyebrow">DIFFERENTIAL CTLE</label><button class="link" id="resetPrompt">Reset prompt</button></div>
 <textarea id="designText" spellcheck="false"></textarea><div id="feedback" aria-live="polite"></div>
 <div class="row"><small>Architecture preview · No PDK connected</small><button class="primary" id="continueDesign">Continue to Design Studio →</button></div></section>`
 const box=$('#designText')
 box.value=sessionStorage.viraDraft||str
 function update(){
 const d=readEQ(box.value)
 $('#feedback').textContent=eqSummary(d)
 $('#continueDesign').disabled=!isEqualizer(box.value)
 if(!isEqualizer(box.value))$('#feedback').textContent='Keep CTLE in the prompt to use this preview.'
 }
 box.oninput=()=>{sessionStorage.viraDraft=box.value;update()}
 $('#resetPrompt').onclick=()=>{box.value=str;box.oninput()}
 update()
 $('#continueDesign').onclick=()=>{
 const brief=box.value.trim(),eq=readEQ(brief)
 p={name:'Differential CTLE',rev:1,eq,brief,approved:false}
 projects=JSON.parse(localStorage.viraDemo||'null')||projects
 projects.unshift(p);save();localStorage.viraCurrent='0'
 for(const k of ['viraThread','viraBrief','viraValues','viraDraft'])sessionStorage.removeItem(k)
 location.replace('./#studio')
 }
}
function eqEdit(){
 sessionStorage.viraThread=JSON.stringify([p.brief])
 sessionStorage.removeItem('viraDraft')
 location.assign('chat.html')
}
function eqTestPlan(){
 const d=p.eq
 return [
 ['Schematic testbench','Drive VIN+ and VIN− around '+(d.cm?d.cm+' V':'the input common-mode')+' with equal and opposite signals. Connect VDD to '+(d.supply?d.supply+' V':'the specified supply')+'. Set the CMFB reference to vCM. Check the DC operating point before AC analysis.'],
 ['AC · eqON off and on','Use AC magnitudes of 0.5 V with phases 0° and 180° for a normalized 1 V differential small-signal input. Plot 20 log₁₀ |(VOUT+ − VOUT−)/(VIN+ − VIN−)| versus frequency. Compare low-frequency gain, peak gain and peak frequency for both states.'],
 ['Transient · eqON off and on','Apply a balanced differential step within the input range. Compare differential output, overshoot and settling. Plot (VOUT+ + VOUT−)/2 against vCM. Set amplitude, edge time and duration before running.'],
 ['Before running Maestro','Confirm the GBWP measurement scope. Select validated device models and dimensions. Set the bias, degeneration network, resistive loads, sweep range and transient stimulus. Check terminal limits with the PDK.']
 ]
}
function eqExport(){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify({...p,testPlan:eqTestPlan(),status:'Proposal only. No PDK checks, Cadence cells or simulation results.'},null,2)],{type:'application/json'}))
 a.download='CTLE-design-brief.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1500)
}
function eqStudio(){
 const d=p.eq
 topbar.innerHTML=brand()+'<nav>'+['Projects','Design Studio','Simulation','Reports'].map(k=>btn(k,"go('"+k+"')",page===k?'active':'',k)).join('')+'</nav>'+localStatus()
 const test=page==='Simulation',report=page==='Reports'
 const architecture=`<div class="card"><div class="row"><h2>Proposed architecture</h2><small>Functional view</small></div>
 <div class="eqDiagram in"><svg viewBox="0 0 720 350" role="img" aria-label="Differential PMOS stage, degeneration network, output loads and common-mode feedback">
 <defs><marker id="arr" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0 0L6 3 0 6Z" fill="var(--wire)"/></marker></defs>
 <g fill="none" stroke="var(--wire)" stroke-width="2" marker-end="url(#arr)"><path d="M18 165H138"/><path d="M334 165H416"/><path d="M592 165H697"/><path d="M236 96V130"/><path d="M415 61H334"/><path d="M690 61H592"/><path d="M638 165V284H592"/><path d="M416 284H236V202"/><path d="M504 343V320"/></g>
 ${[[138,26,196,'Source degeneration','Rdeg ∥ switched Cdeg'],[416,26,176,'Transmission gate','eqON / eqON̅'],[138,130,196,'PMOS input pair','Differential stage'],[416,130,176,'Resistive loads','RL+ and RL−'],[416,249,176,'CMFB OTA','Sense average output']].map(([x,y,w,a,b])=>`<rect x="${x}" y="${y}" width="${w}" height="70" rx="14" stroke="var(--wire)" fill="var(--bg)"/><text x="${x+w/2}" y="${y+29}" font-weight="bold">${a}</text><text x="${x+w/2}" y="${y+51}" fill="var(--sub)">${b}</text>`).join('')}
 <text x="70" y="152">VIN±</text><text x="650" y="152">VOUT±</text><text x="649" y="48">eqON</text><text x="320" y="272">Bias control</text><text x="551" y="342">vCM</text></svg></div>
 <p class="muted">The transmission gate switches the degeneration capacitance for peaking. The CMFB OTA adjusts the bias to bring the average output voltage toward vCM.</p></div>`
 const brief='<section class="card"><h2>Design brief</h2><p class="eqBrief">'+esc(p.brief)+'</p></section>'
 const plan='<section class="card"><div class="row"><h2>ADE Maestro test plan</h2><small>Not run</small></div>'+eqTestPlan().map(([k,v])=>'<h3 style="margin:18px 0 4px">'+esc(k)+'</h3><p class="muted">'+esc(v)+'</p>').join('')+'</section>'
 app.innerHTML='<div class="row intro"><div><h1>Differential CTLE</h1><small>'+esc(d.process||'PDK pending')+' · Architecture preview</small></div>'+btn('Refine in chat','eqEdit()','','chat')+'</div><div class="grid"><div class="stack">'+(test?plan:report?brief+plan:architecture+brief)+'</div><aside class="card eqSide"><h2>Requirements</h2>'+eqFields(d).map(([k,v])=>'<div class="row"><small>'+k+'</small><b>'+esc(v||'Unspecified')+'</b></div>').join('')+'<div class="line"></div><p class="muted">No PDK or Cadence session is connected. Device sizing and verification are pending.</p>'+(!test?btn('View test plan',"go(\'Simulation\')",'wide primary','Simulation'):'')+btn('Export brief and test plan','eqExport()','wide','download')+'</aside></div>'
}
