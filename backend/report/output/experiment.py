"""개인 미리보기 전용. 입력값은 브라우저 메모리에서만 계산합니다."""


def experiment(copies):
    if len(copies) < 2 or copies[0].strip() == copies[1].strip():
        return ""
    return """
    <h2>시안 1 · 2 전환율 비교</h2>
    <p>같은 기간과 채널에서 한 사람에게 한 시안만 보여 주세요. 목표 행동은 두 시안에 동일하게 적용합니다.
    아래 입력은 저장하거나 전송하지 않습니다.</p>
    <style>#ab input{width:90%;padding:9px;margin:6px 0;border:1px solid #abc;border-radius:6px}
    #ab button{background:#112944;color:white;border:none;border-radius:8px;padding:10px;cursor:pointer}
    #ab output{display:block;color:#086b62;font-weight:bold;margin:12px 0}</style>
    <form id="ab"><section>
    """ + "".join(f"""<article><b>시안 {n}</b>
    <label>순방문자 수<input type="number" min="0" step="1" required></label>
    <label>목표 행동 완료자 수<input type="number" min="0" step="1" required></label>
    <output></output></article>""" for n in (1,2)) + """
    </section><output aria-live="polite"></output><button type="reset">입력 초기화</button></form>
    <script>
    function rate(n,k){
      if(n==='' || k==='') return '두 수치를 입력하세요.';
      n=Number(n); k=Number(k);
      if(!Number.isSafeInteger(n)||!Number.isSafeInteger(k)||k<0||n<0||k>n)
        return '완료자는 방문자 수 이하의 음이 아닌 정수여야 합니다.';
      return n===0?'방문자가 없어 계산할 수 없습니다.':100*k/n;
    }
    const form=document.querySelector('#ab');
    function update(){
      const v=Array.from(form.querySelectorAll('input'),x=>x.validity.badInput? 'invalid':x.value);
      const out=form.querySelectorAll('output');
      const rates=[rate(v[0],v[1]),rate(v[2],v[3])];
      rates.forEach((r,i)=>out[i].textContent=typeof r==='number'? r.toFixed(2)+'%':r);
      const diff=rates[1]-rates[0];
      out[2].textContent=Number.isFinite(diff)?
        '시안 2 − 시안 1 차이 '+diff.toFixed(2)+'%p · 관측값이며 우열을 확정할 수 없습니다.':'';
    }
    form.oninput=update;
    form.onreset=()=>setTimeout(update,0);
    form.onsubmit=event=>event.preventDefault();
    update();
    </script>"""
