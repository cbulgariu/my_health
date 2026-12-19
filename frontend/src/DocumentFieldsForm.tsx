import { today } from './format'
import type { DocumentFields } from './types'

type Props = {
  idPrefix: string // keeps input ids unique when two forms exist on the page
  values: DocumentFields
  onChange: (values: DocumentFields) => void
}

/** The descriptive fields shared by the upload form and the edit dialog. */
export default function DocumentFieldsForm({ idPrefix, values, onChange }: Props) {
  const set = (name: keyof DocumentFields) => (e: { target: { value: string } }) =>
    onChange({ ...values, [name]: e.target.value })

  return (
    <>
      <label htmlFor={`${idPrefix}-title`}>Titlu</label>
      <input
        id={`${idPrefix}-title`}
        type="text"
        required
        maxLength={200}
        placeholder="ex. Hemoleucogramă completă"
        value={values.title}
        onChange={set('title')}
      />

      <label htmlFor={`${idPrefix}-date`}>Data documentului</label>
      <input
        id={`${idPrefix}-date`}
        type="date"
        required
        max={today()}
        value={values.document_date}
        onChange={set('document_date')}
      />
      <p className="hint">Data analizei sau a vizitei, nu data de azi.</p>

      <div className="field-row">
        <div>
          <label htmlFor={`${idPrefix}-facility`}>Clinică sau laborator (opțional)</label>
          <input
            id={`${idPrefix}-facility`}
            type="text"
            maxLength={200}
            value={values.facility}
            onChange={set('facility')}
          />
        </div>
        <div>
          <label htmlFor={`${idPrefix}-doctor`}>Medic (opțional)</label>
          <input
            id={`${idPrefix}-doctor`}
            type="text"
            maxLength={200}
            value={values.doctor}
            onChange={set('doctor')}
          />
        </div>
      </div>

      <label htmlFor={`${idPrefix}-notes`}>Observații (opțional)</label>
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
