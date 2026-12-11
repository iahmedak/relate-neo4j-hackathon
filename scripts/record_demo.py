#!/usr/bin/env python3
"""Record the 1-2 minute demo: real UI, real MCP output, Windows narration.

This is a production script, not part of the app runtime. It needs:

  * Playwright for Python with Chromium installed (the system Python has it)
  * `edge-tts` for the neural narration (falls back to Windows SAPI)
  * ffmpeg on PATH

Run from the repo root:

    python scripts/record_demo.py

It rebuilds the store, starts the UI on port 8766, records a 1440x1000 video,
generates narration per scene, muxes docs/demo.mp4, then rebuilds the store so
the committed data stays pristine.
"""

from __future__ import annotations

import html
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
if not VENV_PYTHON.exists():
    VENV_PYTHON = ROOT / ".venv" / "bin" / "python"
DOCS = ROOT / "docs"
OUT = DOCS / "demo.mp4"
PORT = 8766
BASE = f"http://127.0.0.1:{PORT}"
EDGE_VOICE = os.environ.get("DEMO_VOICE", "en-US-AvaNeural")

SCENES = [
    {
        "caption": "A memory graph with a switch on every memory.",
        "narration": (
            "Coding agents remember everything, or nothing. This is Memory Dial: "
            "a memory graph where every memory has a switch. Here is the whole graph; "
            "every note in the palace is a memory you can switch."
        ),
        "min": 8.0,
    },
    {
        "caption": "Ask a question. The answer leads with the active memories and their paths.",
        "narration": (
            "I ask how export pagination works. Two active memories answer, and the answer "
            "puts their paths first: memory, checkpoint, session, agent. The map below "
            "traces the selected memory."
        ),
        "min": 10.5,
    },
    {
        "caption": "Nearby memories: paths two to four hops through checkpoints and sessions.",
        "narration": (
            "A note also shows what was decided around it. Relate walks two to four hops "
            "through the checkpoint and session, so related decisions surface without a "
            "fixed join."
        ),
        "min": 8.5,
    },
    {
        "caption": "Switch one memory off. The node stays; the answer changes.",
        "narration": (
            "Switch the cursor decision off. The node stays in the graph, dimmed, but "
            "the answer changes. Now only the 500-row cap is used, and the path proves it."
        ),
        "min": 9.5,
    },
    {
        "caption": "Superseded memories stay. Turn one on to see the conflict.",
        "narration": (
            "Switch it back on. The older offset decision was superseded, so it's off. "
            "Turn it on, and the answer doesn't pick silently: it flags the conflict and "
            "shows both paths. I'll switch the stale one back off."
        ),
        "min": 12.0,
    },
    {
        "caption": "Reset all memories. Nothing is deleted. Undo restores the set.",
        "narration": (
            "Reset all memories. Every switch goes off, and the answer has no memory path. "
            "But nothing is deleted: the reset is an event in the graph, and Undo restores "
            "the previous set."
        ),
        "min": 12.0,
    },
    {
        "caption": "Compare: no memory, one memory, full set — side by side.",
        "narration": (
            "Compare runs the same question against no memory, one memory, and the full "
            "set, side by side. The store is not modified."
        ),
        "min": 8.5,
    },
    {
        "caption": "MCP reads the same switches. Inactive memories never reach the agent.",
        "narration": (
            "Here is the same store through MCP. I switch off the import error note. "
            "The server now returns six active memories for main, and the nightly-import "
            "answer only has the retry decision. Inactive memories never reach the agent."
        ),
        "min": 12.0,
    },
    {
        "caption": "Memory Dial — context you can switch.",
        "narration": (
            "Relate keeps the graph in one file. The UI and the MCP server open it per "
            "request. Memory Dial: context you can switch."
        ),
        "min": 8.0,
    },
]

