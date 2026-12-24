# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "edge-tts>=7.2,<8",
#   "imageio-ffmpeg>=0.6,<1",
#   "numpy>=1.26,<3",
#   "pillow>=10.4,<13",
#   "playwright>=1.65,<2",
# ]
# ///
"""把 learn/<技術>/video/ 的旁白稿與場景做成影片：voice 產生旁白語音，sheet 把每一段抽格拼成總覽圖，
render 只錄有改動的段落並合成上一層的 video.mp4，再檢查成品。結果以 JSON 寫到 stdout。
結束碼：0 成功；1 輸入有錯或檢查沒通過；3 找不到瀏覽器。"""

import argparse
import asyncio
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
VOICE_NAME = "zh-TW-HsiaoChenNeural"
VOICE_RATE = "+4%"
FPS = 60
RATE = 48000
SIZE = {"width": 1920, "height": 1080}
CHUNK = (120, 300)
WORKERS = max(2, min(10, (os.cpu_count() or 4) * 5 // 8))
SMALL = (64, 36)
STILL_LIMIT = 2.5
SHOW_LIMIT = 14
EXIT_NO_BROWSER = 3
INSTALL_HINT = "uv run --with playwright playwright install chromium"
VIDEO_OPTIONS = [
    "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p",
    "-c:v", "libx264", "-preset", "fast", "-tune", "animation", "-crf", "25", "-threads", "2",
    "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
]


class InputError(Exception):
    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def clean(value: str) -> str:
    return re.sub(r"[\W_]", "", value)


# ---------- 旁白 ----------

def load_script(folder: Path) -> list:
    path = folder / "script.json"
    if not path.is_file():
        raise InputError(f"找不到 {path}，請先照 templates/script.json 撰寫旁白稿。")
    try:
        parts = json.loads(path.read_text(encoding="utf-8")).get("parts")
    except (json.JSONDecodeError, AttributeError) as error:
        raise InputError(f"{path} 不是正確的 JSON：{error}") from error
    if not isinstance(parts, list) or not parts:
        raise InputError(f"{path} 的 parts 必須是至少一段的清單。")
    for number, part in enumerate(parts, 1):
        lines = part.get("lines") if isinstance(part, dict) else None
        if not isinstance(lines, list) or not lines or not all(isinstance(x, dict) and clean(str(x.get("text", ""))) for x in lines):
            raise InputError(f"{path} 第 {number} 段的 lines 必須是清單，每一句都要有 text。")
        if lines[-1].get("think"):
            raise InputError(f"{path} 第 {number} 段的最後一句不能標 think，後面要接解法的旁白。")
    return parts


def voice_path(folder: Path, text: str) -> Path:
    key = hashlib.sha1(f"{VOICE_NAME}{VOICE_RATE}{text}".encode()).hexdigest()[:12]
    return folder / "voice" / f"{key}.mp3"


async def speak(folder: Path, text: str, gate: asyncio.Semaphore) -> bool:
    import edge_tts

    path = voice_path(folder, text)
    if path.with_suffix(".json").is_file():
        return False
    async with gate:
        for attempt in range(4):
            audio, words = b"", []
            try:
                async for piece in edge_tts.Communicate(text, VOICE_NAME, rate=VOICE_RATE, boundary="WordBoundary").stream():
                    if piece["type"] == "audio":
                        audio += piece["data"]
                    elif piece["type"] == "WordBoundary" and clean(piece["text"]):
                        start = piece["offset"] / 1e7
                        words.append([piece["text"], round(start, 3), round(start + piece["duration"] / 1e7, 3)])
                if audio and words:
                    break
            except Exception as error:  # 連線失敗的類型很多，一律重試
                log(f"語音服務連線失敗，重試第 {attempt + 1} 次：{error}")
            await asyncio.sleep(2)
        else:
            raise InputError(f"產生不了這一句的語音，請確認網路連得到語音服務：{text}")
    path.write_bytes(audio)
    path.with_suffix(".json").write_text(json.dumps({"text": text, "words": words}, ensure_ascii=False), encoding="utf-8")
    return True


def load_voice(folder: Path, parts: list) -> list:
    result = []
    for part in parts:
        lines = []
        for line in part["lines"]:
            path = voice_path(folder, line["text"]).with_suffix(".json")
            if not path.is_file():
                raise InputError(f"這一句還沒有語音，請先執行 voice：{line['text']}")
            lines.append({**json.loads(path.read_text(encoding="utf-8")), "think": bool(line.get("think"))})
        result.append(lines)
    return result


def missing_words(voice: list) -> list:
    return [
        {"part": n, "text": line["text"], "spoken": "".join(w[0] for w in line["words"])}
        for n, lines in enumerate(voice, 1) for line in lines
        if clean("".join(w[0] for w in line["words"])) != clean(line["text"])
    ]


async def make_voice(folder: Path) -> dict:
    parts = load_script(folder)
    (folder / "voice").mkdir(exist_ok=True)
    gate = asyncio.Semaphore(6)
    texts = list(dict.fromkeys(line["text"] for part in parts for line in part["lines"]))
    made = await asyncio.gather(*(speak(folder, text, gate) for text in texts))
    voice = load_voice(folder, parts)
    # 停頓的預設長度與 templates/film.js 的 go() 相同
    pause = lambda lines, last: .75 + sum(2.4 if line["think"] else .5 for line in lines[:-1]) + (4 if last else 1.4)
    seconds = [round(sum(line["words"][-1][2] for line in lines) + pause(lines, n == len(voice)), 1) for n, lines in enumerate(voice, 1)]
    missing = missing_words(voice)
    return {
        "ok": not missing, "new_lines": sum(made), "part_seconds": seconds, "film_seconds": round(sum(seconds), 1),
        "missing_words": missing,
        "parts": [[{"line": i, "words": " ".join(w[0] for w in line["words"])} for i, line in enumerate(lines)] for lines in voice],
    }


# ---------- 畫面 ----------

def build_page(folder: Path, voice: list, number: int) -> tuple:
    scene, props = folder / f"scene-{number}.js", folder / "props.js"
    for path in (scene, props):
        if not path.is_file():
            raise InputError(f"找不到 {path}，請照 templates/scene.js 與 templates/props.js 撰寫。")
    film = {"part": number, "first": number == 1, "last": number == len(voice), "lines": voice[number - 1]}
    film_json = json.dumps(film, ensure_ascii=False)
    shell, engine = TEMPLATES / "film.html", TEMPLATES / "film.js"
    digest = hashlib.sha1("\0".join([film_json, " ".join(VIDEO_OPTIONS), *(p.read_text(encoding="utf-8") for p in (shell, engine, props, scene))]).encode()).hexdigest()
    page = shell.read_text(encoding="utf-8")
    for key, value in {"film_json": film_json.replace("</", "<\\/"), "engine_url": engine.as_uri(), "props_url": props.as_uri(), "scene_url": scene.as_uri()}.items():
        page = page.replace("{{" + key + "}}", value)
    path = folder / "build" / f"part-{number}.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path, digest


async def launch(playwright):
    """先用 Playwright 的 Chromium，沒有時改用電腦上已安裝的 Chrome 或 Edge。"""
    for channel in (None, "chrome", "msedge"):
        try:
            return await playwright.chromium.launch(channel=channel)
        except Exception as error:
            if "Executable doesn't exist" not in str(error) and "is not found" not in str(error):
                raise
    raise InputError(f"找不到 Chromium、Chrome 或 Edge。請先詢問使用者，同意後執行：{INSTALL_HINT}", EXIT_NO_BROWSER)


async def open_page(browser, path: Path) -> tuple:
    page = await browser.new_page(viewport=SIZE)
    errors = []
    page.on("pageerror", lambda e: errors.append(e.message + "".join(re.findall(r"\n\s+at [^\n]*(?:scene-\d+|props)\.js:\d+[^\n]*", e.stack or "")[:2])))
    await page.goto(path.as_uri())
    if not errors and not await page.evaluate("async () => window.gsap && window.ready ? await ready() : false"):
        errors.append("動畫工具或字型沒有載入，請確認網路連得到 cdn.jsdelivr.net 與 fonts.googleapis.com。")
    if errors:
        raise InputError(f"{path.stem} 的畫面有錯：" + "；".join(errors))
    return page, await page.context.new_cdp_session(page), await page.evaluate("info()")


async def shoot(page, cdp, at: float) -> bytes:
    await page.evaluate("t => { seek(t); }", at)
    shot = await cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92, "optimizeForSpeed": True})
    return base64.b64decode(shot["data"])


