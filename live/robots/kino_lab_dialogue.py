"""Narrow Lab dialogue adapter. No production app, credentials, tools or background jobs.

The caller supplies an explicitly reviewed model adapter. This is not a replacement
for the Unified Self or the full Kino Chat turn pipeline. Initial tests use a stub.
No provider is selected, and nothing runs automatically.
"""
import json
import threading

# kino_one.voice() is the existing shared conversational identity accessor.
# Do not call its production turn(), prompt(), or local_times() here.
import kino_one

LAB_BOUNDARY = """You are Kino in a private, isolated development test.
Use the existing voice and values, and respond in the language and register
of the person speaking, including mixed languages. The conversation is synthetic
test material, not production memory. You have no ability here to send messages,
trade, pay, contact people, browse, book, operate tools or work after the reply.
Explain limitations naturally. You may discuss or draft actions, but never claim
to have executed them or promise future execution. Return only your conversational
reply, with no tool commands, internal notes or action protocol lines."""

class LabDialogue:
    """One explicitly owned synthetic conversation, no cross-user memory."""

    def __init__(self, adapter):
        if not callable(adapter):
            raise TypeError("An explicit reviewed model adapter is required")
        self._adapter = adapter
        self._lock = threading.Lock()
        self._history = []

    def reset(self):
        with self._lock:
            self._history = []

    def turn(self, message):
        if not isinstance(message, str) or not message.strip() or len(message) > 4000:
            raise ValueError("Invalid Lab message")
        with self._lock:
            history = self._history[-18:] + [{"role": "user", "text": message}]
            # The selected model receives dialogue only, not a production
            # context collector, account ID, data path, or action capability.
            system = kino_one.voice() + "\n\n" + LAB_BOUNDARY
            reply = self._adapter(system, json.dumps(history, ensure_ascii=False))
            if not isinstance(reply, str) or not reply.strip() or len(reply) > 12000:
                raise RuntimeError("Model did not return a usable reply")
            # Deliberately do not parse or dispatch any production action syntax.
            self._history = history + [{"role": "assistant", "text": reply}]
            return {"reply": reply, "mode": "lab_dialogue", "external_actions": 0}
