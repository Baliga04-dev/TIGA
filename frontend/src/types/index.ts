export interface Email {
  id: string;
  thread_id: string;
  subject: string;
  from: string;
  to: string;
  date: string;
  snippet: string;
  body: string;
  labels: string[];
}

export interface ParsedEmail {
  email: Email;
  is_cold_email: boolean;
  is_reply: boolean;
  key_topics: string[];
  action_items: string[];
  contact_info: {
    emails: string[];
    phones: string[];
    linkedin: string[];
    websites: string[];
  };
  sentiment: 'positive' | 'negative' | 'neutral';
  summary: string;
}

export interface EmailSummary {
  period_days: number;
  total_emails: number;
  cold_emails: number;
  replies_received: number;
  positive_responses: number;
  action_items: string[];
  top_topics: Record<string, number>;
  emails: ParsedEmail[];
}

export interface EmailTemplate {
  subject: string;
  body: string;
}

export interface TemplateResponse {
  ok: boolean;
  source: string;
  template: EmailTemplate;
  ms: number;
  error?: string;
}

export interface SendEmailRequest {
  to: string;
  subject: string;
  body: string;
  cc?: string;
  bcc?: string;
  is_html?: boolean;
}

export interface SendEmailResponse {
  ok: boolean;
  message_id?: string;
  thread_id?: string;
  error?: string;
  ms: number;
}

export interface FetchEmailsResponse {
  ok: boolean;
  source: string;
  emails: ParsedEmail[];
  count: number;
  ms: number;
  error?: string;
}

export interface EmailSummaryResponse {
  ok: boolean;
  source: string;
  period_days: number;
  total_emails: number;
  cold_emails: number;
  replies_received: number;
  positive_responses: number;
  action_items: string[];
  top_topics: Record<string, number>;
  emails: ParsedEmail[];
  ms: number;
  error?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  actions?: ToolAction[];
}

export interface ChatResponse {
  reply: string;
  actions: ToolAction[];
  mode: 'claude' | 'llm' | 'builtin';
}

export interface ToolAction {
  tool: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
  ok: boolean;
  ms: number;
  /** Present when the action is waiting for the owner's click. */
  status?: 'needs_confirmation';
  pending_id?: string;
  summary?: string;
}

export interface StatusResponse {
  name: string;
  github_repository: string;
  agents: string[];
  brain: string;
  tts: string;
  metrics_endpoint: boolean;
  booking_webhook: boolean;
  gmail_configured: boolean;
  /** "own" login, "connector" (mail goes through Claude) or "" (no Gmail at all) */
  gmail_mode: 'own' | 'connector' | '';
  version: string;
}

export type ServiceType = 'web_development' | 'software_development' | 'general';

export interface TemplateGenRequest {
  service_type: ServiceType;
  recipient_name: string;
  company_name: string;
  portfolio_link: string;
}

export type AgentId = 'analyst' | 'writer' | 'nera' | 'mailer' | 'rnd' | 'dev' | 'tester' | 'manager';
export type DeskState = 'working' | 'idle' | 'paused' | 'off';

/** One piece of work an agent did, or has in hand (`working`). */
export interface WorkEntry {
  id: number;
  agent: AgentId;
  name: string;
  working: boolean;
  text: string;
  ok: boolean;
  started_at: string;
  ended_at: string;
}

export interface Desk {
  id: AgentId;
  name: string;
  kannada: string;
  meaning: string;
  role: string;
  job: string;
  team: 'clients' | 'tiga';
  state: DeskState;
  now: WorkEntry | null;
  last: WorkEntry | null;
  /** when it works next, or why it can't */
  next: string;
  pile: { count: number; label: string; link: string } | null;
  /** pieces of work in hand in each of the last 24 clock hours, oldest first */
  hours: number[];
  done_today: number;
}

export interface FloorState {
  desks: Desk[];
  at: string;
  log: WorkEntry[];
}

export interface AgentStatusResponse {
  name: string;
  github: {
    repository: string;
    configured: boolean;
    token_configured: boolean;
    branch: string;
    working_tree: string;
  };
}

export interface AgentCheck {
  name: string;
  ok: boolean;
  detail: string;
}

export interface AgentRunResponse {
  ok: boolean;
  run_at: string;
  flow: string[];
  manager: { status: string; responsibilities: string[]; next_actions: string[] };
  dev: { status: string; responsibilities: string[] };
  tester: { ok: boolean; status: string; checks: AgentCheck[] };
}

