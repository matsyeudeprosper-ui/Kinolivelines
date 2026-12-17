"""kino_video - Kino's video hands (2026-12-17, owner: promo shorts from animations, screenshots, a client's photos).

One engine: anything a page can show becomes a video. Kino writes an HTML page (CSS animations / Web Animations,
or a window.kinoFrame(t) function for JS-driven scenes); this records it frame by frame, exactly (every animation is
set to the frame's time, nothing depends on the machine's speed), joins the frames with ffmpeg into an MP4 (H.264,
plays everywhere: TikTok, Reels, Shorts, WhatsApp), adds a sound file if he gives one, and makes a contact sheet
(frames side by side) so he can LOOK at his video with his eyes ("see") before he shows it.

Free: ffmpeg + the browser already on the server. No paid service is called here.
"""
import base64
import os
import shutil
import subprocess
import tempfile
import time

FFMPEG = r"C:\KinoWorld\tools\ffmpeg\ffmpeg.exe"
FFPROBE = r"C:\KinoWorld\tools\ffmpeg\ffprobe.exe"

FORMATS = {                     # name -> (width, height)
    "vertical": (1080, 1920),   # TikTok, Reels, Shorts, stories
    "square": (1080, 1080),     # feed posts
    "wide": (1920, 1080),       # YouTube, websites
}
MAX_S = 90.0
MAX_FRAMES = 2700

# sets every animation on the page to time t (ms); a page may also draw itself from window.kinoFrame(t_seconds)
_SEEK_JS = """(ms) => {
  for (const a of document.getAnimations()) { try { a.pause(); a.currentTime = ms; } catch (e) {} }
  for (const v of document.querySelectorAll('video')) { try { v.pause(); v.currentTime = ms / 1000; } catch (e) {} }
  if (typeof window.kinoFrame === 'function') { try { window.kinoFrame(ms / 1000); } catch (e) {} }
  return true;
}"""


def _run(cmd, timeout=600):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return p.returncode, (p.stderr or "")[-600:]


def probe(path):
    """duration (s), width, height, has sound - of a video or sound file"""
    try:
        p = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
                            "-of", "default=nw=1", path], capture_output=True, text=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        d = {"duration": 0.0, "width": 0, "height": 0, "sound": False}
        for ln in (p.stdout or "").splitlines():
            k, _, v = ln.partition("=")
            if k == "duration":
                try:
                    d["duration"] = round(float(v), 2)
                except ValueError:
                    pass
            elif k in ("width", "height") and v.isdigit():
                d[k] = d[k] or int(v)
            elif k == "codec_type" and v == "audio":
                d["sound"] = True
        return d
    except Exception:
        return {}


def contact_sheet(video, out_png, n=6):
    """n frames spread over the video, side by side in one image - to look at it with his eyes"""
    d = probe(video).get("duration") or 0
    if d <= 0:
        return None
    fps = max(0.01, n / d)
    cols = 3 if n > 4 else n
    rows = (n + cols - 1) // cols
    rc, err = _run([FFMPEG, "-y", "-v", "error", "-i", video, "-vf",
                    "fps=%.4f,scale=360:-2,tile=%dx%d:padding=8:color=white" % (fps, cols, rows),
                    "-frames:v", "1", out_png], timeout=120)
    return out_png if rc == 0 and os.path.exists(out_png) else None


