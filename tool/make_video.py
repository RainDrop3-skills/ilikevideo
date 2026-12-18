"""개념 설명 영상 렌더러 (ilikevideo 스킬) · 동적 시각화 지원판.

사용법 (<topic 폴더> = scenes.json과 slides/ 가 있는 작업 폴더):
  python -I make_video.py <topic 폴더> check              # scenes.json·슬라이드 검사(금지 패턴 포함), 대본 글자 수와 예상 길이
  python -I make_video.py <topic 폴더> preview [s03 ...]  # 장면·단계별 화면을 <topic>/preview/ 에 PNG로 저장(예상 길이 기준)
  python -I make_video.py <topic 폴더> times [s03 ...]    # TTS를 만들고 실제 길이로 문장별 시각 표 출력(움직임 지연 맞출 때)
  python -I make_video.py <topic 폴더> shots [s03 ...]    # 실제 TTS 길이 기준 단계별 4컷을 <topic>/shots/ 에 저장
  python -I make_video.py <topic 폴더> render             # TTS + 프레임 캡처 + 합성 → scenes.json의 output 경로
  python -I make_video.py <topic 폴더> render --scenes s01 s02   # 일부 장면만 시험 렌더(<topic>/partial.mp4)
환경 변수: MV_PAGES=동시에 띄우는 브라우저 수(기본 2, 메모리가 넉넉하면 3) · MV_BROWSER=playwright 채널(기본 msedge)

scenes.json 형식:
{
  "title": "01 · 주제 이름",              # 화면 오른쪽 위 태그에 쓴다
  "output": "C:/.../영상/01. 주제 이름 - 개념설명.mp4",   # 상대 경로면 topic 폴더 기준
  "voice": "ko-KR-SunHiNeural",          # 생략 가능(기본값). edge-tts 음성 이름
  "rate": "+8%",                          # 생략 가능(기본값). 말 빠르기
  "scenes": [
    {"id": "s01", "slide": "slides/s01.html", "tag": "Part A",
     "steps": [ {"step": 1, "say": ["문장 하나.", "문장 둘."]},
                {"step": 2, "say": ["문장 셋."]} ]}
  ]
}
- 문장 하나가 자막 한 화면이자 TTS 한 번이다. 문장은 70자 이하로 쓴다.
- 발음이 걱정되는 문장은 문자열 대신 {"say": "TTS가 읽을 글(한글 발음)", "cap": "화면 자막"} 으로 쓴다.
  예: {"say": "큐오에스의 릴라이어블 설정", "cap": "QoS의 RELIABLE 설정"}
- step 번호는 슬라이드의 data-step 값과 맞춘다(그 번호 이하인 요소가 보인다).

움직임(동적 시각화):
- 슬라이드의 CSS 애니메이션·data-along·data-count-to·data-typewriter·window.ANIM 을 도구가 시간축으로 제어한다.
  사용법은 tool/slide.css 의 '움직임' 절과 tool/slide.js 맨 위 설명을 본다.
- 화면이 변하는 동안은 초당 30장을 찍고, 변하지 않는 구간은 마지막 장면을 그대로 이어 붙인다.
- preview: 움직임이 있는 단계는 4개 시점(0.15초·0.6초·1.5초·끝 무렵)을 2×2로 묶은 PNG, 없는 단계는 한 장.

같은 문장·같은 화면은 cache/ 에 저장해 두므로, 고친 부분만 다시 만든다.
"""
import asyncio
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import edge_tts
import imageio_ffmpeg

sys.stdout.reconfigure(encoding="utf-8")