def grid(images: list, labels: list, columns: int, width: int, path: Path) -> None:
    height = width * 9 // 16
    rows = (len(images) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * (width + 6), rows * (height + 24)), "#888")
    pen = ImageDraw.Draw(sheet)
    for i, (image, label) in enumerate(zip(images, labels)):
        x, y = i % columns * (width + 6), i // columns * (height + 24)
        sheet.paste(image.convert("RGB").resize((width, height), Image.LANCZOS), (x, y + 20))
        pen.text((x + 4, y + 4), label, fill="#000")
    sheet.save(path, quality=88)


async def make_sheet(folder: Path, only: list, times: list) -> dict:
    from playwright.async_api import async_playwright

    voice = load_voice(folder, load_script(folder))
    numbers = pick(only, len(voice))
    result = []
    async with async_playwright() as playwright:
        browser = await launch(playwright)

        async def one(number: int) -> None:
            path, _ = build_page(folder, voice, number)
            try:
                page, cdp, info = await open_page(browser, path)
            except InputError as error:
                result.append({"part": number, "error": str(error)})
                return
            end = info["DUR"]
            # 每句字幕快說完時各看一格，加上最後一格
            points = [t for t in times if t < end] or [round(a + (b - a) * .75, 2) for _, a, b in info["SUB"]] + [round(end - .8, 2)]
            shots = [Image.open(io.BytesIO(await shoot(page, cdp, t))) for t in points]
            target = folder / "build" / f"sheet-{number}{'-at' if times else ''}.jpg"
            grid(shots, [f"{t:.2f}" for t in points], 4, 600, target)
            await page.close()
            result.append({"part": number, "seconds": end, "line_starts": [round(t, 2) for t in info["T0"]], "sheet": str(target)})

        gate = asyncio.Semaphore(5)

        async def guarded(number: int) -> None:
            async with gate:
                await one(number)

        await asyncio.gather(*(guarded(n) for n in numbers))
        await browser.close()
    result.sort(key=lambda x: x["part"])
    return {"ok": not any("error" in x for x in result), "parts": result}


