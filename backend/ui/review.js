const id=location.pathname.split('/')[2],home='/#'+encodeURIComponent(id)
$('back').href=home
let state,busy=false
const head=['전략 / 월 손익','30%','60%','100%','150%','손익분기','점수']
function line(v,label,pick=false){return [pick,esc(label),...v.rows.map(r=>money(r.profit_krw)),v.rows[2].break_even_customers==null?'산정 불가':num(v.rows[2].break_even_customers)+'명',num(v.score)]}
function describe(v){
 let o=v.option
 return '<div class="item"><h3>'+esc(o.name)+'</h3><p>'+esc(o.action)+'</p><p>초기비 '+money(o.startup)+'　·　단가 '+money(o.price)+' × '+num(o.customers)+'명　·　고정비 '+money(o.fixed.reduce((a,b)=>a+b.amount_krw,0))+'　·　고객당 변동비 '+money(o.unit)+'</p><small>'+esc(o.basis)+' / '+esc(o.tradeoff)+'</small>'+ (v.flags.length?'<p class="warn">'+esc(v.flags.join(' · '))+'</p>':'')+'</div>'
}
function comparison(r){
 let a=r.actual,html=''
 if(a)html+='<h3>'+esc(a.month)+' 실적과 당시 예측</h3>'+table(['항목','당시 예측','입력 실적','차이'],Object.entries({customers:'고객 수(명)',sales:'매출',fixed:'고정비',variable:'변동비 합계',profit:'손익'}).map(([k,v])=>[k==='profit',v,...[a.expected,a.actual,a.delta].map(x=>k==='customers'?num(x[k]):money(x[k]))]))+'<p>'+esc(a.drivers.join(' · '))+' '+esc(a.note)+'</p>'
 if(a)html+=statement(state.idea,a.actual,a.expected,a.month)
 html+=table(head,[line(r.before,a?'실적 반영 기준':'수정 전'),line(r.final,'검토 결과',true)])
 html+=r.rounds.map((x,i)=>'<div class="item"><b>검토 '+(i+1)+'</b>　'+esc(x.audit.concern)+' '+esc(x.audit.request)+(x.audit.decision==='revise'?'<p>'+esc(x.after.option.action)+' '+esc(x.reason)+'</p><b>'+esc(x.verdict)+'</b> · 기본 손익 '+money(x.after.rows[2].profit_krw)+' · 보수 손익 '+money(x.after.rows[1].profit_krw):'')+'</div>').join('')
 return html+describe(r.final)
}
function render(){
 const s=state,r=s.review,v=s.pending?r.final:s.approved,row=v.rows[2],first=s.version===1
 $('mode').textContent=s.demo?'무료 시연':'실제 API'
 let html='<div class="eyebrow">'+(first?'04　/　재무 검토':s.pending?'실적 반영 · 재검토':'운영 기록')+'</div><h1>'+esc(s.idea)+'</h1><p>초기 자금 '+money(s.budget)+'　·　'+(s.demo?'가상 수치로 계산한 시연입니다.':'모든 예측은 검증할 가정입니다.')+'</p>'
 html+=card(s.pending?'검토 결과 요약':'현재 승인한 기준',metrics([['월 매출',money(row.revenue_krw)],['월 비용',money(row.cost_krw)],['월 손익',money(row.profit_krw)],['손익분기',row.break_even_customers==null?'산정 불가':num(row.break_even_customers)+'명']])+
 '<b>'+esc(v.option.name)+'</b> · '+esc(v.option.action)+(!v.eligible?'<p class="warn">실행 조건 미충족 또는 자금 미확인 · 승인해도 비교 기준으로만 저장됩니다.</p>':'')+
 (s.pending?'<p class="hint">'+(first?'아래에서 손익과 근거를 확인하고 계획을 선택하세요. 승인 후 마케팅과 보고서가 자동으로 이어집니다.':'승인하면 다음 달의 비교 기준이 바뀝니다. 최초 보고서는 보존됩니다.')+'</p>':'<p><a class="btn primary" href="'+home+'">보고서와 진행 상태 열기　→</a></p>'))
 if(first)html+=card('처음 비교한 세 가지 전략',table(head,s.options.map(x=>line(x,x.option.name,x.option.name===s.selected.option.name)))+'<p>추천 후보 · <b>'+esc(s.selected.option.name)+'</b></p><small>열의 비율은 목표 고객 달성률입니다. 초기비는 월 손익에서 제외합니다.</small><details><summary>선정 기준과 가정</summary><p>수익성 30 · 적자 방어 25 · 손익분기 15 · 초기 자금 15 · 경쟁력 10 · 성장성 5. 점수는 성공 확률이 아닙니다.</p>'+s.options.map(describe).join('')+'</details>')
 if(s.pending)html+=card('수정 전후 비교',comparison(r)+'<details><summary>수정 전 기준 자세히 보기</summary>'+describe(r.before)+'</details>')
 html+=statement(s.idea,row,s.pending?r.before.rows[2]:null)
 html+=card('비용 근거','<p class="sub">추가 검색 결과는 비교용입니다. 시연과 승인안의 금액은 바뀌지 않습니다.</p><button id="lookup">+ 비용 추가 검색 (유료)</button><p role="status" id="lookupStatus"></p>'+costEvidence(withCosts({market_findings:s.facts,sources:s.sources},s.extra_costs),s.idea,s.demo)+(s.initial_cost_notes?.length?'<details><summary>초기 비용 산정 근거 · 승인 금액과 다를 수 있습니다</summary>'+lines(s.initial_cost_notes)+'</details>':'')+'<small>실제 계약 금액과 단가는 거래처에 확인하세요.</small>')
 if(s.pending){
  html+=card('다음 단계에 사용할 계획','<div class="tools"><button class="primary" data-choice="final">검토 결과 승인 · '+won(r.final.rows[2].profit_krw)+'</button><button data-choice="before">수정 전 기준 선택 · '+won(r.before.rows[2].profit_krw)+'</button>'+(s.approved?'<button data-choice="keep">기존 승인안 유지</button>':'')+'</div><small>금액은 예상 월 손익입니다. 승인해도 광고비가 집행되지 않습니다.</small>')
 }else{
  html+=card(s.demo?'가상 월 실적 입력':'월 실적 입력','<p>최근 최대 3개 월별 기록을 반영합니다. 저장 후 수정할 수 없으니 월과 금액을 확인하세요.</p><form id="actual"><div class="split"><label>대상 월<input name="month" type="month" required></label>'+['유료 고객 수 (명)','매출 (원)','고정비 (원)','변동비 합계 (원)'].map((x,i)=>'<label>'+x+'<input name="'+['customers','sales','fixed','variable'][i]+'" type="number" min="0" required value="'+(s.demo?[40,400000,400000,200000][i]:'')+'"></label>').join('')+'<label>상황 메모 (선택)<input name="note" maxlength="500"></label></div><p class="hint" id="net"></p>'+(s.demo?'':'<p>입력한 실적과 메모가 외부 모델로 전송되며 비용이 발생합니다.</p>')+'<button class="primary">실적 저장 및 재검토</button></form>')
 }
 html+=card('검토 이력',s.history.slice().reverse().map(x=>'<details><summary>버전 '+x.version+'　'+(x.kind==='approve'?'승인한 계획':x.kind==='actual'?esc(x.body.actual.month)+' 실적 검토':'최초 검토')+'　'+esc(x.created)+' UTC</summary>'+(x.kind==='approve'?describe(x.body.approved):comparison(x.body))+'</details>').join('')+(s.export?'<button id="export">승인 결과 JSON 저장</button>':''))
 $('view').innerHTML=html
 for(let b of $('view').querySelectorAll('[data-choice]'))b.onclick=()=>act({op:'approve',choice:b.dataset.choice})
 if($('export'))$('export').onclick=()=>saveFile((s.demo?'DEMO_':'')+id+'_'+s.version+'.json',JSON.stringify(s.export,null,2),'application/json')
 $('lookup').onclick=async()=>{
  if(busy||!confirm('사업 주제를 Tavily와 OpenAI에 전송합니다. 검색 2회와 GPT-4o mini 검토 최대 2회에 API 비용이 발생할 수 있습니다. 비용 근거만 추가할까요?'))return
  busy=true
  document.querySelectorAll('button').forEach(b=>b.disabled=true)
  $('lookupStatus').textContent='고정비와 변동비 원문을 확인하고 있습니다…'
  try{
   const result=await api(location.pathname+'/cost-search',{confirm_paid:true},sessionHeaders)
   const extra=await api('/projects/'+id+'/cost-sources')
   const inputs=$('actual')?Object.fromEntries(new FormData($('actual'))):null
   state.extra_costs=extra
   render()
   if(inputs){for(const [k,v] of Object.entries(inputs))$('actual').elements[k].value=v;$('actual').oninput()}
   $('lookupStatus').textContent=result.message
  }catch(e){$('lookupStatus').textContent=e.message}
  finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false)}
 }
 let form=$('actual')
 if(form){
  for(const k of ["sales","fixed","variable"])bindAmount(form.elements[k])
  form.oninput=()=>{let a=Object.fromEntries(new FormData(form));$('net').textContent='입력한 월 손익　'+won(asAmount(a.sales)-asAmount(a.fixed)-asAmount(a.variable))}
  form.oninput()
  form.onsubmit=e=>{e.preventDefault();let a=Object.fromEntries(new FormData(form));for(let k of ['customers','sales','fixed','variable'])a[k]=asAmount(a[k]);act({op:'actual',actual:a})}
 }
}
async function act(body){
 if(busy)return
 busy=true;error('')
 let old=state?.version
 document.querySelectorAll('button').forEach(b=>b.disabled=true)
 try{
  if(body.op==='actual')$('net').textContent='실적을 검토하고 있습니다. 창을 닫지 마세요.'
  state=await api(location.pathname+'/api',{...body,version:old},sessionHeaders)
  if(old===1&&body.op==='approve'){location.replace(home);return}
  render();scrollTo(0,0)
 }catch(e){error(e);if($('actual'))$('actual').oninput()}
 finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false)}
}
act({op:'get'})

