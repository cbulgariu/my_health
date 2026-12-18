import { downloadUrl } from './api'
import { categoryLabel, type DocumentItem } from './types'

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

const dateFormat: Intl.DateTimeFormatOptions = { year: 'numeric', month: 'short', day: 'numeric' }

// Upload time: a full timestamp from the server.
function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, dateFormat)
}

// Document date: a plain "YYYY-MM-DD". Build it from its parts so time zones can't shift the day.
function formatDay(isoDate: string): string {
  const [y, m, d] = isoDate.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString(undefined, dateFormat)
}

type Props = {
  items: DocumentItem[]
  loading: boolean
  error: string
  searching: boolean
  onEdit: (doc: DocumentItem) => void
}

export default function DocumentList({ items, loading, error, searching, onEdit }: Props) {
  if (error)
    return (
      <p role="alert" className="error">
        {error}
      </p>
    )
  if (loading) return <p className="muted">Loading…</p>
  if (items.length === 0)
    return (
      <p className="muted empty">
        {searching ? 'No documents match your search.' : 'No documents in this category yet.'}
      </p>
    )

  // On narrow screens CSS turns each row into a card; data-label supplies the field names.
  return (
    <table className="doc-table">
      <thead>
        <tr>
          <th>Document</th>
          <th>Date</th>
          <th>Clinic / doctor</th>
          <th>Uploaded</th>
          <th>Size</th>
          <th>
            <span className="visually-hidden">Actions</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {items.map((d) => (
          <tr key={d.id}>
            <td className="doc-main">
              <span className="doc-title">{d.title}</span>
              <span className="doc-sub">
                {categoryLabel(d.category)} · {d.original_filename}
              </span>
              {d.notes && (
                <details className="doc-notes">
                  <summary>Notes</summary>
                  <p>{d.notes}</p>
                </details>
              )}
            </td>
            <td data-label="Date">{formatDay(d.document_date)}</td>
            <td data-label="Clinic / doctor">
              {d.facility || d.doctor ? (
                <>
                  {d.facility}
                  {d.facility && d.doctor && <br />}
                  {d.doctor && <span className="muted">{d.doctor}</span>}
                </>
              ) : (
                <span className="muted">—</span>
              )}
            </td>
            <td data-label="Uploaded">{formatDate(d.created_at)}</td>
            <td data-label="Size">{formatSize(d.size_bytes)}</td>
            <td className="actions">
              <a className="btn btn-secondary" href={downloadUrl(d.id)}>
                Download
              </a>{' '}
              <button className="btn btn-secondary" onClick={() => onEdit(d)}>
                Edit
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
