# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Tiga is a local-first assistant and email-outreach dashboard: a FastAPI backend (`tiga/`) plus a React/TypeScript/Vite/Tailwind frontend (`frontend/`). It is developed in WSL; `start_dev.ps1` is the legacy Windows launcher. `README.md` has setup and safety notes.

## Commands

```bash
./start_dev.sh --install        # first time: tiga/.venv via uv (Python 3.12), then npm ci
./start_dev.sh                  # API :8000 + web :3000
./start_if_off.sh               # the same, only if nothing holds :8000; logs to ~/.local/state/tiga/tiga.log
```

`autostart.ps1` (Windows, `-DryRun`, `-Remove`) registers the "Tiga" scheduled task: `start_if_off.sh` at sign-in and every five minutes. The owner decides whether it is installed.

Backend (from `tiga/`):

```bash
.venv/bin/pytest -q                        # all backend tests (isolated env, no network)
.venv/bin/pytest tests/test_x.py::test_y   # a single test
.venv/bin/python gmail_auth.py             # one-time Gmail OAuth (the server never does this)
```

Frontend (from `frontend/`, Node via nvm):

```bash
npm run lint && npx tsc --noEmit           # both must be clean
npm test                                   # Vitest + Testing Library + msw
npx vitest run src/pages/Chat.test.tsx     # a single file
npm run e2e                                # Playwright; starts its own servers on :8765/:3100
npm run build
```

Playwright needs Chromium's system libraries; see README.md ("Browser tests").

## Architecture

**Two UIs, one API.** The React app is the product. `tiga/static/` is an older standalone HUD that `main.py` also serves at `/`; it only uses `/api/status`, `/api/chat` and `/api/tts`.

**Backend modules use flat imports** (`import config`, `import tools`), so `tiga/` must be on `sys.path` (pytest.ini sets it). `main.py` holds request models, routes, a cross-origin write guard and the lifespan-managed maintenance loop; everything else is delegated.

**Chat flow** (`brain.py` + `tools.py`): `brain.respond()` asks `ai.provider()`: Claude (subscription CLI, JSON tool protocol) or an OpenAI-compatible tool loop; otherwise (or if the model fails before doing anything) the regex router `_builtin_respond`. Every path runs tools only through `executor.execute(name, args, turn)` (see `GLOSSARY.md` and `docs/adr/0003`): each tool has a tier in `executor.TIERS` (READ, LOCAL, OUTWARD, FORBIDDEN); OUTWARD tools, and LOCAL ones after an `UNTRUSTED` read in the same Turn, become Pending actions confirmed only by `POST /api/actions/{id}/confirm`. Adding a tool means `tools.TOOL_FUNCS`, `TOOL_SPECS`, a tier in `executor.TIERS` (missing = refused) and, if wanted, a builtin-router branch. `respond()` handles "Tiga stop"/"resume" before any model. Router branch order matters (template before send, booking before metrics).

**Gmail** is a module-level singleton, `gmail_service.gmail_service`, read by `tools.py` at call time. Its parsing helpers are pure. `authenticate()` is non-interactive by default; tools call Gmail through `asyncio.to_thread`.

