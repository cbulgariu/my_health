import type { DocumentFields } from './types'

type Props = {
  idPrefix: string // keeps input ids unique when two forms exist on the page
  values: DocumentFields
  onChange: (values: DocumentFields) => void
}

// Local "today" as YYYY-MM-DD, used as the latest selectable date.
function today(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** The descriptive fields shared by the upload form and the edit dialog. */
export default function DocumentFieldsForm({ idPrefix, values, onChange }: Props) {
  const set = (name: keyof DocumentFields) => (e: { target: { value: string } }) =>
    onChange({ ...values, [name]: e.target.value })

  return (
    <>
      <label htmlFor={`${idPrefix}-title`}>Title</label>
      <input
        id={`${idPrefix}-title`}
        type="text"
        required
        maxLength={200}
        placeholder="e.g. Complete blood count"
        value={values.title}
        onChange={set('title')}
      />

      <label htmlFor={`${idPrefix}-date`}>Date of the document</label>
      <input
        id={`${idPrefix}-date`}
        type="date"
        required
        max={today()}
        value={values.document_date}
        onChange={set('document_date')}
      />
      <p className="hint">When the test or visit took place, not today&rsquo;s date.</p>

      <div className="field-row">
        <div>
          <label htmlFor={`${idPrefix}-facility`}>Clinic or laboratory (optional)</label>
          <input
            id={`${idPrefix}-facility`}
            type="text"
            maxLength={200}
            value={values.facility}
            onChange={set('facility')}
          />
        </div>
        <div>
          <label htmlFor={`${idPrefix}-doctor`}>Doctor (optional)</label>
          <input
            id={`${idPrefix}-doctor`}
            type="text"
            maxLength={200}
            value={values.doctor}
            onChange={set('doctor')}
          />
        </div>
      </div>

      <label htmlFor={`${idPrefix}-notes`}>Notes (optional)</label>
      <textarea
        id={`${idPrefix}-notes`}
        rows={3}
        maxLength={2000}
        value={values.notes}
        onChange={set('notes')}
      />
    </>
  )
}
