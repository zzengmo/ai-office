const steps={discover:'아이디어',research:'시장조사',strategy:'사업 전략',finance:'재무 검토',marketing:'마케팅',report:'최종 보고서'}
const statuses={discovering:'탐색 중',awaiting_confirmation:'후보 선택',queued:'대기 중',running:'분석 중',failed:'진행 중단',completed:'보고서 완료'}
let demo=true,selected=null,news=[],epoch=0,key='',timer,loadedNews=false,cache={},source=null,last='',tab='report'
const path=()=>'/projects/'+key
const review=()=>'/review/'+key
async function headlines(){
 try{
  let d=await api('/news');news=d.items
  if(!news.length)throw Error('뉴스를 가져오지 못했어요.')
  $('newsTime').textContent=new Date(d.fetched_at).toLocaleTimeString('ko-KR',{hour:'2-digit',minute:'2-digit'})+' 수집'
  $('news').innerHTML=news.map((n,i)=>'<article class="card tile"><div class="row"><span class="pill">'+esc(n.theme)+'</span><small>'+esc(n.publisher)+' · '+esc(day(n.date))+'</small></div><h3>'+esc(n.title)+'</h3><p>아이디어 · '+esc(n.idea)+'</p><div class="row">'+link(n.url,'기사 원문')+'<button data-use="'+i+'">이 주제로 시작</button></div></article>').join('')
  for(let b of $('news').querySelectorAll('button'))b.onclick=()=>{
   selected=news[b.dataset.use]
   $('prompt').value=selected.idea
   $('picked').hidden=false;$('picked').innerHTML='<small class="sub">연결 기사 · '+esc(selected.publisher)+' / '+esc(selected.title)+'</small> <button id="detach" type="button">기사 연결 해제</button>'
   $('detach').onclick=()=>{selected=null;$('picked').hidden=true;$('prompt').focus()}
   $('prompt').focus();$('start').scrollIntoView({block:'center'})
  }
 }catch(e){$('news').innerHTML='<p class="card">뉴스를 불러올 수 없습니다. 위에 직접 입력하거나 잠시 후 다시 시도하세요. <button id="retryNews">다시 불러오기</button></p>';$('retryNews').onclick=headlines}
}
async function historyList(){
 let data=(await api('/projects')).projects
 $('saved').innerHTML=data.map(v=>'<div class="row item"><div><small>'+esc(day(v.created_at))+' · '+esc(statuses[v.status])+'</small><br><strong>'+esc(v.selected_idea||v.prompt)+'</strong></div><a class="btn" href="#'+encodeURIComponent(v.project_id)+'">'+(v.status==='completed'?'보고서 열기':'이어보기')+'</a></div>').join('')||'처음 만든 프로젝트가 여기에 저장됩니다.'
}
$('reload').onclick=()=>historyList().catch(error)
$('start').onsubmit=async e=>{
 e.preventDefault();error('')
 let q=$('prompt').value.trim()
 if(!q){$('prompt').focus();return error('사업 주제를 입력해 주세요.')}
 $('begin').disabled=true
 try{
  let models=Object.fromEntries(['research','strategy','finance','marketing'].map(k=>[k,{model_id:$('model').value,reasoning_effort:null}]))
  let v=await api('/projects',{prompt:q,models,news_id:selected?.id})
  location.hash=v.project_id
 }catch(e){error(e)}finally{$('begin').disabled=false}
}
async function route(){
 const n=++epoch;clearTimeout(timer);last='';tab='report';cache={};source=null;error('')
 key=location.hash.slice(1)
 let home=!key||key==='history'
 $('home').hidden=!home;$('project').hidden=home
 if(home){
  if(!loadedNews){loadedNews=true;headlines()}
  await historyList();if(n===epoch&&key==='history')$('history').scrollIntoView()
  return
 }
 if(!/^[a-f0-9-]{36}$/i.test(key))return error('잘못된 프로젝트 주소입니다.')
 scrollTo(0,0);$('panel').replaceChildren();$('intro').replaceChildren();$('status').innerHTML='<div class="wait"></div>'
 let base=path(),[originData,list]=await Promise.all([api(base+'/news'),api('/projects?limit=100')]);if(n!==epoch)return
 source=originData.item;let p=list.projects.find(v=>v.project_id===key)
 $('intro').innerHTML='<div class="eyebrow">프로젝트　/　'+esc(key.slice(0,8))+'</div><h1 id="name">'+esc(p?.selected_idea||p?.prompt||'사업계획서')+'</h1>'+origin(source)
 await poll(n)
}
async function poll(n){
 if(n!==epoch)return
 let base=path(),s=await api(base+'/status')
 if(n!==epoch)return
 let state=s.review_required?'review':s.status
 $('status').innerHTML='<div class="flow">'+Object.entries(steps).map(([k,title],i)=>{
  let row=s.tasks.find(t=>t.task_key===k),cls=row?.status==='completed'?'done':row?.status==='running'?'now':''
  if(state==='review'&&k==='finance')cls='now'
  return '<div class="'+cls+'"><b>0'+(i+1)+'　'+(cls==='done'?'완료':cls==='now'?'진행 중':'')+'</b>'+title+'</div>'
 }).join('')+'</div>'
 if(state!==last){
  last=state
  if(state==='awaiting_confirmation'){
   let d=(await api(base+'/results/discover')).data;if(n!==epoch)return
   choose(d)
  }else if(state==='failed'){
   $('panel').innerHTML=card('분석을 마치지 못했어요','<p class="warn">'+esc(s.tasks.find(t=>t.error)?.error||'분석 오류')+'</p><a href="/" class="btn">새 프로젝트 시작</a>')
  }else if(state==='review'||state==='completed'){
   let entries=await Promise.all(s.tasks.filter(t=>t.status==='completed').map(t=>api(base+'/results/'+t.task_key)))
   if(n!==epoch)return
   const extra=await api(base+'/cost-sources').catch(()=>null)
   if(n!==epoch)return
   cache=Object.fromEntries(entries.map(v=>[v.task_key,v.data]))
   cache.research=withCosts(cache.research,extra)
   $('name').textContent=cache.research.business_name
   tab=state==='review'?'finance':'report';render()
  }else{
   $('panel').innerHTML=card(state==='discovering'?'아이디어 후보를 찾고 있어요':'분석을 진행하고 있어요','<div class="wait"></div><p id="activity"></p><small>서버가 켜져 있으면 창을 닫아도 계속됩니다. 프로젝트 목록에서 이어볼 수 있어요.</small>')
  }
 }
 let doing=s.tasks.find(x=>x.status==='running')?.task_key
 if($('activity'))$('activity').textContent=demo?'시연 데이터로 결과를 준비하고 있습니다.':({discover:'주제와 관련된 원문을 대조하고 후보를 정리합니다.',research:'시장의 근거를 확인하고 빠진 비용·광고 자료를 추가로 찾습니다. 여러 분 걸릴 수 있습니다.',strategy:'고객과 경쟁 자료를 토대로 전략을 정리합니다.',finance:'목표 고객 달성률별 손익과 위험을 비교합니다.',marketing:'홍보비 한도 안에서 채널과 캠페인을 검토합니다.',report:'승인된 수치와 출처를 모아 보고서를 작성합니다.'}[doing]||'다음 단계로 넘어가고 있습니다.')
 if(['queued','running','discovering','review'].includes(state))timer=setTimeout(()=>poll(n).catch(error),1800)
}
function choose(d){
 let opts=d.candidates,idx=0,drafts=opts.map(o=>[o.title,o.target_customer])
 $('panel').innerHTML=card('사업 주제와 고객을 확정하세요','<div class="grid">'+opts.map((o,i)=>'<div class="card tile" id="opt'+i+'"><h3>'+esc(o.title)+'</h3><p>'+esc(o.problem)+'</p><small>'+esc(o.reason)+'</small>'+sources(o.source_ids,d.sources)+'<button data-index="'+i+'">선택</button></div>').join('')+'</div>'+notes(d)+'<form id="confirm"><label>사업 주제<input id="idea" required maxlength="300"></label><div class="split"><label>대상 고객<input id="target" maxlength="300" placeholder="선택 입력"></label><label>초기 자금 (원)<input id="cash" type="number" min="0" max="9007199254740991" placeholder="미정이면 비워 두세요"></label></div><p class="hint">'+(demo?'무료 시연은 업종 공통 가상 수치를 사용합니다.':'주제와 고객을 외부 API에 전달합니다. 재무·마케팅 근거가 부족하면 최대 4건을 추가 검색하며 비용이 발생합니다.')+'</p><button class="primary">확정하고 시장조사 시작　→</button></form>')
 const pick=i=>{
  idx=i;[$('idea').value,$('target').value]=drafts[i]
  opts.forEach((_,j)=>{let el=$('opt'+j);el.classList.toggle('selected',j===i);let b=el.querySelector('button');b.textContent=j===i?'선택됨':'이 후보 선택';b.setAttribute('aria-pressed',j===i)})
 }
 for(let b of $('panel').querySelectorAll('[data-index]'))b.onclick=()=>{drafts[idx]=[$('idea').value,$('target').value];pick(+b.dataset.index)}
 pick(0)
 bindAmount($('cash'))
 $('confirm').onsubmit=async e=>{
  e.preventDefault();let v=$('idea').value.trim();if(!v)return $('idea').focus()
  let b=e.target.querySelector('button');b.disabled=true;let n=epoch
  try{await api(path()+'/confirm',{candidate_id:opts[idx].candidate_id,selected_idea:v,target_customer:$('target').value.trim()||null,budget_krw:$('cash').value===''?null:asAmount($('cash').value)});if(n===epoch)await route()}catch(err){error(err);b.disabled=false}
 }
}
function finance(f){

 return metrics([['월 매출',money(f.revenue_krw)],['월 비용',money(f.cost_krw)],['월 손익',money(f.profit_krw)],['손익분기 고객',f.break_even_customers==null?'산정 불가':num(f.break_even_customers)+'명']])+
 '<p>월 단가 '+money(f.price_krw)+' × '+num(f.monthly_customers)+'명 · 고객당 변동비 '+money(f.variable_cost_per_customer_krw)+'</p>'+
 statement(cache.research.business_name,f)+
 '<h3>계산에 사용한 가정</h3>'+lines(f.assumptions)+notes(f)
}
function strategy(s){
 return '<h3>'+esc(s.value_proposition)+'</h3><p>'+esc(s.revenue_model)+'</p>'+lines(s.mvp_features)+'<div class="split">'+Object.entries({strengths:'강점',weaknesses:'약점',opportunities:'기회',threats:'위협'}).map(([k,v])=>card(v,lines(s.swot[k])||'미확인')).join('')+'</div><h3 class="sectionhead">위험과 대응</h3>'+s.risks.map(x=>'<p>'+esc(x.risk)+' → '+esc(x.mitigation)+'</p>').join('')+notes(s)
}
function marketing(m){
 return '<p>'+esc(m.persona)+'</p><h3>'+esc(m.brand_message)+'</h3><p>월 광고비 배정 합계 '+money(m.monthly_budget_krw)+'</p>'+m.channels.map(x=>'<div class="item"><b>'+esc(x.name)+' · '+won(x.budget_krw)+'</b><div class="bar"><i style="width:'+Math.min(100,x.budget_krw/Math.max(1,m.monthly_budget_krw)*100)+'%"></i></div><p>'+esc(x.plan)+'</p></div>').join('')+
 '<h3>캠페인</h3>'+m.campaigns.map(x=>'<p><b>'+esc(x.title)+'</b>　'+esc(x.content)+'</p>').join('')+'<h3>광고 문안</h3>'+lines(m.ad_copy)+'<h3>성과 목표 · 가정</h3>'+m.kpis.map(x=>'<p>'+esc(x.name)+' · '+esc(x.target)+' · '+esc(x.measurement)+'</p>').join('')+notes(m)
}
function render(){
 let {research:r,strategy:s,finance:f,marketing:m,report:p}=cache
 let pending=last==='review'
 let html='<div class="card row noprint"><div><b>'+(pending?'다음 단계 · 재무 계획 선택':'사업계획서 완성')+'</b><br><small>'+(pending?'시나리오를 비교하고 승인하면 마케팅과 보고서가 이어집니다.':'결과를 저장하거나 실제 운영 기록을 입력하세요.')+'</small></div><div class="tools"><a class="btn primary" href="'+review()+'">'+(pending?'비교하고 승인하기　→':'비용 검색 · 월별 실적과 이력')+'</a>'+(p?'<button id="html">HTML 저장</button><button id="md">MD 저장</button><button id="print">인쇄 / PDF</button>':'')+'</div></div>'
 html+='<nav>'+['report','research','strategy','finance','marketing','sources'].filter(k=>cache[k]||k==='sources').map(k=>'<button data-tab="'+k+'" class="'+(k===tab?'active':'')+'">'+(steps[k]||'전체 근거')+'</button>').join('')+'</nav>'
 html+='<p class="sub">'+(demo?'무료 시연 · 실제 시장조사 없이 공통 가상 수치로 계산했습니다.':'AI 제안과 재무 수치는 가정입니다. 원문 대조 항목은 출처와 문맥을 직접 확인하세요.')+'</p>'
 if(tab==='report'){
  html+=card('사업 개요','<p>'+esc(r.problem)+'</p><p>'+esc(r.solution)+'</p><p>대상 고객 · '+esc(r.target_segments.join(', '))+'</p>'+metrics([['예상 월 손익',money(f.profit_krw)],['월 광고 예산',money(m.monthly_budget_krw)],['연결된 조사 원문',new Set(r.sources.map(x=>x.url)).size+'건']]))
  html+=card('시장과 경쟁',facts(r,['시장','경쟁'])+notes(r))
  html+=card('사업 전략',strategy(s))
  html+=card('승인한 재무 계획',finance(f)+costEvidence(r,r.business_name,demo))
  html+=card('마케팅 실행안',marketing(m)+facts(r,['채널','광고비']))
  html+='<div class="noprint">'+card('보고서 원문','<details><summary>저장된 전체 문서 읽기</summary><div class="body">'+esc(p.markdown)+'</div></details>')+'</div>'
 }else if(tab==='research')html+=card('고객 문제와 해결 가설',lines([r.problem,r.solution,...r.target_segments])+notes(r))
 else if(tab==='strategy')html+=card('전략과 실행 가설',strategy(s))
 else if(tab==='finance')html+=card(pending?'검토 전 재무 초안':'승인한 재무 계획',finance(f))
 else if(tab==='marketing')html+=card('채널별 실행 계획',marketing(m))
 const kinds={finance:['고정비','변동비'],marketing:['채널','광고비']}
 if(tab!=='report')html+=card('판단 근거와 원문','<p class="sub">출처 번호를 확인하고 인용 문장과 원문을 비교하세요. 출처 수는 사업 성공 확률이 아닙니다.</p>'+(tab==='finance'?costEvidence(r,r.business_name,demo):facts(r,kinds[tab])))
 if(tab==='sources'){
  html+=card('조사 범위와 한계',lines(r.limitations))
  let d=cache.discover
  html+=card('후보 탐색 당시 자료',sources(d.sources.map(x=>x.source_id),d.sources)||'연결된 자료 없음')
 }
 $('panel').innerHTML=html
 for(let b of $('panel').querySelectorAll('[data-tab]'))b.onclick=()=>{tab=b.dataset.tab;render()}
 if(p){$('html').onclick=()=>exportReport().catch(error);$('md').onclick=()=>saveFile('AI_OFFICE_'+key.slice(0,8)+'.md',p.markdown,'text/markdown');$('print').onclick=()=>window.print()}
}
async function exportReport(){
 const current=key
 const old=tab;tab='report';render()
 const copy=$('project').cloneNode(true)
 tab=old;render()
 for(let el of copy.querySelectorAll('nav,.noprint,button,.flow,.btn'))el.remove()
 for(let el of copy.querySelectorAll('details'))el.open=true
 const style=await fetch('/ui/office.css').then(r=>{if(!r.ok)throw Error('스타일을 불러오지 못했습니다.');return r.text()})
 const html='<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI OFFICE 사업계획서</title><style>'+style+'</style><body><main>'+copy.innerHTML+'</main></body></html>'
 saveFile('AI_OFFICE_'+current.slice(0,8)+'.html',html,'text/html')
}
async function init(){
 let cfg=await api('/models');demo=cfg.mode==='demo'
 $('mode').textContent=demo?'무료 시연':'실제 API'
 $('notice').textContent=demo?'가상 수치로 시연합니다. 실제 조사에는 START_LIVE.bat를 실행하세요.':'주제와 선택한 기사 제목을 외부 API로 보냅니다. 검색·모델 이용료가 발생합니다.'
 cfg.models.forEach(m=>$('model').add(new Option(m.label,m.model_id)));$('model').hidden=demo
 $('begin').disabled=false;window.onhashchange=()=>route().catch(error);await route()
}
init().catch(error)

