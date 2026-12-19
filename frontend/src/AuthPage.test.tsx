import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from './api'
import AuthPage from './AuthPage'
import type { Auth } from './types'

// Keep the real ApiError class, replace only the network functions.
vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  login: vi.fn(),
  register: vi.fn(),
  googleLogin: vi.fn(),
}))
// The real button loads Google's script: replace it with nothing.
vi.mock('./GoogleSignIn', () => ({ default: () => <div data-testid="google-button" /> }))

const auth: Auth = {
  user: { id: 'u1', email: 'a@x.io', created_at: '2026-01-01T00:00:00Z' },
  csrf_token: 'csrf',
}

async function fillAndSubmit(user: ReturnType<typeof userEvent.setup>, button: string) {
  await user.type(screen.getByLabelText('Email'), 'a@x.io')
  await user.type(screen.getByLabelText('Parolă'), 'Abcdef1!')
  await user.click(screen.getByRole('button', { name: button }))
}

describe('AuthPage', () => {
  beforeEach(() => vi.clearAllMocks())

  it('logs in and hands the result to the app', async () => {
    vi.mocked(api.login).mockResolvedValue(auth)
    const onAuth = vi.fn()
    const user = userEvent.setup()
    render(<AuthPage onAuth={onAuth} />)

    // "Autentificare" is both a tab and the submit button: pick the submit button.
    await fillAndSubmit(user, 'Autentificare')
    expect(api.login).toHaveBeenCalledWith('a@x.io', 'Abcdef1!')
    expect(onAuth).toHaveBeenCalledWith(auth)
  })

  it('shows the server error and does not log in', async () => {
    vi.mocked(api.login).mockRejectedValue(new api.ApiError(401, 'Invalid email or password'))
    const onAuth = vi.fn()
    const user = userEvent.setup()
    render(<AuthPage onAuth={onAuth} />)

    await fillAndSubmit(user, 'Autentificare')
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password')
    expect(onAuth).not.toHaveBeenCalled()
  })

  it('register tab shows the password rules and calls register', async () => {
    vi.mocked(api.register).mockResolvedValue(auth)
    const onAuth = vi.fn()
    const user = userEvent.setup()
    render(<AuthPage onAuth={onAuth} />)

    expect(screen.queryByText(/literă mare/)).not.toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Creează cont' }))
    expect(screen.getByText(/literă mare/)).toBeInTheDocument()

    await fillAndSubmit(user, 'Creează cont')
    expect(api.register).toHaveBeenCalledWith('a@x.io', 'Abcdef1!')
    expect(onAuth).toHaveBeenCalledWith(auth)
  })

  it('clears an old error when switching tabs', async () => {
    vi.mocked(api.login).mockRejectedValue(new api.ApiError(401, 'Invalid email or password'))
    const user = userEvent.setup()
    render(<AuthPage onAuth={vi.fn()} />)

    await fillAndSubmit(user, 'Autentificare')
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Creează cont' }))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('offers Google sign-in', () => {
    render(<AuthPage onAuth={vi.fn()} />)
    expect(screen.getByTestId('google-button')).toBeInTheDocument()
  })
})
