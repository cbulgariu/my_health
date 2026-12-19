import { useCallback, useEffect, useState } from 'react'
import { getMe, setCsrfToken, setSessionExpiredHandler } from './api'
import AssistantPage from './AssistantPage'
import AuthPage from './AuthPage'
import DocumentsPage from './DocumentsPage'
import Header, { type View } from './Header'
import TreatmentsPage from './TreatmentsPage'
import type { Auth } from './types'

// Few screens, no router needed: logged out -> AuthPage; logged in -> header + one section.
export default function App() {
  const [auth, setAuth] = useState<Auth | null>(null)
  const [checking, setChecking] = useState(true)
  const [view, setView] = useState<View>('documents')

  const onAuth = useCallback((a: Auth) => {
    setCsrfToken(a.csrf_token)
    setAuth(a)
  }, [])

  const onLoggedOut = useCallback(() => {
    setCsrfToken('')
    setAuth(null)
    setView('documents')
  }, [])

  useEffect(() => {
    setSessionExpiredHandler(onLoggedOut)
    // On page load, ask the backend whether our session cookie is still valid.
    getMe()
      .then(onAuth)
      .catch(() => {})
      .finally(() => setChecking(false))
  }, [onAuth, onLoggedOut])

  if (checking) return <p className="muted centered">Loading…</p>
  if (!auth) return <AuthPage onAuth={onAuth} />
  return (
    <div className="page">
      <Header auth={auth} view={view} onViewChange={setView} onLoggedOut={onLoggedOut} />
      {view === 'documents' && <DocumentsPage />}
      {view === 'treatments' && <TreatmentsPage />}
      {view === 'assistant' && <AssistantPage />}
    </div>
  )
}