DEFAULT_VOICE = "ko-KR-SunHiNeural"
DEFAULT_RATE = "+8%"
VOICE, RATE = DEFAULT_VOICE, DEFAULT_RATE   # load()가 scenes.json 값으로 바꾼다
SENT_GAP = 0.30      # 문장 사이 쉼(초)
STEP_GAP = 0.45      # 단계가 바뀔 때 쉼
SCENE_GAP = 0.90     # 장면이 바뀔 때 쉼
MAX_SENT = 70
FPS = 30
PAGES = int(os.environ.get("MV_PAGES", "2"))  # 동시에 프레임을 찍는 브라우저 수. 탭을 늘리면 오히려 느리고, 3개 이상은 메모리가 부족해질 수 있다
CHARS_PER_SEC = 330 / 60
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
TOOL = Path(__file__).resolve().parent
VENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-profile:v", "high", "-level", "4.1", "-g", "60",
        "-color_range", "tv", "-colorspace", "smpte170m", "-color_primaries", "smpte170m", "-color_trc", "smpte170m"]
# PNG(RGB)와 JPEG(full range YUV) 입력을 같은 색 공간(BT.601, TV range)으로 맞춘다. 클립마다 다르면 이어 붙일 때 색이 틀어진다.
TO_YUV = "scale=out_color_matrix=bt601:out_range=tv,format=yuv420p"
AENC = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


def h(*parts):
    m = hashlib.sha1()
    for p in parts:
        m.update(p if isinstance(p, bytes) else str(p).encode("utf-8"))
        m.update(b"\0")
    return m.hexdigest()[:16]


def kstr(k):
    return f"{float(k):g}"


# 프레임을 시간축으로 찍기 때문에 실제 시계로 움직이는 것은 렌더를 깨뜨린다.
BANNED = [
    (r"Math\.random", "Math.random() 금지(고정 값이나 시드 계산을 쓸 것)"),
    (r"Date\.now|new Date\(|performance\.now", "실제 시계(Date·performance.now) 금지"),
    (r"setTimeout|setInterval|requestAnimationFrame", "타이머(setTimeout·setInterval·requestAnimationFrame) 금지"),
    (r"transition\s*:", "CSS transition 금지(움직임 클래스나 window.ANIM을 쓸 것)"),
    (r"<animate|<set\b", "SVG SMIL(<animate>·<animateMotion>·<set>) 금지"),
    (r"slide\.(css|js)", "slide.css·slide.js를 직접 링크하지 말 것(도구가 넣는다)"),
    (r"(src|href)=\"https?://|@import\s+url\(\s*['\"]?https?:", "외부 리소스(CDN·웹 이미지·웹폰트) 금지"),
]


def lint(sid, html):
    out = []
    html = re.sub(r"<!--.*?-->|/\*.*?\*/", "", html, flags=re.S)   # 주석 속 단어는 검사하지 않는다
    html = re.sub(r"(^|\s)//[^\n]*", r"\1", html)
    for pat, msg in BANNED:
        if re.search(pat, html):
            out.append(f"{sid}: {msg}")
    for tag in re.findall(r"<[a-zA-Z]+\b[^>]*\ba-draw\b[^>]*>", html):
        if "pathLength" not in tag:
            out.append(f"{sid}: a-draw 요소에 pathLength=\"1\"이 없음 → {tag[:60]}")
    for ref in set(re.findall(r'data-along="#([\w-]+)"', html)):
        if not re.search(rf'id="{re.escape(ref)}"', html):
            out.append(f"{sid}: data-along이 가리키는 경로 #{ref}가 없음")
    return out