export interface GithubSyncResponse {
  ok: boolean;
  pushed?: boolean;
  commits?: number;
  repository?: string;
  branch?: string;
  detail?: string;
  error?: string;
}

export interface FoundLead {
  title: string;
  url: string;
  source: string;
  published: string;
  score: number;
  signals: string[];
}

export interface FindLeadsResponse {
  ok: boolean;
  leads: FoundLead[];
  errors: string[];
}

export type OutreachStatus =
  | 'drafted' | 'approved' | 'sent' | 'replied' | 'interested'
  | 'declined' | 'unsubscribed' | 'bounced' | 'rejected';

export interface OutreachItem {
  id: number;
  email: string;
  company: string;
  lead_url: string;
  source_note: string;
  subject: string;
  body: string;
  status: OutreachStatus;
  warnings: string;
  last_error: string;
  thread_id: string;
  followup_n: number;
  /** Who last wrote the words: '' (nobody has read it yet), 'nera' (the mail editor) or 'owner'. */
  edited_by?: '' | 'nera' | 'owner';
  /** What Nera saw on their website, or why it left the words alone. */
  edit_note?: string;
  /** The mail this one answers or follows up; with followup_n 0 it is an answer to their reply. */
  parent_id?: number | null;
  /** Its address is only on the map: it can't be approved until the owner has checked or changed the address. */
  held?: boolean;
  sent_at: string;
  replied_at: string;
  updated_at: string;
}

/** One of the few drafts to read today, best first, and the reason it was picked. */
export interface TodaysPick {
  id: number;
  why: string;
}

export interface NewDraft {
  email: string;
  subject: string;
  body: string;
  company?: string;
  lead_url?: string;
  source_note?: string;
}

export interface Scorecard {
  sent_today: number;
  sent_week: number;
  replies: number;
  interested: number;
  declined: number;
  unsubscribed: number;
  bounced: number;
  followups_sent: number;
  awaiting_approval: number;
  /** Drafts waiting for the owner to check an address that is only on the map. */
  held?: number;
  by_source?: SourceBounces[];
  daily_cap: number;
  /** Why the daily limit isn't rising; empty when nothing holds it back. */
  cap_note?: string;
  pipeline: Record<string, number>;
}

/** First mails sent and bounced, by where the address was found. */
export interface SourceBounces {
  source: 'site' | 'owner' | 'map' | 'other';
  label: string;
  held: boolean;
  sent: number;
  bounced: number;
  replies: number;
  waiting: number;
}

/** Drafts grouped by the kind of shop they go to ('' = news leads), with how the sent ones answered. */
export interface Batch {
  niche: string;
  label: string;
  drafted: number;
  approved: number;
  /** How many of the drafts wait for an address check, so a batch approval leaves them out. */
  held?: number;
  sent: number;
  replies: number;
  interested: number;
  declined: number;
  unsubscribed: number;
  bounced: number;
  draft_ids: number[];
}

export interface ReportRow {
  id: number;
  kind: string;
  report_date: string;
  subject: string;
  body: string;
  recipient: string;
  sent_at: string;
  delivery_error: string;
}

export interface ReportPreview {
  ok: true;
  status: 'red' | 'amber' | 'green';
  subject: string;
  body: string;
  date: string;
}

export interface Issue {
  id: number;
  kind: 'bug' | 'improvement' | 'idea';
  title: string;
  body: string;
  status: string;
  severity: string;
  source: string;
  occurrences: number;
  updated_at: string;
  pr_url?: string;
  dev_note?: string;
  /** A research bot proposal still waiting for a yes or no. */
  suggestion?: boolean;
}

/** Small improvements that need no yes: whether that is switched on, and the ones that went ahead. */
export interface GoAhead {
  ok: true;
  on: boolean;
  items: Pick<Issue, 'id' | 'title' | 'status' | 'pr_url' | 'dev_note' | 'updated_at'>[];
}

export interface RndStatus {
  ok: true;
  last_run: string;
  undecided: number;
  manual_left: number;
  manual_limit: number;
  latest: { kind: string; report_date: string; subject: string; body: string; created_at: string } | null;
}

export interface DevStatus {
  ok: true;
  busy: boolean;
  runs_today: number;
  daily_limit: number;
  auto: boolean;
  ready: boolean;
}

