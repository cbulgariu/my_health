import { useCallback, useEffect, useState } from 'react'
import GoogleSignIn from './GoogleSignIn'

type Auth = { user: { email: string }; csrf_token: string }

export default function App() {
  const [status, setStatus] = useState('checking...')
  const [auth, setAuth] = useState<Auth | null>(null)
  const [message, setMessage] = useState('')
  // Bumped after each attempt so the Google button fetches a fresh single-use nonce.
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    fetch('/api/health')
      .then((res) => res.json())
      .then((data: { status: string }) => setStatus(data.status))
      .catch(() => setStatus('backend unreachable'))
    fetch('/api/auth/me').then(async (res) => {
      if (res.ok) setAuth((await res.json()) as Auth)
    })
  }, [])

  const onCredential = useCallback(async (idToken: string) => {
    const res = await fetch('/api/auth/google', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id_token: idToken }),
    })
    if (res.ok) {
      setAuth((await res.json()) as Auth)
      setMessage('')
    } else {
      const body = (await res.json().catch(() => ({}))) as { detail?: string }
      setMessage(`Google sign-in failed (${res.status}): ${body.detail ?? ''}`)
      setAttempt((n) => n + 1)
    }
  }, [])

  async function logout() {
    if (!auth) return
    await fetch('/api/auth/logout', { method: 'POST', headers: { 'X-CSRF-Token': auth.csrf_token } })
    setAuth(null)
    setAttempt((n) => n + 1)
  }

  return (
    <main>
      <h1>MyHealth</h1>
      <p>Backend status: {status}</p>
      {auth ? (
        <p>
          Signed in as {auth.user.email} <button onClick={logout}>Log out</button>
        </p>
      ) : (
        <GoogleSignIn key={attempt} onCredential={onCredential} onError={setMessage} />
      )}
      {message && <p role="alert">{message}</p>}
    </main>
  )
}
