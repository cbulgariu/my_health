import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from './api'
import AssistantPage from './AssistantPage'
import type { ChatEvent } from './types'

vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  streamChat: vi.fn(),
  getAssistantMode: vi.fn(),
}))

/** Make the next answer play these events, one after the other. */
function answerWith(...events: ChatEvent[]) {
  vi.mocked(api.streamChat).mockImplementationOnce(async (_turns, onEvent) => {
    for (const e of events) onEvent(e)
  })
}

describe('AssistantPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.getAssistantMode).mockResolvedValue({ mode: 'local' })
  })

  it('shows the answer as it arrives, with what the assistant looked at', async () => {
    answerWith(
      { type: 'status', text: 'Caut în documente…' },
      { type: 'token', text: 'TGO este ' },
      { type: 'token', text: '25 U/L.' },
      { type: 'sources', items: [{ type: 'document', id: 'd1', title: 'Analize noiembrie', date: '2026-11-20' }] },
      { type: 'done' },
    )
    const user = userEvent.setup()
    render(<AssistantPage />)
    await user.type(screen.getByLabelText('Întrebarea ta'), 'Care e TGO?')
    await user.click(screen.getByRole('button', { name: 'Trimite' }))

    expect(await screen.findByText('TGO este 25 U/L.')).toBeInTheDocument()
    expect(screen.getByText('Care e TGO?')).toBeInTheDocument()
    expect(screen.getByText('Analize noiembrie')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Trimite' })).toBeDisabled() // input is empty again
  })

  it('sends the whole conversation with the next question', async () => {
    answerWith({ type: 'token', text: 'Prima.' }, { type: 'done' })
    answerWith({ type: 'token', text: 'A doua.' }, { type: 'done' })
    const user = userEvent.setup()
    render(<AssistantPage />)
    await user.type(screen.getByLabelText('Întrebarea ta'), 'Una{Enter}') // Enter sends
    await screen.findByText('Prima.')
    await user.type(screen.getByLabelText('Întrebarea ta'), 'Doua{Enter}')
    await screen.findByText('A doua.')
    expect(vi.mocked(api.streamChat).mock.calls[1][0]).toEqual([
      { role: 'user', content: 'Una' },
      { role: 'assistant', content: 'Prima.' },
      { role: 'user', content: 'Doua' },
    ])
  })

  it('Shift+Enter adds a line instead of sending', async () => {
    const user = userEvent.setup()
    render(<AssistantPage />)
    await user.type(screen.getByLabelText('Întrebarea ta'), 'a{Shift>}{Enter}{/Shift}b')
    expect(api.streamChat).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Întrebarea ta')).toHaveValue('a\nb')
  })

  it('shows an error from the assistant, and from a failed request', async () => {
    answerWith({ type: 'error', text: 'The assistant is not running.' })
    vi.mocked(api.streamChat).mockRejectedValueOnce(new api.ApiError(422, 'Invalid input'))
    const user = userEvent.setup()
    render(<AssistantPage />)
    await user.type(screen.getByLabelText('Întrebarea ta'), 'x{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('The assistant is not running.')
    await user.type(screen.getByLabelText('Întrebarea ta'), 'y{Enter}')
    await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(2))
    expect(screen.getAllByRole('alert')[1]).toHaveTextContent('Invalid input')
  })

  it('a suggested question is sent right away, and a new conversation clears the chat', async () => {
    answerWith({ type: 'token', text: 'Răspuns.' }, { type: 'done' })
    const user = userEvent.setup()
    render(<AssistantPage />)
    await user.click(screen.getByRole('button', { name: /ultima valoare pentru TGO/ }))
    expect(await screen.findByText('Răspuns.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Conversație nouă' }))
    expect(screen.queryByText('Răspuns.')).not.toBeInTheDocument()
    expect(screen.getByText('Încearcă una dintre aceste întrebări:')).toBeInTheDocument()
  })

  it('cuts long history to what the server accepts', async () => {
    const long = 'x'.repeat(2000)
    for (let i = 0; i < 12; i++) answerWith({ type: 'token', text: long + 'overflow' }, { type: 'done' })
    const user = userEvent.setup()
    render(<AssistantPage />)
    const box = screen.getByLabelText('Întrebarea ta')
    for (let i = 0; i < 12; i++) {
      await user.type(box, 'q{Enter}')
      await waitFor(() => expect(api.streamChat).toHaveBeenCalledTimes(i + 1))
      await waitFor(() => expect(box).not.toBeDisabled())
    }
    const last = vi.mocked(api.streamChat).mock.calls[11][0]
    expect(last).toHaveLength(20) // 23 messages so far: only the newest 20
    expect(last.every((t) => t.content.length <= 2000)).toBe(true)
  })

  it('keeps the conversation when the page is hidden and shown again (as when changing tabs)', async () => {
    answerWith({ type: 'token', text: 'Răspuns păstrat.' }, { type: 'done' })
    const user = userEvent.setup()
    const { rerender } = render(<AssistantPage visible />)
    await user.type(screen.getByLabelText('Întrebarea ta'), 'Salut{Enter}')
    await screen.findByText('Răspuns păstrat.')
    rerender(<AssistantPage visible={false} />)
    rerender(<AssistantPage visible />)
    expect(screen.getByText('Salut')).toBeInTheDocument()
    expect(screen.getByText('Răspuns păstrat.')).toBeInTheDocument()
  })

  it('tells the truth about where the model runs', async () => {
    vi.mocked(api.getAssistantMode).mockResolvedValueOnce({ mode: 'local' })
    const first = render(<AssistantPage />)
    expect(await screen.findByText(/nimic nu este trimis către un serviciu extern/)).toBeInTheDocument()
    first.unmount()

    vi.mocked(api.getAssistantMode).mockResolvedValueOnce({ mode: 'online' })
    render(<AssistantPage />)
    expect(await screen.findByText(/Acum răspunde un model online/)).toBeInTheDocument()
    expect(screen.queryByText(/nimic nu este trimis/)).not.toBeInTheDocument()
  })

  it('makes no claim when the mode cannot be read', async () => {
    vi.mocked(api.getAssistantMode).mockRejectedValueOnce(new Error('down'))
    render(<AssistantPage />)
    await waitFor(() => expect(api.getAssistantMode).toHaveBeenCalled())
    expect(screen.queryByText(/nimic nu este trimis/)).not.toBeInTheDocument()
    expect(screen.queryByText(/Acum răspunde un model online/)).not.toBeInTheDocument()
  })
})
