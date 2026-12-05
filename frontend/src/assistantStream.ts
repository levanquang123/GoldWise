import { api, ApiError, apiUrl } from './api'

export async function streamAssistant<T>(
  accountId: string, messages: string[], signal: AbortSignal, progress: (phase: string) => void,
  conversation?: { id: string; turns: number },
): Promise<T> {
  const options = { session: true, accountId, method: 'POST', body: {
    messages, ...(conversation && { conversation_id: conversation.id, expected_turns: conversation.turns }),
  }, signal }
  const response = await fetch(apiUrl('/trade-assistant/stream'), {
    method: 'POST', credentials: 'include', signal, cache: 'no-store',
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', 'X-GoldWise-Account': accountId },
    body: JSON.stringify(options.body),
  })
  if (response.status === 404 && !conversation) return api<T>('/trade-assistant', options)
  if (!response.ok) {
    const detail = await response.json().catch(() => null)
    throw new ApiError(response.status, typeof detail?.detail === 'string' ? detail.detail : 'Trợ lý chưa phản hồi được.')
  }
  if (!response.body || !response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new Error('Invalid reply stream')
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      if (done) throw new Error('Reply stream closed without an answer')
      buffer += value
      let boundary: number
      while ((boundary = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, boundary).split('\n')
        buffer = buffer.slice(boundary + 2)
        const event = frame.find(line => line.startsWith('event: '))?.slice(7)
        const json = frame.find(line => line.startsWith('data: '))?.slice(6)
        if (!json) continue
        const data = JSON.parse(json)
        if (event === 'error') throw new ApiError(data.status, typeof data.detail === 'string' ? data.detail : 'Trợ lý chưa phản hồi được.')
        if (event === 'reply') return data as T
        if (event === 'progress' && typeof data.phase === 'string') progress(data.phase)
      }
      if (buffer.length > 128_000) throw new Error('Reply frame too large')
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
