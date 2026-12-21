---
title: A PowerShell helper process for Windows APIs (WinRT, COM, Win32)
kind: concept
date: 2026-12-07
summary: One long-lived powershell.exe that compiles C# at start-up and answers JSON lines; how DeskDeck reads media, volume, mic and battery from Node
---
## What it is
Node can't call Windows APIs like the media session (WinRT), Core Audio (COM) or `keybd_event` (Win32) on its own. DeskDeck starts one Windows PowerShell 5.1 process, which compiles a small C# class with `Add-Type`, then reads one JSON request per line on stdin and writes one JSON reply per line on stdout. Node treats it like a tiny local server over pipes.

## Why we picked it
Native Node addons need a C++ toolchain and break between Node versions. A compiled .NET helper needs the .NET SDK, which wasn't installed. Running a new PowerShell for every request costs about a second each time. PowerShell 5.1 ships with every Windows 10 and 11, so one long-lived process needs nothing installed and answers in milliseconds after start-up. The cost: C# lives inside a PowerShell string (no IDE help), and start-up takes 1–2 s while it compiles.

## How it works here
- `agent/platform/pshost.ps1`: C# `DeskDeck.Native` class for Core Audio (`IAudioEndpointVolume` via `IMMDeviceEnumerator`), mic mute, `keybd_event` key presses and network byte counters; PowerShell functions for the WinRT media session and battery
- Commands: `snapshot`, `keys {vks}`, `volume {command, value}`, `mic {command}`; it prints `{"ready":true}` once compiled
- `agent/platform/pshost.ts` spawns it with `-NoProfile -ExecutionPolicy Bypass -File`, matches replies by `id`, times out requests after 3 s, and restarts the helper with backoff (1 s up to 30 s) if it dies
- `agent/providers/host.ts` asks for a `snapshot` every second, only while a phone is connected, and turns byte counters into download and upload rates
- I tested the script on its own first by piping requests into it: `printf '{"id":2,"cmd":"snapshot"}\n' | powershell.exe -File pshost.ps1`
- Pitfalls designed around: WinRT async calls can't be awaited in PowerShell 5.1, so the script finds `WindowsRuntimeSystemExtensions.AsTask` by reflection and waits on the .NET `Task` with a timeout; COM interfaces are declared in exact vtable order (all 13 `IAudioEndpointVolume` methods up to `GetMute`), because a skipped method silently calls the wrong one; virtual adapters (vEthernet, Hyper-V, WSL) are skipped so network totals aren't counted twice

## What bit us
- Nothing broke: the helper answered correctly on its first run on the real laptop (song from Edge, volume 100, mic muted, battery charging). A typo in a throwaway test script (using `System.Windows.Forms` before `Add-Type` loaded it) was the only error, and it never reached the real script.

## Say it in an interview
My Node agent needed Windows-only APIs, like the current media session and the master volume. Instead of a native addon, I run one PowerShell process that compiles a small C# class at start-up and speaks JSON lines over stdin and stdout. Node treats it like a local RPC server, with request ids, timeouts and automatic restart. The tricky parts were awaiting WinRT calls from PowerShell 5.1 and declaring COM interfaces in the right vtable order.

## What interviewers ask
**Q: Why keep one helper process alive instead of spawning PowerShell per request?**
Starting PowerShell and compiling the C# takes about a second, and the panel polls every second. A long-lived process pays that once and then answers in milliseconds.

**Q: How do you stop a hung helper from freezing the app?**
Every request has a timeout and is rejected on its own; if the process exits, pending requests fail fast and it restarts with exponential backoff. Inside the helper, WinRT waits also have timeouts.

**Q: What is the difference between COM and WinRT here?**
Core Audio is classic COM: you declare the interface by GUID and vtable order and call it through interop. The media session is WinRT, a newer layer with metadata and async operations, which PowerShell can load by type name with `ContentType=WindowsRuntime`.

## Go deeper
- Microsoft, IAudioEndpointVolume interface: https://learn.microsoft.com/en-us/windows/win32/api/endpointvolume/nn-endpointvolume-iaudioendpointvolume
- Microsoft, GlobalSystemMediaTransportControlsSessionManager: https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager
- Microsoft, Add-Type: https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/add-type
