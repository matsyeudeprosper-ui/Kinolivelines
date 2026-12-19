"""speed of the local multilingual model (multilingual-e5-small, int8 ONNX) on this VPS, on real stream posts"""
import asyncio, json, time, sys, os
import numpy as np, onnxruntime as ort, websockets
from tokenizers import Tokenizer
D = "C:/ProgramData/kino_models/me5small"


async def grab(n):
    out = []
    async with websockets.connect("wss://jetstream2.us-east.bsky.network/subscribe?wantedCollections=app.bsky.feed.post", max_size=2**20) as ws:
        while len(out) < n:
            m = json.loads(await ws.recv()); c = m.get("commit") or {}
            r = c.get("record") or {}
            if c.get("operation") == "create" and not r.get("reply") and len(r.get("text") or "") >= 20:
                out.append(r["text"])
    return out

T = asyncio.run(grab(int(sys.argv[1]) if len(sys.argv) > 1 else 1000))
tok = Tokenizer.from_file(D + "/tokenizer.json"); tok.enable_truncation(128); tok.enable_padding()
for th in (2, 4):
    so = ort.SessionOptions(); so.intra_op_num_threads = th; so.inter_op_num_threads = 1
    s = ort.InferenceSession(D + "/" + os.environ.get("ONNX", "model_quantized.onnx"), so, providers=["CPUExecutionProvider"])
    names = [i.name for i in s.get_inputs()]
    t0 = time.time(); B = 32
    for k in range(0, len(T), B):
        e = tok.encode_batch(["query: " + t for t in T[k:k + B]])
        ids = np.array([x.ids for x in e], dtype=np.int64); am = np.array([x.attention_mask for x in e], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": am}
        if "token_type_ids" in names: feed["token_type_ids"] = np.zeros_like(ids)
        h = s.run(None, feed)[0]
    dt = time.time() - t0
    print("threads %d: %.0f posts/s (%d posts in %.1f s)" % (th, len(T) / dt, len(T), dt))
