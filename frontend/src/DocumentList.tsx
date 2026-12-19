import { downloadUrl, viewUrl } from './api'
import { formatDate, formatDay, formatSize } from './format'
import { categoryLabel, type DocumentItem } from './types'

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
  if (loading) return <p className="muted">Se încarcă…</p>
  if (items.length === 0)
    return (
      <p className="muted empty">
        {searching ? 'Niciun document nu corespunde căutării.' : 'Nu există încă documente în această categorie.'}
      </p>
    )

  // On narrow screens CSS turns each row into a card; data-label supplies the field names.
  return (
    <table className="doc-table">
      <thead>
        <tr>
          <th>Document</th>
          <th>Data</th>
          <th>Clinică / medic</th>
          <th>Încărcat</th>
          <th>Mărime</th>
          <th>
            <span className="visually-hidden">Acțiuni</span>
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
              {!d.has_text && (
                <span className="badge badge-warning" title="Acest PDF nu are text care poate fi citit (poate fi o scanare), deci asistentul nu îl poate citi.">
                  Fără text lizibil
                </span>
              )}
              {d.notes && (
                <details className="doc-notes">
                  <summary>Observații</summary>
                  <p>{d.notes}</p>
                </details>
              )}
            </td>
            <td data-label="Data">{formatDay(d.document_date)}</td>
            <td data-label="Clinică / medic">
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
            <td data-label="Încărcat">{formatDate(d.created_at)}</td>
            <td data-label="Mărime">{formatSize(d.size_bytes)}</td>
            <td className="actions">
              {/* New tab: the list stays open. rel=noopener: the PDF tab gets no access to this page. */}
              <a
                className="btn btn-secondary"
                href={viewUrl(d.id)}
                target="_blank"
                rel="noopener"
                aria-label={`Vezi ${d.title} (se deschide într-o filă nouă)`}
              >
                Vezi
              </a>{' '}
              <a className="btn btn-secondary" href={downloadUrl(d.id)}>
                Descarcă
              </a>{' '}
              <button className="btn btn-secondary" onClick={() => onEdit(d)}>
                Editează
              </button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
