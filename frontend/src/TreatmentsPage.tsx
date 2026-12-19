import { useEffect, useState } from 'react'
import { ApiError, listTreatments } from './api'
import AddTreatmentForm from './AddTreatmentForm'
import EditTreatmentDialog from './EditTreatmentDialog'
import { today } from './format'
import TreatmentList from './TreatmentList'
import type { Treatment, TreatmentStatus } from './types'

export default function TreatmentsPage() {
  const [status, setStatus] = useState<TreatmentStatus | ''>('')
  const [onDate, setOnDate] = useState('') // "what was I taking on this date?"
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('') // the search actually sent (after a short pause)
  const [reload, setReload] = useState(0) // bump to refetch the list
  const [editing, setEditing] = useState<Treatment | null>(null)

  // Debounce: wait 300 ms after the last keystroke so we don't query on every letter.
  useEffect(() => {
    const timer = setTimeout(() => setQuery(search.trim()), 300)
    return () => clearTimeout(timer)
  }, [search])

  // Same pattern as the documents page: each request has a key, "loading" means the stored
  // result belongs to an older key, and a stale response is ignored.
  const requestKey = `${status}|${onDate}|${query}|${reload}`
  const [result, setResult] = useState<{ key: string; items: Treatment[]; error: string } | null>(null)
  const loading = result?.key !== requestKey
  const items = result?.items ?? []
  const error = result && !loading ? result.error : ''

  useEffect(() => {
    let ignore = false
    listTreatments(status, query, onDate)
      .then((data) => !ignore && setResult({ key: requestKey, items: data, error: '' }))
      .catch(
        (e) =>
          !ignore &&
          setResult({
            key: requestKey,
            items: [],
            error: e instanceof ApiError ? e.message : 'Nu s-au putut încărca tratamentele',
          }),
      )
    return () => {
      ignore = true
    }
  }, [status, onDate, query, requestKey])

  const refresh = () => setReload((n) => n + 1)

  return (
    <main className="content">
      <h1>Tratamentele mele</h1>
      <p className="muted section-intro-text">
        Ține evidența medicamentelor și terapiilor pe care le iei sau le-ai luat: când a început și
        s-a terminat fiecare, pentru ce a fost, eventualele reacții adverse și rețeta aferentă.
        Folosește filtrul de dată ca să vezi ce luai într-o anumită zi.
      </p>

      <AddTreatmentForm onAdded={refresh} />

      <section className="card list-card" aria-label="Tratamente">
        <div className="filters">
          <div>
            <label htmlFor="t-status">Stare</label>
            <select id="t-status" value={status} onChange={(e) => setStatus(e.target.value as TreatmentStatus | '')}>
              <option value="">Toate</option>
              <option value="ongoing">În curs</option>
              <option value="completed">Încheiate</option>
            </select>
          </div>
          <div>
            <label htmlFor="t-on">Luate la data</label>
            <input id="t-on" type="date" max={today()} value={onDate} onChange={(e) => setOnDate(e.target.value)} />
          </div>
          <div className="filter-search">
            <label htmlFor="t-search">Caută</label>
            <input
              id="t-search"
              type="search"
              placeholder="Nume, motiv, doză, medic, observații…"
              maxLength={100}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>
        <TreatmentList
          items={items}
          loading={loading}
          error={error}
          filtering={status !== '' || onDate !== '' || query !== ''}
          onEdit={setEditing}
          onChanged={refresh}
        />
      </section>

      {editing && (
        <EditTreatmentDialog
          key={editing.id}
          treatment={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            refresh()
          }}
        />
      )}
    </main>
  )
}
