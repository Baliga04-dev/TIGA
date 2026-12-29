import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { mock } from '../../test/mock'
import { mockMountCalls, renderApp } from '../../test/render'

const shop = (over = {}) => ({ id: 1, name: 'Sri Cafe', category: 'cafe', area: 'Indiranagar', website: 'https://sri.in', handle: 'sri.cafe', profile_url: 'https://www.instagram.com/sri.cafe/', chat_url: 'https://ig.me/m/sri.cafe', warning: '', finding: 'sri.in does not open.', page: 'https://sri.in', message: 'Hi! Your website does not open.', status: 'ready', sent_at: '', answered_at: '', ...over })
const summary = (over = {}) => ({ size: 20, a_day: 5, sent: 0, sent_today: 0, replies: 0, interested: 0, mails: 10, mail_replies: 0, decide_on: '', verdict: '', ...over })
const post = (over = {}) => ({ id: 1, title: 'Opening hours', colour: 'blue', cards: [{ kind: 'sign', head: 'Are you open?', body: 'Say so.' }], caption: 'Check your hours.', status: 'draft', version: 1, link: '', error: '', posted_at: '', goes_out: '', ...over })
const chat = (over = {}) => ({ id: 'c1', handle: 'sri.cafe', waiting: true, draft: 'Yes, I can look today.', last_in_at: '2027-01-04T05:00:00+00:00', until: '2027-01-05T05:00:00+00:00', finding: '', url: 'https://ig.me/m/sri.cafe', messages: [{ id: 'm1', direction: 'in', text: 'Can you fix it?', at: '2027-01-04T05:00:00+00:00' }], ...over })
const account = { username: 'adithya.builds', name: 'Adithya', type: 'BUSINESS', followers: 3, broken: '', reads: true, reads_error: '', expires_at: '2027-03-01T05:00:00+00:00' }
const desk = (over = {}) => ({ ok: true, account: null, posts: [], missing: '', chats: [], auto: { on: false, text: 'This is an automatic reply.' }, ...over })

beforeEach(() => {
  mockMountCalls()
  mock.get('/instagram', desk())
  mock.get('/marketing/instagram', { ok: true, items: [], summary: summary() })
})
const open = () => renderApp('/marketing?tab=instagram')

