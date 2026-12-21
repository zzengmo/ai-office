"""외부 리소스가 필요 없는 개인 검토 화면. 팀 결과 JSON은 변경하지 않습니다."""
from html import escape as e
from pathlib import Path
from .experiment import experiment


def asset(filename):
    return Path(__file__).with_name(filename).read_text(encoding="utf8")


def render(report, marketing, label, limit):
    m = marketing["data"]
    total = m["monthly_budget_krw"]
    title = report["data"]["title"]
    ratio = total / limit * 100 if limit else 0
    channels = "".join(f"""<article><b>{e(c['name'])}</b><p>{e(c['plan'])}</p>
        <label>월 배정 가정 (원)<input class="money" type="number" min="0" step="1"
        value="{c['budget_krw']}" required></label><progress max="{max(1,limit)}"
        value="{c['budget_krw']}"></progress></article>""" for c in m["channels"])
    tasks = "".join(f"""<article><label class="task"><input type="checkbox">
        <b>{e(c['title'])}</b></label><p>{e(c['content'])}</p></article>""" for c in m["campaigns"])
    copies = "".join(f"""<article><b>시안 {i}</b><button class="copy" type="button">문안 복사</button>
        <p>{e(v)}</p></article>""" for i,v in enumerate(m["ad_copy"],1))
    goals = "".join(f"""<article><b>{e(k['name'])}</b><p>{e(k['target'])}</p>
        <small>측정 방법</small><p>{e(k['measurement'])}</p></article>""" for k in m["kpis"])
    sections = "".join(f"<details><summary>{e(x['heading'])}</summary><pre>{e(x['body'])}</pre></details>"
                       for x in report["data"]["sections"])
    limits = "".join(f"<li>{e(v)}</li>" for v in m["limitations"])
    sources = ", ".join(m["source_ids"]) or "연결된 조사 근거 없음 · 가설 검증 필요"
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} · 마케팅</title>
    <style>{asset('office.css')}</style></head><body><main>
    <nav><b>AI OFFICE　/　04</b><a href="#budget">예산</a><a href="#work">실행</a>
    <a href="#creative">광고</a><a href="#review">검토</a></nav>
    <header><small>MARKETING　·　{e(label)}</small><h1>{e(title.removesuffix(' 사업계획서'))}</h1>
    <p>{e(m['brand_message'])}</p></header>
    <section><article><small>먼저 할 일</small><p>{e(marketing['summary'])}</p></article>
    <article><small>고객 가설</small><p>{e(m['persona'])}</p></article></section>
    <h2 id="budget">01　월 예산 검토</h2>
    <article id="allocation" data-limit="{limit}"><div id="ring" style="--ratio:{ratio}%">
    <b id="pct">{f'{ratio:.1f}%' if limit else '0원'}</b></div><div>재무팀 한도 <b>{limit:,}원</b>
    <p>원안 배정 {total:,}원 · 미배정 {limit-total:,}원</p>
    <output id="balance" aria-live="polite"></output></div><button id="restore">원안 복원</button></article>
    <p>채널별 금액을 바꿔 한도를 확인하세요. 화면에서 바꾼 값은 보고서와 실제 광고에 반영되지 않습니다.</p>
    <section>{channels}</section>
    <h2 id="work">02　캠페인 실행 목록</h2><p id="done"></p><section>{tasks}</section>
    <h2 id="creative">03　광고 문안과 유입 추적</h2><section>{copies}</section>
    <article><b>시안별 추적 링크</b><p>캠페인 이름과 채널을 같게 두고 시안만 바꾸면 어느 문안에서 유입됐는지 구분할 수 있습니다.</p>
    <label>공개 방문 페이지 주소<input id="landing" type="url" placeholder="https://example.com/join"></label>
    <section><label>채널 식별자<input id="source" placeholder="instagram"></label>
    <label>캠페인 이름<input id="campaign" placeholder="spring_launch"></label>
    <label>매체<select id="medium"><option>social</option><option>email</option><option>cpc</option><option>referral</option></select></label></section>
    <div id="links" aria-live="polite"></div><p>HTTPS 주소만 사용하세요. 방문 집계는 연결한 사이트의 분석 도구가 필요합니다.</p></article>
    <h2>04　성과 목표 · 실적 아님</h2><section>{goals}</section>{experiment(m['ad_copy'])}
    <h2 id="review">05　게시 전 검토</h2><article><b>{e(sources)}</b><ul>{limits}</ul></article>
    <h2>사업계획서 원본</h2>{sections}
    <footer><a href="report.md" download>보고서 내려받기</a><a href="marketing.json">마케팅 JSON</a>
    <a href="report.json">보고서 JSON</a></footer><p>입력과 체크 상태는 새로고침하면 초기화됩니다.</p>
    </main><script>{asset('office.js')}</script></body></html>"""