def load(topic):
    global VOICE, RATE
    spec = json.loads((topic / "scenes.json").read_text(encoding="utf-8"))
    VOICE, RATE = spec.get("voice", DEFAULT_VOICE), spec.get("rate", DEFAULT_RATE)
    sents = []
    problems = []
    n_scenes = len(spec["scenes"])
    ids = [sc["id"] for sc in spec["scenes"]]
    if len(set(ids)) != len(ids):
        problems.append("장면 id가 겹침: " + ", ".join(sorted({i for i in ids if ids.count(i) > 1})))
    for si, sc in enumerate(spec["scenes"]):
        slide = (topic / sc["slide"]).resolve()
        if not slide.exists():
            problems.append(f"{sc['id']}: 슬라이드 없음 {slide}")
            continue
        html = slide.read_text(encoding="utf-8")
        problems += lint(sc["id"], html)
        steps_in_slide = {float(x) for x in re.findall(r'data-step="([\d.]+)"', html)}
        for st_i, st in enumerate(sc["steps"]):
            k = st["step"]
            if steps_in_slide and k < max(steps_in_slide) and st_i == len(sc["steps"]) - 1:
                problems.append(f"{sc['id']}: 마지막 step {k}가 슬라이드의 최대 data-step {max(steps_in_slide)}보다 작음(끝까지 안 보이는 요소가 있음)")
            for j, item in enumerate(st["say"]):
                if isinstance(item, dict):
                    text, cap = item["say"].strip(), item.get("cap", item["say"]).strip()
                else:
                    text = cap = item.strip()
                if len(cap) > MAX_SENT or len(text) > MAX_SENT + 15:
                    problems.append(f"{sc['id']} step{k}: 문장이 {len(cap)}자(>{MAX_SENT}) → 나눌 것: {cap[:30]}…")
                gap = SENT_GAP
                if j == len(st["say"]) - 1:
                    gap = SCENE_GAP if st_i == len(sc["steps"]) - 1 else STEP_GAP
                sents.append({
                    "scene": sc["id"], "si": si, "slide": slide, "html": html, "step": k, "text": text, "cap": cap,
                    "tag": f"{spec.get('title', '')}" + (f" · {sc['tag']}" if sc.get("tag") else ""),
                    "progress": (si + 1) / n_scenes, "gap": gap,
                })
    return spec, sents, problems


def timeline(sents, dur_of):
    """문장마다 장면 시각 T0와 길이 D, 장면별 단계 시작 시각을 붙인다."""
    by_scene = {}
    for f in sents:
        by_scene.setdefault(f["si"], []).append(f)
    for fs in by_scene.values():
        t = 0.0
        starts = {}
        for f in fs:
            starts.setdefault(kstr(f["step"]), t)
            f["T0"] = t
            f["D"] = dur_of(f) + f["gap"]
            t += f["D"]
        for f in fs:
            f["starts"] = starts
            f["scene_len"] = t


def cmd_check(topic):
    spec, sents, problems = load(topic)
    chars = sum(len(re.sub(r"\s", "", f["text"])) for f in sents)
    print(f"장면 {len(spec['scenes'])}개 · 문장 {len(sents)}개 · 대본 {chars}자")
    print(f"예상 길이 ≈ {chars / 330 + sum(f['gap'] for f in sents) / 60:.1f}분 (분당 약 330자 + 쉼)")
    for p in problems:
        print("PROBLEM:", p)
    print("RESULT:", "OK" if not problems else f"{len(problems)} problem(s)")
    return not problems


# ── 브라우저 ────────────────────────────────────────────────────────────────

def frame_html(f):
    inject_head = f'<link rel="stylesheet" href="{(TOOL / "slide.css").as_uri()}">'
    inject_body = (
        "<script>"
        f"window.__STEP={json.dumps(f['step'])};window.__CAPTION={json.dumps(f['cap'], ensure_ascii=False)};"
        f"window.__TAG={json.dumps(f['tag'], ensure_ascii=False)};window.__PROGRESS={f['progress']:.4f};"
        f"window.__STEP_STARTS={json.dumps(f['starts'])};window.__T={f['T0']:.4f};"
        "</script>"
        f'<script src="{(TOOL / "slide.js").as_uri()}"></script>'
    )
    html = f["html"]
    html = html.replace("<head>", "<head>" + inject_head, 1) if "<head>" in html else inject_head + html
    html = html.replace("</body>", inject_body + "</body>", 1) if "</body>" in html else html + inject_body
    return html


