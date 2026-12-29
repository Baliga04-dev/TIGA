import logging
import re
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

import hmac

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import brain
import config
import desk_api
import floor
import floor_api
import ig_api
import ig_desk
import ig_first
import jobs
import lab_api
import learn
import outreach_api
import prompt_api
import analyst_api
import assistant_api
import bridge as bridge_mod
import deals_api
import marketing_api
import phone
import services
import tts as tts_mod
import ai
import crew
import git_ops
import asyncio

STATIC_DIR = Path(__file__).parent / "static"
ENV_EXAMPLE = Path(__file__).parent / ".env.example"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
logger = logging.getLogger("tiga")


_sleep = asyncio.sleep


async def _maintenance_once() -> dict:
    return await jobs.run_configured_daily()


DAILY_CHECK_SECONDS = 900   # how often the loop looks at the clock
FIRST_CHECK_SECONDS = 45   # and how soon after a start: the laptop is often awake only for a short while


def _local_now():
    import datetime
    from zoneinfo import ZoneInfo

    return datetime.datetime.now(ZoneInfo(config.TIMEZONE))


async def _daily_maintenance() -> None:
    """The daily run, once per Bengaluru day from DAILY_RUN_HOUR on. A claim per date means a restart (WSL, a new
    session) never skips the day or runs it twice; a run that crashes gives the claim back and is tried again."""
    wait = FIRST_CHECK_SECONDS
    while True:
        await _sleep(wait)
        wait = DAILY_CHECK_SECONDS
        now = _local_now()
        if now.hour < config.DAILY_RUN_HOUR:
            continue
        day = now.date().isoformat()
        store = services.get_store()
        if not store.claim_job("daily_run", day):
            continue
        try:
            outcome = await _maintenance_once()
            if not outcome["report"].get("ok"):
                logger.warning("Daily report not sent: %s", outcome["report"].get("error"))
            for error in outcome["errors"]:
                logger.warning("Daily run step failed: %s", error)
        except Exception:
            store.release_job("daily_run", day)
            logger.exception("Daily run failed; will try again at the next check")


async def _analyst_loop() -> None:
    """Every few minutes: the Analyst decides by the clock whether to collect, write, or rest."""
    import datetime

    while True:
        await _sleep(config.ANALYST_TICK_MINUTES * 60)
        try:
            result = await services.get_analyst().tick(datetime.datetime.now(datetime.timezone.utc))
            for error in result["errors"]:
                logger.warning("Analyst: %s", error)
        except Exception:
            logger.exception("Analyst tick failed; will retry")
        try:   # drafts Nera hasn't read yet: older ones, and any that failed when they were written
            read = await services.get_nera().tick()
            if read["error"]:
                logger.warning("Nera: %s", read["error"])
        except Exception:
            logger.exception("Nera could not read the drafts; will retry")


async def _routine_loop() -> None:
    """Every minute: run any recurring task that is due, through the same assistant path as chat."""
    import datetime
    from zoneinfo import ZoneInfo

    import routines

    while True:
        await _sleep(config.ROUTINE_TICK_SECONDS)
        try:
            now = datetime.datetime.now(ZoneInfo(config.TIMEZONE))
            await routines.Routines(services.get_store()).run_due(now, lambda text: brain.respond(text, []))
        except Exception:
            logger.exception("Routine tick failed; will retry")


async def _lab_watch_loop() -> None:
    """While ShopLab runs, turn what breaks into incidents on the Lab page (and close them when it heals)."""
    import lab

    while True:
        await _sleep(config.LAB_WATCH_SECONDS)
        try:
            watcher = lab.Lab(store=services.get_store())
            if (await asyncio.to_thread(watcher.status)).get("running"):
                await asyncio.to_thread(watcher.watch_once, services.get_store())
        except Exception:
            logger.exception("Lab watch failed; will retry")


OUTREACH_TICK_SECONDS = 300
REPLY_CHECK_SECONDS = 2 * 3600   # replies are read every two hours in the day, not only at the daily run
BOUNCE_CHECK_SECONDS = 240   # and this long after a send, so a dead address pauses sending quickly


