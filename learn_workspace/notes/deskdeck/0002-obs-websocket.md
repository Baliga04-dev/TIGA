---
title: OBS WebSocket (protocol v5)
kind: tool
date: 2026-12-07
summary: OBS Studio's built-in remote-control API; DeskDeck uses it to go live, record, switch scenes and mute inputs from the phone
---
## What it is
OBS Studio has a WebSocket server built in since OBS 28. Any program can connect, log in with a password, send requests (like `StartStream` or `SetCurrentProgramScene`) and receive events (like `StreamStateChanged`). It runs on the PC, next to OBS.

## Why we picked it
The stream deck must control OBS while a game has focus. Hotkeys were the alternative, but synthetic key presses are ignored by some games with anti-cheat and blocked into elevated windows, and they can't read state back (am I live? which scene?). The WebSocket API gives both commands and live state. For the client, the `obs-websocket-js` library would have pulled in msgpack, crypto-js, debug and type-fest; the protocol is small, so a ~150-line client with Node's own `crypto` was simpler and easy to test against a fake server. The cost: we maintain the client ourselves.

## How it works here
- `agent/obs/client.ts` speaks the protocol: Hello (op 0) → Identify (op 1) → Identified (op 2); then Request (op 6) / RequestResponse (op 7) and Event (op 5)
- Auth string: `base64(sha256(base64(sha256(password + salt)) + challenge))`, in `authResponse()`
- `agent/providers/obs.ts` loads scenes, inputs (mute state) and stream/record/replay status on connect, patches state from events, and polls `GetStreamStatus` every 2 s while live to work out kbps and dropped frames
- The password lives in `config/secrets.json` (`obsPassword`), the URL in `config/deck.jsonc` (`ws://127.0.0.1:4455`)
- `test/integration.test.ts` runs a fake OBS server with the `ws` package to test auth, requests and events
- `ECONNREFUSED` is turned into "OBS is not running, or its WebSocket server is off" so the phone says something useful; `sortScenes()` reverses OBS's bottom-up `sceneIndex` order to match the OBS window

## What bit us
- Not tested against a real OBS yet: OBS wasn't installed when this was written. The client passes tests against a fake server built from the protocol doc, and the agent shows the "not running" message correctly on the real PC.

## Say it in an interview
My stream deck talks to OBS over its built-in WebSocket API instead of faking hotkeys, so it can both send commands and show live state like the stream timer and dropped frames. I wrote a small client for protocol v5 myself, including the SHA-256 challenge-response login, and tested it against a fake OBS server. Going live needs a press-and-hold on the phone, so a stray tap can't start or end a stream.

## What interviewers ask
**Q: Why does OBS use a challenge-response login instead of sending the password?**
The password never crosses the wire. The server sends a random salt and challenge; the client proves it knows the password by hashing them together, and a captured reply is useless for another session because the challenge changes.

**Q: Why not just send keyboard shortcuts to OBS?**
Keys are one-way: you can't ask "am I live?". They also fail when another app has focus in some setups, or when anti-cheat drops synthetic input. The API is two-way and reliable.

**Q: How do you keep the phone in sync if events are missed during a disconnect?**
On every (re)connect the provider reloads the full state (scenes, inputs, outputs) and only then relies on events. Events patch state; reconnects rebuild it.

## Go deeper
- obs-websocket protocol reference: https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md
- OBS Remote Control Guide: https://obsproject.com/kb/remote-control-guide
