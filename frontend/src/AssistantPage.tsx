import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { ApiError, getAssistantMode, streamChat } from './api'
import { formatDay } from './format'
import type { ChatSource, ChatTurn } from './types'

type Message = {
  id: number
  role: 'user' | 'assistant'
  content: string
  sources?: ChatSource[]
  error?: string
}

const EXAMPLES = [
  'Care este ultima valoare pentru TGO din analizele mele?',
  'Adu-mi aminte de raportul consultației de la ORL.',
  'Ce tratamente urmez în prezent?',
]
const MAX_QUESTION = 2000 // the server accepts at most this many characters per message
const MAX_TURNS = 20 // ...and at most this many messages per request

const SOURCE_LABEL: Record<ChatSource['type'], string> = {
  document: 'Document',
  prescription: 'Rețeta pentru',
  treatment: 'Tratament',
}

/** The conversation we send: only real text, the newest turns, cut to the server's limits. */
function toTurns(messages: Message[]): ChatTurn[] {
  return messages
    .filter((m) => m.content.trim())
    .slice(-MAX_TURNS)
    .map((m) => ({ role: m.role, content: m.content.slice(0, MAX_QUESTION) }))
}

export default function AssistantPage({ visible = true }: { visible?: boolean }) {
  const [mode, setMode] = useState<'local' | 'online' | null>(null) // which model answers
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('')
  const nextId = useRef(1)
  const abort = useRef<AbortController | null>(null)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => () => abort.current?.abort(), []) // leaving the page stops the answer
  useEffect(() => {
    getAssistantMode()
      .then((r) => setMode(r.mode))
      .catch(() => {}) // without it the page simply makes no claim about where the model runs
  }, [])
  useEffect(() => {
    // Also when the tab is shown again: a hidden element forgets its scroll position.
    if (visible) end.current?.scrollIntoView?.({ block: 'end' })
  }, [messages, status, visible])

  async function ask(question: string) {
    const text = question.trim()
    if (!text || busy) return
    const user: Message = { id: nextId.current++, role: 'user', content: text }
    const reply: Message = {
      id: nextId.current++,
      role: 'assistant',
      content: '',
    }
    const conversation = [...messages, user]
    setMessages([...conversation, reply])
    setInput('')
    setBusy(true)
    setStatus('Mă gândesc…')

    const update = (change: (m: Message) => Message) =>
      setMessages((all) => all.map((m) => (m.id === reply.id ? change(m) : m)))
    const controller = new AbortController()
    abort.current = controller
    try {
      await streamChat(
        toTurns(conversation),
        (event) => {
          if (event.type === 'token') update((m) => ({ ...m, content: m.content + event.text }))
          else if (event.type === 'status') setStatus(event.text)
          else if (event.type === 'sources') update((m) => ({ ...m, sources: event.items }))
          else if (event.type === 'error') update((m) => ({ ...m, error: event.text }))
        },
        controller.signal,
      )
    } catch (e) {
      if (!controller.signal.aborted) {
        const message = e instanceof ApiError ? e.message : 'Asistentul nu poate fi contactat'
        update((m) => ({ ...m, error: message }))
      }
    } finally {
      setBusy(false)
      setStatus('')
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    void ask(input)
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter adds a line. Not while an input method (IME) is composing text.
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      void ask(input)
    }
  }

  return (
    <main className="content">
      <h1>Asistent personal</h1>
      <p className="muted section-intro-text">
        Pune întrebări despre propriile tale documente, de exemplu ultima valoare a unei analize sau ce spunea
        un raport de consultație. Asistentul citește textul PDF-urilor încărcate și tratamentele tale.
        {mode === 'local' && ' Rulează pe acest calculator: nimic nu este trimis către un serviciu extern.'}
      </p>
      {mode === 'online' && (
        <p className="notice" role="note">
          Acum răspunde un model online. Înainte de trimitere sunt eliminate numele și alte date personale
          (CNP, telefon, email, antetele din buletine), dar valorile analizelor, datele și laboratorul rămân
          vizibile pentru furnizorul modelului.
        </p>
      )}
      <p className="notice" role="note">
        Nu este medic și poate greși. Verifică fiecare valoare în documentul original. PDF-urile marcate „Fără
        text lizibil” (scanări) nu pot fi citite. Un răspuns poate dura până la un minut.
      </p>

      <section className="card chat" aria-label="Conversație">
        <div className="chat-log" role="log" aria-live="polite">
          {messages.length === 0 && (
            <div className="chat-empty">
              <p className="muted">Încearcă una dintre aceste întrebări:</p>
              <div className="chips">
                {EXAMPLES.map((q) => (
                  <button key={q} className="chip" disabled={busy} onClick={() => void ask(q)}>
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages
            .filter((m) => m.role === 'user' || m.content || m.error || m.sources) // no empty bubble while waiting
            .map((m) => (
              <div key={m.id} className={`bubble bubble-${m.role}`}>
                <span className="visually-hidden">{m.role === 'user' ? 'Tu: ' : 'Asistent: '}</span>
                {m.content && <p className="bubble-text">{m.content}</p>}
                {m.error && (
                  <p role="alert" className="error">
                    {m.error}
                  </p>
                )}
                {m.sources && m.sources.length > 0 && (
                  <div className="sources">
                    <span className="muted">Am consultat:</span>
                    <ul>
                      {m.sources.map((s) => (
                        <li key={`${s.type}-${s.id}`}>
                          {SOURCE_LABEL[s.type]} <strong>{s.title}</strong>{' '}
                          <span className="muted">({formatDay(s.date)})</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ))}
          {busy && <p className="muted chat-status">{status}</p>}
          <div ref={end} />
        </div>

        <form className="chat-form" onSubmit={onSubmit}>
          <label htmlFor="question" className="visually-hidden">
            Întrebarea ta
          </label>
          <textarea
            id="question"
            rows={2}
            maxLength={MAX_QUESTION}
            placeholder="Scrie întrebarea… (Enter trimite, Shift+Enter adaugă un rând)"
            value={input}
            disabled={busy}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
          />
          <div className="chat-actions">
            {messages.length > 0 && !busy && (
              <button type="button" className="btn btn-secondary" onClick={() => setMessages([])}>
                Conversație nouă
              </button>
            )}
            {busy ? (
              <button type="button" className="btn btn-secondary" onClick={() => abort.current?.abort()}>
                Oprește
              </button>
            ) : (
              <button type="submit" className="btn btn-primary" disabled={!input.trim()}>
                Trimite
              </button>
            )}
          </div>
        </form>
      </section>
    </main>
  )
}
