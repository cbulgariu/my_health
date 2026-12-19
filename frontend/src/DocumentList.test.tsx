import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import DocumentList from './DocumentList'
import type { DocumentItem } from './types'

const doc = (over: Partial<DocumentItem> = {}): DocumentItem => ({
  id: 'doc-1',
  title: 'Brain MRI',
  document_date: '2026-03-05',
  facility: 'Regina Maria',
  doctor: 'Dr. Popescu',
  notes: null,
  original_filename: 'scan_0231.pdf',
  category: 'imaging',
  created_at: '2026-04-01T10:00:00Z',
  size_bytes: 1536,
  has_text: true,
  ...over,
})

const props = { loading: false, error: '', searching: false, onEdit: vi.fn() }
const day = (y: number, m: number, d: number) =>
  new Date(y, m - 1, d).toLocaleDateString('ro-RO', { year: 'numeric', month: 'short', day: 'numeric' })

describe('DocumentList', () => {
  it('shows what the user needs to recognise a document', () => {
    render(<DocumentList {...props} items={[doc()]} />)
    const row = screen.getByText('Brain MRI').closest('tr')!
    expect(within(row).getByText(/Imagistică · scan_0231\.pdf/)).toBeInTheDocument()
    expect(within(row).getByText('Regina Maria')).toBeInTheDocument()
    expect(within(row).getByText('Dr. Popescu')).toBeInTheDocument()
    expect(within(row).getByText('1.5 KB')).toBeInTheDocument()
  })

  it('shows the document date as written, whatever the time zone', () => {
    render(<DocumentList {...props} items={[doc({ document_date: '2026-03-05' })]} />)
    expect(screen.getByText(day(2026, 3, 5))).toBeInTheDocument()
  })

  it('formats sizes in B, KB and MB', () => {
    render(
      <DocumentList
        {...props}
        items={[
          doc({ id: 'a', title: 'tiny', size_bytes: 500 }),
          doc({ id: 'b', title: 'big', size_bytes: 2 * 1024 * 1024 }),
        ]}
      />,
    )
    expect(screen.getByText('500 B')).toBeInTheDocument()
    expect(screen.getByText('2.0 MB')).toBeInTheDocument()
  })

  it('shows notes only when there are some', () => {
    const { rerender } = render(<DocumentList {...props} items={[doc()]} />)
    expect(screen.queryByText('Observații')).not.toBeInTheDocument()
    rerender(<DocumentList {...props} items={[doc({ notes: 'Follow up in 6 months' })]} />)
    expect(screen.getByText('Observații')).toBeInTheDocument()
    expect(screen.getByText('Follow up in 6 months')).toBeInTheDocument()
  })

  it('shows a dash when there is no clinic or doctor', () => {
    render(<DocumentList {...props} items={[doc({ facility: null, doctor: null })]} />)
    expect(screen.getByText('—')).toBeInTheDocument()
  })

  it('links to the download and reports edit clicks', async () => {
    const onEdit = vi.fn()
    const item = doc()
    render(<DocumentList {...props} items={[item]} onEdit={onEdit} />)
    expect(screen.getByRole('link', { name: 'Descarcă' })).toHaveAttribute('href', '/api/documents/doc-1/download')
    await userEvent.click(screen.getByRole('button', { name: 'Editează' }))
    expect(onEdit).toHaveBeenCalledWith(item)
  })

  it('has separate empty messages for "nothing yet" and "no search match"', () => {
    const { rerender } = render(<DocumentList {...props} items={[]} />)
    expect(screen.getByText('Nu există încă documente în această categorie.')).toBeInTheDocument()
    rerender(<DocumentList {...props} items={[]} searching />)
    expect(screen.getByText('Niciun document nu corespunde căutării.')).toBeInTheDocument()
  })

  it('shows loading and error states', () => {
    const { rerender } = render(<DocumentList {...props} items={[]} loading />)
    expect(screen.getByText('Se încarcă…')).toBeInTheDocument()
    rerender(<DocumentList {...props} items={[]} error="Could not load documents" />)
    expect(screen.getByRole('alert')).toHaveTextContent('Could not load documents')
  })

  it('flags a PDF without readable text', () => {
    render(
      <DocumentList
        items={[doc({ id: 'a', title: 'scan', has_text: false }), doc({ id: 'b', title: 'text' })]}
        loading={false}
        error=""
        searching={false}
        onEdit={vi.fn()}
      />,
    )
    expect(screen.getAllByText('Fără text lizibil')).toHaveLength(1)
  })

  it('opens the PDF in a new tab, safely, next to the download link', () => {
    render(<DocumentList {...props} items={[doc({ id: 'abc', title: 'Brain MRI' })]} />)
    const view = screen.getByRole('link', { name: /Vezi Brain MRI/ })
    expect(view).toHaveAttribute('href', '/api/documents/abc/view')
    expect(view).toHaveAttribute('target', '_blank')
    expect(view).toHaveAttribute('rel', expect.stringContaining('noopener'))
    expect(screen.getByRole('link', { name: 'Descarcă' })).toHaveAttribute('href', '/api/documents/abc/download')
  })
})