class Browser:
    async def __aenter__(self):
        from playwright.async_api import async_playwright
        self._pw = await async_playwright().start()
        args = ["--hide-scrollbars", "--force-device-scale-factor=1"]
        try:   # 설치된 Edge(Windows 기본)를 쓴다. 없으면 playwright 내장 Chromium(`python -m playwright install chromium`)
            self.browser = await self._pw.chromium.launch(
                channel=os.environ.get("MV_BROWSER", "msedge"), headless=True, args=args)
        except Exception:  # noqa: BLE001
            self.browser = await self._pw.chromium.launch(headless=True, args=args)
        self.ctx = await self.browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        return self

    async def __aexit__(self, *exc):
        await self.browser.close()
        await self._pw.stop()

    async def tab(self):
        page = await self.ctx.new_page()
        cdp = await self.ctx.new_cdp_session(page)
        return Tab(page, cdp)


OVERFLOW_JS = r"""(() => {
  const bad = new Set(), out = [];
  document.querySelectorAll('.slide *').forEach(el => {
    if (el.closest('.step-hidden')) return;
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') return;   // SVG 안은 viewBox가 잘라 준다
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) return;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return;
    if (r.bottom > 933 || r.right > 1922 || r.left < -2 || r.top < -2) {
      bad.add(el);
      if (bad.has(el.parentElement)) return;
      const txt = (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 24);
      out.push(`${el.tagName.toLowerCase()}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : ''}`
        + ` [${Math.round(r.left)},${Math.round(r.top)}–${Math.round(r.right)},${Math.round(r.bottom)}] "${txt}"`);
    }
  });
  return out.slice(0, 6);
})()"""


class Tab:
    n = 0

    def __init__(self, page, cdp):
        self.page, self.cdp = page, cdp
        Tab.n += 1
        self.id = Tab.n

    async def open(self, f):
        tmp = f["slide"].parent / f".frame_{os.getpid()}_{self.id}.html"
        tmp.write_text(frame_html(f), encoding="utf-8")
        await self.page.goto(tmp.as_uri())
        await self.page.evaluate("document.fonts.ready.then(() => 1)")
        tmp.unlink(missing_ok=True)

    async def seek(self, T):
        await self.page.evaluate(f"window.__seek({T:.5f})")

    async def anim_end(self):
        v = await self.page.evaluate("(() => { const e = window.__animEnd(); return e === Infinity ? 1e9 : e; })()")
        return float(v)

    async def overflow(self):
        """본문(.slide 1920x930) 밖으로 나간 요소. 자막 띠 침범·화면 밖 잘림을 잡는다."""
        return await self.page.evaluate(OVERFLOW_JS)

    async def shot(self, fmt="jpeg"):
        import base64
        params = {"format": fmt}
        if fmt == "jpeg":
            params["quality"] = 92
            params["optimizeForSpeed"] = True
        r = await self.cdp.send("Page.captureScreenshot", params)
        return base64.b64decode(r["data"])


# ── 미리보기 ────────────────────────────────────────────────────────────────

def nominal_dur(f):
    return max(1.2, len(re.sub(r"\s", "", f["text"])) / CHARS_PER_SEC)


def cmd_preview(topic, only):
    spec, sents, problems = load(topic)
    for p in problems:
        print("PROBLEM:", p)
    timeline(sents, nominal_dur)
    out = topic / "preview"
    out.mkdir(exist_ok=True)
    firsts = {}
    for f in sents:
        if only and f["scene"] not in only:
            continue
        firsts.setdefault((f["scene"], f["step"]), f)
    asyncio.run(_preview(list(firsts.values()), out))