REPLY_CHECK_KEY = "outreach.replies_checked"


def _reply_check_due(store, now) -> bool:
    """Every two hours in the day, and soon after a send, since bounces come back within seconds. The time of the last
    check is kept in the database: the laptop sleeps and restarts, and a check must not be forgotten with it."""
    from datetime import datetime

    sent = [r["sent_at"] for r in store.list_outreach("sent") if r["sent_at"]]
    if not sent or not 9 <= now.hour < 23:   # sending ends at 22:30 Bengaluru time, so its last bounce is still seen
        return False
    checked = store.get_value(REPLY_CHECK_KEY, "")
    if not checked:
        return True
    last_check, last_send = datetime.fromisoformat(checked), datetime.fromisoformat(max(sent))
    since_send = (now - last_send).total_seconds()
    return (last_send > last_check and since_send >= BOUNCE_CHECK_SECONDS
            or (now - last_check).total_seconds() >= REPLY_CHECK_SECONDS)


async def _outreach_loop() -> None:
    """Send approved mail as limits allow (weekday hours, daily cap, gaps between sends), and read replies every
    two hours from 09:00 to 23:00 so an interested owner hears back the same day."""
    wait = FIRST_CHECK_SECONDS
    while True:
        await _sleep(wait)
        wait = OUTREACH_TICK_SECONDS
        try:
            await asyncio.to_thread(services.get_mailer().send_next)
        except Exception:
            logger.exception("Outreach send tick failed; will retry")
        mailer = services.get_mailer()
        if not _reply_check_due(mailer.store, _local_now()):
            continue
        mailer.store.set_value(REPLY_CHECK_KEY, _local_now().isoformat())
        try:
            await asyncio.to_thread(mailer.check_replies, services.thread_reader(), own_address=config.GMAIL_USER_EMAIL)
        except Exception:
            logger.exception("Reply check failed; will retry")


async def _instagram_loop() -> None:
    """Every few minutes: post what is approved and due, read new messages, and look again at the sites of today's shops."""
    import datetime

    wait = FIRST_CHECK_SECONDS
    while True:
        await _sleep(wait)
        wait = config.INSTAGRAM_TICK_MINUTES * 60
        try:
            result = await ig_desk.tick(services.get_store(), datetime.datetime.now(datetime.timezone.utc))
            for error in result["errors"]:
                logger.warning("Instagram: %s", error)
        except Exception:
            logger.exception("Instagram tick failed; will retry")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    import datetime

    floor.open_up(services.get_store(), datetime.datetime.now(datetime.timezone.utc))
    ig_first.seed(services.get_store())
    tasks = []
    if config.GITHUB_SYNC_INTERVAL_MINUTES > 0:
        # Reports are archived in the app even with no Gmail or GitHub, so the daily run always starts.
        tasks.append(asyncio.create_task(_daily_maintenance()))
        if services.gmail_mode():
            tasks.append(asyncio.create_task(_outreach_loop()))
    if config.ANALYST_TICK_MINUTES > 0:
        tasks.append(asyncio.create_task(_analyst_loop()))
    if config.INSTAGRAM_TICK_MINUTES > 0:
        tasks.append(asyncio.create_task(_instagram_loop()))
    if config.ROUTINE_TICK_SECONDS > 0:
        tasks.append(asyncio.create_task(_routine_loop()))
    if config.LEARN_ENABLED and config.LAB_WATCH_SECONDS > 0:
        tasks.append(asyncio.create_task(_lab_watch_loop()))
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="Tiga", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(learn.router)
app.include_router(lab_api.router)
app.include_router(outreach_api.router)
app.include_router(desk_api.router)
app.include_router(floor_api.router)
app.include_router(prompt_api.router)
app.include_router(analyst_api.router)
app.include_router(assistant_api.router)
app.include_router(deals_api.router)
app.include_router(deals_api.pricing_router)
app.include_router(marketing_api.router)
app.include_router(ig_api.router)
app.include_router(phone.router)