CAPTION_JS = """
(() => {
  if (document.getElementById('demo-caption')) return;
  const style = document.createElement('style');
  style.textContent = `
    .stage { padding-bottom: 112px !important; }
    #demo-caption {
      position: fixed; left: 0; right: 0; bottom: 0; z-index: 99999;
      padding: 18px 24px 20px; text-align: center; pointer-events: none;
      background: linear-gradient(180deg, rgba(10,12,16,0), rgba(10,12,16,.94) 45%);
      opacity: 0; transition: opacity .22s ease;
      font: 600 19px/1.35 ui-sans-serif, system-ui, sans-serif;
    }
    #demo-caption span {
      display: inline-block; max-width: 1120px; padding: 9px 18px;
      color: #f7f7f5; background: rgba(12,14,18,.82);
      border: 1px solid rgba(255,255,255,.16); border-radius: 10px;
      box-shadow: 0 10px 30px rgba(0,0,0,.25);
    }
  `;
  document.head.appendChild(style);
  const cap = document.createElement('div');
  cap.id = 'demo-caption';
  cap.innerHTML = '<span></span>';
  document.body.appendChild(cap);
  window.setCaption = (text) => {
    cap.querySelector('span').textContent = text;
    cap.style.opacity = text ? '1' : '0';
  };
  window.highlight = (selector) => {
    const el = document.querySelector(selector);
    if (!el) return;
    const old = { outline: el.style.outline, offset: el.style.outlineOffset, shadow: el.style.boxShadow };
    el.style.outline = '3px solid #4fc08d';
    el.style.outlineOffset = '3px';
    el.style.boxShadow = '0 0 0 7px rgba(79,192,141,.22)';
    setTimeout(() => {
      el.style.outline = old.outline;
      el.style.outlineOffset = old.offset;
      el.style.boxShadow = old.shadow;
    }, 1600);
  };
  window.smoothScroll = (selector) => {
    const el = document.querySelector(selector);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  };
  window.stageTop = (smooth = true) => {
    const stage = document.querySelector('.stage');
    if (stage) stage.scrollTo({ top: 0, behavior: smooth ? 'smooth' : 'instant' });
  };
})();
"""

