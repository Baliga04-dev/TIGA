---
title: Node + TypeScript agent over .NET for a Windows companion app
kind: decision
date: 2026-12-07
summary: Why DeskDeck's PC agent is Node 24 + TypeScript with a PowerShell helper, not C#/.NET like PhoneBox
---
## What it is
DeskDeck needs a program on the Windows laptop that reads PC stats, controls media, volume and OBS, and serves a panel to the phone. This note records which language and runtime that agent uses, and why.

## Why we picked it
Three options were weighed. C#/.NET (what PhoneBox uses) has the best Windows API access, but the laptop had only the .NET runtime, not the SDK, and the panel would still be JavaScript, so every feature would touch two languages. Python has psutil, but packaging native wheels on Windows is painful and it is still a second language. Node 24 + TypeScript was already installed on both Windows and WSL, runs `.ts` files with no build step, and shares one protocol file with the phone panel. The part that changes every week (widgets, layout, actions) gets the fastest edit loop. The cost: Windows-only APIs (media session, Core Audio, key presses) have to go through a PowerShell helper with C# inside a string, which adds about 1–2 s at start-up.

## How it works here
- `agent/main.ts` is the entry point; `npm run win` runs it with Windows' own `node.exe` straight from the WSL folder (`scripts/win.sh` passes `wslpath -w agent/main.ts`, a `\\wsl.localhost\Ubuntu\...` path)
- `shared/protocol.ts` and `shared/deck.ts` are imported by both the agent and the panel, so a message shape can't drift between them
- Windows-only work lives behind one interface, `agent/platform/types.ts` (`Platform`), with `windows.ts`, `linux.ts` and a demo implementation
- `DeskDeck.cmd` lets the owner start it by double-clicking in Explorer
- Designed in from the start: PowerShell dislikes a UNC working directory, so the helper is spawned with `cwd` set to `C:\Windows`; apps are started with `spawn(..., { detached: true })` because libuv kills non-detached children (via a job object) when the agent exits; `deck.jsonc` is watched with `fs.watchFile` polling because change events across the WSL share are unreliable

## What bit us
- Nothing broke on Windows itself. Verified by hand: stopping the WSL-side launcher also ended `node.exe`, the PowerShell helper and `nvidia-smi`, so no orphans were left.

## Say it in an interview
For my phone stream deck I chose Node and TypeScript for the PC agent instead of .NET, even though the app is Windows-only. The deciding factor was changeability: the panel is web code, so one language and one shared protocol file meant a new widget touches one language and needs no compile step. The Windows-specific APIs are small and stable, so I isolated them behind a `Platform` interface and a PowerShell helper. If that helper ever becomes a bottleneck, I can swap it for a compiled .NET helper without touching anything else.

## What interviewers ask
**Q: How do you choose a stack when one option has better platform APIs?**
Look at which part of the system will change most. Here the Windows API surface is small and stable, while the UI changes weekly, so I optimised for the UI's edit loop and paid a small, isolated cost for the platform part.

**Q: Why not just use C# like the project you were inspired by?**
It needed an SDK install, a slower build-and-run loop, and a second language next to the JavaScript panel. Nothing in my requirements needed .NET's performance.

**Q: What makes this decision cheap to reverse?**
All Windows calls go through one interface and one JSON-lines helper process. A compiled helper could replace the PowerShell script while keeping the same messages.

## Go deeper
- Node.js, child_process spawn (detached): https://nodejs.org/api/child_process.html#optionsdetached
- Microsoft, Working across Windows and Linux file systems (WSL): https://learn.microsoft.com/en-us/windows/wsl/filesystems
