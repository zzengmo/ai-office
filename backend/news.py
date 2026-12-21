"""RSS metadata only. Article text, model calls and attributions are kept separate."""
import hashlib, html, json, re, threading, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as XML

FEEDS = {
    "연합뉴스": ("https://www.yna.co.kr/rss/industry.xml","yna.co.kr"),
    "전자신문": ("https://rss.etnews.com/Section901.xml","etnews.com"),
    "한국경제": ("https://www.hankyung.com/feed/economy","hankyung.com"),
    "매일경제": ("https://www.mk.co.kr/rss/30100041/","mk.co.kr"),
}
THEMES = [
    ("유통", "편의점|마트|장보기", "동네 매장 할인과 재고를 모아 보는 장보기 알림"),
    ("식품", "급식|먹거리|식품|외식|식당", "소형 음식점의 식재료 발주와 폐기량 관리"),
    ("브랜드 보호", "짝퉁|위조|모조품", "온라인 판매자의 상품 도용 신고 관리 서비스"),
    ("지역 관광", "여행|관광|지역축제", "지역 상점과 여행객을 잇는 반나절 체험 예약"),
    ("고용", "채용|구인|취업|고용", "지역 소상공인과 구직자를 잇는 단기 채용 도구"),
    ("안전 관리", "위생|과태료|인증|검사|제재|단속", "소규모 업체의 규정 준수와 점검을 돕는 서비스"),
    ("소상공인", "소상공|자영업|가맹|골목|점포|전통시장", "동네 매장의 비용과 고객 이탈을 줄일 서비스"),
    ("소비 생활", "소비자|소비시장|물가|배송|유통|식품|편의점|장보기|쇼핑", "구매 비용이나 시간을 줄이는 서비스"),
    ("기술", "인공지능|AI|디지털|데이터|보안|로봇|플랫폼", "소규모 사업자의 반복 업무를 줄이는 도구"),
    ("지역", "관광|지역|인구|교통|빈집|여행|지방", "지역 주민과 방문객을 연결하는 서비스"),
    ("일과 돌봄", "돌봄|보육|고령|취업|고용|채용|육아|교육", "정보 탐색과 예약 부담을 덜어주는 서비스"),
    ("산업", "기업|제조|창업|수출|물류|에너지|환경|탄소", "중소기업의 운영 부담을 줄일 사업"),
]
_lock=threading.Lock()
_cache={}
_expiry=0

def parse(raw, publisher, domain, now):
    if len(raw)>2500000 or b'<!ENTITY' in raw.upper() or b'<!DOCTYPE' in raw.upper():
        return []
    rows=[]
    for node in XML.fromstring(raw).findall(".//item")[:70]:
        title=html.unescape(node.findtext("title") or "").strip()
        link=(node.findtext("link") or "").strip()
        try:
            u=urlsplit(link)
            if u.scheme!="https" or u.username is not None or not (u.hostname==domain or (u.hostname or "").endswith("."+domain)):continue
            rawdate=node.findtext("pubDate") or ""
            when=parsedate_to_datetime(re.sub(r"([+-]\d\d):(\d\d)$",r"\1\2",rawdate))
            if not timedelta(0)<=now-when<=timedelta(days=7):continue
        except (ValueError,OverflowError,TypeError):continue
        if not title or re.search("부고|인사\\]|속보|사망|성폭|살인|참사|재판|사고로|주가|코스피|코스닥",title):continue
        for theme,pattern,idea in THEMES:
            if re.search(pattern,title,re.I):
                rows.append(dict(id=hashlib.sha256(link.encode()).hexdigest()[:20],title=title[:155],url=link,
                    publisher=publisher,date=when.isoformat(),theme=theme,idea=idea))
                break
    return sorted(rows,key=lambda x:datetime.fromisoformat(x["date"]),reverse=True)

def fetch(name):
    url,domain=FEEDS[name]
    try:
        with urlopen(Request(url,headers={"User-Agent":"AI-Office/1.0 RSS Reader"}),timeout=5) as res:
            return parse(res.read(2500001),name,domain,datetime.now(timezone.utc))
    except (OSError,ValueError,XML.ParseError,RuntimeError):return []

def headlines():
    global _expiry,_cache
    with _lock:
        if time.monotonic()<_expiry:return _cache
        with ThreadPoolExecutor(max_workers=4) as pool:
            groups=list(pool.map(fetch,FEEDS))
        chosen=[];seen=set();tags=set()
        for _ in range(2):
            for group in groups:
                for row in group:
                    key=re.sub(r'\W','',row['title'])[:20]
                    if key in seen or row['theme'] in tags:continue
                    seen.add(key);tags.add(row['theme']);chosen.append(row)
                    break
        _cache=dict(items=chosen[:6],fetched_at=datetime.now(timezone.utc).isoformat())
        _expiry=time.monotonic()+(900 if chosen else 60)
        return _cache

def setup(app):
    from fastapi import HTTPException
    db=app.state.database
    with db.transaction() as con:
        con.execute("CREATE TABLE IF NOT EXISTS news_context(project_id TEXT PRIMARY KEY REFERENCES projects(project_id),item TEXT NOT NULL)")
    @app.get('/news')
    def current():return headlines()

    def pick(key):
        row=next((x for x in _cache.get("items",[]) if x["id"]==key),None)
        if not row:raise HTTPException(409,"기사 목록이 변경됐어요. 새로고침 후 다시 선택해 주세요.")
        return row
    app.state.pick_news=pick
    @app.get('/projects/{key}/news')
    def origin(key):return {"item":read(db,key)}

def read(db,key):
    with db.connection() as con:
        row=con.execute("SELECT item FROM news_context WHERE project_id=?",(key,)).fetchone()
        return json.loads(row[0]) if row else None
