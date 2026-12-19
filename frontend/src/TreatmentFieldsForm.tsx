import { today } from './format'
import type { TreatmentFields } from './types'

type Props = {
  idPrefix: string // keeps input ids unique when two forms exist on the page
  values: TreatmentFields
  onChange: (values: TreatmentFields) => void
}

/** The fields of a treatment, shared by the "add" form and the edit dialog. */
export default function TreatmentFieldsForm({ idPrefix, values, onChange }: Props) {
  const set = (name: keyof TreatmentFields) => (e: { target: { value: string } }) =>
    onChange({ ...values, [name]: e.target.value })

  return (
    <>
      <label htmlFor={`${idPrefix}-name`}>Tratament</label>
      <input
        id={`${idPrefix}-name`}
        type="text"
        required
        maxLength={200}
        placeholder="ex. Amoxicilină 500 mg"
        value={values.name}
        onChange={set('name')}
      />

      <div className="field-row">
        <div>
          <label htmlFor={`${idPrefix}-start`}>Data de început</label>
          <input
            id={`${idPrefix}-start`}
            type="date"
            required
            max={today()}
            value={values.start_date}
            onChange={set('start_date')}
          />
        </div>
        <div>
          <label htmlFor={`${idPrefix}-end`}>Data de sfârșit (opțional)</label>
          <input
            id={`${idPrefix}-end`}
            type="date"
            min={values.start_date || undefined}
            value={values.end_date}
            onChange={set('end_date')}
          />
        </div>
      </div>
      <p className="hint">Lasă data de sfârșit goală dacă tratamentul este încă în curs.</p>

      <label htmlFor={`${idPrefix}-reason`}>Pentru ce a fost (opțional)</label>
      <input
        id={`${idPrefix}-reason`}
        type="text"
        maxLength={200}
        placeholder="ex. Sinuzită"
        value={values.reason}
        onChange={set('reason')}
      />

      <label htmlFor={`${idPrefix}-dose`}>Doză și frecvență (opțional)</label>
      <input
        id={`${idPrefix}-dose`}
        type="text"
        maxLength={200}
        placeholder="ex. 500 mg, de 3 ori pe zi"
        value={values.dose}
        onChange={set('dose')}
      />

      <div className="field-row">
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
      </div>

      <label htmlFor={`${idPrefix}-notes`}>Observații (opțional)</label>
      <textarea
        id={`${idPrefix}-notes`}
        rows={3}
        maxLength={2000}
        value={values.notes}
        onChange={set('notes')}
      />

      <label className="checkbox-row" htmlFor={`${idPrefix}-side`}>
        <input
          id={`${idPrefix}-side`}
          type="checkbox"
          checked={values.had_side_effects}
          onChange={(e) => onChange({ ...values, had_side_effects: e.target.checked })}
        />
        Am avut reacții adverse
      </label>
    </>
  )
}
