import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, updateDocument } from './api'
import DocumentFieldsForm from './DocumentFieldsForm'
import type { DocumentFields, DocumentItem } from './types'

type Props = { doc: DocumentItem; onClose: () => void; onSaved: () => void }

/** Edit the descriptive fields. Uses the browser's built-in <dialog>: modal, Esc closes it. */
export default function EditDialog({ doc, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [fields, setFields] = useState<DocumentFields>({
    title: doc.title,
    document_date: doc.document_date,
    facility: doc.facility ?? '',
    doctor: doc.doctor ?? '',
    notes: doc.notes ?? '',
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    dialog.current?.showModal()
  }, [])

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      await updateDocument(doc.id, fields)
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Nu s-au putut salva modificările')
      setBusy(false)
    }
  }

  return (
    <dialog ref={dialog} className="dialog" onClose={onClose} aria-labelledby="edit-title">
      <form onSubmit={submit}>
        <h2 id="edit-title">Editează documentul</h2>
        <p className="muted file-note">Fișier: {doc.original_filename} (PDF-ul în sine nu se schimbă)</p>
        <DocumentFieldsForm idPrefix="edit" values={fields} onChange={setFields} />
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" className="btn btn-secondary" onClick={() => dialog.current?.close()}>
            Anulează
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Se salvează…' : 'Salvează'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