@app.websocket("/ws/bridge")
async def bridge_socket(ws: WebSocket):
    """The Tiga Bridge extension connects here; it must present the shared token from tiga/.env."""
    token = ws.query_params.get("token", "")
    if not _from_this_pc(ws.client.host if ws.client else ""):
        await ws.close(code=4403)
        return
    if not config.BRIDGE_TOKEN or not hmac.compare_digest(token, config.BRIDGE_TOKEN):
        await ws.close(code=4401)
        return
    await ws.accept()
    bridge_mod.bridge.attach(ws)
    try:
        while True:
            message = await ws.receive_json()
            if isinstance(message, dict) and "id" in message:
                bridge_mod.bridge.resolve(message)
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        bridge_mod.bridge.detach(ws)


@app.get("/api/bridge/status")
def bridge_status() -> dict:
    return {"ok": True, "connected": bridge_mod.bridge.connected(), "configured": bool(config.BRIDGE_TOKEN)}


@app.get("/api/bridge/setup")
def bridge_setup() -> dict:
    """The token to paste into the extension. Readable only by Tiga's own pages (no CORS headers)."""
    return {"ok": True, "token": config.BRIDGE_TOKEN, "server": f"ws://127.0.0.1:{config.PORT}/ws/bridge"}


@app.get("/api/features")
def features() -> dict:
    """Which optional, private services the UI should show."""
    return {"learn": config.LEARN_ENABLED}


def _origin_allowed(origin: str, request: Request) -> bool:
    parsed = urlparse(origin)
    if parsed.scheme in ("http", "https") and parsed.hostname in _LOCAL_HOSTS:
        return True
    if origin.rstrip("/") == f"{request.url.scheme}://{request.headers.get('host', '')}":
        return True   # Tiga's own page, such as the phone remote opened at the PC's Wi-Fi address
    return origin.rstrip("/") in config.ALLOWED_ORIGINS


@app.middleware("http")
async def refuse_cross_site_writes(request: Request, call_next):
    """A page on another site must not be able to trigger state-changing calls."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if origin is not None and not _origin_allowed(origin, request):
            return JSONResponse(status_code=403, content={"detail": "Cross-site request refused"})
    return await call_next(request)


def _from_this_pc(host: str) -> bool:
    return config.HOST in _LOCAL_HOSTS or host in _LOCAL_HOSTS


def _phone_route(path: str) -> bool:
    return config.PHONE_ENABLED and (path == "/phone" or path.startswith(("/phone/", "/api/phone/")))


@app.middleware("http")
async def only_the_phone_from_the_network(request: Request, call_next):
    """When Tiga listens on the Wi-Fi (the phone remote), other devices reach the phone's page and API and nothing else."""
    if not _from_this_pc(request.client.host if request.client else "") and not _phone_route(request.url.path):
        return JSONResponse(status_code=403, content={"detail": "Only the phone remote is reachable from other devices"})
    return await call_next(request)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    history: list = Field(default_factory=list)


class TTSIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class EmailSendIn(BaseModel):
    to: str = Field(min_length=3)
    subject: str = Field(min_length=1)
    body: str = Field(min_length=1)
    cc: str = ""
    bcc: str = ""
    is_html: bool = False


class EmailFetchIn(BaseModel):
    query: str = ""
    max_results: int = Field(default=20, ge=1, le=100)
    days_back: int = Field(default=1, ge=0, le=365)


class EmailSummaryIn(BaseModel):
    days: int = Field(default=1, ge=1, le=90)


class TemplateGenIn(BaseModel):
    service_type: str = "general"
    recipient_name: str = ""
    company_name: str = ""
    portfolio_link: str = ""


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
async def status():
    return {
        "brain": ai.provider() or "builtin",
        "ai_usage": ai.usage_today(),
        "tts": "elevenlabs" if config.ELEVENLABS_API_KEY else "browser",
        "metrics_endpoint": bool(config.METRICS_ENDPOINT),
        "booking_webhook": bool(config.BOOKING_WEBHOOK),
        "gmail_configured": services.gmail_mode() == "own",
        "gmail_mode": services.gmail_mode(),   # "own" login, "connector" (sends through Claude) or "" (neither)
        "version": app.version,
        "name": "Tiga",
        "github_repository": config.GITHUB_REPOSITORY,
        "agents": ["manager", "dev", "tester"],
    }