export interface AuditEntry {
  id: number;
  ts: string;
  actor: string;
  action: string;
  entity: string;
  entity_id: string;
  detail: string;
}

export interface Interview {
  id: string;
  slots: Record<string, string>;
  asked: string[];
  status: 'asking' | 'ready';
  question: { slot: string; text: string } | null;
}

export interface Prospect {
  id: number;
  source: 'osm' | 'news';
  name: string;
  category: string;
  website: string;
  email: string;
  email_source: string;
  phone: string;
  address: string;
  link: string;
  title: string;
  signals: string[];
  problems: string[];
  score: number;
  status: string;
  note: string;
}

export interface AnalystStatus {
  ok: true;
  counts: Record<string, number>;
  last: { phase: string; at: string; drafted?: number; new?: number; checked?: number; category?: string; errors: string[] } | null;
  schedule: string;
  enabled: boolean;
}

export type DealStage = 'interested' | 'call_booked' | 'proposal_sent' | 'won' | 'lost' | 'in_progress' | 'delivered' | 'paid';

export interface Deal {
  id: number;
  email: string;
  contact: string;
  company: string;
  phone: string;
  service: string;
  stage: DealStage;
  amount: number;
  advance_paid: number;
  balance_paid: number;
  minutes_logged: number;
  notes: string;
  paid_at: string;
  updated_at: string;
}

export interface MoneySummary {
  pipeline_value: number;
  advance_due: number;
  balance_due: number;
  paid_this_month: number;
  open_deals: number;
}

export interface Rate {
  id: string;
  name: string;
  price: number;
  unit: 'project' | 'image' | 'month' | 'page' | 'hour';
  days: number;
  description: string;
  /** Costs the client nothing; proposals say "included". Otherwise a price of 0 means it isn't set yet. */
  free?: boolean;
}

export interface DealDocument {
  id: number;
  kind: 'proposal' | 'invoice' | 'handover' | 'review_card';
  number: string;
  created_at: string;
}

export interface LabService { name: string; container: string; state: string; health: string }
export interface LabStatus {
  ok: true;
  docker: boolean;
  running: boolean;
  services: LabService[];
  hint?: string;
  job: string | null;
  last_job: { name: string; ok: boolean; detail: string } | null;
}
export interface LabRates { rps: number; error_rate: number; p95_s: number; backlog?: number; db_qps?: number; routes?: Record<string, { rps: number; error_rate: number; p95_s: number }> }
export interface LabSnapshot {
  ok: true;
  up: boolean;
  error?: string;
  health?: Record<string, string>;
  customers?: { requests: number; ok: number; failed: number; sold_out: number; rejected: number; error_rate: number; p50_s: number; p95_s: number; rps_target: number };
  services?: Record<string, LabRates>;
  stock?: { items: { sku: string; name: string; price_paise: number; stock: number }[]; oversold: { sku: string; name: string; stock: number }[]; indexes: string[] };
  ledger?: { charges: number; doubled_ever?: number; charged_more_than_once: { order_ref: string; times: number }[] };
  queue?: { backlog: number; dead: number; consumers: number };
  orders?: { by_status: Record<string, number>; breaker: string };
}
export interface LabIncident { id: number; rule: string; title: string; detail: string; mission: string; opened_at: string; last_seen: string; resolved_at: string; seen: number }
export interface LabMissionSummary { id: string; title: string; topic: string; actions: string[] }
export interface LabMission extends LabMissionSummary { sections: { title: string; text: string }[] }
export interface LearnLink { label: string; url: string }
export interface LearnTrack {
  number: number; title: string; week: number | null; lesson: string; covers: string; code: string;
  build: string; shows: string; guide: LearnLink | null; section: LearnLink | null; lists: LearnLink[];
}
export interface BuildNoteSummary { id: string; project: string; title: string; kind: string; date: string; summary: string }
export interface BuildNote extends BuildNoteSummary { sections: { title: string; text: string }[] }
export interface LabLogLine { ts: number; service: string; event: string; request_id: string; route?: string; status?: number; ms?: number; [key: string]: unknown }

export interface Meeting {
  id: number;
  title: string;
  created_at: string;
  status: 'transcribing' | 'writing' | 'done' | 'failed';
  duration_s: number;
  notes: string;
  error: string;
  transcript?: string;
}

export interface Routine {
  id: number;
  command: string;
  when: string;
  next_at: string;
  last_at: string;
  last_result: string;
  runs: number;
  active: number;
}

