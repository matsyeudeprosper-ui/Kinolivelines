"""Bounded mutual-authentication protocol for the Lab-only broker.

No network, credential discovery, execution or deserialization of objects.
The transport must enforce OS caller permissions as well as this protocol.
The broker's model adapter is injected by a separately reviewed host.
"""
import hmac
import json
import secrets

from kino_lab_model import dialogue_messages

MAX_REQUEST = 250000
MAX_REPLY = 100000
VERSION = b"KinoLab-broker-v1\0"


def _key(key):
    if not isinstance(key, bytes) or len(key) != 32:
        raise ValueError("Dedicated 32-byte broker authentication key required")
    return key


def _tag(key, label, *parts):
    return hmac.digest(_key(key), VERSION + label + b"\0" + b"".join(parts), "sha256")


def _equal(a, b):
    if not isinstance(a, bytes) or not hmac.compare_digest(a, b):
        raise ValueError("Broker authentication failed")


def _json(raw, limit):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= limit:
        raise ValueError("Invalid broker message size")
    return json.loads(raw)


def broker_exchange(channel, key, adapter):
    """Serve exactly one authenticated, text-only request; caller closes channel.

    channel.send(bytes, timeout), channel.receive(max_size, timeout) must enforce
    hard message limits and timeouts. Nothing logs a request, reply or key.
    """
    _key(key)
    client = channel.receive(32, 5)
    if len(client) != 32:
        raise ValueError("Invalid client nonce")
    server = secrets.token_bytes(32)
    channel.send(server + _tag(key, b"server", client, server), 5)
    signed = channel.receive(MAX_REQUEST + 32, 5)
    if len(signed) < 33:
        raise ValueError("Invalid signed request")
    body = signed[32:]
    _equal(signed[:32], _tag(key, b"request", client, server, body))
    try:
        row = _json(body, MAX_REQUEST)
        if not isinstance(row, dict) or set(row) != {"system", "history"}:
            raise ValueError("Unexpected broker request")
        history = json.dumps(row["history"], ensure_ascii=False)
        dialogue_messages(row["system"], history)
        reply = adapter(row["system"], history)
        if not isinstance(reply, str) or not reply.strip() or len(reply) > 12000:
            raise ValueError("Invalid broker reply")
        response = {"reply": reply}
    except Exception:
        response = {"error": "model_unavailable"}
    payload = json.dumps(response, ensure_ascii=False).encode("utf-8")
    if len(payload) > MAX_REPLY:
        raise ValueError("Broker response too large")
    channel.send(_tag(key, b"reply", client, server, payload) + payload, 5)
    # Confirm the client received the complete response before the pipe resets.
    _equal(channel.receive(32, 5), _tag(key, b"received", client, server, payload))


def client_exchange(channel, key, system, history):
    _key(key)
    dialogue_messages(system, history)
    body = json.dumps({"system": system, "history": json.loads(history)},
                      ensure_ascii=False).encode("utf-8")
    if len(body) > MAX_REQUEST:
        raise ValueError("Broker request too large")
    client = secrets.token_bytes(32)
    channel.send(client, 5)
    proof = channel.receive(64, 5)
    if len(proof) != 64:
        raise ValueError("Invalid broker challenge")
    server = proof[:32]
    _equal(proof[32:], _tag(key, b"server", client, server))
    # Do not release dialogue data until the broker proves its identity.
    channel.send(_tag(key, b"request", client, server, body) + body, 5)
    signed = channel.receive(MAX_REPLY + 32, 65)
    if len(signed) < 33:
        raise ValueError("Invalid broker response")
    payload = signed[32:]
    _equal(signed[:32], _tag(key, b"reply", client, server, payload))
    channel.send(_tag(key, b"received", client, server, payload), 5)
    row = _json(payload, MAX_REPLY)
    if not isinstance(row, dict) or set(row) != {"reply"}:
        raise RuntimeError("Lab model unavailable")
    reply = row["reply"]
    if not isinstance(reply, str) or not reply.strip() or len(reply) > 12000:
        raise ValueError("Invalid broker reply")
    return reply