@app.get("/api/env-example")
async def env_example():
    if not ENV_EXAMPLE.exists():
        return PlainTextResponse("", status_code=404)
    lines = []
    for line in ENV_EXAMPLE.read_text().splitlines():
        key, sep, _ = line.partition("=")
        if sep and not line.lstrip().startswith("#") and re.search(r"KEY|TOKEN|SECRET|PASSWORD", key.upper()):
            line = f"{key}="
        lines.append(line)
    return PlainTextResponse("\n".join(lines) + "\n")


@app.post("/api/chat")
async def chat(payload: ChatIn):
    result = await brain.respond(payload.text.strip(), payload.history)
    actions = [{"tool": a["tool"], "ok": a["ok"], "status": a.get("status", "")} for a in result["actions"]]
    services.get_store().add_chat(payload.text.strip(), result["reply"], result["mode"], actions)
    return result


@app.get("/api/chat/history")
def chat_history(limit: int = 100):
    return {"ok": True, "items": services.get_store().list_chats(limit=max(1, min(limit, 500)))}


@app.get("/api/ai/usage")
def ai_usage(days: int = 7):
    import datetime

    since = (datetime.date.today() - datetime.timedelta(days=max(1, min(days, 90)) - 1)).isoformat()
    report = services.get_store().ai_usage(since)
    today = next((d for d in report["by_day"] if d["day"] == datetime.date.today().isoformat()), None)
    return {"ok": True, "provider": ai.provider() or "builtin", "model": config.CLAUDE_MODEL,
            "today": {"calls": (today or {}).get("calls", 0), "cap": config.AI_DAILY_CALLS}, **report}


@app.get("/api/ai/calls")
def ai_calls(limit: int = 50, feature: str = ""):
    return {"ok": True, "items": services.get_store().list_ai_calls(limit=max(1, min(limit, 500)), feature=feature or None)}


@app.post("/api/tts")
async def tts(payload: TTSIn):
    audio = await tts_mod.synthesize(tts_mod.clean_for_speech(payload.text))
    if audio:
        return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    return JSONResponse(
        status_code=501,
        content={
            "fallback": "browser",
            "reason": "ELEVENLABS_API_KEY not set (or synthesis failed) — using browser speechSynthesis",
        },
    )


@app.post("/api/email/send")
async def send_email(payload: EmailSendIn):
    from tools import send_email_now
    result = await send_email_now(
        to=payload.to,
        subject=payload.subject,
        body=payload.body,
        cc=payload.cc,
        bcc=payload.bcc,
        is_html=payload.is_html,
    )
    return result


@app.post("/api/email/fetch")
async def fetch_emails(payload: EmailFetchIn):
    from tools import fetch_recent_emails
    result = await fetch_recent_emails(
        query=payload.query,
        max_results=payload.max_results,
        days_back=payload.days_back,
    )
    return result


@app.post("/api/email/summary")
async def email_summary(payload: EmailSummaryIn):
    from tools import get_email_summary
    result = await get_email_summary(days=payload.days)
    return result


@app.post("/api/email/template")
async def generate_template(payload: TemplateGenIn):
    from tools import generate_cold_email_template
    result = await generate_cold_email_template(
        service_type=payload.service_type,
        recipient_name=payload.recipient_name,
        company_name=payload.company_name,
        portfolio_link=payload.portfolio_link,
    )
    return result


@app.get("/api/agents/status")
async def agent_status():
    return {
        "name": "Tiga",
        "github": await git_ops.status(),
    }


@app.post("/api/agents/run")
async def run_agents():
    return await crew.run_agent_cycle()


@app.post("/api/github/sync")
async def github_sync():
    return await git_ops.push_current_branch()


if __name__ == "__main__":
    import uvicorn

    # proxy_headers off: the client address is the socket's, so no header can make a phone look like this PC.
    uvicorn.run("main:app", host=config.HOST, port=config.PORT, proxy_headers=False)