async def _preview(items, out):
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("malgunbd.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    async with Browser() as br:
        tab = await br.tab()
        for f in items:
            await tab.open(f)
            s0 = f["starts"][kstr(f["step"])]
            nxt = [v for v in f["starts"].values() if v > s0]
            s1 = min(nxt) if nxt else f["scene_len"]
            end = await tab.anim_end()
            png = out / f"{f['scene']}_step{kstr(f['step'])}.png"
            settle = min(end, s1 - 0.05) if end < 1e8 else min(s0 + 4.0, s1 - 0.05)
            if end - s0 <= 0.8:  # 등장 효과뿐: 한 장
                await tab.seek(max(s0, settle))
                png.write_bytes(await tab.shot("png"))
                print("saved", png)
                await warn_overflow(tab, f)
                continue
            times = [s0 + 0.15, s0 + 0.6, s0 + 1.5, max(s0 + 1.6, settle)]
            sheet = Image.new("RGB", (1920, 1080), "white")
            for i, T in enumerate(times):
                await tab.seek(T)
                im = Image.open(io.BytesIO(await tab.shot("jpeg"))).resize((960, 540))
                sheet.paste(im, ((i % 2) * 960, (i // 2) * 540))
                d = ImageDraw.Draw(sheet)
                lab = f" +{T - s0:.2f}s "
                x, y = (i % 2) * 960 + 8, (i // 2) * 540 + 8
                d.rectangle([x, y, x + 150, y + 42], fill="#c22f3c")
                d.text((x + 8, y + 4), lab, fill="white", font=font)
            ImageDraw.Draw(sheet).line([(960, 0), (960, 1080)], fill="#c22f3c", width=3)
            ImageDraw.Draw(sheet).line([(0, 540), (1920, 540)], fill="#c22f3c", width=3)
            sheet.save(png)
            print("saved", png, "(움직임 4컷)" + (" · 무한 반복" if end >= 1e8 else ""))
            await warn_overflow(tab, f)


async def warn_overflow(tab, f):
    for o in await tab.overflow():
        print(f"  WARN {f['scene']} step{kstr(f['step'])}: 본문 영역(1920x930) 밖으로 나감 → {o}")


def sheet4(shots, labels, color):
    """1920x1080 JPEG 4장을 2x2로 묶고 왼쪽 위에 시각 라벨을 단다."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("malgunbd.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    sheet = Image.new("RGB", (1920, 1080), "white")
    d = ImageDraw.Draw(sheet)
    for i, (b, lab) in enumerate(zip(shots, labels)):
        sheet.paste(Image.open(io.BytesIO(b)).resize((960, 540)), ((i % 2) * 960, (i // 2) * 540))
        x, y = (i % 2) * 960 + 8, (i // 2) * 540 + 8
        d.rectangle([x, y, x + 150, y + 42], fill=color)
        d.text((x + 8, y + 4), lab, fill="white", font=font)
    d.line([(960, 0), (960, 1080)], fill=color, width=3)
    d.line([(0, 540), (1920, 540)], fill=color, width=3)
    return sheet


# ── 렌더 ───────────────────────────────────────────────────────────────────

async def tts_one(text, path, sem):
    err = None
    async with sem:
        for attempt in range(4):
            try:
                await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path))
                if path.exists() and path.stat().st_size > 1000:
                    return
            except Exception as e:  # noqa: BLE001
                err = e
            await asyncio.sleep(2 + attempt * 3)
    raise RuntimeError(f"TTS 실패: {text[:30]}… ({err})")


def duration(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-i", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


async def make_clip(tab, f, stats):
    await tab.open(f)
    T0, D = f["T0"], f["D"]
    end = await tab.anim_end()
    tmp = f["clip"].with_suffix(".part.mp4")
    if end <= T0 + 1e-3:  # 정지 화면
        await tab.seek(T0)
        png = f["clip"].with_suffix(".png")
        png.write_bytes(await tab.shot("png"))
        cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-i", str(png),
               "-i", str(f["mp3"]), "-vf", TO_YUV, "-af", "apad", *VENC, *AENC, "-t", f"{D:.3f}", str(tmp)]
        p = await asyncio.create_subprocess_exec(*cmd)
        await p.wait()
        png.unlink(missing_ok=True)
        stats["still"] += 1
    else:
        n = max(1, math.ceil((min(end, T0 + D) - T0) * FPS))
        cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
               "-c:v", "mjpeg", "-i", "-", "-i", str(f["mp3"]),
               "-vf", f"{TO_YUV},tpad=stop_mode=clone:stop_duration={D:.3f}", "-af", "apad", *VENC, *AENC, "-t", f"{D:.3f}", str(tmp)]
        p = await asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.PIPE)
        for i in range(n):
            await tab.seek(T0 + i / FPS)
            p.stdin.write(await tab.shot("jpeg"))
            await p.stdin.drain()
        p.stdin.close()
        await p.wait()
        stats["frames"] += n
        stats["anim"] += 1
    if p.returncode != 0 or not tmp.exists():
        raise RuntimeError(f"클립 인코딩 실패: {f['scene']} step{f['step']} {f['cap'][:20]}")
    os.replace(tmp, f["clip"])
    stats["done"] += 1
    if stats["done"] % 20 == 0:
        print(f"  클립 {stats['done']}/{stats['total']} · 움직임 프레임 {stats['frames']}장", flush=True)


async def _capture(need):
    stats = {"done": 0, "total": len(need), "frames": 0, "still": 0, "anim": 0}
    q = asyncio.Queue()
    for f in need:
        q.put_nowait(f)

    async def worker():
        async with Browser() as br:
            tab = await br.tab()
            while not q.empty():
                f = q.get_nowait()
                await make_clip(tab, f, stats)

    await asyncio.gather(*(worker() for _ in range(min(PAGES, len(need)))))
    return stats


def prepare_audio(topic, sents):
    """문장마다 TTS mp3를 만들고(캐시) 실제 길이로 타임라인을 붙인다."""
    cache = topic / "cache"
    (cache / "tts").mkdir(parents=True, exist_ok=True)
    jobs = {}
    for f in sents:
        f["mp3"] = cache / "tts" / f"{h(VOICE, RATE, f['text'])}.mp3"
        if not f["mp3"].exists():
            jobs[str(f["mp3"])] = (f["text"], f["mp3"])
    print(f"TTS {len(jobs)}개 생성 (캐시 {len({str(f['mp3']) for f in sents}) - len(jobs)}개)")

    async def run_tts():
        sem = asyncio.Semaphore(3)
        await asyncio.gather(*(tts_one(t, p, sem) for t, p in jobs.values()))
    if jobs:
        asyncio.run(run_tts())

    durs_file = cache / "durations.json"
    durs = json.loads(durs_file.read_text(encoding="utf-8")) if durs_file.exists() else {}
    with ThreadPoolExecutor(6) as ex:
        missing = [f["mp3"] for f in sents if f["mp3"].name not in durs]
        for p, d in zip(missing, ex.map(duration, missing)):
            durs[p.name] = d
    durs_file.write_text(json.dumps(durs), encoding="utf-8")
    timeline(sents, lambda f: durs[f["mp3"].name])


def scene_offsets(sents):
    """장면이 영상 전체에서 시작하는 시각(초)."""
    off, acc = {}, 0.0
    for f in sents:
        if f["si"] not in off:
            off[f["si"]] = acc
            acc += f["scene_len"]
    return off, acc


def cmd_times(topic, only):
    spec, sents, problems = load(topic)
    for p in problems:
        print("PROBLEM:", p)
    prepare_audio(topic, sents)
    off, total = scene_offsets(sents)
    print("영상 시각  장면 단계  단계 안 시각  길이  자막")
    for f in sents:
        if only and f["scene"] not in only:
            continue
        st = f["starts"][kstr(f["step"])]
        print(f"{off[f['si']] + f['T0']:8.1f}s  {f['scene']} step{kstr(f['step'])}  +{f['T0'] - st:5.1f}s  "
              f"{f['D']:4.1f}s  {f['cap'][:40]}")
    print(f"총 {int(total // 60)}분 {total % 60:04.1f}초 ({total / 60:.2f}분)")


def cmd_shots(topic, only):
    spec, sents, problems = load(topic)
    for p in problems:
        print("PROBLEM:", p)
    prepare_audio(topic, sents)
    out = topic / "shots"
    out.mkdir(exist_ok=True)
    groups = {}
    for f in sents:
        if only and f["scene"] not in only:
            continue
        groups.setdefault((f["scene"], f["step"]), []).append(f)
    asyncio.run(_shots(groups, out))


async def _shots(groups, out):
    async with Browser() as br:
        tab = await br.tab()
        for k, fs in groups.items():
            s0 = fs[0]["starts"][kstr(fs[0]["step"])]
            e = fs[-1]["T0"] + fs[-1]["D"]
            L = e - s0
            times = [s0 + min(1.0, L * .2), s0 + .35 * L, s0 + .7 * L, e - .05]
            shots, cur = [], None
            for T in times:   # 그 시각에 나오는 문장(자막)의 화면을 연다
                f = [x for x in fs if x["T0"] <= T + 1e-6][-1]
                if f is not cur:
                    await tab.open(f)
                    cur = f
                await tab.seek(T)
                shots.append(await tab.shot("jpeg"))
            png = out / f"{k[0]}_step{kstr(k[1])}.png"
            sheet4(shots, [f" +{T - s0:.1f}s" for T in times], "#1d6f42").save(png)
            print("saved", png)
            await warn_overflow(tab, f)


def cmd_render(topic, only):
    spec, sents, problems = load(topic)
    if problems:
        for p in problems:
            print("PROBLEM:", p)
        raise SystemExit("check 문제를 먼저 고칠 것")
    (topic / "cache" / "clip").mkdir(parents=True, exist_ok=True)
    cache = topic / "cache"

    # 1) TTS
    prepare_audio(topic, sents)

    # 2) 클립(프레임 캡처 + 인코딩)
    if only:
        sents = [f for f in sents if f["scene"] in only]
    css_js = (TOOL / "slide.css").read_bytes() + (TOOL / "slide.js").read_bytes()
    for f in sents:
        key = h(f["html"], f["step"], f["cap"], f["tag"], f"{f['progress']:.4f}", json.dumps(f["starts"], sort_keys=True),
                f"{f['T0']:.3f}", f"{f['D']:.3f}", f["mp3"].name, css_js, FPS, " ".join(VENC), TO_YUV)
        f["clip"] = cache / "clip" / f"{key}.mp4"
    need = [f for f in sents if not f["clip"].exists()]
    print(f"클립 {len(need)}개 만들기 (캐시 {len(sents) - len(need)}개)", flush=True)
    if need:
        st = asyncio.run(_capture(need))
        print(f"  정지 화면 클립 {st['still']}개 · 움직임 클립 {st['anim']}개 · 움직임 프레임 {st['frames']}장")

    # 3) 이어 붙이기
    out = Path(spec["output"]) if not only else topic / "partial.mp4"
    if not out.is_absolute():
        out = topic / out
    out.parent.mkdir(parents=True, exist_ok=True)
    lst = topic / "concat.txt"
    lst.write_text("".join(f"file '{f['clip'].as_posix()}'\n" for f in sents), encoding="utf-8")
    tmp_out = out.with_name(out.stem + ".rendering.mp4")
    subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:v", "copy", *AENC, "-movflags", "+faststart", str(tmp_out)], check=True)
    os.replace(tmp_out, out)
    total = duration(out)
    print(f"완료: {out} · {total / 60:.1f}분 · {out.stat().st_size / 1e6:.1f} MB · 문장 {len(sents)}개")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        raise SystemExit(1)
    topic = Path(sys.argv[1]).resolve()
    cmd = sys.argv[2]
    rest = [a for a in sys.argv[3:] if a != "--scenes"]
    if cmd == "check":
        raise SystemExit(0 if cmd_check(topic) else 1)
    if cmd == "preview":
        cmd_preview(topic, set(rest))
    elif cmd == "times":
        cmd_times(topic, set(rest))
    elif cmd == "shots":
        cmd_shots(topic, set(rest))
    elif cmd == "render":
        cmd_render(topic, set(rest))
    else:
        print(__doc__)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
