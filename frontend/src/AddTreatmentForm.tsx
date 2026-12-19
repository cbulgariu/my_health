import { useRef, useState, type FormEvent } from 'react'
import { addPrescription, ApiError, createTreatment } from './api'
import TreatmentFieldsForm from './TreatmentFieldsForm'
import { EMPTY_TREATMENT_FIELDS, type TreatmentFields } from './types'

export default function AddTreatmentForm({ onAdded }: { onAdded: () => void }) {
  const fileInput = useRef<HTMLInputElement>(null)
  const [fields, setFields] = useState<TreatmentFields>(EMPTY_TREATMENT_FIELDS)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError('')
    setMessage('')
    // Keep the form now: e.currentTarget is cleared once we have awaited something.
    const form = e.currentTarget
    const file = fileInput.current?.files?.[0]
    if (file && !file.name.toLowerCase().endsWith('.pdf')) return setError('The prescription must be a PDF file.')

    setBusy(true)
    try {
      const treatment = await createTreatment(fields)
      let note = `Added “${fields.name}”.`
      if (file) {
        try {
          await addPrescription(treatment.id, file)
        } catch (err) {
          const why = err instanceof ApiError ? err.message : 'upload failed'
          note += ` The treatment was saved, but the prescription could not be attached (${why}). You can attach it from the list.`
        }
      }
      setMessage(note)
      setFields(EMPTY_TREATMENT_FIELDS)
      form.reset()
      onAdded()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save the treatment')
    } finally {
      setBusy(false)
    }
  }

  return (
    <details className="card add-treatment">
      <summary>Add a treatment</summary>
      <form onSubmit={submit}>
        <TreatmentFieldsForm idPrefix="add" values={fields} onChange={setFields} />
        <label htmlFor="add-prescription">Prescription (optional PDF)</label>
        <input id="add-prescription" ref={fileInput} type="file" accept="application/pdf,.pdf" />
        <div aria-live="polite">
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          {message && <p className="success">{message}</p>}
        </div>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Saving…' : 'Save treatment'}
        </button>
      </form>
    </details>
  )
}