def render(page, out, seconds, fmt="vertical", fps=24, sound=None, sound_start=0.0):
    """record a page (an .html file) into an MP4. Returns dict ok/path/seconds/size/sheet or ok False + err."""
    if not os.path.exists(FFMPEG):
        return {"ok": False, "err": "ffmpeg is not installed"}
    if not str(page).lower().endswith((".html", ".htm")) or not os.path.exists(page):
        return {"ok": False, "err": "the page must be an .html file in your world"}
    w, h = FORMATS.get(str(fmt or "vertical").lower(), FORMATS["vertical"])
    try:
        seconds = float(seconds)
    except (TypeError, ValueError):
        return {"ok": False, "err": "seconds must be a number"}
    fps = int(fps or 24)
    fps = 24 if fps < 24 else (60 if fps > 60 else fps)
    if seconds <= 0 or seconds > MAX_S:
        return {"ok": False, "err": "seconds must be between 1 and %d" % MAX_S}
    nf = int(round(seconds * fps))
    if nf > MAX_FRAMES:
        fps = max(24, int(MAX_FRAMES / seconds))
        nf = int(round(seconds * fps))
    if not str(out).lower().endswith(".mp4"):
        out = os.path.splitext(out)[0] + ".mp4"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="kvid_")
    t0 = time.time()
    try:
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"C:\ProgramData\kino_browser\browsers")   # same browser as his finger
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            br = pw.chromium.launch(headless=True)
            try:
                pg = br.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                pg.goto("file:///" + os.path.abspath(page).replace("\\", "/"), wait_until="load", timeout=60000)
                try:
                    pg.evaluate("document.fonts ? document.fonts.ready.then(() => true) : true")
                except Exception:
                    pass
                pg.wait_for_timeout(300)
                cdp = pg.context.new_cdp_session(pg)     # jpeg through the browser's own channel: ~0.3 s a frame (png: 1.4 s)
                for i in range(nf):
                    pg.evaluate(_SEEK_JS, i * 1000.0 / fps)
                    shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92})
                    with open(os.path.join(tmp, "f%05d.jpg" % i), "wb") as f:
                        f.write(base64.b64decode(shot["data"]))
            finally:
                br.close()
        cmd = [FFMPEG, "-y", "-v", "error", "-framerate", str(fps), "-i", os.path.join(tmp, "f%05d.jpg")]
        if sound:
            if not os.path.exists(sound):
                return {"ok": False, "err": "the sound file was not found"}
            cmd += ["-ss", str(float(sound_start or 0)), "-i", sound, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "160k",
                    "-af", "afade=t=out:st=%.2f:d=1" % max(0.0, seconds - 1), "-shortest"]
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
        rc, err = _run(cmd, timeout=900)
        if rc != 0 or not os.path.exists(out):
            return {"ok": False, "err": "ffmpeg: " + err.strip()[-300:]}
        sheet = contact_sheet(out, os.path.splitext(out)[0] + "_frames.png")
        d = probe(out)
        return {"ok": True, "path": out, "seconds": d.get("duration") or seconds, "size": "%dx%d" % (w, h), "fps": fps,
                "sound": bool(d.get("sound")), "mb": round(os.path.getsize(out) / 1e6, 2), "sheet": sheet,
                "took_s": round(time.time() - t0, 1)}
    except Exception as e:
        return {"ok": False, "err": "%s: %s" % (type(e).__name__, str(e)[:200])}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def join(clips, out):
    """several MP4 clips of the same size one after another (scenes made separately)"""
    clips = [c for c in clips if c and os.path.exists(c)]
    if len(clips) < 2:
        return {"ok": False, "err": "give at least two clips that exist"}
    tmp = tempfile.mkdtemp(prefix="kvidj_")
    try:
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for c in clips:
                f.write("file '%s'\n" % c.replace("'", "'\\''"))
        rc, err = _run([FFMPEG, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c:v", "libx264", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", out], timeout=900)
        if rc != 0:
            return {"ok": False, "err": "ffmpeg: " + err.strip()[-300:]}
        return {"ok": True, "path": out, "seconds": probe(out).get("duration"),
                "sheet": contact_sheet(out, os.path.splitext(out)[0] + "_frames.png")}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def describe(r):
    """one line for his desk"""
    if not r.get("ok"):
        return "video: " + str(r.get("err"))
    s = "video ready: %s (%s s, %s, %s MB%s)" % (r["path"], r.get("seconds"), r.get("size", ""), r.get("mb", "?"),
                                                  ", with sound" if r.get("sound") else ", silent")
    if r.get("sheet"):
        s += ". Its frames side by side: %s - look at them (see) before you show it or call it done." % r["sheet"]
    return s
