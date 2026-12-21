(() => {
const $=id=>document.getElementById(id);
const list=q=>Array.from(document.querySelectorAll(q));
const money=list('.money'),limit=Number($('allocation').dataset.limit);
const won=n=>n.toLocaleString('ko-KR')+'원';
function recalc(){
  let total=0;
  for(const el of money){
    const value=el.valueAsNumber;
    total+=value;
    el.parentElement.nextElementSibling.value=el.validity.valid?value:0;
  }
  const invalid=!Number.isSafeInteger(total)||money.some(el=>!el.validity.valid);
  const pct=invalid||!limit?0:100*total/limit;
  $('ring').style.setProperty('--ratio',Math.min(100,pct)+'%');
  $('pct').textContent=invalid?'확인':limit?pct.toFixed(1)+'%':'0원';
  $('balance').classList.toggle('bad',invalid||total>limit);
  $('balance').textContent=invalid?'0원 이상의 정수를 입력하세요.':
    '검토안 '+won(total)+' · '+(total>limit?'한도 초과 '+won(total-limit):'남은 예산 '+won(limit-total));
}
money.forEach(el=>el.oninput=recalc);
$('restore').onclick=()=>{money.forEach(el=>el.value=el.defaultValue);recalc()};
recalc();
function count(){
  $('done').textContent='확인한 작업 '+list('.task :checked').length+' / '+list('.task').length;
}
list('.task input').forEach(el=>el.onchange=count);
count();
list('.copy').forEach(btn=>btn.onclick=async()=>{
  const p=btn.nextElementSibling;
  try{await navigator.clipboard.writeText(p.textContent);btn.textContent='복사 완료'}
  catch{window.getSelection().selectAllChildren(p);btn.textContent='Ctrl+C로 복사'}
});
function links(){
  const box=$('links');
  box.replaceChildren();
  const values=['landing','source','campaign'].map(id=>$(id).value.trim());
  if(values.some(v=>!v))return;
  let url;
  try{
    url=new URL(values[0]);
    if(url.protocol!=='https:'||url.username||url.password)throw Error();
  }catch{box.textContent='계정 정보가 없는 HTTPS 주소를 입력하세요.';return}
  url.searchParams.set('utm_source',values[1]);
  url.searchParams.set('utm_campaign',values[2]);
  url.searchParams.set('utm_medium',$('medium').value);
  list('.copy').forEach((_,i)=>{
    url.searchParams.set('utm_content','copy_'+(i+1));
    const el=document.createElement('input');
    el.readOnly=true;el.value=url.href;el.onclick=()=>el.select();
    el.setAttribute('aria-label','시안 '+(i+1)+' 추적 주소');
    box.append('시안 '+(i+1),el);
  });
}
['landing','source','campaign','medium'].forEach(id=>$(id).oninput=links);
})();
