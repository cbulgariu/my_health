import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import * as api from './api'
import UploadForm from './UploadForm'

vi.mock('./api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./api')>()),
  uploadDocument: vi.fn(),
}))

const pdf = () => new File(['%PDF-1.4'], 'blood test.pdf', { type: 'application/pdf' })

// applyAccept: false lets us choose a non-PDF file to test our own check
// (a real browser would normally hide it in the file picker).
const setup = () => userEvent.setup({ applyAccept: false })

describe('UploadForm', () => {
  beforeEach(() => vi.clearAllMocks())

  it('refuses a non-PDF file without calling the server', async () => {
    const user = setup()
    render(<UploadForm category="lab_test" onUploaded={vi.fn()} />)
    await user.upload(screen.getByLabelText('Fișier PDF'), new File(['x'], 'notes.txt', { type: 'text/plain' }))
    await user.type(screen.getByLabelText('Titlu'), 'Notes')
    fireEvent.change(screen.getByLabelText('Data documentului'), { target: { value: '2026-03-05' } })
    await user.click(screen.getByRole('button', { name: 'Încarcă' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Sunt acceptate doar fișiere PDF')
    expect(api.uploadDocument).not.toHaveBeenCalled()
  })

  it('asks for a file first', async () => {
    const user = setup()
    render(<UploadForm category="lab_test" onUploaded={vi.fn()} />)
    await user.type(screen.getByLabelText('Titlu'), 'x')
    fireEvent.change(screen.getByLabelText('Data documentului'), { target: { value: '2026-03-05' } })
    await user.click(screen.getByRole('button', { name: 'Încarcă' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Alege mai întâi un fișier PDF')
  })

  it('suggests the filename (without .pdf) as the title', async () => {
    const user = setup()
    render(<UploadForm category="lab_test" onUploaded={vi.fn()} />)
    await user.upload(screen.getByLabelText('Fișier PDF'), pdf())
    expect(screen.getByLabelText('Titlu')).toHaveValue('blood test')
  })

  it('does not overwrite a title the user already typed', async () => {
    const user = setup()
    render(<UploadForm category="lab_test" onUploaded={vi.fn()} />)
    await user.type(screen.getByLabelText('Titlu'), 'My own title')
    await user.upload(screen.getByLabelText('Fișier PDF'), pdf())
    expect(screen.getByLabelText('Titlu')).toHaveValue('My own title')
  })

  // Regression test for the bug where a successful upload also showed "Upload failed"
  // (the form was reset through e.currentTarget after an await, which threw).
  it('after a successful upload: success message, no error, form cleared, list refreshed', async () => {
    vi.mocked(api.uploadDocument).mockResolvedValue({} as never)
    const onUploaded = vi.fn()
    const user = setup()
    render(<UploadForm category="imaging" onUploaded={onUploaded} />)

    await user.upload(screen.getByLabelText('Fișier PDF'), pdf())
    fireEvent.change(screen.getByLabelText('Data documentului'), { target: { value: '2026-03-05' } })
    await user.type(screen.getByLabelText('Clinică sau laborator (opțional)'), 'Regina Maria')
    await user.click(screen.getByRole('button', { name: 'Încarcă' }))

    expect(await screen.findByText(/Am încărcat „blood test”/)).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument() // no "Upload failed"
    expect(onUploaded).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText('Titlu')).toHaveValue('')
    expect(screen.getByLabelText('Clinică sau laborator (opțional)')).toHaveValue('')
    expect(api.uploadDocument).toHaveBeenCalledWith(
      'imaging',
      expect.objectContaining({ title: 'blood test', document_date: '2026-03-05', facility: 'Regina Maria' }),
      expect.objectContaining({ name: 'blood test.pdf' }),
    )
  })

  it('shows the server error and keeps what the user typed', async () => {
    vi.mocked(api.uploadDocument).mockRejectedValue(new api.ApiError(413, 'File is too large'))
    const onUploaded = vi.fn()
    const user = setup()
    render(<UploadForm category="lab_test" onUploaded={onUploaded} />)

    await user.upload(screen.getByLabelText('Fișier PDF'), pdf())
    fireEvent.change(screen.getByLabelText('Data documentului'), { target: { value: '2026-03-05' } })
    await user.click(screen.getByRole('button', { name: 'Încarcă' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('File is too large')
    expect(onUploaded).not.toHaveBeenCalled()
    expect(screen.getByLabelText('Titlu')).toHaveValue('blood test')
  })
})