describe('Instagram', () => {
  it('copies a first message, opens the chat, and marks it as sent', async () => {
    mock.get('/marketing/instagram', { ok: true, items: [shop()], summary: summary() })
    const calls = mock.record('/marketing/instagram/1/outcome', { ok: true, items: [shop({ status: 'sent', sent_at: '2026-12-29T06:00:00+00:00' })], summary: summary({ sent: 1, sent_today: 1 }) })
    const user = userEvent.setup()
    const written = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue()
    open()
    const link = await screen.findByRole('link', { name: /copy and open the chat with sri cafe/i })
    expect(link).toHaveAttribute('href', 'https://ig.me/m/sri.cafe')
    await user.click(link)
    expect(written).toHaveBeenCalledWith('Hi! Your website does not open.')
    expect(await screen.findByText(/copied\. paste it in the chat/i)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /i sent it to sri cafe/i }))
    expect(calls).toEqual([{ outcome: 'sent' }])
    expect(await screen.findByText('1 / 20')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /they replied/i }))
    expect(calls).toEqual([{ outcome: 'sent' }, { outcome: 'replied' }])
  })

  it('warns when the thing a message is about seems fixed, and keeps to five a day', async () => {
    const shops = [1, 2, 3].map((id) => shop({ id, name: `Cafe ${id}`, handle: `cafe${id}`, warning: id === 1 ? 'This site opened normally when Tiga looked again.' : '' }))
    mock.get('/marketing/instagram', { ok: true, items: shops, summary: summary({ sent: 3, sent_today: 3 }) })
    open()
    expect(await screen.findByRole('heading', { name: 'Today (2)' })).toBeInTheDocument()
    expect(screen.getByText('This site opened normally when Tiga looked again.')).toBeInTheDocument()
    expect(screen.getByText('Later (1)')).toBeInTheDocument()
  })

  it('saves your own words for a first message', async () => {
    mock.get('/marketing/instagram', { ok: true, items: [shop({ message: 'Old words' })], summary: summary() })
    const calls = mock.record('/marketing/instagram/1/message', { ok: true, items: [shop({ message: 'New words' })], summary: summary() })
    const user = userEvent.setup()
    open()
    await user.click(await screen.findByRole('button', { name: /edit the message to sri cafe/i }))
    const box = screen.getByLabelText('Message to Sri Cafe')
    await user.clear(box)
    await user.type(box, 'New words')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(calls).toEqual([{ text: 'New words' }])
    expect(await screen.findByText('New words')).toBeInTheDocument()
  })

  it('approves every draft in one press, each at the version that was read', async () => {
    const drafts = [post(), post({ id: 2, title: 'Tap your number', version: 3 })]
    mock.get('/instagram', desk({ posts: drafts }))
    const calls = mock.record('/instagram/posts/approve', desk({ posts: drafts.map((p) => ({ ...p, status: 'approved', goes_out: '2027-01-04T18:30+05:30' })) }))
    const user = userEvent.setup()
    open()
    expect(await screen.findAllByRole('img', { name: 'Are you open?. Say so.' })).toHaveLength(2)
    await user.click(screen.getByRole('button', { name: 'Approve all 2' }))
    expect(calls).toEqual([{ picks: [{ id: 1, version: 1 }, { id: 2, version: 3 }] }])
    expect(await screen.findByRole('heading', { name: 'Going out (2)' })).toBeInTheDocument()
    expect(screen.getAllByText('Approved. It goes out once Instagram is connected.')).toHaveLength(2)
  })

  it('edits the words on the picture and says why an edit was refused', async () => {
    mock.get('/instagram', desk({ posts: [post()] }))
    mock.put('/instagram/posts/1', { ok: false, error: 'Head is longer than 90 characters.' })
    const user = userEvent.setup()
    open()
    await user.click(await screen.findByRole('button', { name: /edit “opening hours”/i }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit “Opening hours”' })
    expect(within(dialog).getByLabelText('Smaller words')).toHaveValue('Say so.')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('longer than 90')
  })

  it('connects with a token, which it then forgets', async () => {
    const calls = mock.record('/instagram/connect', desk({ account }))
    const user = userEvent.setup()
    open()
    await user.type(await screen.findByLabelText('Token from Meta'), 'IGAAsecret')
    await user.click(screen.getByRole('button', { name: 'Connect' }))
    expect(await screen.findByRole('heading', { name: '@adithya.builds' })).toBeInTheDocument()
    expect(calls).toEqual([{ token: 'IGAAsecret' }])
    expect(screen.queryByLabelText('Token from Meta')).not.toBeInTheDocument()
  })

  it('sends the drafted answer, and only offers to copy it after a day', async () => {
    mock.get('/instagram', desk({ account, chats: [chat(), chat({ id: 'c2', handle: 'late.cafe', until: '', draft: 'Sorry, late.' })] }))
    const calls = mock.record('/instagram/chats/c1/send', desk({ account, chats: [chat({ waiting: false })] }))
    const user = userEvent.setup()
    open()
    expect(await screen.findByRole('heading', { name: 'Messages (2 waiting)' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Copy the answer' })).toBeInTheDocument()
    const box = screen.getByLabelText('Your answer to sri.cafe')
    expect(box).toHaveValue('Yes, I can look today.')
    await user.type(box, ' Send me the address.')
    await user.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(calls).toEqual([{ text: 'Yes, I can look today. Send me the address.' }]))
    expect(await screen.findByText('Nobody is waiting for an answer.')).toBeInTheDocument()
  })

  it('keeps the automatic reply off until its words are approved', async () => {
    mock.get('/instagram', desk({ account }))
    const user = userEvent.setup()
    open()
    expect(await screen.findByText('Off')).toBeInTheDocument()
    mock.put('/instagram/auto', desk({ account, auto: { on: true, text: 'This is an automatic reply.' } }))
    await user.click(screen.getByRole('button', { name: /approve these words and switch on/i }))
    expect(await screen.findByText('On')).toBeInTheDocument()
  })
})
