import { useEffect, useRef } from 'react'
import { getGoogleNonce } from './api'

// Minimal typing for the Google Identity Services script we load below.
type GoogleId = {
  initialize: (config: {
    client_id: string
    nonce: string
    callback: (response: { credential: string }) => void
  }) => void
  renderButton: (
    parent: HTMLElement,
    options: { theme: string; size: string; text: string; width?: number },
  ) => void
}
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } }
  }
}

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined
const GSI_SRC = 'https://accounts.google.com/gsi/client'

function loadGoogleScript(): Promise<void> {
  if (window.google) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = GSI_SRC
    script.async = true
    script.onload = () => resolve()
    script.onerror = () => reject(new Error('Nu s-a putut încărca scriptul Google'))
    document.head.appendChild(script)
  })
}

type Props = {
  onCredential: (idToken: string) => void
  onError: (message: string) => void
  text?: 'signin_with' | 'signup_with' | 'continue_with'
}

export default function GoogleSignIn({ onCredential, onError, text = 'signin_with' }: Props) {
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!CLIENT_ID) {
      onError('Autentificarea cu Google nu este configurată (lipsește VITE_GOOGLE_CLIENT_ID).')
      return
    }
    let cancelled = false
    ;(async () => {
      try {
        await loadGoogleScript()
        // The backend issues the nonce and remembers it in an HttpOnly cookie. Google puts
        // it inside the signed ID token, and the backend checks that the two match.
        const { nonce } = await getGoogleNonce()
        if (cancelled || !window.google || !container.current) return
        window.google.accounts.id.initialize({
          client_id: CLIENT_ID,
          nonce,
          callback: (r) => onCredential(r.credential),
        })
        window.google.accounts.id.renderButton(container.current, {
          theme: 'outline',
          size: 'large',
          text,
        })
      } catch (e) {
        onError(e instanceof Error ? e.message : 'Autentificarea cu Google nu a putut porni')
      }
    })()
    return () => {
      cancelled = true
    }
  }, [onCredential, onError, text])

  return <div ref={container} className="google-button" />
}
