"""30 s look at Bluesky Jetstream: posts/s, languages, replies, text length (no storage of post text)"""
import asyncio, json, time, collections, sys
import websockets
URL = "wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post"


async def main(sec):
    n = rep = 0; L = collections.Counter(); chars = 0; lag = []
    async with websockets.connect(URL, max_size=2**20) as ws:
        t0 = time.time()
        while time.time() - t0 < sec:
            m = json.loads(await ws.recv())
            c = m.get("commit") or {}
            if m.get("kind") != "commit" or c.get("operation") != "create":
                continue
            r = c.get("record") or {}
            n += 1; rep += bool(r.get("reply")); chars += len(r.get("text") or "")
            L[(r.get("langs") or ["?"])[0][:2]] += 1
            lag.append(time.time() - m["time_us"] / 1e6)
    print("posts/s %.1f  replies %.0f%%  avg chars %.0f  stream lag median %.1f s" % (n / sec, 100 * rep / max(n, 1), chars / max(n, 1), sorted(lag)[len(lag) // 2]))
    print("langs", [(k, round(100 * v / n)) for k, v in L.most_common(15)])

asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 30))
