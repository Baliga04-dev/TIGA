import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent


def resolve_path(value: str) -> str:
    """Relative file settings are anchored to the backend folder, not the cwd."""
    path = Path(value)
    return str(path if path.is_absolute() else BASE_DIR / path)


ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "onwK4e9ZLuTAKqWW03F9")
ELEVENLABS_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_turbo_v2_5")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

METRICS_ENDPOINT = os.getenv("METRICS_ENDPOINT", "").strip()
BOOKING_WEBHOOK = os.getenv("BOOKING_WEBHOOK", "").strip()

# Gmail API Configuration
GMAIL_CREDENTIALS_FILE = resolve_path(os.getenv("GMAIL_CREDENTIALS_FILE", "credentials.json"))
GMAIL_TOKEN_FILE = resolve_path(os.getenv("GMAIL_TOKEN_FILE", "token.json"))
GMAIL_USER_EMAIL = os.getenv("GMAIL_USER_EMAIL", "").strip()
ADMIN_REPORT_EMAIL = os.getenv("ADMIN_REPORT_EMAIL", GMAIL_USER_EMAIL).strip()

GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "").strip()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip()
GITHUB_SYNC_INTERVAL_MINUTES = int(os.getenv("GITHUB_SYNC_INTERVAL_MINUTES", "1440"))

# The phone remote (phone.py): Tiga also listens on the home Wi-Fi, where only a paired phone gets anything.
PHONE_ENABLED = os.getenv("TIGA_PHONE", "").strip().lower() in ("1", "on", "true", "yes")


def listen_host(host: str, phone: bool) -> str:
    """Where the server listens: this PC only, unless the phone remote is on (then every interface; main.py lets
    other devices reach only the phone's routes). An explicit non-loopback HOST is kept as it is."""
    host = host.strip()
    if phone and host in ("", "127.0.0.1", "localhost", "::1"):
        return "0.0.0.0"
    return host or "127.0.0.1"


HOST = listen_host(os.getenv("HOST", ""), PHONE_ENABLED)
PORT = int(os.getenv("PORT", "8000"))

# Extra browser origins allowed to call state-changing API routes (comma separated).
ALLOWED_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]

# SQLite file for issues, outreach, suppressions and the audit log.
DB_PATH = resolve_path(os.getenv("TIGA_DB_PATH", "tiga.db"))

