// The only place that calls fetch(). Every component goes through these functions.
//
// Auth model: the browser keeps the HttpOnly session cookie by itself (JavaScript can't read it).
// For POST requests the backend also wants an X-CSRF-Token header. We keep that token in memory
// only (not localStorage), and fetch it again from /me after a page refresh.

import type {
  Auth,
  ChatEvent,
  ChatTurn,
  Category,
  DocumentFields,
  DocumentItem,
  Treatment,
  TreatmentFields,
  TreatmentStatus,
} from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

let csrfToken = ''
let onSessionExpired: () => void = () => {}

export function setCsrfToken(token: string) {
  csrfToken = token
}

/** App registers a callback so any 401 while logged in sends the user back to the login screen. */
export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler
}

// FastAPI errors look like {detail: "text"} or, for validation, {detail: [{msg: "..."}]}.
function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const msg = String((detail[0] as { msg?: string }).msg ?? '')
    return msg.replace(/^Value error, /, '') || 'Date invalide'
  }
  return `Cererea a eșuat (${status})`
}

async function request<T>(
  path: string,
  options: { method?: string; json?: unknown; form?: FormData } = {},
): Promise<T> {
  const method = options.method ?? 'GET'
  const headers: Record<string, string> = {}
  let body: BodyInit | undefined
  if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.json)
  } else if (options.form) {
    body = options.form // the browser sets the multipart Content-Type (with boundary) itself
  }
  if (method !== 'GET' && csrfToken) headers['X-CSRF-Token'] = csrfToken

  const res = await fetch(path, { method, headers, body })
  if (res.status === 204) return undefined as T
  const data: unknown = await res.json().catch(() => null)
  if (!res.ok) {
    // 401 while we think we're logged in = the session expired or was revoked.
    // (Not for Google endpoints: there a 401 means "bad Google token", not "logged out".)
    if (res.status === 401 && csrfToken && !path.startsWith('/api/auth/google')) onSessionExpired()
    throw new ApiError(res.status, errorMessage(data, res.status))
  }
  return data as T
}

// ---- auth ----
export const getMe = () => request<Auth>('/api/auth/me')
export const register = (email: string, password: string) =>
  request<Auth>('/api/auth/register', { method: 'POST', json: { email, password } })
export const login = (email: string, password: string) =>
  request<Auth>('/api/auth/login', { method: 'POST', json: { email, password } })
export const logout = () => request<void>('/api/auth/logout', { method: 'POST' })

// ---- Google ----
export const getGoogleNonce = () =>
  request<{ nonce: string }>('/api/auth/google/nonce', { method: 'POST' })
export const googleLogin = (idToken: string) =>
  request<Auth>('/api/auth/google', { method: 'POST', json: { id_token: idToken } })
export const googleLink = (idToken: string) =>
  request<void>('/api/auth/google/link', { method: 'POST', json: { id_token: idToken } })

// ---- documents ----
export const listDocuments = (category: Category, search: string) => {
  const params = new URLSearchParams({ category })
  if (search) params.set('q', search)
  return request<DocumentItem[]>(`/api/documents?${params}`)
}
export const uploadDocument = (category: Category, fields: DocumentFields, file: File) => {
  const form = new FormData()
  form.append('category', category)
  for (const [name, value] of Object.entries(fields)) form.append(name, value)
  form.append('file', file)
  return request<DocumentItem>('/api/documents', { method: 'POST', form })
}
// PATCH: an empty optional field is sent as null, which clears it on the server.
export const updateDocument = (id: string, fields: DocumentFields) =>
  request<DocumentItem>(`/api/documents/${id}`, {
    method: 'PATCH',
    json: {
      title: fields.title,
      document_date: fields.document_date,
      facility: fields.facility.trim() || null,
      doctor: fields.doctor.trim() || null,
      notes: fields.notes.trim() || null,
    },
  })
// Downloads are a plain link: the browser sends the cookie and saves the attachment.
export const downloadUrl = (id: string) => `/api/documents/${id}/download`
// Same file, but shown in the browser's PDF viewer instead of being saved.
export const viewUrl = (id: string) => `/api/documents/${id}/view`

// ---- treatments ----
export const listTreatments = (status: TreatmentStatus | '', search: string, on: string) => {
  const params = new URLSearchParams()
  if (status) params.set('status', status)
  if (search) params.set('q', search)
  if (on) params.set('on', on)
  return request<Treatment[]>(`/api/treatments?${params}`)
}

// Blank optional fields become null; an empty end date means "still ongoing".
const treatmentBody = (f: TreatmentFields) => ({
  name: f.name,
  start_date: f.start_date,
  end_date: f.end_date || null,
  reason: f.reason.trim() || null,
  dose: f.dose.trim() || null,
  doctor: f.doctor.trim() || null,
  facility: f.facility.trim() || null,
  notes: f.notes.trim() || null,
  had_side_effects: f.had_side_effects,
})
export const createTreatment = (fields: TreatmentFields) =>
  request<Treatment>('/api/treatments', { method: 'POST', json: treatmentBody(fields) })
export const updateTreatment = (id: string, fields: TreatmentFields) =>
  request<Treatment>(`/api/treatments/${id}`, { method: 'PATCH', json: treatmentBody(fields) })
export const addPrescription = (id: string, file: File) => {
  const form = new FormData()
  form.append('file', file)
  return request<Treatment>(`/api/treatments/${id}/files`, { method: 'POST', form })
}
export const removePrescription = (id: string, fileId: string) =>
  request<void>(`/api/treatments/${id}/files/${fileId}`, { method: 'DELETE' })
export const prescriptionUrl = (id: string, fileId: string) =>
  `/api/treatments/${id}/files/${fileId}/download`
export const prescriptionViewUrl = (id: string, fileId: string) =>
  `/api/treatments/${id}/files/${fileId}/view`

/** Upload several prescription files, one request each. Returns a message per file that failed. */
export async function addPrescriptions(id: string, files: File[]): Promise<string[]> {
  const failures: string[] = []
  for (const file of files) {
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      failures.push(`${file.name}: sunt acceptate doar fișiere PDF`)
      continue
    }
    try {
      await addPrescription(id, file)
    } catch (err) {
      failures.push(`${file.name}: ${err instanceof ApiError ? err.message : 'încărcarea a eșuat'}`)
    }
  }
  return failures
}

// ---- personal assistant ----

export const getAssistantMode = () => request<{ mode: 'local' | 'online' }>('/api/assistant/mode')

/**
 * Ask the assistant. The answer arrives as a stream of lines (one JSON object each), so
 * `onEvent` is called as the text is produced instead of after the whole answer.
 */
export async function streamChat(
  messages: ChatTurn[],
  onEvent: (event: ChatEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (csrfToken) headers['X-CSRF-Token'] = csrfToken
  const res = await fetch('/api/assistant/chat', {
    method: 'POST',
    headers,
    body: JSON.stringify({ messages }),
    signal,
  })
  if (!res.ok) {
    const data: unknown = await res.json().catch(() => null)
    if (res.status === 401 && csrfToken) onSessionExpired()
    throw new ApiError(res.status, errorMessage(data, res.status))
  }
  if (!res.body) throw new ApiError(res.status, 'Browserul nu a putut citi răspunsul')

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    buffer += decoder.decode(value, { stream: !done })
    const lines = buffer.split('\n')
    buffer = done ? '' : (lines.pop() ?? '') // keep the unfinished last line for the next chunk
    for (const line of lines) if (line.trim()) onEvent(JSON.parse(line) as ChatEvent)
    if (done) return
  }
}
