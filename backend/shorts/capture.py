"""Record actual offline interactions for the optional vertical video overlay."""
from pathlib import Path
import subprocess
import time
import os
from playwright.sync_api import sync_playwright
from imageio_ffmpeg import get_ffmpeg_exe

SUPPORTED=("idle","runner","dodge","bakery","collection","apparel","quiz","portfolio","shop","cafe","school","booking")


def preview(folder,site,kind,seconds):
    if kind not in SUPPORTED:
        raise ValueError("이 유형은 자동 녹화가 지원되지 않습니다.")
    with sync_playwright() as pw:
        for channel in ("chrome","msedge"):
            try:
                browser=pw.chromium.launch(channel=channel,headless=True)
                break
            except Exception:
                browser=None
        if not browser:
            raise RuntimeError("브라우저를 확인하세요.")
        page=browser.new_page(viewport={"width":960,"height":560},offline=True)
        page.set_default_timeout(2500)
        page.goto(Path(site).as_uri())
        page.click("#start")
        started=time.monotonic()
        count=0
        while time.monotonic()-started<8 or count<8:
            if kind=="idle" and count in (3,14,26,36):
                selector={3:"#upgrade",14:"#skill",26:"#lamp",36:"#upgrade"}[count]
                if page.is_enabled(selector):
                    page.click(selector)
            elif kind=="runner":
                if count%12==6:
                    page.keyboard.press("Space")
                if count%16==12:
                    page.keyboard.down("ArrowDown")
                elif count%16==15:
                    page.keyboard.up("ArrowDown")
                if page.locator('#run[data-state="lost"]').count():
                    page.click("#start")
            elif kind=="dodge" and count%8==0:
                for key in ("ArrowLeft","ArrowRight"):
                    page.keyboard.up(key)
                if page.locator('#sky[data-state="lost"]').count():
                    page.click("#start")
                page.keyboard.down("ArrowLeft" if count%16 else "ArrowRight")
            elif kind=="bakery":
                if count==1:
                    page.click("#pan0")
                elif count==4:
                    page.click("#fill0")
                elif count==6 or page.locator("#pan0[data-step=flip],#pan0[data-step=serve]").count():
                    page.click("#pan0")
            elif kind=="quiz" and count%8==2:
                item=page.locator("#next,.choice:enabled,#start").first
                if item.count():
                    item.click()
            elif kind=="collection" and count%10==0:
                page.click("#start")
            elif kind=="portfolio" and count==8:
                page.locator("summary").first.click()
            elif kind in ("shop","school","cafe","booking","apparel"):
                if count==10:
                    page.click("#item0")
                elif count==26 and kind!="apparel":
                    page.click("#continue")
            page.screenshot(path=folder/f"frame{count:03}.jpg",quality=88)
            count+=1
            time.sleep(max(0,started+count/12-time.monotonic()))
        elapsed=time.monotonic()-started
        browser.close()
    # Loop just the captured frames to match the spoken narration.
    (folder/"short.mp4").rename(folder/"narration.mp4")
    subprocess.run([get_ffmpeg_exe(),"-nostdin","-hide_banner","-loglevel","error","-i","narration.mp4",
            "-stream_loop","-1","-framerate",str(round(count/elapsed,3)),"-i","frame%03d.jpg",
            "-filter_complex","[1:v]scale=930:-2,setsar=1[screen];[0:v][screen]overlay=75:360:shortest=1[v]",
            "-map","[v]","-map","0:a","-t",str(seconds),"-c:v","libx264","-preset","veryfast","-threads","4",
            "-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart","short.mp4"],
            check=True,timeout=150,capture_output=True,cwd=folder,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

