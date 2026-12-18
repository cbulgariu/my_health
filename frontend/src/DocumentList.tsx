import { downloadUrl } from './api'
import { categoryLabel, type DocumentItem } from './types'

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  })
}

type Props = { items: DocumentItem[]; loading: boolean; error: string }

export default function DocumentList({ items, loading, error }: Props) {
  if (error)
    return (
      <p role="alert" className="error">
        {error}
      </p>
    )
  if (loading) return <p className="muted">Loading…</p>
  if (items.length === 0) return <p className="muted empty">No documents in this category yet.</p>

  // On narrow screens CSS turns each row into a card; data-label supplies the field names.
  return (
    <table className="doc-table">
      <thead>
        <tr>
          <th>Filename</th>
          <th>Category</th>
          <th>Uploaded</th>
          <th>Size</th>
          <th>
            <span className="visually-hidden">Download</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {items.map((d) => (
          <tr key={d.id}>
            <td data-label="Filename" className="filename">
              {d.original_filename}
            </td>
            <td data-label="Category">{categoryLabel(d.category)}</td>
            <td data-label="Uploaded">{formatDate(d.created_at)}</td>
            <td data-label="Size">{formatSize(d.size_bytes)}</td>
            <td className="actions">
              <a className="btn btn-secondary" href={downloadUrl(d.id)}>
                Download
              </a>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