TERMINAL_HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>MCP · Memory Dial</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center;
    background: #0e1014; color: #e7e9ee;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }
  .term { width: min(1180px, 92vw); border: 1px solid #2c313b; border-radius: 12px;
    overflow: hidden; box-shadow: 0 30px 80px rgba(0,0,0,.5); background: #14171d; }
  .bar { display: flex; align-items: center; gap: 8px; padding: 10px 14px;
    border-bottom: 1px solid #2c313b; background: #1b1f27; color: #9aa2b1; font-size: 13px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
  .r { background: #e06c5f; } .y { background: #d8a94a; } .g { background: #56b787; }
  .bar strong { color: #d9dde6; font-weight: 600; margin-left: 8px; }
  pre { margin: 0; padding: 22px 24px 28px; font-size: 16px; line-height: 1.5;
    white-space: pre-wrap; word-break: break-word; }
  .prompt { color: #4fc08d; }
  .dim { color: #8b94a5; }
  .cap { position: fixed; left: 0; right: 0; bottom: 0; padding: 18px 24px 20px;
    text-align: center; font: 600 19px/1.35 ui-sans-serif, system-ui, sans-serif;
    background: linear-gradient(180deg, rgba(10,12,16,0), rgba(10,12,16,.94) 45%); }
  .cap span { display: inline-block; padding: 9px 18px; color: #f7f7f5;
    background: rgba(12,14,18,.82); border: 1px solid rgba(255,255,255,.16);
    border-radius: 10px; }
</style></head>
<body>
  <div class="term">
    <div class="bar"><i class="dot r"></i><i class="dot y"></i><i class="dot g"></i>
      <strong>MCP · stdio</strong><span style="margin-left:auto">memory-dial</span></div>
    <pre id="out"><span class="prompt">$</span> .venv\Scripts\python.exe scripts\mcp_smoke.py --question "Why did the nightly import fail?"
<span class="dim"># the real server reads data/memory-dial.rl read-only</span>
</pre>
  </div>
  <div class="cap"><span>__CAPTION__</span></div>
</body></html>
"""


def log(message: str) -> None:
    print(f"[demo] {message}", flush=True)


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, **kwargs)


def build_store() -> None:
    result = run([str(VENV_PYTHON), "scripts/build_store.py"])
    if result.returncode != 0:
        raise RuntimeError(f"build_store failed:\n{result.stdout}\n{result.stderr}")
    log("store rebuilt")


def wait_for_server(timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/api/health", timeout=1) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("UI server did not start")


def tts(text: str, out: Path, voice: str = EDGE_VOICE) -> None:
    """Neural narration via Edge TTS; Windows SAPI only if that fails."""
    mp3 = out.with_suffix(".mp3")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "edge_tts",
            "--voice",
            voice,
            "--rate=-4%",
            "--text",
            text,
            "--write-media",
            str(mp3),
        ],
        text=True,
        capture_output=True,
    )
    if result.returncode == 0 and mp3.exists():
        converted = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(mp3),
                "-ar",
                "24000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(out),
            ],
            text=True,
            capture_output=True,
        )
        mp3.unlink(missing_ok=True)
        if converted.returncode == 0 and out.exists():
            return
        log(f"edge-tts conversion failed: {converted.stderr.strip()[:200]}")

    log(f"edge-tts failed ({result.stderr.strip()[:160]}); using SAPI fallback")
    text_file = out.with_suffix(".txt")
    text_file.write_text(text, encoding="utf-8")
    script = out.with_suffix(".ps1")
    script.write_text(
        "param([string]$TextPath,[string]$OutPath)\n"
        "Add-Type -AssemblyName System.Speech\n"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        "$s.SelectVoice('Microsoft Zira Desktop')\n"
        "$s.Rate = 1\n"
        "$s.SetOutputToWaveFile($OutPath)\n"
        "$s.Speak((Get-Content -Raw -Encoding UTF8 $TextPath))\n"
        "$s.Dispose()\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            str(text_file),
            str(out),
        ],
        text=True,
        capture_output=True,
    )
    if result.returncode != 0 or not out.exists():
        raise RuntimeError(f"TTS failed:\n{result.stdout}\n{result.stderr}")


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        return handle.getnframes() / float(handle.getframerate())


def build_narration(
    scene_audio: list[Path],
    scene_offsets: list[float],
    scene_durations: list[float],
    out: Path,
) -> None:
    """Lay each scene's voice at its real start offset in the video."""
    with wave.open(str(scene_audio[0]), "rb") as first:
        params = first.getparams()
    rate = params.framerate
    silence = b"\x00" * (params.sampwidth * params.nchannels)

    with wave.open(str(out), "wb") as track:
        track.setparams(params)
        cursor = 0.0
        for audio, offset, duration in zip(scene_audio, scene_offsets, scene_durations):
            gap = max(0.0, offset - cursor)
            track.writeframes(silence * int(rate * gap))
            cursor += gap

            with wave.open(str(audio), "rb") as handle:
                if handle.getparams()[:3] != params[:3]:
                    raise RuntimeError(f"audio format mismatch in {audio}")
                frames = handle.readframes(handle.getnframes())
                seconds = handle.getnframes() / float(handle.getframerate())
            track.writeframes(frames)
            cursor += seconds

            end = offset + duration
            pad = max(0.0, end - cursor)
            track.writeframes(silence * int(rate * pad))
            cursor = end

        track.writeframes(silence * int(rate * 0.3))
    log(f"narration {cursor + 0.3:.1f}s")


def mcp_output() -> str:
    result = run(
        [
            str(VENV_PYTHON),
            "scripts/mcp_smoke.py",
            "--question",
            "Why did the nightly import fail?",
        ],
        timeout=90,
    )
    if result.returncode != 0:
        raise RuntimeError(f"mcp_smoke failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout.strip()


def set_caption(page, text: str) -> None:
    page.evaluate("(text) => window.setCaption(text)", text)


def hold(page, start: float, duration: float) -> None:
    remaining = duration - (time.monotonic() - start)
    if remaining > 0:
        page.wait_for_timeout(int(remaining * 1000))


def record() -> tuple[Path, list[float], list[float], list[Path]]:
    from playwright.sync_api import sync_playwright

    tmp = Path(tempfile.mkdtemp(prefix="memory-dial-demo-"))
    audio_dir = tmp / "audio"
    audio_dir.mkdir()
    scene_audio: list[Path] = []
    for index, scene in enumerate(SCENES, start=1):
        target = audio_dir / f"scene-{index:02d}.wav"
        tts(scene["narration"], target)
        scene_audio.append(target)
        log(f"voice {index:02d}: {wav_duration(target):.1f}s")

    server = subprocess.Popen(
        [str(VENV_PYTHON), "-m", "memdial.app", "--port", str(PORT)],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_server()
        log("server ready")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context = browser.new_context(
                viewport={"width": 1440, "height": 1000},
                record_video_dir=str(tmp / "video"),
                record_video_size={"width": 1440, "height": 1000},
                color_scheme="dark",
                device_scale_factor=1,
            )
            page = context.new_page()
            video_t0 = time.monotonic()
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(BASE, wait_until="domcontentloaded")
            page.wait_for_selector("#memoryList .memory")
            page.evaluate(CAPTION_JS)
            page.wait_for_timeout(400)

            offsets: list[float] = []
            durations: list[float] = []

            def begin(index: int) -> float:
                start = time.monotonic()
                offsets.append(start - video_t0)
                set_caption(page, SCENES[index]["caption"])
                return start

            def finish(index: int, start: float) -> None:
                hold(
                    page,
                    start,
                    max(SCENES[index]["min"], wav_duration(scene_audio[index]) + 0.7),
                )
                durations.append(time.monotonic() - start)

            # 1. Title: show the full graph, then return to the answer-first view
            start = begin(0)
            page.evaluate("window.stageTop(false)")
            page.wait_for_timeout(700)
            page.evaluate("window.highlight('#fullGraphBtn')")
            page.locator("#fullGraphBtn").click()
            page.wait_for_selector("#graphModal:not([hidden]) #fullGraph .node")
            page.wait_for_timeout(2400)
            page.locator("#closeFullGraph").click()
            page.wait_for_timeout(700)
            finish(0, start)

            # 2. Ask, then trace the selected memory in the map
            start = begin(1)
            page.evaluate("window.smoothScroll('#askForm')")
            page.wait_for_timeout(700)
            page.evaluate("window.highlight('.suggestion')")
            page.locator(".suggestion").first.click()
            page.wait_for_selector("#answer .answer-text")
            page.wait_for_timeout(800)
            page.evaluate("window.smoothScroll('#answer')")
            page.wait_for_timeout(900)
            page.evaluate("window.smoothScroll('.map-section')")
            page.wait_for_timeout(2200)
            page.evaluate("window.smoothScroll('#answer')")
            page.wait_for_timeout(500)
            finish(1, start)

            # 3. Nearby memories: variable-length paths through checkpoint/session
            start = begin(2)
            page.evaluate("window.stageTop()")
            page.wait_for_timeout(700)
            page.evaluate("window.highlight('.note-nearby')")
            page.wait_for_timeout(900)
            page.hover(".nearby-chip")
            page.wait_for_timeout(2400)
            finish(2, start)

            # 4. Switch the cursor decision off; the selected node stays, dimmed
            start = begin(3)
            page.evaluate("window.smoothScroll('.memory[data-id=\"m-ck-2-1\"]')")
            page.wait_for_timeout(700)
            page.evaluate("window.highlight('.memory[data-id=\"m-ck-2-1\"] .switch')")
            page.locator('.memory[data-id="m-ck-2-1"] .switch').click()
            page.wait_for_timeout(800)
            page.evaluate("window.smoothScroll('.map-section')")
            page.wait_for_timeout(1700)
            page.evaluate("window.smoothScroll('#answer')")
            page.wait_for_timeout(800)
            finish(3, start)

            # 5. Conflict: cursor on, superseded offset on, hold, then stale one off
            start = begin(4)
            page.evaluate("window.smoothScroll('.memory[data-id=\"m-ck-2-1\"]')")
            page.wait_for_timeout(500)
            page.locator('.memory[data-id="m-ck-2-1"] .switch').click()
            page.wait_for_timeout(600)
            page.evaluate("window.smoothScroll('.memory[data-id=\"m-ck-1-1\"]')")
            page.wait_for_timeout(700)
            page.evaluate("window.highlight('.memory[data-id=\"m-ck-1-1\"] .switch')")
            page.locator('.memory[data-id="m-ck-1-1"] .switch').click()
            page.wait_for_timeout(800)
            page.evaluate("window.smoothScroll('#answer')")
            page.wait_for_timeout(6500)
            page.evaluate("window.smoothScroll('.memory[data-id=\"m-ck-1-1\"]')")
            page.wait_for_timeout(700)
            page.locator('.memory[data-id="m-ck-1-1"] .switch').click()
            page.wait_for_timeout(700)
            page.evaluate("window.smoothScroll('#answer')")
            page.wait_for_timeout(800)
            finish(4, start)

            # 5. Reset and undo
            start = begin(5)
            page.evaluate("window.stageTop()")
            page.wait_for_timeout(600)
            page.evaluate("window.highlight('#resetBtn')")
            page.locator("#resetBtn").click()
            page.wait_for_selector("#banner:not([hidden])")
            page.wait_for_timeout(700)
            page.evaluate("window.highlight('#banner')")
            page.wait_for_timeout(1800)
            page.evaluate("window.smoothScroll('#answer')")
            page.wait_for_timeout(2600)
            page.evaluate("window.stageTop()")
            page.wait_for_timeout(600)
            page.evaluate("window.highlight('#undoBtn')")
            page.wait_for_timeout(800)
            page.locator("#undoBtn").click()
            page.wait_for_timeout(1000)
            page.evaluate("window.smoothScroll('#answer')")
            page.wait_for_timeout(900)
            finish(5, start)

            # 6. Compare
            start = begin(6)
            page.evaluate("window.stageTop()")
            page.wait_for_timeout(500)
            page.evaluate("window.highlight('#compareBtn')")
            page.locator("#compareBtn").click()
            page.wait_for_selector("#compareModal:not([hidden]) .compare-col .answer-text")
            page.wait_for_timeout(1200)
            page.evaluate(
                "document.querySelector('#compareModal .modal-card').scrollTo({top: 160, behavior: 'smooth'})"
            )
            page.wait_for_timeout(1200)
            finish(6, start)
            page.locator("#closeCompare").click()
            page.wait_for_timeout(500)

            # 7. Switch off the import error note, then show MCP output
            start = begin(7)
            page.evaluate("window.smoothScroll('.memory[data-id=\"m-ck-4-1\"]')")
            page.wait_for_timeout(600)
            page.evaluate("window.highlight('.memory[data-id=\"m-ck-4-1\"] .switch')")
            page.locator('.memory[data-id="m-ck-4-1"] .switch').click()
            page.wait_for_timeout(900)

            output = mcp_output()
            terminal = TERMINAL_HTML.replace(
                "__CAPTION__", html.escape(SCENES[7]["caption"])
            )
            page.set_content(terminal)
            page.wait_for_timeout(400)
            page.evaluate(
                """(text) => {
                    const out = document.getElementById('out');
                    const lines = text.split('\\n');
                    let i = 0;
                    const timer = setInterval(() => {
                        if (i >= lines.length) { clearInterval(timer); return; }
                        const line = document.createElement('div');
                        line.textContent = lines[i];
                        out.appendChild(line);
                        i += 1;
                    }, 110);
                }""",
                output,
            )
            page.wait_for_timeout(1000)
            finish(7, start)

            # 8. Close on the restored UI
            page.goto(BASE, wait_until="domcontentloaded")
            page.wait_for_selector("#memoryList .memory")
            page.wait_for_timeout(600)
            page.evaluate(CAPTION_JS)
            start = begin(8)
            # Put the import error note back on so the demo ends at 8 active · 1 off.
            page.evaluate("window.smoothScroll('.memory[data-id=\"m-ck-4-1\"]')")
            page.wait_for_timeout(400)
            page.locator('.memory[data-id="m-ck-4-1"] .switch').click()
            page.wait_for_timeout(700)
            page.evaluate("window.stageTop(false)")
            page.wait_for_timeout(1000)
            finish(8, start)

            context.close()
            video = Path(page.video.path())
            browser.close()
        return video, offsets, durations, scene_audio
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    build_store()
    tmp: Path | None = None
    try:
        video, offsets, durations, scene_audio = record()
        tmp = video.parent.parent
        log(f"video {video} ({video.stat().st_size} bytes)")
        log("offsets " + ", ".join(f"{d:.1f}" for d in offsets))
        log("durations " + ", ".join(f"{d:.1f}" for d in durations))

        narration = video.parent / "narration.wav"
        build_narration(scene_audio, offsets, durations, narration)

        result = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video),
                "-i",
                str(narration),
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-movflags",
                "+faststart",
                str(OUT),
            ],
            text=True,
            capture_output=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg failed:\n{result.stdout}\n{result.stderr}")
        log(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
        return 0
    finally:
        build_store()
        log("store restored")
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