export interface Reminder {
  id: number;
  text: string;
  due_at: string;
  status: string;
}

export interface Note {
  id: number;
  text: string;
  created_at: string;
}

export interface Briefing {
  ok: true;
  cards: { title: string; lines: string[] }[];
  text: string;
  greeting?: string;
  todo?: { text: string; link: string }[];
  weather?: { summary: string; high: number; low: number; rain: number } | null;
  figures?: { sent_today: number; daily_cap: number; cap_note?: string; replies: number; interested: number; pipeline_value: number; to_collect: number };
}

export interface UsageRow {
  calls: number;
  input_tokens: number | null;
  output_tokens: number | null;
  cost_usd: number | null;
  failed: number | null;
}

export interface AiUsage {
  ok: true;
  provider: string;
  model: string;
  today: { calls: number; cap: number };
  by_day: (UsageRow & { day: string })[];
  by_feature: (UsageRow & { feature: string })[];
}

export interface AiCall {
  id: number;
  ts: string;
  feature: string;
  model: string;
  system: string;
  prompt: string;
  reply: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  duration_ms: number;
  ok: number;
  error: string;
}

export interface ChatLogEntry {
  id: number;
  ts: string;
  user_text: string;
  reply: string;
  mode: string;
  actions: { tool: string; ok: boolean; status: string }[];
}

// --- marketing desk -----------------------------------------------------------------------------
export type ContactSource = 'warm' | 'walk_in' | 'inbound' | 'referral' | 'map' | 'other' | 'client';
export type Channel = 'whatsapp' | 'call' | 'email';
export type VisitOutcome = 'not_met' | 'talked' | 'interested' | 'not_interested' | 'come_back';

export interface Gate {
  ok: boolean;
  reason: string;
}

export interface Contact {
  id: number;
  name: string;
  business: string;
  category: string;
  phone: string;
  email: string;
  area: string;
  source: ContactSource;
  source_detail: string;
  owner_published: boolean;
  prospect_id: number | null;
  consent: Partial<Record<Channel, { at: string; how: string }>>;
  notice_at: string;
  dnc: boolean;
  dnc_reason: string;
  note: string;
  created_at: string;
  updated_at: string;
  gates: Record<Channel, Gate>;
  last_out_at: string;
  last_in_at: string;
  visits: number;
  last_outcome: VisitOutcome | '';
}

export interface Touch {
  id: number;
  contact_id: number;
  channel: Channel | 'visit';
  direction: 'in' | 'out';
  kind: 'message' | 'call' | 'email' | 'visit';
  outcome: VisitOutcome | '';
  note: string;
  at: string;
}

export interface RouteStop {
  id: number;
  name: string;
  category: string;
  address: string;
  website: string;
  phone: string;
  problems: string[];
  why: string[];
  ref: string;
  walk_m: number;
  /** What the owner saw of the hours on Google; null until they look. */
  hours: HoursCheck | null;
  /** The first thing to say at the door, when the hours give one. */
  opener: string;
  /** People look these shops up to go right now, so check the hours before anything else. */
  hours_first: boolean;
  maps_url: string;
}

export type HoursVerdict = 'right' | 'wrong' | 'missing';

export interface HoursCheck {
  verdict: HoursVerdict;
  listed: string;
  actual: string;
  holidays_missing: boolean;
  at?: string;
}

export type InstagramOutcome = 'ready' | 'sent' | 'replied' | 'interested' | 'declined' | 'skipped';

/** One shop in the Instagram test, with the message the owner sends by hand. */
export interface InstagramShop {
  id: number;
  name: string;
  category: string;
  area: string;
  website: string;
  handle: string;
  profile_url: string;
  /** Opens the chat with the shop, in the app or on the web. */
  chat_url: string;
  /** Set when the thing the message is about seems to be fixed. */
  warning: string;
  /** What is wrong, and the page that shows it. */
  finding: string;
  page: string;
  message: string;
  status: InstagramOutcome;
  sent_at: string;
  answered_at: string;
}

export interface InstagramSummary {
  size: number;
  a_day: number;
  sent: number;
  sent_today: number;
  replies: number;
  interested: number;
  mails: number;
  mail_replies: number;
  /** Two weeks after the last message; empty until every shop has one. */
  decide_on: string;
  verdict: string;
}

