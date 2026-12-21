const $=id=>document.getElementById(id)
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const num=x=>x==null?'미정':Number(x).toLocaleString('ko-KR')
const won=x=>x==null?'미정':num(x)+'원'
const money=x=>'<span class="'+(x<0?'loss':'')+'">'+won(x)+'</span>'
const safe=u=>{try{let x=new URL(u);return x.protocol==='https:'&&!x.username&&!x.password?esc(x.href):''}catch{return ''}}
function link(u,text){return safe(u)?'<a href="'+safe(u)+'" target="_blank" rel="noopener noreferrer">'+esc(text)+' ↗</a>':esc(text)}
function day(s){return s?new Date(s).toLocaleDateString('ko-KR',{year:'numeric',month:'short',day:'numeric',timeZone:'Asia/Seoul'}):''}
function error(e){$('error').textContent=e?.message||e||''}
async function api(path,body,headers={}){
 let r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json',...headers},body:JSON.stringify(body)}:{cache:'no-store'})
 let data=await r.json().catch(()=>({}));if(!r.ok)throw Error(data.error||(typeof data.detail==='string'?data.detail:'입력값이나 서버 연결을 확인해 주세요. (HTTP '+r.status+')'))
 return data
}
function metrics(rows){return '<div class="stats">'+rows.map(([a,b])=>'<div class="metric"><small>'+esc(a)+'</small><b>'+b+'</b></div>').join('')+'</div>'}
function lines(items){return (items||[]).map(x=>'<p>'+esc(x)+'</p>').join('')}
function notes(d){return d?.limitations?.length?'<details><summary>가정과 주의사항 ('+d.limitations.length+')</summary>'+lines(d.limitations)+'</details>':''}
function card(title,html){return '<section class="card"><h2>'+esc(title)+'</h2>'+html+'</section>'}
function sources(ids,docs){
 return (docs||[]).filter(s=>ids?.includes(s.source_id)).map(s=>'<div class="ref"><small>'+esc(s.source_id)+' · '+esc(day(s.retrieved_at))+' 조회</small><br>'+link(s.url,s.title)+'<blockquote>'+esc(s.evidence)+'</blockquote></div>').join('')
}
function facts(r,kinds){
 let rows=(r?.market_findings||[]).filter(f=>(!kinds||kinds.some(k=>f.claim.startsWith('['+k+']')))&&f.source_ids?.some(id=>r.sources?.some(s=>s.source_id===id&&safe(s.url))))
 if(!rows.length)return '<p class="warn">연결된 원문 근거가 없습니다. 수치와 제안은 검증 전 가정으로 보세요.</p>'
 return rows.map(f=>'<div class="item"><strong>'+esc(f.claim)+'</strong><details open><summary>인용 자료 '+f.source_ids.length+'건</summary>'+sources(f.source_ids,r.sources)+'</details></div>').join('')
}
function saveFile(name,body,type='text/plain'){
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([body],{type:type+';charset=utf-8'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
function table(header,rows){return '<div class="scroll"><table><thead><tr>'+header.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(([flag,...cells])=>'<tr class="'+(flag?'pick':'')+'">'+cells.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
function origin(x){return x?'<p class="hint">시작 기사 · '+esc(x.publisher)+' / '+esc(day(x.date))+'　'+link(x.url,x.title)+'<br><small>아이디어를 찾은 기사입니다. 사업성은 아래 조사 근거와 구분해 보세요.</small></p>':''}

const asAmount=value=>Number(value.replaceAll(',',''))
function bindAmount(input){
 input.type='text'
 input.inputMode='numeric'
 function reformat(){
  let raw=input.value, digits=raw.replaceAll(',','')
  if(raw&&(!/^\d+$/.test(digits)||!Number.isSafeInteger(Number(digits)))){
   input.setCustomValidity('0 이상의 정수를 입력하세요.')
   return
  }
  input.setCustomValidity('')
  if(!raw)return
  let offset=raw.slice(input.selectionStart).replaceAll(',','').length
  input.value=num(digits)
  let pos=input.value.length
  while(pos>0&&offset>0)if(input.value[--pos]!==',')offset--
  input.setSelectionRange(pos,pos)
 }
 input.addEventListener('input',reformat)
 reformat()
}
function statement(title,current,prior,month){
 function normalize(x){
  if(x.sales!=null)return x
  const fixed=x.fixed_costs.reduce((n,c)=>n+c.amount_krw,0)
  return {sales:x.revenue_krw,variable:x.cost_krw-fixed,fixed,profit:x.profit_krw}
 }
 const columns=(prior?[current,prior]:[current]).map(normalize)
 const rows=[]
 function row(label,read,bold=false){
  rows.push([bold,label,...columns.map(x=>{
   const n=read?.(x)
   return n==null?'미산정':'<span class="'+(n<0?'loss':'')+'">'+num(n)+'</span>'
  })])
 }
 row('Ⅰ. 매출액',x=>x.sales,true)
 row('Ⅱ. 매출원가',x=>x.variable)
 row('Ⅲ. 매출총손익',x=>x.sales-x.variable,true)
 row('Ⅳ. 판매비와관리비',x=>x.fixed)
 const costs=x=>(x?.fixed_costs||[]).reduce((map,c)=>map.set(c.name,(map.get(c.name)||0)+c.amount_krw),new Map())
 const [now,then]=[costs(current),costs(prior)]
 for(const name of new Set([...now.keys(),...then.keys()])){
  row('　'+esc(name==='marketing'?'광고선전비':name),x=>(x===columns[0]?now:then).get(name)??0)
 }
 row('Ⅴ. 영업손익',x=>x.profit,true)
 for(const label of ['Ⅵ. 영업외수익','Ⅶ. 영업외비용','Ⅷ. 법인세비용차감전손익','Ⅸ. 법인세비용','Ⅹ. 당기순손익'])row(label,null,label.startsWith('Ⅹ.'))
 return '<div class="statement"><h3>'+(month?'월별':'추정')+' 손익계산서</h3><p>'+esc(title)+' · '+esc(month||'기준 시나리오 1개월')+' · 단위 원</p>'+
 table(['계정과목',month?'입력 실적':prior?'검토안':'월 추정액',...(prior?[month?'당시 예측':'수정 전']:[])],rows)+
 '<small>변동비는 매출원가, 고정비는 판매비와관리비로 가정했습니다. 초기 투자금은 월 비용에서 제외했습니다. 영업외 항목과 세금 자료가 없어 순손익은 미산정입니다. 신고용 서류로 사용할 수 없습니다. '+link('https://www.law.go.kr/LSW/flDownload.do?bylClsCd=110202&flSeq=150369693&gubun=#page=1','표준손익계산서 서식 참고')+'</small></div>'
}
function costEvidence(r,title,simulation){
 const kinds=['고정비','변동비','광고비']
 const missing=kinds.filter(k=>!r.market_findings?.some(f=>f.claim.startsWith('['+k+']')&&f.source_ids?.some(id=>r.sources?.some(s=>s.source_id===id&&safe(s.url)))))
 let html=missing.length<3?facts(r,kinds):''
 if(missing.length)html+='<p class="warn">'+esc(missing.join(' · '))+' 원문 미확인. '+(simulation?'기본 시연은 가상 금액입니다. 재무 검토에서 비용 추가 검색을 선택하거나, 앱 종료 후 START_LIVE.bat로 전체 조사를 시작하세요. API 사용료가 발생합니다.':'검색 결과에서 금액과 적용 조건을 확인하지 못했습니다. 해당 비용은 견적을 받기 전까지 가정입니다.')+'</p>'
 let refs=[]
 if(/쇼츠|유튜브|영상|숏폼|youtube|shorts/i.test(title)){
  refs.push(link('https://www.blackmagicdesign.com/kr/products/davinciresolve','DaVinci Resolve 편집 도구')+' · 무료 버전 선택 시 소프트웨어 구입비 0원. 장비와 작업 시간은 별도입니다.')
  refs.push(link('https://support.google.com/youtube/answer/12504220?hl=ko','YouTube Shorts 수익 배분 조건')+' · 고객 수 × 단가 방식으로 계산한 매출을 조회수 기반 광고 수익으로 해석할 수 없습니다.')
 }
 if(simulation||/앱|플랫폼|서버|개발|AI|SaaS/i.test(title))refs.push(link('https://aws.amazon.com/ko/lightsail/pricing/','AWS Lightsail 서버 요금표')+' · 지역과 사양, 통화 확인')
 refs.push(link('https://support.google.com/google-ads/answer/6385083?hl=ko','Google Ads 예산 설정')+' · 광고주가 정한 예산과 실제 청구액을 구분하세요.')
 return html+'<h3>공식 요금과 조건 확인</h3><small>직접 비교할 참고 자료입니다. 위 계산에 적용된 금액의 증빙은 아닙니다.</small>'+refs.map(v=>'<p>'+v+'</p>').join('')
}

function withCosts(r,extra){
 return {...r,market_findings:[...(r.market_findings||[]),...(extra?.market_findings||[])],
 sources:[...(r.sources||[]),...(extra?.sources||[])]}
}
