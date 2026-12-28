import type { AgentId, Desk, EmailSummaryResponse, FloorState, ParsedEmail, StatusResponse, WorkEntry } from '../types'

export function parsedEmail(over: Partial<ParsedEmail['email']> = {}, flags: Partial<ParsedEmail> = {}): ParsedEmail {
  return {
    email: {
      id: 'e1',
      thread_id: 't1',
      subject: 'Re: your proposal',
      from: 'Alex Doe <alex@acme.com>',
      to: 'me@example.com',
      date: 'Mon, 20 Oct 2026 10:00:00 +0000',
      snippet: 'Sounds great',
      body: 'Sounds great, let us talk.',
      labels: ['INBOX'],
      ...over,
    },
    is_cold_email: false,
    is_reply: true,
    key_topics: ['web_development'],
    action_items: [],
    contact_info: { emails: ['alex@acme.com'], phones: ['+1 415-555-0132'], linkedin: [], websites: [] },
    sentiment: 'positive',
    summary: 'Alex wants to talk',
    ...flags,
  }
}

export const summaryOk: EmailSummaryResponse = {
  ok: true,
  source: 'live',
  period_days: 7,
  total_emails: 12,
  cold_emails: 5,
  replies_received: 3,
  positive_responses: 2,
  action_items: ['Send the pricing sheet to Alex'],
  top_topics: { web_development: 4, ai_ml: 2 },
  emails: [parsedEmail()],
  ms: 5,
}

export const statusOk: StatusResponse = {
  name: 'Tiga',
  brain: 'builtin',
  tts: 'browser',
  metrics_endpoint: false,
  booking_webhook: false,
  gmail_configured: true,
  gmail_mode: 'own',
  version: '0.2.0',
  github_repository: 'Baliga04-dev/TIGA',
  agents: ['manager', 'dev', 'tester'],
}

export const gmailNotAuthorized = {
  ok: false,
  error: 'Gmail is not authorized yet. Run `python gmail_auth.py` from the tiga folder to authorize it.',
  ms: 1,
}

const DESKS: [AgentId, string, string][] = [
  ['analyst', 'Disha', 'Analyst'], ['writer', 'Akshara', 'Email writer'], ['nera', 'Nera', 'Mail editor'], ['mailer', 'Anche', 'Mailer'],
  ['rnd', 'Shodha', 'Research bot'], ['dev', 'Shilpi', 'Dev bot'], ['tester', 'Satya', 'Tester'], ['manager', 'Varadi', 'Manager'],
]

/** One line of an agent's work. */
export const work = (agent: AgentId, text: string, over: Partial<WorkEntry> = {}): WorkEntry => ({
  id: 1, agent, name: DESKS.find(([id]) => id === agent)![1], working: false, text, ok: true,
  started_at: '2026-12-28T09:59:00+00:00', ended_at: '2026-12-28T10:00:00+00:00', ...over,
})

/** The eight desks, everybody idle except as `over` says. */
export const floorOf = (over: Partial<Record<AgentId, Partial<Desk>>> = {}, log: WorkEntry[] = []): FloorState & { ok: true } => ({
  ok: true, at: '2026-12-28T10:00:30+00:00', log,
  desks: DESKS.map(([id, name, role], i) => ({
    id, name, role, kannada: 'ನೇರ', meaning: 'straight', job: `The job of ${name}`, team: i < 4 ? 'clients' : 'tiga', state: 'idle',
    now: null, last: null, next: `${name} is back at 4 PM`, pile: null, hours: Array(24).fill(0), done_today: 0, ...over[id],
  })),
})
