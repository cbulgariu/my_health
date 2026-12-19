import { useRef, useState, type FormEvent } from 'react'
import { addPrescriptions, ApiError, createTreatment } from './api'
import AddPanel from './AddPanel'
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
    if (notPdf) return setError(`„${notPdf.name}” nu este un fișier PDF.`)

    setBusy(true)
    try {
      const treatment = await createTreatment(fields)
      let note = `Am adăugat „${fields.name}”.`
      if (files.length > 0) {
        const failures = await addPrescriptions(treatment.id, files)
        if (failures.length > 0)
          note += ` Tratamentul a fost salvat, dar unele fișiere nu au putut fi atașate: ${failures.join(' · ')}. Le poți atașa din listă.`
      }
      setMessage(note)
      setFields(EMPTY_TREATMENT_FIELDS)
      form.reset()
      onAdded()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Nu s-a putut salva tratamentul')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AddPanel label="Adaugă un tratament">
      <form className="card" onSubmit={submit}>
        <TreatmentFieldsForm idPrefix="add" values={fields} onChange={setFields} />
        <label htmlFor="add-prescription">Rețete (PDF-uri opționale, poți alege mai multe)</label>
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
          {busy ? 'Se salvează…' : 'Salvează tratamentul'}
        </button>
      </form>
    </AddPanel>
  )
}