/** One picture of a post: a painted shop board (signboard.py). */
export interface InstagramCard {
  kind: 'sign' | 'list' | 'browser' | 'phone';
  head: string;
  body?: string;
  rows?: string[];
  address?: string;
  says?: string;
  screen?: string;
}

export interface InstagramPost {
  id: number;
  title: string;
  colour: string;
  cards: InstagramCard[];
  caption: string;
  status: 'draft' | 'approved' | 'publishing' | 'posted' | 'failed' | 'skipped';
  /** Goes up with every edit; an approval names the version that was read. */
  version: number;
  link: string;
  error: string;
  posted_at: string;
  goes_out: string;
}

export interface InstagramChat {
  id: string;
  handle: string;
  waiting: boolean;
  draft: string;
  last_in_at: string;
  /** Until when Instagram takes an answer from Tiga; empty once a day has passed. */
  until: string;
  finding: string;
  url: string;
  messages: { id: string; direction: 'in' | 'out' | 'auto'; text: string; at: string }[];
}

/** The owner's own Instagram: the connection, the posts and the messages. */
export interface InstagramDesk {
  account: { username: string; name: string; type: string; followers: number; broken: string; reads: boolean; reads_error: string; expires_at: string } | null;
  posts: InstagramPost[];
  missing: string;
  chats: InstagramChat[];
  auto: { on: boolean; text: string };
}

/** Something the owner can offer a shop. Never carries an amount: prices live on the rate card. */
export interface Offer {
  id: 'founding' | 'plan' | 'service_pages' | 'whatsapp';
  title: string;
  who: string;
  get: string[];
  ask: string[];
  /** Words to say or send; empty when the offer is over. */
  say: string;
  note: string;
  rates: string[];
  priced: boolean;
  print: string;
  taken?: { shop: string; at: string }[];
  places?: number;
  steps?: { title: string; how: string }[];
}

export interface WalkRoute {
  locality: string;
  stops: RouteStop[];
  without_coordinates: number;
  total_m: number;
  minutes: number;
}

export interface MarketingWeek {
  start: string;
  warm_sent: number;
  visits: number;
  conversations: number;
  interested: number;
  messages_in: number;
  consents: number;
  proposals: number;
  won: number;
  revenue: number;
}

export interface FollowUp {
  contact: Contact;
  visit_at: string;
  overdue: boolean;
  text: string;
}

/** What a proposal says about year two: the yearly renewal the client pays, in their own name. */
export interface RenewalTerms {
  renewal_yearly: number;
  renewal_what: string;
}

export interface CommissionMaths {
  orders: number;
  average: number;
  commission_pct: number;
  direct_share_pct: number;
  site_price: number;
  app_sales: number;
  commission: number;
  saved_monthly: number;
  saved_yearly: number;
  payback_months: number | null;
}

export type LadderPoint = 'too_cheap' | 'bargain' | 'expensive' | 'too_expensive';

export interface OwnerInterview {
  id: number;
  business: string;
  category: string;
  answers: Record<string, string>;
  prices: Record<string, Partial<Record<LadderPoint, number>>>;
  at: string;
}

export interface InterviewSummary {
  count: number;
  goal: number;
  by_category: Record<string, number>;
  offers: Record<string, Partial<Record<LadderPoint, number | null>> & { answers: number; range: [number, number] | null }>;
}

export interface Ask {
  deal_id: number;
  company: string;
  kind: 'review' | 'referral';
  due: string;
  text: string;
  contact: Contact | null;
}

export type ProofItem = 'name' | 'logo' | 'screenshots' | 'quote' | 'numbers';

export interface ProofDrafts {
  ok: boolean;
  reason?: string;
  case_study?: string;
  linkedin?: string;
  gbp?: string;
  status?: string[];
}

export interface ProofResponse {
  proof: { permissions: Partial<Record<ProofItem, boolean>>; facts: Partial<Record<'problem' | 'built' | 'results' | 'quote', string>> };
  items: Record<ProofItem, string>;
  drafts: ProofDrafts;
}

export interface WhatWorked {
  channels: { id: string; label: string; attempts: number | null; results: number; week_attempts: number | null; week_results: number; retire: boolean }[];
  experiment: string;
  next_steps: string[];
  retire: string[];
  enough_data: boolean;
}

/** The phone remote's pairing, from the PC's Settings page. */
export interface PhonePairing {
  ok: true;
  enabled: boolean;
  how?: string;
  url?: string;
  token?: string;
  address?: string;
  hint?: string;
  qr_svg?: string;
}
