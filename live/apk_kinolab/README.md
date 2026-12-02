# Kino Lab — proposed staging contract

Status: preparation only. No server, DNS record, signing key, or APK has been provisioned by this change.

## Android

The template reuses the existing Kino Chat TWA manifest, with a different package
(`org.duckdns.owltrader.kinolab`), launcher name, proposed origin
(`https://lab.kinoverseai.com`), and lab-only signing key (`kinolab.jks`).
It intentionally disables notifications until a separate lab configuration exists.
All lab icon and web manifest URLs are placeholders until the lab serves them.

Before building:
- Provision authenticated staging HTTPS and the specified web manifest and icon assets.
- Generate a dedicated lab signing key outside Git; never copy the production key.
  Keep the key and its passwords out of commits, CI logs and public artifacts.
- Generate the Bubblewrap Android project in a separate build directory from this
  manifest, using the existing Kino Chat build as the reference. Verify the exact
  package, start URL and certificate before distribution.
- Serve the lab package certificate fingerprint at the lab origin's
  `/.well-known/assetlinks.json`; do not change production asset links.
- Publish the signed APK through an authenticated download or another private
  channel. This repository is public; artifacts are not assumed private.
- Install alongside Kino Chat, verify both remain separate and test that the lab
  cannot log in with or access production data.

Server-side changes normally need no APK rebuild. Rebuild only for Android
wrapper, permission, signing-compatible version, or native capability changes.

## VPS staging acceptance gate

Audit the actual application server, startup tasks, hard-coded Windows paths,
network ports, external side effects, and runtime file ownership first.
A second checkout alone is NOT isolation. Do not start a copy of the live server
until these checks have passed.

- Use a separate working tree, non-admin Windows identity, runtime/data/log
  directories, loopback listener/port, process supervisor and authentication
  realm. Deny staging access to production files, local services, MT5 terminals,
  secrets, browser profiles, and payment credentials at the OS/network layer.
- Use only synthetic or explicitly authorized test fixtures. No production
  customer chats, histories, tokens, backups, or account copies.
- Disable by construction real trading, payments, spending, outbound social
  posts, emails, SMS, calls and helper dispatch. Use mocks or dedicated sandbox
  credentials and allowlisted endpoints where needed. Verify negative tests.
- Measure CPU, memory, disk, model cost and latency before sharing VPS capacity.
- A non-admin deployment service may fetch an explicitly approved staging SHA
  over an outbound connection; do not execute arbitrary commands supplied by
  repository content or expose an Internet PowerShell endpoint.
- Validate a clean checkout of the exact approved SHA, compile and run offline
  regression tests, then run staging-only preflight. If any check fails, keep
  the previous staging revision. Stage the new version before switching; retain
  a known-good release and verify rollback. Report SHA and sanitized health
  status privately. Never restart production as part of staging deployment.
- A production release requires its own owner authorization, checks, backup,
  downtime guard and rollback plan. No automatic promotion.

## Collaboration

Feature branches -> draft PR against staging -> review + passing tests ->
approved staging deployment -> owner behavioral checks -> separate release PR
and explicit production deployment. Review each other's changes, rebase or
resolve conflicts against current source, and record tests and outstanding risks.
The public repository must not contain private strategy, user records,
credentials, protected identity text, or raw operational logs.

## Initial work queue

P0: commitment retention and exact resolution; mission-specific completion
evidence; access isolation and protected kernel boundaries; payment concurrency.
P1: reuse the existing unified core and its faculty owners; measure coordination,
fallback behavior and continuity before expanding.
P2: integrate qualified opportunity discovery and mission/payment readiness.
Staging provisioning and an installable lab APK remain gated on VPS and Android
build access. No business or production activation is implied.
