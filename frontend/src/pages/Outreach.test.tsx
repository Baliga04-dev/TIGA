import { beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { server } from '../test/server'
import { mock } from '../test/mock'
import { mockMountCalls, renderApp } from '../test/render'

const item = (over: Record<string, unknown> = {}) => ({
  id: 1, email: 'owner@acme.io', company: 'Acme', lead_url: '', source_note: 'contact page',
  subject: 'Quick idea', body: 'Hi there', status: 'drafted', warnings: '', last_error: '',
  thread_id: '', followup_n: 0, sent_at: '', replied_at: '', updated_at: '2026-12-27T10:00:00+00:00', ...over,
})

const card = {
  sent_today: 2, sent_week: 5, replies: 3, interested: 1, declined: 1, unsubscribed: 1,
  bounced: 0, followups_sent: 1, awaiting_approval: 1, daily_cap: 5, pipeline: {},
}

const batch = (over: Record<string, unknown> = {}) => ({
  niche: 'cafe', label: 'Cafés', drafted: 1, approved: 0, sent: 0, replies: 0, interested: 0, declined: 0,
  unsubscribed: 0, bounced: 0, draft_ids: [1], ...over,
})

function load(items: unknown[] = [item()], batches: unknown[] = []) {
  mock.get('/outreach', { ok: true, items })
  mock.get('/outreach/scorecard', { ok: true, scorecard: card })
  mock.get('/outreach/batches', { ok: true, items: batches })
  mock.get('/outreach/connector', { ok: true, enabled: false, halted: '' })
}

beforeEach(() => mockMountCalls())

describe('Outreach', () => {
  it('leads with the scorecard', async () => {
    load()
    renderApp('/outreach')
    const dl = await screen.findByLabelText('Outreach scorecard')
    expect(within(dl).getByText('2 / 5')).toBeInTheDocument()
    expect(within(dl).getByText('Replies').nextSibling).toHaveTextContent('3')
  })

  it('shows drafts waiting for approval with their source and warnings', async () => {
    load([item({ warnings: 'review: strict-consent region, get consent or skip' })])
    renderApp('/outreach')
    expect(await screen.findByText(/address found via: contact page/i)).toBeInTheDocument()
    expect(screen.getByText(/strict-consent/i)).toBeInTheDocument()
  })

  it('approves a draft and refreshes', async () => {
    const calls: string[] = []
    load()
    mock.post('/outreach/1/approve', () => { calls.push('approve'); return { ok: true, draft: item({ status: 'approved' }) } })
    const user = userEvent.setup()
    renderApp('/outreach')
    await user.click(await screen.findByRole('button', { name: /approve owner@acme.io/i }))
    await waitFor(() => expect(calls).toEqual(['approve']))
  })

  it('narrows the drafts to one kind of shop and approves that batch after a second click', async () => {
    load([item(), item({ id: 2, email: 'head@school.in', company: 'School' })],
      [batch(), batch({ niche: 'school', label: 'Schools', draft_ids: [2] })])
    const calls = mock.record('/outreach/batches/approve', { ok: true, count: 1 })
    const user = userEvent.setup()
    renderApp('/outreach')
    await user.click(await screen.findByRole('button', { name: /^Schools/ }))
    expect(screen.getByRole('button', { name: /^Schools/ })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.queryByLabelText('Subject for owner@acme.io')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Subject for head@school.in')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Approve all 1' }))
    expect(calls).toEqual([])
    await user.click(screen.getByRole('button', { name: 'Yes, approve 1' }))
    await waitFor(() => expect(calls).toEqual([{ niche: 'school' }]))
    expect(await screen.findByText('Approved 1 schools draft')).toBeInTheDocument()
  })

  it('must save edits before approving', async () => {
    load()
    const user = userEvent.setup()
    renderApp('/outreach')
    const subject = await screen.findByLabelText('Subject for owner@acme.io')
    await user.type(subject, ' v2')
    expect(screen.getByRole('button', { name: /approve owner@acme.io/i })).toBeDisabled()
    expect(screen.getByRole('button', { name: /save changes/i })).toBeInTheDocument()
  })

  it('explains why nothing was sent', async () => {
    load([item({ status: 'approved' })])
    mock.post('/outreach/send-next', { ok: true, sent: null })
    const user = userEvent.setup()
    renderApp('/outreach')
    await user.click(await screen.findByRole('button', { name: /send next/i }))
    expect(await screen.findByText(/nothing sent/i)).toBeInTheDocument()
  })

  it('surfaces a refusal from the server', async () => {
    load([item({ status: 'approved' })])
    mock.post('/outreach/send-next', { ok: false, error: 'Set a postal address before sending' })
    const user = userEvent.setup()
    renderApp('/outreach')
    await user.click(await screen.findByRole('button', { name: /send next/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/postal address/i)
  })

  it('turns a found lead into a draft form with the source recorded', async () => {
    load([])
    mock.post('/leads/find', {
      ok: true, errors: [],
      leads: [{ title: 'Acme raises seed', url: 'https://n.example/a', source: 'Google News', published: '', score: 7, signals: ['funding'] }],
    })
    const user = userEvent.setup()
    renderApp('/outreach')
    await user.click(await screen.findByRole('button', { name: /find leads/i }))
    await user.click(await screen.findByRole('button', { name: /draft email/i }))
    expect(screen.getByLabelText(/where you found this address/i)).toHaveValue('Google News: Acme raises seed')
  })

  it('shows history with reply statuses', async () => {
    load([item({ id: 2, status: 'interested', email: 'a@a.io' }), item({ id: 3, status: 'unsubscribed', email: 'b@b.io' })])
    renderApp('/outreach')
    expect(await screen.findByText('interested')).toBeInTheDocument()
    expect(screen.getByText('unsubscribed')).toBeInTheDocument()
  })

  it('says so when the server is unreachable', async () => {
    mock.get('/outreach', { detail: 'database locked' }, 500)
    mock.get('/outreach/scorecard', { ok: true, scorecard: card })
    mock.get('/outreach/batches', { ok: true, items: [] })
    mock.get('/outreach/connector', { ok: true, enabled: false, halted: '' })
    renderApp('/outreach')
    expect(await screen.findByRole('alert')).toHaveTextContent('database locked')
  })

  it('lets Tiga write the email for a lead, leaving only approval to you', async () => {
    load([])
    mock.post('/leads/find', {
      ok: true, errors: [],
      leads: [{ title: 'Acme raises seed', url: 'https://n.example/a', source: 'Google News', published: '', score: 7, signals: ['funding'] }],
    })
    const sent = mock.record('/outreach/auto-draft', { ok: true, draft: item() })
    const user = userEvent.setup()
    renderApp('/outreach')
    await user.click(await screen.findByRole('button', { name: /find leads/i }))
    await user.click(await screen.findByRole('button', { name: /draft email/i }))
    const write = screen.getByRole('button', { name: /write it for me/i })
    expect(write).toBeDisabled()
    await user.type(screen.getByLabelText(/contact email/i), 'owner@acme.io')
    await user.click(write)
    await waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toMatchObject({ email: 'owner@acme.io', lead_title: 'Acme raises seed', signals: ['funding'] })
  })

  it('says when mail goes out through the Gmail connector', async () => {
    load()
    mock.get('/outreach/connector', { ok: true, enabled: true, halted: '' })
    renderApp('/outreach')
    expect(await screen.findByText(/goes out by itself through Claude's Gmail connector/)).toBeInTheDocument()
  })

  it('shows why sending halted and resumes it', async () => {
    load()
    mock.get('/outreach/connector', { ok: true, enabled: true, halted: 'a session sending to a@b.in timed out' })
    const calls = mock.record('/outreach/connector/resume', { ok: true })
    renderApp('/outreach')
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Sending is halted')
    expect(alert).toHaveTextContent('timed out')
    mock.get('/outreach/connector', { ok: true, enabled: true, halted: '' })
    await userEvent.click(within(alert).getByRole('button', { name: 'Resume sending' }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(await screen.findByText('Sending resumed.')).toBeInTheDocument()
  })

  it("shows what Nera saw on the shop's website", async () => {
    load([item({ edited_by: 'nera', edit_note: 'Nera saw: Your Contact page link opens an error.' })])
    renderApp('/outreach')
    expect(await screen.findByText('Nera saw: Your Contact page link opens an error.')).toBeInTheDocument()
    expect(screen.queryByText(/still has/)).not.toBeInTheDocument()
  })

  it('says how many drafts Nera has left and reads the next ones on request', async () => {
    load()
    mock.get('/nera', { ok: true, waiting: 12 })
    const calls = mock.record('/nera/run', { ok: true, read: 8, waiting: 4, error: '' })
    renderApp('/outreach')
    expect(await screen.findByText(/still has 12 drafts/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /read the next 8 now/i }))
    expect(await screen.findByText('Nera read 8 drafts, 4 to go.')).toBeInTheDocument()
    expect(calls).toHaveLength(1)
  })

  it('changes only the address when only the address was edited', async () => {
    load()
    const sent: unknown[] = []
    server.use(http.patch('*/api/outreach/1', async ({ request }) => { sent.push(await request.json()); return HttpResponse.json({ ok: true, draft: item() }) }))
    renderApp('/outreach')
    const to = await screen.findByLabelText('Send to (Acme)')
    await userEvent.clear(to)
    await userEvent.type(to, 'blr@acme.io')
    await userEvent.click(screen.getByRole('button', { name: /save changes/i }))
    await waitFor(() => expect(sent).toEqual([{ email: 'blr@acme.io' }]))
  })

  describe("today's five", () => {
    const three = [item(), item({ id: 2, email: 'b@b.in', company: 'Bee', updated_at: 'v2' }), item({ id: 3, email: 'c@c.in', company: 'Cee' })]
    const best = { ok: true, items: [{ id: 2, why: 'Wrong opening hours on their site (café)' }, { id: 1, why: 'A broken link on their site' }] }

    it('shows only the best drafts with the reason, and the rest on request', async () => {
      load(three)
      mock.get('/outreach/today', best)
      const user = userEvent.setup()
      renderApp('/outreach')
      expect(await screen.findByRole('heading', { name: "Today's 2" })).toBeInTheDocument()
      expect(screen.getByText('Wrong opening hours on their site (café)')).toBeInTheDocument()
      expect(screen.queryByLabelText('Subject for c@c.in')).not.toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: 'Show all 3' }))
      expect(screen.getByLabelText('Subject for c@c.in')).toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: "Back to today's 2" }))
      expect(screen.queryByLabelText('Subject for c@c.in')).not.toBeInTheDocument()
    })

    it('shows each mail in full and approves exactly the versions on screen in one tap', async () => {
      load(three)
      mock.get('/outreach/today', best)
      const calls = mock.record('/outreach/approve-seen', { ok: true, approved: 1, changed: 1 })
      const user = userEvent.setup()
      renderApp('/outreach')
      const all = await screen.findByRole('button', { name: 'Approve all 2' })
      expect(screen.getAllByText('Hi there')).toHaveLength(2)
      expect(calls).toEqual([])
      await user.click(all)
      await waitFor(() => expect(calls).toEqual([{ items: [{ id: 2, updated_at: 'v2' }, { id: 1, updated_at: '2026-12-27T10:00:00+00:00' }] }]))
      expect(await screen.findByText('Approved 1 mail. 1 changed since you read it, so read it again.')).toBeInTheDocument()
    })

    it('holds "approve all" back while an edit is unsaved', async () => {
      load(three)
      mock.get('/outreach/today', best)
      const user = userEvent.setup()
      renderApp('/outreach')
      await user.click(await screen.findByRole('button', { name: 'Edit the mail to b@b.in' }))
      await user.type(screen.getByLabelText('Subject for b@b.in'), '!')
      expect(screen.queryByRole('button', { name: 'Approve all 2' })).not.toBeInTheDocument()
      expect(screen.getByText(/save your changes first/i)).toBeInTheDocument()
    })
  })

  it('says when the approved mails already fill the day', async () => {
    load([item(), ...[2, 3, 4, 5, 6].map((id) => item({ id, email: `a${id}@x.in`, status: 'approved' }))])
    renderApp('/outreach')
    expect(await screen.findByText(/already fill today's limit of 5/i)).toBeInTheDocument()
  })

  it('takes an approved mail back', async () => {
    load([item({ status: 'approved' })])
    const calls = mock.record('/outreach/1/take-back', { ok: true, draft: item() })
    renderApp('/outreach')
    await userEvent.click(await screen.findByRole('button', { name: /take back the mail to owner@acme.io/i }))
    await waitFor(() => expect(calls).toHaveLength(1))
    expect(await screen.findByText(/waits as a draft again/i)).toBeInTheDocument()
  })

  it('holds a mail back until the owner has checked an address that is only on the map', async () => {
    load([item({ held: true, warnings: 'address only on OpenStreetMap' })], [batch({ held: 1 }), batch({ niche: 'salon', label: 'Salons', draft_ids: [] })])
    const calls = mock.record('/outreach/1/confirm-address', { ok: true, draft: item() })
    renderApp('/outreach')
    await userEvent.click(await screen.findByRole('button', { name: /^Cafés/ }))
    expect(screen.getByRole('heading', { name: 'Waiting for your approval (0)' })).toBeInTheDocument()
    expect(screen.getByText(/1 of them held back/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^approve/i })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /checked this address/i }))
    await waitFor(() => expect(calls).toHaveLength(1))
  })

  it('shows which kind of address bounces', async () => {
    load()
    const row = { held: false, sent: 6, bounced: 0, replies: 0, waiting: 67 }
    mock.get('/outreach/scorecard', { ok: true, scorecard: { ...card, by_source: [
      { ...row, source: 'site', label: "On the shop's own website" }, { ...row, source: 'map', label: 'Only on OpenStreetMap', held: true, sent: 5, bounced: 2, waiting: 32 }] } })
    renderApp('/outreach')
    const map = await screen.findByRole('row', { name: /only on openstreetmap/i })
    expect(within(map).getAllByRole('cell').map((c) => c.textContent)).toEqual(['5', '2', '0'])
    expect(map).toHaveTextContent('32 held back until you check the address')
  })

  it('says why the daily limit is on hold', async () => {
    load()
    mock.get('/outreach/scorecard', { ok: true, scorecard: { ...card, cap_note: 'The limit stays at 5 a day.' } })
    renderApp('/outreach')
    expect(await screen.findByText('The daily limit is on hold')).toBeInTheDocument()
    expect(screen.getByText('The limit stays at 5 a day.')).toBeInTheDocument()
  })
})
