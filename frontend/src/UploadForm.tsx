import { useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { ApiError, uploadDocument } from './api'
import AddPanel from './AddPanel'
import DocumentFieldsForm from './DocumentFieldsForm'
import { categoryLabel, EMPTY_FIELDS, type Category, type DocumentFields } from './types'

type Props = { category: Category; onUploaded: () => void }

export default function UploadForm({ category, onUploaded }: Props) {
  const fileInput = useRef<HTMLInputElement>(null)
  const [fields, setFields] = useState<DocumentFields>(EMPTY_FIELDS)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)

  // Convenience: when a file is chosen and the title is still empty, suggest the filename.
  function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    const name = e.target.files?.[0]?.name
    if (name && !fields.title) setFields({ ...fields, title: name.replace(/\.pdf$/i, '') })
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError('')
    setSuccess('')
    // Keep a reference to the form now: React clears e.currentTarget once the handler has
    // awaited something, so using it after the upload would throw.
    const form = e.currentTarget
    const file = fileInput.current?.files?.[0]
    if (!file) return setError('Choose a PDF file first.')
    // Quick check for a friendlier message. The backend is the real gatekeeper.
    if (!file.name.toLowerCase().endsWith('.pdf')) return setError('Only PDF files are accepted.')

    setBusy(true)
    try {
      await uploadDocument(category, fields, file)
      setSuccess(`Uploaded “${fields.title}”.`)
      setFields(EMPTY_FIELDS)
      form.reset() // clears the file input
      onUploaded()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Upload failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <AddPanel label="Add a document">
      <form className="card upload-form" onSubmit={submit}>
        <h2>Upload to {categoryLabel(category)}</h2>
        <label htmlFor="file">PDF file</label>
        <input id="file" ref={fileInput} type="file" accept="application/pdf,.pdf" onChange={onFileChange} />
        <DocumentFieldsForm idPrefix="upload" values={fields} onChange={setFields} />
        <div aria-live="polite">
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          {success && <p className="success">{success}</p>}
        </div>
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? 'Uploading…' : 'Upload'}
        </button>
      </form>
    </AddPanel>
  )
}
