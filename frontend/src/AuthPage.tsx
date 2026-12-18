import { useCallback, useState, type FormEvent } from 'react'
import { ApiError, googleLogin, login, register } from './api'
import GoogleSignIn from './GoogleSignIn'
import type { Auth } from './types'

type Mode = 'login' | 'register'

function messageOf(e: unknown): string {
  return e instanceof ApiError || e instanceof Error ? e.message : 'Something went wrong'
}

export default function AuthPage({ onAuth }: { onAuth: (auth: Auth) => void }) {
  const [mode, setMode] = useState<Mode>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  // Changing this key re-creates the Google button, which fetches a fresh single-use nonce.
  const [googleAttempt, setGoogleAttempt] = useState(0)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      onAuth(await (mode === 'login' ? login : register)(email, password))
    } catch (err) {
      setError(messageOf(err))
    } finally {
      setBusy(false)
    }
  }

  const onGoogleCredential = useCallback(
    async (idToken: string) => {
      try {
        onAuth(await googleLogin(idToken))
      } catch (err) {
        setError(messageOf(err))
        setGoogleAttempt((n) => n + 1)
      }
    },
    [onAuth],
  )

  return (
    <main className="auth-page">
      <div className="card auth-card">
        <h1 className="brand">MyHealth</h1>
        <p className="muted">Your medical documents, in one private place.</p>

        <div className="tabs" role="tablist" aria-label="Sign in or create an account">
          {(['login', 'register'] as const).map((m) => (
            <button
              key={m}
              role="tab"
              aria-selected={mode === m}
              className="tab"
              onClick={() => {
                setMode(m)
                setError('')
              }}
            >
              {m === 'login' ? 'Log in' : 'Create account'}
            </button>
          ))}
        </div>

        <form onSubmit={submit}>
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />

          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {mode === 'register' && (
            <p className="hint">
              At least 6 characters with an uppercase letter, a lowercase letter, a digit and a
              punctuation mark.
            </p>
          )}

          <div aria-live="polite">
            {error && (
              <p role="alert" className="error">
                {error}
              </p>
            )}
          </div>

          <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
            {busy ? 'Please wait…' : mode === 'login' ? 'Log in' : 'Create account'}
          </button>
        </form>

        <div className="divider">
          <span>or</span>
        </div>
        <GoogleSignIn
          key={googleAttempt}
          onCredential={onGoogleCredential}
          onError={setError}
          text={mode === 'login' ? 'signin_with' : 'signup_with'}
        />
      </div>
    </main>
  )
}
