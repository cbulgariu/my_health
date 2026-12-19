import { useCallback, useEffect, useState } from 'react'
import { ApiError, googleLink, listDocuments } from './api'
import DocumentList from './DocumentList'
import GoogleSignIn from './GoogleSignIn'
import UploadForm from './UploadForm'
import EditDialog from './EditDialog'
import { CATEGORIES, categoryLabel, type Category, type DocumentItem } from './types'

export default function DocumentsPage() {
  const [category, setCategory] = useState<Category>('lab_test')
  const [reload, setReload] = useState(0) // bump to refetch the list
  const [search, setSearch] = useState('') // what the user is typing
  const [query, setQuery] = useState('') // the search actually sent (after a short pause)
  const [editing, setEditing] = useState<DocumentItem | null>(null)

  // Debounce: wait 300 ms after the last keystroke so we don't query on every letter.
  useEffect(() => {
    const timer = setTimeout(() => setQuery(search.trim()), 300)
    return () => clearTimeout(timer)
  }, [search])

  // Each fetch is identified by a key. "Loading" is simply "the stored result is for an older
  // key", so we never need to call setState synchronously inside the effect.
  const requestKey = `${category}:${query}:${reload}`
  const [result, setResult] = useState<{ key: string; items: DocumentItem[]; error: string } | null>(null)
  const loading = result?.key !== requestKey
  const items = result?.items ?? []
  const error = result && !loading ? result.error : ''

  // Load the list whenever the tab changes or an upload finishes.
  useEffect(() => {
    let ignore = false // if the user switches tabs quickly, drop the stale response
    listDocuments(category, query)
      .then((data) => !ignore && setResult({ key: requestKey, items: data, error: '' }))
      .catch(
        (e) =>
          !ignore &&
          setResult({
            key: requestKey,
            items: [],
            error: e instanceof ApiError ? e.message : 'Nu s-au putut încărca documentele',
          }),
      )
    return () => {
      ignore = true
    }
  }, [category, query, requestKey])

  // ---- optional: link a Google account to this (password) account ----
  const [linkOpen, setLinkOpen] = useState(false)
  const [linkMessage, setLinkMessage] = useState('')
  const [linkIsError, setLinkIsError] = useState(false)
  const [linkAttempt, setLinkAttempt] = useState(0) // new key = new Google button + fresh nonce

  const onLinkCredential = useCallback(async (idToken: string) => {
    try {
      await googleLink(idToken)
      setLinkIsError(false)
      setLinkMessage('Contul Google a fost conectat. Te poți autentifica acum și cu Google.')
    } catch (e) {
      setLinkIsError(true)
      setLinkMessage(e instanceof ApiError ? e.message : 'Nu s-a putut conecta contul Google')
    }
    setLinkAttempt((n) => n + 1)
  }, [])
  const onLinkError = useCallback((message: string) => {
    setLinkIsError(true)
    setLinkMessage(message)
  }, [])

  return (
    <main className="content">
      <h1>Documentele mele</h1>

      <div className="tabs" role="tablist" aria-label="Categorii de documente">
        {CATEGORIES.map((c) => (
          <button
            key={c.value}
            role="tab"
            aria-selected={category === c.value}
            className="tab"
            onClick={() => setCategory(c.value)}
          >
            {c.label}
          </button>
        ))}
      </div>

      <section className="section-intro" aria-labelledby="section-title">
        <h2 id="section-title">{categoryLabel(category)}</h2>
        <p className="muted">{CATEGORIES.find((c) => c.value === category)?.description}</p>
      </section>

      <UploadForm category={category} onUploaded={() => setReload((n) => n + 1)} />
      <section className="card list-card" aria-label="Documente încărcate">
        <label htmlFor="search" className="visually-hidden">
          Caută în {categoryLabel(category)}
        </label>
        <input
          id="search"
          type="search"
          className="search"
          placeholder={`Caută în ${categoryLabel(category)}: titlu, clinică, medic, observații…`}
          maxLength={100}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <DocumentList
          items={items}
          loading={loading}
          error={error}
          searching={query !== ''}
          onEdit={setEditing}
        />
      </section>
      {editing && (
        <EditDialog
          key={editing.id}
          doc={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            setReload((n) => n + 1)
          }}
        />
      )}

      <details className="account" onToggle={(e) => setLinkOpen(e.currentTarget.open)}>
        <summary>Conectează un cont Google</summary>
        <p className="muted">
          Conectează-ți contul Google ca să te poți autentifica cu el data viitoare. Emailul tău
          MyHealth rămâne același.
        </p>
        {linkOpen && (
          <GoogleSignIn
            key={linkAttempt}
            text="continue_with"
            onCredential={onLinkCredential}
            onError={onLinkError}
          />
        )}
        <div aria-live="polite">
          {linkMessage && (
            <p role={linkIsError ? 'alert' : undefined} className={linkIsError ? 'error' : 'success'}>
              {linkMessage}
            </p>
          )}
        </div>
      </details>
    </main>
  )
}
