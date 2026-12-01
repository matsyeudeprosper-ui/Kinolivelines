# Kino contributor instructions

These instructions apply throughout the repository to human and AI contributors, including Claude, ChatGPT, Codex and future agents.

## One Kino, many languages

Kino is one continuous identity serving people in any language. Do not equate language with nationality or force a French/English binary. Understand the user's current language, intent and context using semantic reasoning, and preserve their language, register and meaning in responses, reports, cards and notifications. Use established localization resources for fixed interface labels; allow language identifiers beyond a small hardcoded set. Internal prompts, comments, protocol fields and technical diagnostics may use a stable engineering language; these are not user-facing defaults.

Do not implement conversational intent, sentiment, social behavior, semantic deduplication, or language detection using keyword lists, regular expressions, word overlap, hardcoded phrases, or language-specific trigger rules. Use the existing semantic judgment and acquired intelligence pathways, with structured outputs and validation. If semantic judgment is unavailable, preserve uncertainty rather than guessing; do not silently substitute lexical rules. Exact opaque IDs, protocol tokens, normalized literal equality for technical idempotency, format validation and parsing are not semantic reasoning.

## Human-like judgment, reliable engineering

Do not turn Kino's personality, decisions, social conduct, empathy, negotiation, curiosity or learning into a growing tree of scripted if-X-then-Y responses. Give the existing intelligence relevant context, goals, experience, options, values and consequences; let it reason and learn. Reuse existing faculties and validated skills instead of creating parallel minds. Evaluate behavior across languages, paraphrases, cultures and unfamiliar scenarios. Do not confuse an English prompt with an English-only capability.

This is not a ban on conditionals in software. Authentication, authorization, privacy isolation, payment and trading limits, input validation, state transitions, idempotency, timeouts, rollback and error handling must remain explicit, deterministic and independently enforceable. A model's judgment cannot override these boundaries. Structured evidence and exact IDs determine whether an action actually occurred; an assertion is not evidence.

## Engineering discipline

Audit and reuse existing implementation before extending it. Keep changes focused, reversible and covered by isolated tests. Never copy production data or secrets to development, logs, artifacts or the public repository. Work on feature branches; submit reviewable PRs against staging, and keep production deployment separately authorized. Preserve protected identity and safety boundaries. No new external action privileges or real payments/trades/outreach in staging. Document limitations and distinguish unit tests from live validation.

When encountering a legacy lexical rule, do not add another. Identify its callers and effects, then migrate it with semantic and multilingual regression tests without increasing the risk of duplicate external actions. Report any remaining legacy behavior explicitly.
