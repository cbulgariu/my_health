import { useCallback, useEffect, useState } from 'react'
import { ApiError, googleLink, listDocuments, logout } from './api'
import DocumentList from './DocumentList'
import GoogleSignIn from './GoogleSignIn'
import UploadForm from './UploadForm'
import EditDialog from './EditDialog'
import { CATEGORIES, categoryLabel, type Auth, type Category, type DocumentItem } from './types'

type Props = { auth: Auth; onLoggedOut: () => void }

export default function DocumentsPage({ auth, onLoggedOut }: Props) {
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
            error: e instanceof ApiError ? e.message : 'Could not load documents',
          }),
      )
    return () => {
      ignore = true
    }
  }, [category, query, requestKey])

  async function handleLogout() {
    try {
      await logout()
    } finally {
      onLoggedOut()
    }
  }

  // ---- optional: link a Google account to this (password) account ----
  const [linkOpen, setLinkOpen] = useState(false)
  const [linkMessage, setLinkMessage] = useState('')
  const [linkIsError, setLinkIsError] = useState(false)
  const [linkAttempt, setLinkAttempt] = useState(0) // new key = new Google button + fresh nonce

  const onLinkCredential = useCallback(async (idToken: string) => {
    try {
      await googleLink(idToken)
      setLinkIsError(false)
      setLinkMessage('Google account linked. You can now also sign in with Google.')
    } catch (e) {
      setLinkIsError(true)
      setLinkMessage(e instanceof ApiError ? e.message : 'Could not link the Google account')
    }
    setLinkAttempt((n) => n + 1)
  }, [])
  const onLinkError = useCallback((message: string) => {
    setLinkIsError(true)
    setLinkMessage(message)
  }, [])

  return (
    <div className="page">
      <header className="topbar">
        <span className="brand">MyHealth</span>
        <div className="topbar-right">
          <span className="muted user-email">{auth.user.email}</span>
          <button className="btn btn-secondary" onClick={handleLogout}>
            Log out
          </button>
        </div>
      </header>

      <main className="content">
        <h1>My documents</h1>

        <div className="tabs" role="tablist" aria-label="Document categories">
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

        <UploadForm category={category} onUploaded={() => setReload((n) => n + 1)} />
        <section className="card list-card" aria-label="Uploaded documents">
          <label htmlFor="search" className="visually-hidden">
            Search in {categoryLabel(category)}
          </label>
          <input
            id="search"
            type="search"
            className="search"
            placeholder={`Search in ${categoryLabel(category)}: title, clinic, doctor, notes…`}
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
          <summary>Link a Google account</summary>
          <p className="muted">
            Link your Google account to sign in with it next time. Your MyHealth email stays the
            same.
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
    </div>
  )
}
