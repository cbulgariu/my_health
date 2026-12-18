import { useRef, useState, type FormEvent } from 'react'
import { ApiError, uploadDocument } from './api'
import { categoryLabel, type Category } from './types'

type Props = { category: Category; onUploaded: () => void }

export default function UploadForm({ category, onUploaded }: Props) {
  const fileInput = useRef<HTMLInputElement>(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setError('')
    setSuccess('')
    const file = fileInput.current?.files?.[0]
    if (!file) return setError('Choose a PDF file first.')
    // Quick check for a friendlier message. The backend is the real gatekeeper.
    if (!file.name.toLowerCase().endsWith('.pdf')) return setError('Only PDF files are accepted.')

    setBusy(true)
    try {
      await uploadDocument(category, file)
      setSuccess(`Uploaded “${file.name}”.`)
      e.currentTarget.reset() // clears the file input
      onUploaded()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Upload failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card upload-form" onSubmit={submit}>
      <h2>Upload to {categoryLabel(category)}</h2>
      <label htmlFor="file">PDF file</label>
      <input id="file" ref={fileInput} type="file" accept="application/pdf,.pdf" />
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
  )
}