# The Learn service is private to you: off unless explicitly enabled in your own .env.
LEARN_ENABLED = os.getenv("TIGA_LEARN_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}
LEARN_DIR = resolve_path(os.getenv("TIGA_LEARN_DIR", "../learn_workspace"))
# ShopLab's incident watcher: how often to look (0 turns it off). Runs only while the lab is up.
LAB_WATCH_SECONDS = int(os.getenv("TIGA_LAB_WATCH_SECONDS", "15"))

# Cold-email compliance and pacing (CAN-SPAM needs a real postal address in every mail).
POSTAL_ADDRESS = os.getenv("TIGA_POSTAL_ADDRESS", "").strip()
OUTREACH_DAILY_CAP = int(os.getenv("TIGA_OUTREACH_DAILY_CAP", "25"))

# Per-bot instructions (SKILL.md files) that the UI can edit.
SKILLS_DIR = resolve_path(os.getenv("TIGA_SKILLS_DIR", "skills"))

# Who the drafts are signed by and what they offer (the bot writes the drafts; you approve them).
SENDER_NAME = os.getenv("TIGA_SENDER_NAME", "").strip()
OFFER = os.getenv("TIGA_OFFER", "websites and custom software for small businesses").strip()

# The overnight Analyst (16:00-02:00 collect, morning drafts). 0 minutes turns the schedule off.
ANALYST_TICK_MINUTES = int(os.getenv("TIGA_ANALYST_TICK_MINUTES", "20"))
DAILY_RUN_HOUR = int(os.getenv("TIGA_DAILY_RUN_HOUR", "7"))  # the daily run happens once a day from this hour (local time)
ANALYST_DRAFTS_PER_MORNING = int(os.getenv("TIGA_ANALYST_DRAFTS_PER_MORNING", "15"))
# Business types the Analyst leaves alone for now (comma-separated places.CATEGORIES names, e.g. "school,coaching").
ANALYST_SKIP = {c.strip() for c in os.getenv("TIGA_ANALYST_SKIP", "").split(",") if c.strip()}
# Send and read mail through Claude's Gmail connector when Tiga has no Gmail login of its own (gmail_connector.py).
GMAIL_CONNECTOR = os.getenv("TIGA_GMAIL_CONNECTOR", "").strip().lower() in ("1", "on", "true", "yes")
TIMEZONE = os.getenv("TIGA_TIMEZONE", "Asia/Kolkata")

# Your own Instagram, through Instagram's official API (ig_client.py). The token gets a file of its own when you paste it
# on Tiga's Instagram page. 0 minutes turns posting and the inbox off.
INSTAGRAM_TICK_MINUTES = int(os.getenv("TIGA_INSTAGRAM_TICK_MINUTES", "5"))
INSTAGRAM_TOKEN_FILE = resolve_path(os.getenv("TIGA_INSTAGRAM_TOKEN_FILE", "instagram_token"))
# The public GitHub repository the pictures are fetched from. Empty: the one behind TIGA_PORTFOLIO_URL on github.io.
INSTAGRAM_PICTURES_REPO = os.getenv("TIGA_INSTAGRAM_PICTURES_REPO", "").strip()

# Recurring tasks ("every Monday at 9am, check who is waiting"). 0 seconds turns the checker off.
ROUTINE_TICK_SECONDS = int(os.getenv("TIGA_ROUTINE_TICK_SECONDS", "60"))
ROUTINE_DAILY_RUNS = int(os.getenv("TIGA_ROUTINE_DAILY_RUNS", "24"))

# Meeting notes: the local faster-whisper model (tiny, base, small, medium; bigger is slower and better).
WHISPER_MODEL = os.getenv("TIGA_WHISPER_MODEL", "base").strip() or "base"

# The Dev bot (approved issues -> draft pull requests through Claude Code on your subscription).
DEV_DAILY_RUNS = int(os.getenv("TIGA_DEV_DAILY_RUNS", "2"))
DEV_MAX_TURNS = int(os.getenv("TIGA_DEV_MAX_TURNS", "60"))
DEV_AUTO = os.getenv("TIGA_DEV_AUTO", "").strip().lower() in ("1", "true", "yes", "on")

# Which AI Tiga uses: auto (your Claude subscription via the claude CLI if installed, else an OpenAI-compatible
# key, else the free built-in rules), claude, openai, or off.
AI_PROVIDER = os.getenv("TIGA_AI_PROVIDER", "auto").strip().lower()
CLAUDE_MODEL = os.getenv("TIGA_CLAUDE_MODEL", "sonnet").strip()
# Hard daily ceiling on Claude calls (chat, drafts, briefings); over it Tiga uses its built-in rules.
AI_DAILY_CALLS = int(os.getenv("TIGA_AI_DAILY_CALLS", "150"))

# Billing: your UPI ID (e.g. name@okaxis) goes on invoices as a scan-to-pay QR; the business name defaults to your name.
UPI_ID = os.getenv("TIGA_UPI_ID", "").strip()
BUSINESS_NAME = os.getenv("TIGA_BUSINESS_NAME", "").strip()
PORTFOLIO_URL = os.getenv("TIGA_PORTFOLIO_URL", "").strip()
WHATSAPP_NUMBER = os.getenv("TIGA_WHATSAPP", "").strip()
REVIEW_LINK = os.getenv("TIGA_REVIEW_LINK", "").strip()  # your Google Business Profile "ask for reviews" link  # the owner's WhatsApp, digits with country code

# Tiga Bridge (Edge extension) shared secret; the extension must present it to connect. Empty = bridge off.
BRIDGE_TOKEN = os.getenv("TIGA_BRIDGE_TOKEN", "").strip()
