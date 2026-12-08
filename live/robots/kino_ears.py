"""kino_ears.py (2026-12-08, owner: "Build those eyes ears touch... now").

At his desk Kino could not hear: a voice note a client sent as a file, the sound of a video he made, a recording someone
asked him to write up. In the chat a voice message already arrives as text; here are the same ears for files in his world.

  hear(path, W=None) -> the words that are said, as text (or "could not hear: why")

Honest about what ears of this kind are: they give the WORDS (any language, it finds it alone). Music, tone of voice,
noise, who is speaking - not heard, and the answer says so. One paid call per listen (cents; booked in the spend guard as
real money, under its hard ceiling). Nothing is sent to anyone but the transcription service the chat already uses.
"""
import json, os, time, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "kino_ears.log")
COSTS = os.path.join(HERE, "brain_costs.jsonl")
MODEL = "gpt-4o-mini-transcribe"
MAX_MB = 24.0
USD_MB = 0.004                   # about a minute of ordinary audio to a megabyte, 0.003 USD a minute - rounded up
KINDS = {"mp3": "audio/mpeg", "m4a": "audio/mp4", "mp4": "video/mp4", "wav": "audio/wav", "ogg": "audio/ogg", "oga": "audio/ogg",
         "webm": "audio/webm", "mpga": "audio/mpeg", "mpeg": "audio/mpeg", "flac": "audio/flac"}
SEND = None                      # tests may set (bytes, ext) -> text


def _log(s):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%m-%d %H:%M:%S"), s))
    except Exception:
        pass


def _send(b, ext):
    if SEND:
        return SEND(b, ext)
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("no listening service is set up")
    bd = "----kino" + uuid.uuid4().hex
    parts = [("--%s\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\n%s\r\n" % (bd, MODEL)).encode(),
             ("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sound.%s\"\r\nContent-Type: %s\r\n\r\n" % (bd, ext, KINDS[ext])).encode() + b + b"\r\n",
             ("--%s--\r\n" % bd).encode()]
    rq = urllib.request.Request("https://api.openai.com/v1/audio/transcriptions", data=b"".join(parts),
                                headers={"Authorization": "Bearer " + key, "Content-Type": "multipart/form-data; boundary=" + bd, "User-Agent": "Kino/1.0"})
    return (json.loads(urllib.request.urlopen(rq, timeout=180).read().decode("utf-8")).get("text") or "").strip()


def hear(path, W=None):
    rid = None
    try:
        ext = os.path.splitext(str(path))[1].lower().lstrip(".")
        if ext not in KINDS:
            return "could not hear: a sound or video file (%s)" % ", ".join(sorted(KINDS))
        mb = os.path.getsize(path) / 1e6
        if mb > MAX_MB:
            return "could not hear: the file is %.0f MB, the most in one listen is %.0f - cut it in parts" % (mb, MAX_MB)
        if mb < 0.001:
            return "could not hear: the file is empty"
        usd = round(max(0.003, mb * USD_MB), 4)
        import kino_spend_guard as G
        W = W or __import__("robot_warm")
        job = str(getattr(W._TL, "job", "") or "")
        lane = G.lane_of("kino_ears:hear", "kino_ears.log", job)
        rid, why = G.reserve(lane, "openai:" + MODEL, api=True, usd=usd)
        if not rid:
            return "could not hear right now: today's room for paid listening is used up (%s)" % why
        t0 = time.time()
        txt = _send(open(path, "rb").read(), ext)
        line = {"t": int(time.time()), "m": "openai:" + MODEL, "usd": usd, "tag": "kino_ears.log", "err": None, "api": True,
                "ms": int((time.time() - t0) * 1000), "src": "kino_ears:hear", "job": job}
        try:
            with open(COSTS, "a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")
        except Exception:
            pass
        G.release(rid)
        rid = None
        G.account(line)
        _log("HEAR %s | %.1f MB | %d chars" % (os.path.basename(str(path)), mb, len(txt)))
        if not txt:
            return "I listened: no words are said in it (music, noise or silence are not something these ears can describe)"
        return ("WHAT IS SAID (words only - the tone of voice, music and noises are not heard):\n" + txt)[:6000]
    except Exception as e:
        _log("HEAR failed: %s" % str(e)[:160])
        return "could not hear: %s" % str(e)[:160]
    finally:
        if rid:
            try:
                __import__("kino_spend_guard").release(rid)
            except Exception:
                pass
