import { useState, type ChangeEvent } from 'react'
import {
  addPrescriptions,
  ApiError,
  prescriptionUrl,
  prescriptionViewUrl,
  removePrescription,
} from './api'
import { formatDay, formatSize } from './format'
import type { Treatment } from './types'

type Props = {
  items: Treatment[]
  loading: boolean
  error: string
  filtering: boolean
  onEdit: (treatment: Treatment) => void
  onChanged: () => void
}

function dateRange(t: Treatment): string {
  if (t.end_date) return `${formatDay(t.start_date)} – ${formatDay(t.end_date)}`
  return `Din ${formatDay(t.start_date)}`
}

// The prescription files of one treatment: each with Download / Remove, and a file picker
// that accepts several PDFs at once.
function Prescriptions({ treatment, onChanged }: { treatment: Treatment; onChanged: () => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function attach(e: ChangeEvent<HTMLInputElement>) {
    const input = e.target // keep it: e.target is cleared after the first await
    const picked = Array.from(input.files ?? [])
    if (picked.length === 0) return
    setError('')
    setBusy(true)
    const failures = await addPrescriptions(treatment.id, picked)
    input.value = '' // allow choosing the same file again
    setBusy(false)
    if (failures.length > 0) setError(failures.join(' · '))
    onChanged() // some files may have been saved even if others failed
  }

  async function remove(fileId: string, name: string) {
    if (!window.confirm(`Ștergi „${name}”? Tratamentul rămâne.`)) return
    setError('')
    setBusy(true)
    try {
      await removePrescription(treatment.id, fileId)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Nu s-a putut șterge fișierul')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="prescription">
      {treatment.files.length > 0 && (
        <ul className="file-list">
          {treatment.files.map((f) => (
            <li key={f.id}>
              <a href={prescriptionViewUrl(treatment.id, f.id)} target="_blank" rel="noopener">
                {f.original_filename}
              </a>{' '}
              <span className="muted">({formatSize(f.size_bytes)})</span>{' '}
              {!f.has_text && (
                <span className="badge badge-warning" title="Fără text lizibil: asistentul nu poate citi acest fișier.">
                  Fără text lizibil
                </span>
              )}{' '}
              <a href={prescriptionUrl(treatment.id, f.id)}>Descarcă</a>{' '}
              <button className="link-button" disabled={busy} onClick={() => remove(f.id, f.original_filename)}>
                Șterge
              </button>
            </li>
          ))}
        </ul>
      )}
      <label className="attach">
        <span className="muted">
          {treatment.files.length === 0 ? 'Nicio rețetă atașată. ' : 'Adaugă mai multe fișiere: '}
        </span>
        <input
          type="file"
          multiple
          accept="application/pdf,.pdf"
          aria-label={`Atașează rețete la ${treatment.name}`}
          disabled={busy}
          onChange={attach}
        />
      </label>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </div>
  )
}

export default function TreatmentList({ items, loading, error, filtering, onEdit, onChanged }: Props) {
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
        {filtering ? 'Niciun tratament nu corespunde filtrelor.' : 'Nu există încă tratamente. Adaugă unul mai sus.'}
      </p>
    )

  return (
    <ul className="treatment-list">
      {items.map((t) => (
        <li key={t.id} className="treatment">
          <div className="treatment-head">
            <span className="doc-title">{t.name}</span>
            <span className={`badge badge-${t.status}`}>{t.status === 'ongoing' ? 'În curs' : 'Încheiat'}</span>
            {t.had_side_effects && <span className="badge badge-warning">Reacții adverse</span>}
            <button className="btn btn-secondary treatment-edit" onClick={() => onEdit(t)}>
              Editează
            </button>
          </div>
          <div className="doc-sub">{dateRange(t)}</div>
          {t.reason && <div>Pentru: {t.reason}</div>}
          {t.dose && <div>Doză: {t.dose}</div>}
          {(t.doctor || t.facility) && (
            <div className="muted">{[t.doctor, t.facility].filter(Boolean).join(' · ')}</div>
          )}
          {t.notes && (
            <details className="doc-notes">
              <summary>Observații</summary>
              <p>{t.notes}</p>
            </details>
          )}
          <Prescriptions treatment={t} onChanged={onChanged} />
        </li>
      ))}
    </ul>
  )
}
