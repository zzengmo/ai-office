"""Offline 9:16 trailer with spoken captions, cut on sentence boundaries."""
import json
import math
import os
from pathlib import Path
import subprocess
import wave

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageDraw, ImageFont


def rings(pen, accent):
    for n in range(6):
        radius = 230 - 30*n
        x = 560 + math.sin(n*.42)*70
        pen.ellipse((x-radius, 638-radius, x+radius, 638+radius),
                    outline=accent, width=5+n*2)


def card(path, index, text, brand, count):
    accents = ["#6BF2C2", "#ADC4FF", "#FFCE72", "#FF91AE", "#BCADFF"]
    accent = accents[index % len(accents)]
    canvas = Image.new("RGB", (1080, 1920), "#11142B")
    pen = ImageDraw.Draw(canvas)
    font_path = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts/malgunbd.ttf"

    def font(size):
        return ImageFont.truetype(str(font_path), size)

    pen.text((88, 178), brand[:18], fill=accent, font=font(44))
    for step in range(count):
        w = 880 / count
        left = 90 + step*w
        pen.rounded_rectangle((left, 286, left+w-12, 296), 5,
                              fill=accent if step <= index else "#393C56")
    if index == count-1:
        pen.ellipse((320, 440, 720, 840), fill=accent)
        pen.line([(408, 640), (495, 720), (635, 556)], fill="#11142B", width=36, joint="curve")
    elif index:
        for n, height in enumerate((130, 235, 185, 340, 390)):
            left = 295 + n*92
            pen.rounded_rectangle((left, 822-height, left+70, 822), 28, fill=accent)
    else:
        rings(pen, accent)
    for size in range(88, 40, -4):
        face = font(size)
        lines = [""]
        for word in text.split():
            candidate = (lines[-1] + " " + word).strip()
            if pen.textlength(candidate, font=face) <= 840:
                lines[-1] = candidate
                continue
            if lines[-1]:
                lines.append("")
            for char in word:
                if pen.textlength(lines[-1] + char, font=face) > 840:
                    lines.append("")
                lines[-1] += char
        if len(lines) <= 5:
            break
    y = 1230 - len(lines)*size*.67
    for line in lines:
        pen.text((510, y), line.strip(), fill="#FFFFFF", font=face, anchor="mt")
        y += size*1.34
    canvas.save(path)


def render(folder, lines, brand):
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                    Path(__file__).with_name("voice.ps1").read_text(encoding="utf8")],
                   input=json.dumps(lines, ensure_ascii=False).encode(), cwd=folder,
                   check=True, capture_output=True, timeout=100,
                   creationflags=subprocess.CREATE_NO_WINDOW)
    ffmpeg = get_ffmpeg_exe()
    clips = []
    total = 0
    captions = []

    def timestamp(seconds):
        minute, ms = divmod(round(seconds*1000), 60000)
        return f"00:{minute:02}:{ms//1000:02},{ms%1000:03}"

    def encode(*args):
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *args],
                       cwd=folder, check=True, capture_output=True, timeout=150,
                       creationflags=subprocess.CREATE_NO_WINDOW)

    for i, line in enumerate(lines):
        with wave.open(str(folder / f"{i}.wav")) as voice:
            duration = voice.getnframes()/voice.getframerate()
        frames = math.ceil((duration + .55)*25)
        seconds = frames/25
        captions.append(f"{i+1}\n{timestamp(total)} --> {timestamp(total+duration)}\n{line}\n")
        total += seconds
        card(folder / f"{i}.png", i, line, brand, len(lines))
        motion = (f"zoompan=z='1+0.045*on/{frames}':x='iw/2-iw/zoom/2':"
                  f"y='ih/2-ih/zoom/2':d={frames}:s=1080x1920:fps=25,"
                  f"fade=in:d=0.14,fade=out:st={seconds-.24}:d=0.22,format=yuv420p")
        encode("-i", f"{i}.png", "-i", f"{i}.wav", "-vf", motion,
               "-af", "apad", "-t", str(seconds), "-c:v", "libx264", "-preset", "veryfast",
               "-threads", "4", "-crf", "19", "-c:a", "aac", "-ar", "48000", f"{i}.mp4")
        clips.append(f"file '{i}.mp4'")
    (folder / "cuts.txt").write_text("\n".join(clips), encoding="ascii")
    (folder / "captions.srt").write_text("\n".join(captions), encoding="utf-8-sig")
    encode("-f", "concat", "-safe", "1", "-i", "cuts.txt", "-c", "copy",
           "-movflags", "+faststart", "short.mp4")
    return round(total, 2)
