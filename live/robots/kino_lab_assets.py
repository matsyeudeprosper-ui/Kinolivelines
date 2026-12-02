"""Fixed Lab PWA assets. No provider calls, file reads or dynamic HTML."""
import json
import struct
import zlib


def _chunk(kind, payload):
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)


def icon(size=512):
    if size not in (192, 512):
        raise ValueError("Unsupported icon size")
    # Purple square with a simple white K, distinct from production.
    pixels = bytearray()
    for y in range(size):
        pixels.append(0)
        v = (y + .5) / size
        for x in range(size):
            u = (x + .5) / size
            mark = (.27 <= u <= .38 and .22 <= v <= .78)
            mark |= (.35 <= u <= .72 and abs(v - (.50 - (u - .38))) < .065)
            mark |= (.35 <= u <= .72 and abs(v - (.50 + (u - .38))) < .065)
            pixels.extend((248, 243, 255) if mark else (56, 37, 101))
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(bytes(pixels), 9)) + _chunk(b"IEND", b""))


def manifest():
    return json.dumps({"id":"/kinochat","name":"Kino Lab","short_name":"Kino Lab",
      "start_url":"/kinochat?v=1","scope":"/","display":"standalone",
      "theme_color":"#382565","background_color":"#382565",
      "icons":[{"src":"/kinolab_192.png","sizes":"192x192","type":"image/png"},
               {"src":"/kinolab_round.png","sizes":"512x512","type":"image/png","purpose":"any"},
               {"src":"/kinolab.png","sizes":"512x512","type":"image/png","purpose":"maskable"}]}).encode("utf-8")