**Crew and git:** `crew.py` runs the manager→dev→tester cycle (tester runs the pytest suite unless `TIGA_TESTER_CHILD` is set). `git_ops.py` owns git: `status()`, `push_current_branch()` (the manual Push button: pushes existing commits only, never stages/commits or edits `origin`, refuses on a dirty tree, wrong branch, or when behind; token through git's environment, never argv) and `git()`, which `codesync.py` uses for the daily `tiga/daily-DATE` branch. `PROJECT_ROOT` is the repo root, not `tiga/`.

**Error convention:** most routes return HTTP 200 with `{ok: false, error}`; validation errors are 422 with `detail`; a cross-origin write is 403 with `detail`. `frontend/src/services/api.ts` turns all of these into `ApiError` with one readable message (an `ok:false` body with no `error` string, such as a research result with `errors[]`, is a normal result).

**Frontend:** fifteen routes under one `Layout` (`<Outlet/>`), defined in `src/App.tsx`: Dashboard `/`, `/email`, `/prospects`, `/pipeline`, `/marketing`, `/outreach`, `/reports`, `/crew`, `/prompts`, `/learn`, `/usage`, `/chat`, `/meetings`, `/agents`, `/settings`, pages in `src/pages` (EmailBot's dialogs live in `src/pages/email/`), all network calls through `src/services/api.ts`. Hooks: `useApi.ts` (data loading, chat), `useAction.ts` (user-triggered calls with pending/error/result; always calls the latest handler), `useSpeech.ts`. Shared primitives (Modal, Field, Notice, Card, CopyButton, Toast, StatusRow) are in `src/components/ui.tsx`. Styling is Tailwind 3 with semantic tokens (`paper`, `sheet`, `ink`, `pen`, `ledger`, `flag`, `mark`) defined as RGB channels in `src/index.css` and mapped in `tailwind.config.js`; fonts are bundled locally. The look is a steel-cased watch (silver or black dial, glass, blued steel, gold): surfaces use `.pane` (glass in a steel edge; add `.glass` for frosting on a few big panes, never on long lists, and `.glass-float` for anything over content), `.plate` is the blued-steel nav and numbers panel, and gold (`mark`, `.baton-gold`, `.pane-gold`) only ever means "you are here" or "do this next". `components/DayDial.tsx` is the dashboard's dial. The desks (`pages/agents/`, drawn in `Bench.tsx`; `FloorStrip` on the dashboard) poll `useFloor` every 3 s: lamp, moving figure and blue edge only for `state === 'working'`, all out when Tiga can't be reached. Dialogs must use `Modal` (focus trap, Escape, focus return).

## Repository layout

- `tiga/`: FastAPI backend (flat modules, tests in `tiga/tests/`, bot instructions in `tiga/skills/<bot>/SKILL.md`, the old HUD and the phone page in `tiga/static/`).
- `frontend/`: the React app (the product).
- `bridge/`: the MV3 Edge extension that talks to `/ws/bridge`.
- `lab/`: ShopLab, a bakery as Docker microservices for the Learn page (missions in `lab/missions/*.md`).
- `learn_workspace/`: what `learn.py` serves, including build notes in `learn_workspace/notes/`.
- `demos/`: a separate Vite app with six demo shop websites, published under the portfolio at `/demos/` (see `demos/README.md`).
- `portfolio/`: the public static site (no build step), see `portfolio/README.md`.
- `docs/adr/` (0001-0008) and `docs/specs/` (`marketing-desk.md`, `research-bot.md`): design decisions; read the ADR before changing the area it covers.
- `.claude/skills/tiga-mail`: the skill for sending approved mail through Claude's Gmail connector.
- `IMPLEMENTATION_SUMMARY.md` is historical (October 2026); where it disagrees with this file, this file is right.
- A separate repo, `deskdeck-tiga`, is a phone desk panel whose Tiga door calls `/api/phone/state`, `/api/phone/command`, `/api/phone/actions/*`, `/api/phone/reminders/*` and `/api/settings/phone` (`/api/phone/instagram*` is only for Tiga's own phone page). Keep those routes' shapes stable or update it too.

## Outreach desk and bots (deep modules, flat imports)

**State and services**
- `store.py` (SQLite: job claims, issue state machine, outreach, suppressions, reports, interviews, audit) is the only place statuses change.
- `services.py` holds the lazy store/mailer singletons (tests reset them in an autouse fixture).
- Routes: `outreach_api.py`, `desk_api.py`, `prompt_api.py`.

**Mail and leads**
- `drafter.py` writes first mails (finding first, one-line intro, a one-word ask, at most one link: the demo, else the portfolio in the signature; flags an address that is only on OpenStreetMap (`mailer.UNCONFIRMED`); raises `NoReason` when a site prospect has nothing visible, and the Analyst skips it) and the one threaded follow-up (`last_note`).
- `nera.py` is Nera, the mail editor: reads every first draft (right after the Analyst writes one, then 8 per Analyst tick), opens the shop's site through `sitefacts.py` and rewrites the mail around one or two things a visitor can see are wrong. The model writes; `objections()` decides (quotes must be on the page, numbers must have been seen, sales phrases refused; after two refusals `plain_version()`). It never approves, sends or changes an address, never touches a mail with `edited_by == "owner"` or a conversation, and warns with `NOTHING_WRONG` when the site gives no honest reason to write. Style guide: `skills/nera/SKILL.md`; routes `GET /api/nera`, `POST /api/nera/run`.
- `sitefacts.py`: `look(url)` returns true sentences about a site (hours, leftover template text, dead links, phone layout...). Every rule there exists to avoid a false claim: when unsure it says nothing.
- `leads.py` finds and scores leads from Google News / Hacker News / GDELT.
- `mailer.py` is the only thing that sends cold mail: drafts need `approve`, then `send_next` enforces suppression, the postal-address footer, weekday hours, a daily cap and gaps; the cap starts at 5 and grows by 5 only for each clean week since the first send (a week with 2 or more bounces, or 2 or more unsubscribes, adds nothing; `cap_note` says why on the dashboard, Outreach and the daily report; the owner can set one date's cap with `Mailer.set_day_cap`); it skips an address whose domain has no mail server and stops while `mailer.PAUSE_KEY` is set (the Outreach page's Resume clears it). `check_replies` classifies replies, cancels waiting follow-ups on any reply, pauses sending after 2 bounces among the last 10 sends (a bounce is never counted as a reply: `_answered`) and, for interested ones, drafts an answer and adds a reminder due now. `followups_due` is the one answer to who is due a follow-up (the briefing and the follow-up radar use it too); `due_followups` drafts (never sends) one per contact. An approved mail that failed waits behind the others. `readdress` sends a draft that is still waiting to a better address (Outreach page, `PATCH /api/outreach/{id}` with `email`). `draft` refuses anything that isn't an address and warns about chains and large companies (`places.looks_like_big_company`, which the Analyst also uses to pass them over). `address_source(note)` says where an address came from (the shop's site, the owner, only the map, other) and `by_source()` counts bounces for each; a first mail to a map-only address is `held`: no kind of approval takes it until `confirm_address` (the owner's "I've checked this address"), and the Analyst doesn't draft to one. `take_back` returns an approved mail to the drafts until it is being sent. `Mailer.batches()`/`approve_batch` group drafts by the prospect's category (`store.outreach_niches`).
- `picks.py` ranks the few drafts worth reading today (`Mailer.todays`, `GET /api/outreach/today`, "Today's 5" on Outreach, full text, one tap for all; never more than the day's limit still has room for): only ones read by Nera with a finding, written by the owner, or owed to someone; the shop's own address; no warning; no chain, school or skipped type; kinds of shop spread. `Mailer.approve_seen` approves several at once, each only if its `updated_at` is still what the owner read.
- `places.py` (OpenStreetMap, Bengaluru), `sitecheck.py` (published emails + site problems, honours robots.txt; takes nothing from a web address that is for sale; local-search problems `no_area_in_title`, `no_phone_on_site`, `no_local_schema`) and `analyst.py` (one `tick(now)`: 16:00-02:00 collect, after 02:00 draft once; business types in `TIGA_ANALYST_SKIP` are neither collected nor written) feed the Prospects page via `analyst_api.py`.

**Instagram** (the owner's own account, through the official API only)
- `instagram.py`: the Instagram test (`dms` table, `/api/marketing/instagram`): 20 shops with no cold mail, one message each that the owner sends by hand, 5 a day. Instagram lets no program write first, so never automate this. The desk and the phone page copy the words and open the chat (`https://ig.me/m/<handle>`); `look_again` warns when the thing a message is about seems fixed. The result is compared with cold mail two weeks after the last one.
- `ig_client.py` is the only thing that calls `graph.instagram.com` (the token never reaches a log, an error or the page); `ig_account.py` connects with a token the owner pastes (its own 0600 file, renewed weekly).
- `ig_posts.py`: `draft -> approved -> publishing -> posted` in `ig_posts`. Nothing is posted without the owner's yes to that exact `version`; when Instagram doesn't confirm a post, Tiga looks at the profile before it tries again, so nothing goes up twice. First three an hour apart, then Mon/Wed/Fri evenings. `ig_first.py` holds the hand-written ones, `ig_writer.py` drafts more; `signboard.py` draws every picture.
- `ig_pictures.py`: Instagram fetches pictures from a public address, so approved ones go to the `instagram-pictures` branch of the public Pages repo. The website's own branch is never touched.
- `ig_inbox.py`: answers are drafted by Tiga and sent only when the owner presses Send, within a day of the person's last message (Instagram's rule). The one automatic message is the first reply, off until the owner approves its words, which must say it is automatic; once per person, never to a shop from the test.
- `ig_desk.py` (`tick` from `_instagram_loop` in `main.py`, `overview`, the daily report's part) and `ig_api.py` (`/api/instagram`); page parts in `pages/marketing/Instagram*.tsx`. Tests in `tests/test_ig.py` fake the client and set `TIGA_INSTAGRAM_TICK_MINUTES=0`. No prices in posts or answers.

**Daily run and reports**
- `reports.py` builds the daily mail (outreach scorecard first). Every report goes to the owner through `services.report_mail()`, whichever way Tiga reaches Gmail (`services.gmail_mode()`).
- The daily run also tidies the board: `store.settle_issue` closes a tester failure that passes again, and `rnd.settle_numbers` closes or rewords the number items (items someone approved are left alone).
- `jobs.py` runs each daily step in isolation. `_daily_maintenance` in `main.py` checks 45 seconds after a start and then every 15 minutes, and runs the whole daily run once per Bengaluru day from `TIGA_DAILY_RUN_HOUR`, claimed per date so restarts never skip or repeat it.
- `codesync.py` pushes a dated `tiga/daily-DATE` branch (never main) after a secret scan.

**Bots**
- `rnd.py` is the R&D bot (docs/specs/research-bot.md): number checks plus a web-research session (`claude_cli.research`: WebSearch/WebFetch only, empty folder) once an ISO week, and again on any day fewer than `TOP_UP_BELOW` suggestions are undecided, that files sourced `improvement`/`idea` issues, learns from approved/rejected ones, saves its report without needing Gmail, at most 2 manual runs a day. `system_map()` shows it what Tiga does today (this file plus the latest commits), so keep this file true; board items that look built get a `dev_note`, never a new status. The Crew page's Suggestions card settles each in one click; an approved `idea` becomes a reminder and can be marked done, a change can't skip the Dev bot's steps. Its goals and topics live in `skills/rnd/SKILL.md`. The Dev bot never picks `idea`s.
- `goahead.py`: small improvements go ahead without a yes (the owner's rule, 29 December 2026; switch in Settings, `/api/goahead`). `why_ask` lets through only a sourced, effort-S `improvement` that isn't about money, contacting people, mail, the public site, sign-ins, installing or deleting; the issue is approved with `auto` set and the daily run builds one a night. The Dev bot then checks the change itself (`refuse`: only files in `MAY_TOUCH`, no new network, file or program access, small) before anything runs, tests it in a bubblewrap sandbox (`sandbox`: no network, no owner files) and opens a PR; anything off goes back to the owner as a suggestion. `may_merge` then decides who merges: when the change only touches the pages and reports that show things (`MAY_MERGE`), adds no call that does things, no address and takes no test away, `devbot.github_merge` merges exactly the tested commit onto exactly the main it was tested on (the owner's yes, 29 December 2026); otherwise it waits as a draft. Merged ones come into use at the next start (`catch_up` in `start_if_off.sh`, only when every new merge is the Dev bot's). Never widen `MAY_TOUCH` or `MAY_MERGE` to anything that sends, approves, spends, signs in or decides which shops are written to. The reports list what went ahead.
- `devbot.py`: approved issue -> throwaway worktree on `tiga/dev-*` -> `claude_cli.code` (file tools only, no shell) -> Tiga runs the tests and secret scan -> push that branch and open a draft PR (issue `pr_open` with `pr_url`); failures go back to `approved` with `dev_note`; never pushes main, and merges only what `goahead.may_merge` lets through (docs/adr/0005). Tests replace `agent`/`run_tests`/`publish`/`merge`; the autouse guard also refuses `claude_cli.code`.
- `interview.py` is the prompt-interview state machine.
- `floor.py` is the floor: the eight agents with their names (Disha analyst, Akshara writer, Nera editor, Anche mailer, Shodha R&D, Shilpi dev, Satya tester, Varadi manager) and what each is really doing. Every piece of agent work runs inside `with floor.at_desk(store, "nera", "Reading ...") as shift:` (`shift.now/did/failed`), which writes one row in `shifts`; an agent shows as working only while this process is inside that block, so **wrap new agent work in it, only once there is real work to do, and never fake a state**. A shift left open by a stopped Tiga reads "Cut off". Kept 14 days; `erase` takes a shop's name out of it. `_ahead` repeats each agent's own schedule for the "next" line: change a schedule, change it there. Routes in `floor_api.py`: `GET /api/floor`, `GET /api/floor/{agent}/log`.
- Bot instructions live in `tiga/skills/<bot>/SKILL.md`, editable on the Crew page.

**AI**
- AI goes through `ai.py`: `auto` uses the owner's Claude subscription via `claude_cli.py` (`claude -p`, API-key env vars stripped, never `--bare`, Claude's own tools off), else an OpenAI key, else rules. Tests force `TIGA_AI_PROVIDER=off`.

**Learn page**
- `learn.py` serves `learn_workspace/` only when `TIGA_LEARN_ENABLED` is set, including the build notes (`learn_workspace/notes/<project>/NNNN-<tool>.md`, one per tool a build brought in, written by the user-level `build-learnings` skill in the mission header-and-sections shape; Learn page tab "Build notes", `pages/learn/BuildNotes.tsx`).
- The main tab is ShopLab (`lab/`, fault/fix knobs in Redis): `lab.py` (compose and gateway seams, snapshot, incident rules, missions in `lab/missions/*.md` with their buttons and checks in `MISSIONS`), routes in `lab_api.py` (same 404 gate), `_lab_watch_loop` in `main.py` (tests set `TIGA_LAB_WATCH_SECONDS=0`).

- The Tracks tab (`pages/learn/Tracks.tsx`, `/api/learn/tracks`) reads `learn_workspace/RESOURCES.md`: 12 tracks of `Key: value` lines, each ending in one project a client could be shown (docs/adr/0008). Link to build-your-own-x, never copy it.

**Money path**
- `deals.py` + `store` deals (one transition function, audited), `billing.py` (rate card: a price of 0 means the owner hasn't set it, so it can't be proposed, unless the rate is `free`; services added later join a saved card by themselves; proposals, numbered UPI invoices with QR, printable pages via `/api/documents/{id}` with a strict CSP), routes in `deals_api.py`; Pipeline page.

**Assistant abilities** (all tiered in `executor.TIERS`)
- `pc.py`: fixed PowerShell snippets for volume/media/apps/lock; tests replace `pc.run_powershell` via the autouse `ran` fixture.
- `desktop.open_url` opens links on the Windows side from WSL (cmd.exe, `&` caret-escaped); tests replace it with a recorder (autouse `opened` fixture) so they never launch real tabs.
- `bridge.py` + `/ws/bridge` + the `bridge/` MV3 Edge extension (token in `TIGA_BRIDGE_TOKEN`; page text is UNTRUSTED).
- `when.py` (time phrases), reminders/notes in the store (notes are also passed to Claude as `<memory>`), `briefing.py` (morning briefing, Open-Meteo weather); follow-up radar, focus sessions and prospect briefs in `tools.py`.
- `routines.py`: recurring tasks ("every Monday at 9am, who is waiting on me"). `_routine_loop` in `main.py` runs due ones through `brain.respond`, cancels anything that would wait for a click, caps runs a day; tests set `TIGA_ROUTINE_TICK_SECONDS=0`.
- `screen.py` + the `look_at_screen` tool (READ, UNTRUSTED): one screenshot on request via PowerShell into a fresh temp folder, Claude reads only that folder (`claude_cli` `tools="Read"`, `workdir`), then it is deleted; tests fake `screen.capture`.
- "Hey Tiga": `components/WakeListener.tsx` (mounted in `Layout`, off until switched on in Chat; browser speech recognition while a Tiga tab is open) hands commands to Chat through router state; push-to-talk pauses it (`lib/wake.ts`).

**Marketing desk** (docs/specs/marketing-desk.md, docs/adr/0006)
- `marketing.py` keeps the consent ledger (`contacts` and `touches` in the store; do-not-contact also suppresses `tel:+<digits>`) and the one gate `can_contact` every outward step goes through.
- `wa.me` links the owner sends by hand (Tiga never messages on WhatsApp or dials), walk-in routes from prospects' map positions (`lat`/`lon`, filled by the Analyst), printable audit and route sheets with QR codes (strict CSP, like invoices) and the weekly scorecard.
- Routes in `marketing_api.py` read the clock through `marketing.now()` (tests pin it); Marketing page with tabs in `pages/marketing/`.
- Round 2: follow-ups owed after visits, `commission_maths` and owner interviews (`owner_interviews`, price ladder medians), the proof engine (`proofs` table; paid clients become `client` contacts, which the gate treats as known; asks owed use `TIGA_REVIEW_LINK`). Proposals carry `billing.TRUST_TERMS` and the year-two renewal (`billing.get_terms`). Handover sheets are documents of kind `handover` and review QR cards for a client's shop are kind `review_card` (Google review links only, no incentives). Audit sheets carry a Google listing checklist (`marketing.GOOGLE_CHECKS`; Google's API costs money, so it's checked by hand).
- Google hours (`save_hours`, `PUT /api/marketing/hours/{id}`): the owner compares Google Maps with the board at the door, and wrong or missing hours lead the audit sheet and give the opening line. By hand, because Google charges for listing data.
- `offers.py` is the Offers tab: founding shops (three places, then it stops being offered), monthly plan, service pages, free WhatsApp Business setup, with words to say and pages to print. No amounts there or on any public site: prices live only on the rate card and in proposals.
- `marketing.run_weekly` (called from `jobs.run_configured_daily`, once per ISO week) purges unengaged contacts after 180 days and saves the "what worked" report. The public privacy notice is `portfolio/privacy.html`.
- Erasure is `marketing.erase_person` -> `store.erase` (keys kept only as `sha256:` suppressions; `store.is_erased` stops the Analyst re-importing them).

**Phone remote** (docs/adr/0007)
- With `TIGA_PHONE` on, Tiga binds 0.0.0.0 and `main.only_the_phone_from_the_network` lets non-loopback clients reach only `/phone`, its assets and `/api/phone/*` (pairing code in `X-Tiga-Phone`, kept in the store as `phone.token`, QR on Settings via `/api/settings/phone`).
- `phone.py` sends commands through `brain.respond` and buttons through `executor.execute`; the page is plain static files in `tiga/static/phone/` with a strict CSP; `phone_setup.ps1` (run once as admin) switches WSL to mirrored networking and opens the port.
- Tests use `TestClient(main.app, client=(ip, port))` to be the phone.

**Meeting notes**
- The Meetings page records a call in the browser (shared tab audio plus mic), `POST /api/meetings` takes the raw audio, `meetings.py` transcribes it locally with faster-whisper (needs PyAV < 16), deletes the audio and writes notes with Claude in a background task; tests replace `whisper_transcribe` (autouse `no_real_whisper`).

**Public sites**
- `portfolio/` is ThreeUI's Kage night temple (MIT) with an ADITHYA wordmark and a plaque that shows the visitor's shop name. `demos/` holds the six demo shop sites, plus `mallige-salon/bridal-makeup/`, the example of a page for one service. Neither says a price, an amount or a payment term (the owner's rule, December 2026). Merging doesn't publish them: they are copied to the `Baliga04-dev.github.io` repo.

## Gotchas

- The owner does not review or merge by hand: Claude lands a finished feature branch with `tiga/.venv/bin/python tiga/ship.py` (tests, push, PR, merge commit, deletes the branch, syncs local main). Never commit to main directly, and never let the Dev bot use it.
- Never add a path that sends mail without going through `Mailer.approve` -> `send_next` (or its two halves, `next_due` -> `record_send`, which `relay.py` uses to send through Claude's Gmail connector by hand; see `.claude/skills/tiga-mail`). The one exception is Tiga's own reports, which go only to the owner (`services.report_mail`, `gmail_connector.send_to_owner`: still sent while outreach is paused, and a doubtful one pauses outreach only if it reached someone else).
- With `TIGA_GMAIL_CONNECTOR=on` and no `credentials.json`, `services.send_email` and `services.thread_reader()` go through `gmail_connector.py`: each send or batch of thread reads is one `claude_cli.connector` session allowed exactly one Gmail tool (`--permission-mode dontAsk`, built-ins denied by name; `--tools` would hide connector tools, so it is not used). Tiga trusts the tool's own input/result in the stream-json, never the model's text; anything it can't account for halts sending (`gmail_connector.HALT_KEY`) until the owner resumes on the Outreach page. Follow-ups go into the first mail's thread (`next_due` returns `reply_thread_id`). Tests: the autouse guard also refuses `claude_cli.connector`; fake sessions return event lists.

- The laptop sleeps and restarts, so loop state that matters lives in the store (`outreach.replies_checked`, job claims), not in a variable. Anything slow inside `async` code (Claude, Gmail, DNS) goes through `asyncio.to_thread`, or the whole app freezes.
- `config.py` calls `load_dotenv()` at import. `tests/conftest.py` sets safe env vars before importing anything; keep new test modules importing through it. Override later with `monkeypatch.setattr(config, ...)`.
- Relative file settings (`GMAIL_CREDENTIALS_FILE`, `GMAIL_TOKEN_FILE`) resolve next to `config.py`, not the cwd.
- `tiga/.env`, `credentials.json` and `token.json` are git-ignored, but `.env.example` is tracked and must keep secret values empty.
- Vitest does not process CSS: a broken Tailwind config only shows up in `npm run build` or the dev server (restart Vite after editing `tailwind.config.js`).
- `TIGA_PROJECT_HANDOFF.md` (outside the repo) predates the push-only sync and `/api/env-example`; where it disagrees with this file, this file is right.
