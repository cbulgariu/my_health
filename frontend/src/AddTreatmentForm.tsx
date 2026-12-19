import { useRef, useState, type FormEvent } from 'react'
import { addPrescriptions, ApiError, createTreatment } from './api'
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
    const files = Array.from(fileInput.current?.files ?? [])
    const notPdf = files.find((f) => !f.name.toLowerCase().endsWith('.pdf'))
    if (notPdf) return setError(`“${notPdf.name}” is not a PDF file.`)

    setBusy(true)
    try {
      const treatment = await createTreatment(fields)
      let note = `Added “${fields.name}”.`
      if (files.length > 0) {
        const failures = await addPrescriptions(treatment.id, files)
        if (failures.length > 0)
          note += ` The treatment was saved, but some files could not be attached: ${failures.join(' · ')}. You can attach them from the list.`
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
    <details className="add-treatment">
      {/* The summary is the clickable header of <details>; styled as a button. */}
      <summary className="btn btn-primary add-button">
        <span className="when-closed">+ Add a treatment</span>
        <span className="when-open">Close</span>
      </summary>
      <form className="card" onSubmit={submit}>
        <TreatmentFieldsForm idPrefix="add" values={fields} onChange={setFields} />
        <label htmlFor="add-prescription">Prescription files (optional PDFs, you can pick several)</label>
        <input id="add-prescription" ref={fileInput} type="file" multiple accept="application/pdf,.pdf" />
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
