import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, updateTreatment } from './api'
import TreatmentFieldsForm from './TreatmentFieldsForm'
import type { Treatment, TreatmentFields } from './types'

type Props = { treatment: Treatment; onClose: () => void; onSaved: () => void }

/** Edit a treatment in the browser's built-in modal <dialog> (Esc closes it). */
export default function EditTreatmentDialog({ treatment, onClose, onSaved }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [fields, setFields] = useState<TreatmentFields>({
    name: treatment.name,
    start_date: treatment.start_date,
    end_date: treatment.end_date ?? '',
    reason: treatment.reason ?? '',
    dose: treatment.dose ?? '',
    doctor: treatment.doctor ?? '',
    facility: treatment.facility ?? '',
    notes: treatment.notes ?? '',
    had_side_effects: treatment.had_side_effects,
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
      await updateTreatment(treatment.id, fields)
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save changes')
      setBusy(false)
    }
  }

  return (
    <dialog ref={dialog} className="dialog" onClose={onClose} aria-labelledby="edit-treatment-title">
      <form onSubmit={submit}>
        <h2 id="edit-treatment-title">Edit treatment</h2>
        <TreatmentFieldsForm idPrefix="edit-treatment" values={fields} onChange={setFields} />
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        <div className="dialog-actions">
          <button type="button" className="btn btn-secondary" onClick={() => dialog.current?.close()}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Saving…' : 'Save'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
