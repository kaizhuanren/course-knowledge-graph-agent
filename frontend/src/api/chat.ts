export interface ChatMessage {
  role: 'system' | 'user' | 'assistant'
  content: string
}

export interface ChatRequest {
  messages: ChatMessage[]
  model_config_id?: number | null
  course_id?: number | null
  embedding_config_id?: number | null
  use_rag: boolean
  top_k: number
}

export interface ChatSource {
  chunk_id: number
  document_id: number
  page_number?: number | null
  slide_number?: number | null
  chapter_title?: string | null
  quote: string
  score?: number | null
}

export async function streamChat(
  payload: ChatRequest,
  onEvent: (event: string, data: Record<string, unknown>) => void,
  signal?: AbortSignal,
) {
  const base = import.meta.env.VITE_API_BASE || window.location.origin
  const url = new URL('/api/chat/stream', base)
  const token = localStorage.getItem('access_token') || ''
  const response = await fetch(url, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    },
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    let message = '模型调用失败'
    try {
      const body = await response.json()
      message = body?.detail || body?.error?.message || message
    } catch {
      message = response.statusText || message
    }
    throw new Error(message)
  }
  if (!response.body) throw new Error('浏览器不支持流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let eventName = 'message'

  const dispatch = (block: string) => {
    let data = ''
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) eventName = line.slice(6).trim()
      if (line.startsWith('data:')) data += line.slice(5).trim()
    }
    if (!data) return
    try {
      onEvent(eventName, JSON.parse(data) as Record<string, unknown>)
    } finally {
      eventName = 'message'
    }
  }

  while (true) {
    const { value, done } = await reader.read()
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() || ''
    for (const block of blocks) dispatch(block)
    if (done) break
  }
  if (buffer.trim()) dispatch(buffer)
}
