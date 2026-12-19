import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  ApiError,
  getMe,
  listDocuments,
  login,
  setCsrfToken,
  setSessionExpiredHandler,
  streamChat,
  updateDocument,
  uploadDocument,
} from './api'
import { EMPTY_FIELDS } from './types'

const fetchMock = vi.fn()
const expired = vi.fn()

function reply(status: number, body?: unknown): Response {
  return status === 204 ? new Response(null, { status }) : new Response(JSON.stringify(body), { status })
}
// Headers and body of the most recent fetch call.
function lastCall() {
  const [url, init] = fetchMock.mock.calls.at(-1)!
  return { url: url as string, init: init as RequestInit & { headers: Record<string, string> } }
}

beforeEach(() => {
  fetchMock.mockReset()
  expired.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  setCsrfToken('')
  setSessionExpiredHandler(expired)
})
afterEach(() => vi.unstubAllGlobals())

describe('CSRF header', () => {
  it('is not sent on reads', async () => {
    setCsrfToken('tok')
    fetchMock.mockResolvedValue(reply(200, []))
    await listDocuments('lab_test', '')
    expect(lastCall().init.headers['X-CSRF-Token']).toBeUndefined()
  })

  it('is sent on writes once we have a token', async () => {
    setCsrfToken('tok')
    fetchMock.mockResolvedValue(reply(200, {}))
    await updateDocument('id1', { ...EMPTY_FIELDS, title: 't', document_date: '2026-01-01' })
    expect(lastCall().init.headers['X-CSRF-Token']).toBe('tok')
  })
})

describe('errors', () => {
  it('uses the text from a FastAPI {detail: "..."} error', async () => {
    fetchMock.mockResolvedValue(reply(401, { detail: 'Invalid email or password' }))
    await expect(login('a@x.io', 'x')).rejects.toMatchObject({
      status: 401,
      message: 'Invalid email or password',
    })
  })

  it('shows the first validation message without the "Value error, " prefix', async () => {
    fetchMock.mockResolvedValue(reply(422, { detail: [{ msg: 'Value error, Password must contain a digit' }] }))
    await expect(login('a@x.io', 'x')).rejects.toThrow('Password must contain a digit')
  })

  it('falls back to a generic message when the body is not JSON', async () => {
    fetchMock.mockResolvedValue(new Response('<html>oops</html>', { status: 502 }))
    await expect(getMe()).rejects.toBeInstanceOf(ApiError)
    await expect(getMe()).rejects.toThrow('Cererea a eșuat (502)')
  })
})

describe('session expiry (401)', () => {
  it('calls the logged-out handler when we thought we were logged in', async () => {
    setCsrfToken('tok')
    fetchMock.mockResolvedValue(reply(401, { detail: 'Not authenticated' }))
    await expect(listDocuments('lab_test', '')).rejects.toThrow()
    expect(expired).toHaveBeenCalledTimes(1)
  })

  it('does nothing when we were not logged in (e.g. a wrong password)', async () => {
    fetchMock.mockResolvedValue(reply(401, { detail: 'Invalid email or password' }))
    await expect(login('a@x.io', 'x')).rejects.toThrow()
    expect(expired).not.toHaveBeenCalled()
  })

  it('ignores a 401 from the Google endpoints (bad Google token, not a logout)', async () => {
    setCsrfToken('tok')
    fetchMock.mockResolvedValue(reply(401, { detail: 'Invalid Google token' }))
    const { googleLink } = await import('./api')
    await expect(googleLink('bad')).rejects.toThrow('Invalid Google token')
    expect(expired).not.toHaveBeenCalled()
  })
})

describe('requests', () => {
  it('returns undefined for 204 No Content', async () => {
    fetchMock.mockResolvedValue(reply(204))
    const { logout } = await import('./api')
    await expect(logout()).resolves.toBeUndefined()
  })

  it('adds the search text to the list URL only when there is some', async () => {
    fetchMock.mockResolvedValue(reply(200, []))
    await listDocuments('imaging', '')
    expect(lastCall().url).toBe('/api/documents?category=imaging')
    await listDocuments('imaging', 'knee mri')
    expect(lastCall().url).toBe('/api/documents?category=imaging&q=knee+mri')
  })

  it('uploads multipart form data and lets the browser set the Content-Type', async () => {
    fetchMock.mockResolvedValue(reply(200, {}))
    const file = new File(['%PDF-'], 'scan.pdf', { type: 'application/pdf' })
    await uploadDocument('imaging', { ...EMPTY_FIELDS, title: 'Knee', document_date: '2026-03-05' }, file)
    const { init } = lastCall()
    expect(init.body).toBeInstanceOf(FormData)
    const form = init.body as FormData
    expect(form.get('category')).toBe('imaging')
    expect(form.get('title')).toBe('Knee')
    expect(form.get('document_date')).toBe('2026-03-05')
    expect((form.get('file') as File).name).toBe('scan.pdf')
    expect(init.headers['Content-Type']).toBeUndefined() // must carry the multipart boundary
  })

  it('sends blank optional fields as null when editing, so the server clears them', async () => {
    fetchMock.mockResolvedValue(reply(200, {}))
    await updateDocument('id1', {
      title: 'T',
      document_date: '2026-01-01',
      facility: '  ',
      doctor: 'Dr. X',
      notes: '',
    })
    expect(JSON.parse(lastCall().init.body as string)).toEqual({
      title: 'T',
      document_date: '2026-01-01',
      facility: null,
      doctor: 'Dr. X',
      notes: null,
    })
  })

  describe('streamChat', () => {
    // A streamed body that arrives in the given pieces (a piece can end in the middle of a line).
    function streamed(...pieces: string[]): Response {
      const enc = new TextEncoder()
      return new Response(
        new ReadableStream({
          start(controller) {
            for (const p of pieces) controller.enqueue(enc.encode(p))
            controller.close()
          },
        }),
      )
    }
    const turns = [{ role: 'user' as const, content: 'TGO?' }]

    it('delivers events as they arrive, even when a line is split across chunks', async () => {
      setCsrfToken('tok')
      fetchMock.mockResolvedValue(
        streamed('{"type":"status","text":"Caut…"}\n{"type":"to', 'ken","text":"25 U/L"}\n{"type":"done"}\n'),
      )
      const events: unknown[] = []
      await streamChat(turns, (e) => events.push(e))
      expect(events).toEqual([
        { type: 'status', text: 'Caut…' },
        { type: 'token', text: '25 U/L' },
        { type: 'done' },
      ])
      const { url, init } = lastCall()
      expect(url).toBe('/api/assistant/chat')
      expect(init.headers['X-CSRF-Token']).toBe('tok')
      expect(JSON.parse(init.body as string)).toEqual({ messages: turns })
    })

    it('turns an HTTP error into an ApiError and reports an expired session', async () => {
      setCsrfToken('tok')
      fetchMock.mockResolvedValue(reply(401, { detail: 'Not authenticated' }))
      await expect(streamChat(turns, vi.fn())).rejects.toMatchObject({ status: 401, message: 'Not authenticated' })
      expect(expired).toHaveBeenCalledTimes(1)
    })
  })
})