def pick(only: list, total: int) -> list:
    wrong = [n for n in only if not 1 <= n <= total]
    if wrong:
        raise InputError(f"--part 只能填 1 到 {total}，收到 {wrong}。")
    return only or list(range(1, total + 1))


async def record(playwright, path: Path, first: int, stop: int, target: Path) -> None:
    browser = await launch(playwright)
    page, cdp, _ = await open_page(browser, path)
    encoder = await asyncio.create_subprocess_exec(
        FFMPEG, "-y", "-loglevel", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-", *VIDEO_OPTIONS, str(target),
        stdin=asyncio.subprocess.PIPE)
    for frame in range(first, stop):
        encoder.stdin.write(await shoot(page, cdp, frame / FPS))
        await encoder.stdin.drain()
    encoder.stdin.close()
    await encoder.wait()
    await browser.close()
    if encoder.returncode:
        raise InputError(f"{target.name} 編碼失敗，請看上方 ffmpeg 的訊息。")


async def record_parts(folder: Path, voice: list) -> tuple:
    from playwright.async_api import async_playwright

    build, jobs, manifests, recorded = folder / "build", [], [], []
    pages = {}
    async with async_playwright() as playwright:
        browser = await launch(playwright)
        for number in range(1, len(voice) + 1):
            path, digest = build_page(folder, voice, number)
            record_file = build / f"part-{number}.json"
            old = json.loads(record_file.read_text(encoding="utf-8")) if record_file.is_file() else {}
            if old.get("digest") == digest and all((build / name).is_file() for name in old["files"]):
                manifests.append(old)
                continue
            page, _, info = await open_page(browser, path)
            await page.close()
            pages[number] = path
            manifests.append({"digest": digest, "frames": round(info["DUR"] * FPS), **info})
            record_file.unlink(missing_ok=True)
            recorded.append(number)
        await browser.close()
        size = min(CHUNK[1], max(CHUNK[0], sum(manifests[n - 1]["frames"] for n in recorded) // WORKERS + 1))
        for number in recorded:
            total = manifests[number - 1]["frames"]
            pieces = -(-total // size)
            files = manifests[number - 1]["files"] = [f"part-{number}-{k}.mp4" for k in range(pieces)]
            jobs += [(pages[number], total * k // pieces, total * (k + 1) // pieces, build / files[k]) for k in range(pieces)]
        if jobs:
            log(f"錄製第 {recorded} 段，共 {sum(j[2] - j[1] for j in jobs)} 格")
        gate = asyncio.Semaphore(WORKERS)

        async def one(job: tuple) -> None:
            async with gate:
                await record(playwright, *job)

        await asyncio.gather(*(one(job) for job in jobs))
    for number in recorded:
        (build / f"part-{number}.json").write_text(json.dumps(manifests[number - 1]), encoding="utf-8")
    return manifests, recorded


# ---------- 聲音 ----------

def make_sounds() -> dict:
    random = np.random.default_rng(3)
    span = lambda d: np.arange(int(d * RATE)) / RATE
    env = lambda t, a, d: np.minimum(1, t / a) * np.exp(-t / d)
    sine = lambda f, t: np.sin(2 * np.pi * f * t)

    def low(x, cut):
        cut = np.broadcast_to(cut, x.shape)
        k, y, out = 1 - np.exp(-2 * np.pi * cut / RATE), 0.0, np.empty_like(x)
        for i in range(len(x)):
            y += (x[i] - y) * k[i]
            out[i] = y
        return out

    noise = lambda d: random.uniform(-1, 1, int(d * RATE))

    def mix(*xs):
        out = np.zeros(max(map(len, xs)))
        for x in xs:
            out[:len(x)] += x
        return out

    late = lambda x, d: np.concatenate([np.zeros(int(d * RATE)), x])
    tone = lambda f, d, g=1.0: g * env(span(d * 5), .003, d) * (sine(f, span(d * 5)) + .25 * sine(f * 2, span(d * 5)))

    def click(cut, d, g):
        x = noise(d * 6)
        x = low(x - low(x, 900), cut)
        return x * g * env(np.arange(len(x)) / RATE, .0005, d)

    def wind(d, a, b, g):
        t = span(d)
        return low(noise(d), a + (b - a) * np.sin(np.pi * t / d)) * np.sin(np.pi * t / d) ** 2 * 1.6 * g

    t2, t5, t9, t95 = span(.2), span(.5), span(.9), span(.95)
    pop = span(.16)
    slam_noise = low(noise(.5), 1800)
    return {
        "pop": .5 * env(pop, .003, .035) * np.sin(2 * np.pi * (380 * pop + 1700 * pop * pop)),
        "tick": click(5000, .008, .5),
        "key": mix(click(3500, .012, .9), .5 * env(t2, .002, .03) * sine(140, t2), late(click(5000, .008, .4), .09)),
        "thud": .75 * env(t5, .003, .09) * np.sin(2 * np.pi * (60 * t5 + 7 * (1 - np.exp(-t5 * 18)))),
        "whoosh": wind(.5, 250, 1900, .55),
        "shutter": mix(click(7000, .014, 1), late(click(4500, .02, .9), .07), late(.25 * env(t2, .002, .03) * sine(210, t2), .07)),
        "clip": mix(click(6000, .008, .7), tone(1250, .02, .12)),
        "ding": mix(tone(784, .22, .2), late(tone(1175, .35, .2), .1)),
        "crack": mix(click(6000, .03, 1), late(click(3500, .05, .8), .05), late(click(5000, .03, .5), .13), .5 * env(t5, .002, .1) * sine(75, t5)),
        "slam": mix(.95 * env(t9, .002, .16) * np.sin(2 * np.pi * (48 * t9 + 9 * (1 - np.exp(-t9 * 16)))), slam_noise * 1.6 * env(np.arange(len(slam_noise)) / RATE, .001, .08)),
        "rewind": .13 * np.sin(np.pi * t95 / .95) * np.sin(2 * np.pi * (300 * t95 + 500 * t95 * t95 + 18 * np.sin(2 * np.pi * 11 * t95) / 6)),
    }


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", str(path), "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<i2") / 32768


def make_audio(folder: Path, voice: list, manifests: list, target: Path) -> int:
    sounds, tracks = make_sounds(), []
    for lines, manifest in zip(voice, manifests):
        track = np.zeros(manifest["frames"] * RATE // FPS)

        def put(clip: np.ndarray, start: float, gain: float) -> None:
            at = max(0, round(start * RATE))
            piece = clip[:max(0, len(track) - at)]
            track[at:at + len(piece)] += piece * gain

        for start, name in manifest["SFX"]:
            if name not in sounds:
                raise InputError(f"沒有「{name}」這個音效，可以用的是：{'、'.join(sounds)}")
            put(sounds[name], start, .5)
        for line, start in zip(lines, manifest["T0"]):
            put(decode(voice_path(folder, line["text"])), start, 1.25)
        tracks.append(track)
    whole = np.concatenate(tracks)
    # 超過上限的尖峰用柔和的方式壓下來，旁白音量維持一致
    whole = np.clip(np.tanh(whole * .95) / np.tanh(1.3) * .92, -1, 1)
    with wave.open(str(target), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((whole * 32767).astype("<i2").tobytes())
    return len(whole)


# ---------- 合成與檢查 ----------

def small_frames(video: Path) -> np.ndarray:
    raw = subprocess.run(
        [FFMPEG, "-loglevel", "error", "-i", str(video), "-vf", f"scale={SMALL[0]}:{SMALL[1]}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, SMALL[0] * SMALL[1], 3)


def changed(frames: np.ndarray, lag: int) -> np.ndarray:
    out = np.zeros(max(0, len(frames) - lag))
    for start in range(0, len(out), 1500):
        stop = min(start + 1500, len(out))
        gap = np.abs(frames[start:stop].astype(np.int16) - frames[start + lag:stop + lag]).sum(axis=2)
        out[start:stop] = (gap > 60).mean(axis=1)
    return out


def find_flashes(frames: np.ndarray, expected: list) -> list:
    """前後畫面很像、中間 1 到 4 格卻差很多；快門、震動與搖擺本來就會這樣，排除。"""
    apart = {lag: changed(frames, lag) for lag in range(1, 6)}
    hits, skip = [], -1
    for i in range(len(apart[5])):
        step = apart[1][i]
        if i < skip or step < .004:
            continue
        for wide in range(1, 5):
            if apart[wide + 1][i] < step * .25:
                at = (i + 1) / FPS
                if not any(a - .05 <= at <= b + .1 for a, b in expected):
                    hits.append({"at": round(at, 2), "frames": wide, "area": round(float(step), 3)})
                skip = i + wide + 1
                break
    return sorted(hits, key=lambda hit: -hit["area"])


def find_stills(frames: np.ndarray) -> list:
    same = np.concatenate([(frames[1:] == frames[:-1]).all(axis=(1, 2)), [False]])
    result, start = [], None
    for i, still in enumerate(same):
        if still and start is None:
            start = i
        elif not still and start is not None:
            if (i - start) / FPS > STILL_LIMIT:
                result.append({"at": round(start / FPS, 2), "seconds": round((i - start) / FPS, 2)})
            start = None
    return result


def frame_strip(video: Path, hits: list, target: Path) -> None:
    images, labels = [], []
    for hit in hits[:SHOW_LIMIT]:
        first = max(0, round(hit["at"] * FPS) - 1)
        raw = subprocess.run(
            [FFMPEG, "-loglevel", "error", "-ss", f"{max(0, (first - .5) / FPS):.4f}", "-i", str(video), "-frames:v", "6", "-vf", "scale=400:225", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            check=True, capture_output=True).stdout
        for k in range(len(raw) // (400 * 225 * 3)):
            images.append(Image.frombytes("RGB", (400, 225), raw[k * 400 * 225 * 3:(k + 1) * 400 * 225 * 3]))
            labels.append(f"{(first + k) / FPS:.3f}")
        while len(images) % 6:
            images.append(Image.new("RGB", (400, 225), "#888"))
            labels.append("")
    grid(images, labels, 6, 400, target)


async def make_film(folder: Path) -> dict:
    began = time.time()
    voice = load_voice(folder, load_script(folder))
    manifests, recorded = await record_parts(folder, voice)
    build, video = folder / "build", folder.parent / "video.mp4"
    samples = make_audio(folder, voice, manifests, build / "sound.wav")
    (build / "list.txt").write_text("".join(f"file '{name}'\n" for m in manifests for name in m["files"]), encoding="utf-8")
    subprocess.run(
        [FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(build / "list.txt"), "-i", str(build / "sound.wav"),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(video)], check=True)
    frames = small_frames(video)
    starts, expected, clock = [], [], 0.0
    for manifest in manifests:
        starts.append(round(clock, 2))
        expected += [(clock + a, clock + b) for a, b in manifest["FX"]]
        clock += manifest["frames"] / FPS
    flashes, stills, missing = find_flashes(frames, expected), find_stills(frames), missing_words(voice)
    strip = build / "check.jpg"
    if flashes:
        frame_strip(video, flashes, strip)
    same_length = abs(len(frames) / FPS - samples / RATE) < .05
    return {
        "ok": same_length and not stills and not missing,
        "video": str(video.resolve()), "seconds": round(len(frames) / FPS, 2), "megabytes": round(video.stat().st_size / 1048576, 1),
        "part_starts": starts, "recorded_parts": recorded, "kept_parts": [n for n in range(1, len(voice) + 1) if n not in recorded],
        "checks": {
            "same_length": same_length, "still_too_long": stills, "missing_words": missing,
            "suspicious_flashes": flashes[:SHOW_LIMIT], "more_flashes": max(0, len(flashes) - SHOW_LIMIT), "flash_frames": str(strip) if flashes else None,
        },
        "took_seconds": round(time.time() - began),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, note in {"voice": "產生旁白語音與每個字的時間", "sheet": "把每一段抽格拼成總覽圖", "render": "錄製、合成並檢查"}.items():
        command = commands.add_parser(name, help=note)
        command.add_argument("folder", type=Path, help="影片資料夾，例如 learn/git/video")
        if name == "sheet":
            command.add_argument("--part", type=int, action="append", default=[], help="只看第幾段，可重複；不填是全部")
            command.add_argument("--at", type=float, action="append", default=[], help="只看這一段的第幾秒，可重複；不填是每句字幕一格")
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    os.environ.pop("SSLKEYLOGFILE", None)
    args = parse_args()
    folder = args.folder.resolve()
    try:
        if args.command == "voice":
            result = asyncio.run(make_voice(folder))
        elif args.command == "sheet":
            result = asyncio.run(make_sheet(folder, args.part, args.at))
        else:
            result = asyncio.run(make_film(folder))
    except InputError as error:
        print(f"錯誤：{error}", file=sys.stderr)
        return error.code
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
