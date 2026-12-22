import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { DayDial } from './DayDial'

const at = (hours: number) => new Date(2026, 11, 23, hours).toISOString()
const reminder = (id: number, text: string, due_at: string) => ({ id, text, due_at, status: 'pending' as const })

beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date(2026, 11, 23, 14, 30))
})
afterEach(() => vi.useRealTimers())

describe('DayDial', () => {
  it('says the time, what was sent, and what is coming up', () => {
    render(<DayDial sent={3} cap={5} reminders={[reminder(1, 'Call Sri Bakery', at(17))]} />)
    const dial = screen.getByRole('img')
    expect(dial).toHaveAccessibleName(/2:30.*3 of 5 emails sent today, 1 reminder in the next 12 hours/i)
    expect(dial).toHaveTextContent(/Call Sri Bakery/)
  })

  it('leaves off reminders that are past or more than twelve hours away', () => {
    render(<DayDial sent={0} cap={5} reminders={[reminder(1, 'Too early', at(9)), reminder(2, 'Too late', at(27))]} />)
    const dial = screen.getByRole('img')
    expect(dial).not.toHaveAccessibleName(/reminder/i)
    expect(dial).not.toHaveTextContent(/Too early|Too late/)
  })
})
