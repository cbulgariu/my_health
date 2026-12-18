import { useCallback, useEffect, useState } from 'react'
import { getMe, setCsrfToken, setSessionExpiredHandler } from './api'
import AuthPage from './AuthPage'
import DocumentsPage from './DocumentsPage'
import type { Auth } from './types'

// Two screens, no router needed: logged out -> AuthPage, logged in -> DocumentsPage.
export default function App() {
  const [auth, setAuth] = useState<Auth | null>(null)
  const [checking, setChecking] = useState(true)

  const onAuth = useCallback((a: Auth) => {
    setCsrfToken(a.csrf_token)
    setAuth(a)
  }, [])

  const onLoggedOut = useCallback(() => {
    setCsrfToken('')
    setAuth(null)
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
  return auth ? <DocumentsPage auth={auth} onLoggedOut={onLoggedOut} /> : <AuthPage onAuth={onAuth} />
}
