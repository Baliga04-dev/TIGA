import { beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { floorOf, work } from '../../test/fixtures'
import { mock } from '../../test/mock'
import { mockMountCalls, renderApp } from '../../test/render'

beforeEach(() => mockMountCalls())

const desk = async (name: string) => (await screen.findByRole('heading', { name: new RegExp(name) })).closest('li')!
const lampsOn = () => document.querySelectorAll('.bench[data-lit="true"]').length
const reading = work('nera', "Reading Shokudo's website", { id: 9, working: true, started_at: '2026-12-28T10:00:00+00:00', ended_at: '' })

describe('The desks', () => {
  it('gives every agent a desk with its name and job', async () => {
    renderApp('/agents')
    for (const [name, role] of [['Disha', 'Analyst'], ['Akshara', 'Email writer'], ['Nera', 'Mail editor'], ['Anche', 'Mailer'],
      ['Shodha', 'Research bot'], ['Shilpi', 'Dev bot'], ['Satya', 'Tester'], ['Varadi', 'Manager']]) {
      expect(within(await desk(name)).getByText(role)).toBeInTheDocument()
    }
  })

  it('lights only the lamp of the agent that is working, and says what it is doing and for how long', async () => {
    mock.get('/floor', floorOf({ nera: { state: 'working', now: reading } }, [reading]) as never)
    renderApp('/agents')
    const nera = await desk('Nera')
    expect(within(nera).getByText('Working')).toBeInTheDocument()
    expect(nera).toHaveTextContent("Reading Shokudo's website for 30 s")
    expect(lampsOn()).toBe(1)
    expect(within(await desk('Anche')).getByText('Idle')).toBeInTheDocument()
    expect(screen.getByText(/is working right now/)).toHaveTextContent('Nera is working right now.')
  })

  it('names everyone at work', async () => {
    const busy = (id: 'writer' | 'nera' | 'tester') => ({ state: 'working' as const, now: work(id, 'Busy', { working: true }) })
    mock.get('/floor', floorOf({ writer: busy('writer'), nera: busy('nera'), tester: busy('tester') }) as never)
    renderApp('/agents')
    expect(await screen.findByText(/are working right now/)).toHaveTextContent('Akshara, Nera and Satya are working right now.')
  })

  it('leaves every lamp off when nobody works, and says what was done last and what comes next', async () => {
    mock.get('/floor', floorOf({
      mailer: { last: work('mailer', 'Sent the mail to Shokudo'), done_today: 4, pile: { count: 2, label: 'approved, to send', link: '/outreach' } },
    }) as never)
    renderApp('/agents')
    const anche = await desk('Anche')
    expect(lampsOn()).toBe(0)
    expect(screen.getByText(/nobody is working this minute/i)).toBeInTheDocument()
    expect(anche).toHaveTextContent('Sent the mail to Shokudo')
    expect(anche).toHaveTextContent('4 done today')
    expect(anche).toHaveTextContent('2 approved, to send')
    expect(anche).toHaveTextContent('Anche is back at 4 PM')
    expect(await desk('Disha')).toHaveTextContent('Nothing on record yet.')
  })

  it("shows a stopped agent as paused or off, and work that failed as failed", async () => {
    mock.get('/floor', floorOf({
      mailer: { state: 'paused', next: 'Sending is paused: 3 mails bounced' },
      dev: { state: 'off', last: work('dev', 'Stopped: no token', { ok: false }) },
    }) as never)
    renderApp('/agents')
    expect(within(await desk('Anche')).getByText('Paused')).toBeInTheDocument()
    const shilpi = await desk('Shilpi')
    expect(within(shilpi).getByText('Off')).toBeInTheDocument()
    expect(shilpi).toHaveTextContent("Didn't work: Stopped: no token")
  })

  it('puts the lamps out when Tiga stops answering, because nobody knows then', async () => {
    mock.get('/floor', floorOf({ nera: { state: 'working', now: reading } }) as never)
    renderApp('/agents')
    await desk('Nera')
    expect(lampsOn()).toBe(1)
    mock.get('/floor', { detail: 'gone' }, 500)
    expect(await screen.findByText(/lost sight of the desks/i, {}, { timeout: 8000 })).toBeInTheDocument()
    expect(lampsOn()).toBe(0)
    expect(within(await desk('Nera')).getByText('Unknown')).toBeInTheDocument()
  })

  it("opens a desk to that agent's own log", async () => {
    mock.get('/floor/:agent/log', { ok: true, items: [work('nera', 'Rewrote the mail to Shokudo')] } as never)
    renderApp('/agents')
    await userEvent.click(within(await desk('Nera')).getByRole('button', { name: /nera/i }))
    const dialog = await screen.findByRole('dialog', { name: 'Nera, mail editor' })
    expect(await within(dialog).findByText('Rewrote the mail to Shokudo')).toBeInTheDocument()
    expect(dialog).toHaveTextContent('is Kannada for “straight”')
  })

  it('starts an agent by hand from its desk, and shows why it could not', async () => {
    const asked = mock.record('/nera/run', { ok: false, error: 'Nera is already reading' })
    renderApp('/agents')
    await userEvent.click(within(await desk('Nera')).getByRole('button', { name: /nera/i }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Read the next mails now' }))
    await waitFor(() => expect(asked).toHaveLength(1))
    expect(await within(dialog).findByText('Nera is already reading')).toBeInTheDocument()
  })

  it('offers no start button for the agent that sends mail', async () => {
    renderApp('/agents')
    await userEvent.click(within(await desk('Anche')).getByRole('button', { name: /anche/i }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).queryByRole('button', { name: /now/i })).not.toBeInTheDocument()
  })

  it('keeps the shared log short until asked', async () => {
    mock.get('/floor', floorOf({}, Array.from({ length: 12 }, (_, i) => work('writer', `Mail number ${i + 1}`, { id: i + 1 }))) as never)
    renderApp('/agents')
    expect(await screen.findByText('Mail number 8')).toBeInTheDocument()
    expect(screen.queryByText('Mail number 9')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Show more' }))
    expect(screen.getByText('Mail number 12')).toBeInTheDocument()
  })
})

describe('The agents on the dashboard', () => {
  it('says who is working and on what', async () => {
    mock.get('/floor', floorOf({ nera: { state: 'working', now: reading } }) as never)
    renderApp('/')
    const strip = await screen.findByRole('region', { name: 'Your agents' })
    expect(strip).toHaveTextContent("Nera: Reading Shokudo's website")
    expect(within(strip).getByRole('link', { name: 'See their desks' })).toHaveAttribute('href', '/agents')
  })

  it('says so when nobody is, with the last thing done', async () => {
    mock.get('/floor', floorOf({}, [work('mailer', 'Sent the mail to Shokudo')]) as never)
    renderApp('/')
    const strip = await screen.findByRole('region', { name: 'Your agents' })
    expect(strip).toHaveTextContent('Nobody is working this minute. Last: Anche, sent the mail to Shokudo')
  })

  it('stays away when Tiga cannot be reached', async () => {
    mock.get('/floor', { detail: 'gone' }, 500)
    renderApp('/')
    await screen.findByText('web development')
    expect(screen.queryByRole('region', { name: 'Your agents' })).not.toBeInTheDocument()
  })
})
