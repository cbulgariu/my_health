import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from './api'
import DocumentsPage from './DocumentsPage'
import type { DocumentItem } from './types'

vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  listDocuments: vi.fn(),
  googleLink: vi.fn(),
}))
vi.mock('./GoogleSignIn', () => ({ default: () => <div /> }))

const doc = (id: string, title: string): DocumentItem => ({
  id,
  title,
  document_date: '2026-03-05',
  facility: null,
  doctor: null,
  notes: null,
  original_filename: `${id}.pdf`,
  category: 'lab_test',
  created_at: '2026-04-01T10:00:00Z',
  size_bytes: 100,
  has_text: true,
})

describe('DocumentsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.listDocuments).mockResolvedValue([])
  })

  it('loads the first category on start', async () => {
    vi.mocked(api.listDocuments).mockResolvedValue([doc('d1', 'Blood count')])
    render(<DocumentsPage />)
    expect(await screen.findByText('Blood count')).toBeInTheDocument()
    expect(api.listDocuments).toHaveBeenCalledWith('lab_test', '')
  })

  it('asks for the right category when a tab is clicked', async () => {
    const user = userEvent.setup()
    render(<DocumentsPage />)
    await user.click(screen.getByRole('tab', { name: 'Imagistică' }))
    expect(screen.getByRole('tab', { name: 'Imagistică' })).toHaveAttribute('aria-selected', 'true')
    await waitFor(() => expect(api.listDocuments).toHaveBeenLastCalledWith('imaging', ''))
  })

  it('ignores a slow answer for a tab the user has already left', async () => {
    let finishLab: (items: DocumentItem[]) => void = () => {}
    vi.mocked(api.listDocuments).mockImplementation((category) =>
      category === 'lab_test'
        ? new Promise((resolve) => (finishLab = resolve)) // pending until we say so
        : Promise.resolve([doc('c1', 'Consultation letter')]),
    )
    const user = userEvent.setup()
    render(<DocumentsPage />)

    await user.click(screen.getByRole('tab', { name: 'Consultații' }))
    expect(await screen.findByText('Consultation letter')).toBeInTheDocument()

    finishLab([doc('l1', 'Old lab result')]) // the first request answers late
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByText('Old lab result')).not.toBeInTheDocument()
    expect(screen.getByText('Consultation letter')).toBeInTheDocument()
  })

  it('searches after the user stops typing', async () => {
    const user = userEvent.setup()
    render(<DocumentsPage />)
    await user.type(screen.getByRole('searchbox'), 'mri')
    await waitFor(() => expect(api.listDocuments).toHaveBeenLastCalledWith('lab_test', 'mri'))
    // typing three letters must not have caused three requests
    const searches = vi.mocked(api.listDocuments).mock.calls.filter(([, q]) => q !== '')
    expect(searches).toHaveLength(1)
  })

  it('shows an error if the list cannot be loaded', async () => {
    vi.mocked(api.listDocuments).mockRejectedValue(new api.ApiError(500, 'Cererea a eșuat (500)'))
    render(<DocumentsPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Cererea a eșuat (500)')
  })
})
