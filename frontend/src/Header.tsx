import { logout } from './api'
import type { Auth } from './types'

export type View = 'documents' | 'treatments' | 'assistant'

type Props = {
  auth: Auth
  view: View
  onViewChange: (view: View) => void
  onLoggedOut: () => void
}

const SECTIONS: { view: View; label: string }[] = [
  { view: 'documents', label: 'Documente' },
  { view: 'treatments', label: 'Tratamente' },
  { view: 'assistant', label: 'Asistent personal' },
]

/** Top bar shown on every logged-in screen: brand, section navigation, user and logout. */
export default function Header({ auth, view, onViewChange, onLoggedOut }: Props) {
  async function handleLogout() {
    try {
      await logout()
    } finally {
      onLoggedOut() // leave the screen even if the request failed (e.g. session already expired)
    }
  }

  return (
    <header className="topbar">
      <span className="brand">MyHealth</span>
      <nav className="nav" aria-label="Secțiuni">
        {SECTIONS.map((s) => (
          <button
            key={s.view}
            className="nav-link"
            aria-current={view === s.view ? 'page' : undefined}
            onClick={() => onViewChange(s.view)}
          >
            {s.label}
          </button>
        ))}
      </nav>
      <div className="topbar-right">
        <span className="muted user-email">{auth.user.email}</span>
        <button className="btn btn-secondary" onClick={handleLogout}>
          Deconectare
        </button>
      </div>
    </header>
  )
}
