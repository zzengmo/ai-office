"""Isolated, offline QA subprocess. Only the reviewed outer shell is served."""
import json
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright


def inspect():
    spec=json.loads(Path("requirements.json").read_text(encoding="utf8"))
    errors=[]
    results=[]
    with sync_playwright() as pw:
        for channel in ("chrome","msedge"):
            try:
                browser=pw.chromium.launch(channel=channel,headless=True,chromium_sandbox=True)
                break
            except Exception:
                browser=None
        if not browser:
            raise RuntimeError("Chrome 또는 Edge 격리 실행 실패")
        page=browser.new_page(viewport={"width":1200,"height":800},offline=True,accept_downloads=False,service_workers="block")
        page.set_default_timeout(3500)
        page.on("pageerror",lambda exc:errors.append(str(exc)[:180]))
        page.on("dialog",lambda d:(errors.append("대화상자 사용 금지"),d.dismiss()))
        url="https://studio.invalid/"
        def route(r):
            if r.request.url==url and r.request.frame==page.main_frame:
                r.fulfill(body=Path("index.html").read_bytes(),content_type="text/html; charset=utf-8")
            else:
                errors.append("외부 요청 차단")
                r.abort()
        page.route("**/*",route)
        page.goto(url)
        for width in (1200,390):
            page.set_viewport_size({"width":width,"height":800})
            page.reload()
            frame=page.frame_locator("#product")
            body=frame.locator("body")
            body.wait_for(state="visible")
            if errors:
                raise ValueError(errors[0])
            if not body.evaluate("b=>b.scrollWidth<=innerWidth+1"):
                raise ValueError(str(width)+"px 가로 넘침")
            images_loaded = body.evaluate("""async body => {
                const images = [...body.querySelectorAll('img')];
                images.forEach(image => image.loading = 'eager');
                const checks = images.map(image => image.decode().then(() => image.naturalWidth > 0, () => false));
                return (await Promise.all(checks)).every(Boolean);
            }""")
            if not images_loaded:
                raise ValueError(str(width)+"px · 표시할 사진을 불러오지 못했습니다.")
            first = "preview" if width==1200 else "mobile"
            page.screenshot(path=first+".png", animations="disabled")
            lower = Path(first+"-lower.png")
            lower.unlink(missing_ok=True)
            scrolled = body.evaluate("""body => {
                const doc = body.ownerDocument, view = doc.defaultView;
                const remaining = doc.scrollingElement.scrollHeight - view.innerHeight;
                if (remaining < 160) return false;
                view.scrollTo({top: Math.min(remaining, view.innerHeight - 80), behavior: 'instant'});
                return true;
            }""")
            if scrolled:
                page.screenshot(path=lower, animations="disabled")
                body.evaluate("b => b.ownerDocument.defaultView.scrollTo({top:0,behavior:'instant'})")
            for step in spec["checks"]:
                el=frame.locator("#"+step["target"])
                out=frame.locator("#"+step["observe"])
                previous=out.inner_text().strip() if out.count() and out.is_visible() else None
                now=None
                try:
                    action=step["action"]
                    if action=="click":
                        el.click()
                    elif action=="fill":
                        el.fill(step["value"])
                    elif action=="press":
                        el.press(step["value"])
                    else:
                        el.select_option(step["value"])
                    for _ in range(32):
                        if errors:
                            raise ValueError(errors[0])
                        if out.count() and out.is_visible():
                            now=out.inner_text().strip()
                            if now and now!=previous and step["expect"] in now:
                                break
                        page.wait_for_timeout(100)
                    else:
                        raise ValueError(f"{action} #{step['target']} → #{step['observe']} 변경 필요. "
                                         f"기대 {step['expect'][:45]!r}, 전 {str(previous)[:45]!r}, 후 {str(now)[:45]!r}")
                except Exception as exc:
                    raise ValueError(str(width)+"px · "+step["purpose"]+" · "+str(exc)[:180]) from exc
                if width==1200:
                    results.append(step["purpose"])
            if page.url!=url or len(page.frames)!=2 or page.frames[1].url!="about:srcdoc":
                raise ValueError("실행 중 화면 이동")
            if not body.evaluate("b=>b.scrollWidth<=innerWidth+1"):
                raise ValueError(str(width)+"px 조작 후 가로 넘침")
            if errors:
                raise ValueError(errors[0])
            page.evaluate("localStorage.clear()")
        browser.close()
    return ["PC와 모바일 조작 검수",*results]


if __name__=="__main__":
    try:
        print(json.dumps({"checks":inspect()},ensure_ascii=False))
    except Exception as exc:
        print(str(exc)[:480])
        sys.exit(1)
