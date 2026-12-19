import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from './api'
import Header from './Header'
import type { Auth } from './types'

vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  logout: vi.fn(),
}))

const auth: Auth = {
  user: { id: 'u1', email: 'a@x.io', created_at: '2026-01-01T00:00:00Z' },
  csrf_token: 'csrf',
}

// These two tests used to live in DocumentsPage.test.tsx, before the header became shared.
describe('Header', () => {
  beforeEach(() => vi.clearAllMocks())

  it('shows the user email', () => {
    render(<Header auth={auth} view="documents" onViewChange={vi.fn()} onLoggedOut={vi.fn()} />)
    expect(screen.getByText('a@x.io')).toBeInTheDocument()
  })

  it('logs out through the server and then leaves the page', async () => {
    vi.mocked(api.logout).mockResolvedValue(undefined)
    const onLoggedOut = vi.fn()
    const user = userEvent.setup()
    render(<Header auth={auth} view="documents" onViewChange={vi.fn()} onLoggedOut={onLoggedOut} />)
    await user.click(screen.getByRole('button', { name: 'Deconectare' }))
    expect(api.logout).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(onLoggedOut).toHaveBeenCalledTimes(1))
  })
})
