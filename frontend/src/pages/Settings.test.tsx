import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, within, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { server } from '../test/server'
import { mock } from '../test/mock'
import { gmailNotAuthorized, statusOk, summaryOk } from '../test/fixtures'
import { mockMountCalls, renderApp } from '../test/render'

const ENV = '# Tiga\nOPENAI_API_KEY=\nHOST=127.0.0.1\n'

beforeEach(() => {
  mockMountCalls()
  server.use(http.get('*/api/env-example', () => HttpResponse.text(ENV)))
})

describe('Settings', () => {
  it('shows the .env template served by the backend', async () => {
    renderApp('/settings')
    const block = await screen.findByLabelText(/environment template/i)
    await waitFor(() => expect(block).toHaveTextContent('OPENAI_API_KEY='))
    expect(block).toHaveTextContent('HOST=127.0.0.1')
  })

  it('copies the template and confirms in the page, never with an alert', async () => {
    const alert = vi.spyOn(window, 'alert').mockImplementation(() => {})
    const user = userEvent.setup()
    renderApp('/settings')
    await screen.findByLabelText(/environment template/i)
    await user.click(screen.getByRole('button', { name: /copy \.env\.example/i }))
    expect(await navigator.clipboard.readText()).toBe(ENV)
    expect(screen.getByRole('button', { name: /copied/i })).toBeInTheDocument()
    expect(alert).not.toHaveBeenCalled()
  })

  it('says when the template cannot be loaded', async () => {
    server.use(http.get('*/api/env-example', () => new HttpResponse(null, { status: 404 })))
    renderApp('/settings')
    expect(await screen.findByRole('alert')).toHaveTextContent(/\.env\.example/i)
  })

  it('does not print anyone\'s personal address', async () => {
    renderApp('/settings')
    await screen.findByLabelText(/environment template/i)
    expect(screen.queryByText(/ymitigaa/i)).not.toBeInTheDocument()
  })

  it('tells the user to add credentials.json when it is missing, and disables the test', async () => {
    mock.get('/status', { ...statusOk, gmail_configured: false })
    renderApp('/settings')
    expect(await screen.findByText(/credentials file missing/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /test connection/i })).toBeDisabled()
    expect(screen.getByText(/add credentials\.json first/i)).toBeInTheDocument()
  })

  it('says mail already works when it goes through Claude, and that the login steps are optional', async () => {
    mock.get('/status', { ...statusOk, gmail_configured: false, gmail_mode: 'connector' })
    renderApp('/settings')
    expect(await screen.findByText('Sends through Claude')).toBeInTheDocument()
    expect(screen.getByText(/steps below\s+are optional/i)).toBeInTheDocument()
    expect(screen.queryByText(/credentials file missing/i)).not.toBeInTheDocument()
  })

  it('does not call Gmail connected just because the credentials file exists', async () => {
    renderApp('/settings')
    expect(await screen.findByText(/credentials found/i)).toBeInTheDocument()
    expect(screen.queryByText(/^connected$/i)).not.toBeInTheDocument()
    expect(screen.getAllByText(/python gmail_auth\.py/).length).toBeGreaterThan(0)
  })

  it('reports a successful connection test', async () => {
    mock.post('/email/summary', { ...summaryOk, total_emails: 7 } as never)
    const user = userEvent.setup()
    renderApp('/settings')
    await user.click(await screen.findByRole('button', { name: /test connection/i }))
    expect(await screen.findByRole('status')).toHaveTextContent('Connected. Read 7 emails from the last 24 hours.')
  })

  it('reports why the connection test failed', async () => {
    mock.post('/email/summary', gmailNotAuthorized)
    const user = userEvent.setup()
    renderApp('/settings')
    await user.click(await screen.findByRole('button', { name: /test connection/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/not authorized yet/i)
  })

  it('describes the active brain without naming a model it may not be using', async () => {
    mock.get('/status', { ...statusOk, brain: 'openai' })
    renderApp('/settings')
    const row = (await screen.findByText('Brain')).parentElement!
    expect(within(row).getByText('OpenAI-compatible model')).toBeInTheDocument()
    expect(screen.queryByText(/gpt-4o/i)).not.toBeInTheDocument()
  })

  it('shows the configured repository and version', async () => {
    renderApp('/settings')
    expect(await screen.findByText('Baliga04-dev/TIGA')).toBeInTheDocument()
    expect(screen.getByText('0.2.0')).toBeInTheDocument()
  })

  it('edits and saves the price list', async () => {
    const saved: unknown[] = []
    server.use(http.put('*/api/pricing', async ({ request }) => { const b = await request.json() as { rates: unknown[] }; saved.push(b); return HttpResponse.json({ ok: true, rates: b.rates }) }))
    const user = userEvent.setup()
    renderApp('/settings')
    const price = await screen.findByLabelText(/price of business website in rupees/i)
    expect(screen.getByRole('button', { name: /save prices/i })).toBeDisabled()
    await user.clear(price)
    await user.type(price, '18000')
    await user.click(screen.getByRole('button', { name: /save prices/i }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect((saved[0] as { rates: { price: number }[] }).rates[0].price).toBe(18000)
    expect(await screen.findByText(/prices saved/i)).toBeInTheDocument()
  })

  it('explains how to connect the Edge extension without printing the token', async () => {
    renderApp('/settings')
    expect(await screen.findByText('Not connected')).toBeInTheDocument()
    expect(screen.getByText(/load unpacked/i)).toBeInTheDocument()
    expect(screen.queryByText('tok')).not.toBeInTheDocument()
    expect(await screen.findByRole('button', { name: /copy token/i })).toBeInTheDocument()
  })

  it('saves the year-two renewal that proposals state', async () => {
    const saved: unknown[] = []
    server.use(http.put('*/api/pricing/terms', async ({ request }) => {
      const body = await request.json()
      saved.push(body)
      return HttpResponse.json({ ok: true, terms: body })
    }))
    const user = userEvent.setup()
    renderApp('/settings')
    const amount = await screen.findByLabelText('Renewal a year (₹)')
    await user.clear(amount)
    await user.type(amount, '900')
    await user.click(screen.getByRole('button', { name: 'Save renewal' }))
    await waitFor(() => expect(saved[0]).toMatchObject({ renewal_yearly: 900 }))
    expect(await screen.findByText(/new proposals state this renewal/i)).toBeInTheDocument()
  })

  it('says how to turn the phone remote on', async () => {
    renderApp('/settings')
    expect(await screen.findByText(/TIGA_PHONE=on/)).toBeInTheDocument()
  })

  it('shows the phone QR code and replaces the pairing code on request', async () => {
    const pairing = { ok: true, enabled: true, url: 'http://192.168.0.102:8000/phone#k=abc', token: 'abc',
      address: '192.168.0.102', hint: 'Your phone must be on the same Wi-Fi.', qr_svg: '<svg data-testid="qr"></svg>' }
    mock.get('/settings/phone', pairing)
    const renewed = mock.record('/settings/phone/new-code', { ...pairing, token: 'def', url: 'http://192.168.0.102:8000/phone#k=def' })
    const user = userEvent.setup()
    renderApp('/settings')
    expect(await screen.findByRole('img', { name: /qr code/i })).toBeInTheDocument()
    expect(screen.getByText('Your phone must be on the same Wi-Fi.')).toBeInTheDocument()
    expect(screen.queryByText(/k=abc/)).not.toBeInTheDocument()   // the code isn't printed on screen
    await user.click(screen.getByRole('button', { name: /new pairing code/i }))
    await waitFor(() => expect(renewed).toHaveLength(1))
  })

  it('lists the small improvements that went ahead and lets the owner switch that off', async () => {
    mock.get('/goahead', { ok: true, on: true, items: [
      { id: 41, title: 'Show the area on each shop', status: 'pr_open', pr_url: 'https://github.com/o/r/pull/9', dev_note: '', updated_at: 'x' },
    ] })
    const asked = mock.record('/goahead', { ok: true, on: false, items: [] })
    renderApp('/settings')
    const box = await screen.findByRole('checkbox', { name: /let small improvements go ahead without asking me/i })
    expect(box).toBeChecked()
    const list = screen.getByRole('list', { name: 'Went ahead without asking' })
    expect(within(list).getByText(/waiting for you to merge/)).toBeInTheDocument()
    expect(within(list).getByRole('link', { name: /see the change for #41/i })).toHaveAttribute('href', 'https://github.com/o/r/pull/9')
    await userEvent.click(box)
    await waitFor(() => expect(box).not.toBeChecked())
    expect(asked).toEqual([{ on: false }])
  })
})
