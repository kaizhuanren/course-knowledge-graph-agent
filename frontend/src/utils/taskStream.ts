import { ElMessage } from 'element-plus'

export interface TaskEventPayload {
  id: number
  event_type: string
  stage?: string | null
  message: string
  payload_json?: string
  created_at: string
}

export interface TaskStreamOptions {
  taskId: number
  token: string
  baseUrl: string
  onEvent: (event: TaskEventPayload) => void
  onError?: (err: Event) => void
  onClose?: () => void
  lastEventId?: number
}

export function createTaskStream(options: TaskStreamOptions): { close: () => void } {
  const { taskId, token, baseUrl, onEvent, onError, onClose, lastEventId } = options
  const url = new URL(`/api/agent/kg-build/${taskId}/stream`, baseUrl)
  // EventSource cannot send Authorization headers; we pass the token via query.
  // 后端需要支持通过 ?token= 解析访问令牌。
  if (token) {
    url.searchParams.set('token', token)
  }
  if (lastEventId && lastEventId > 0) {
    url.searchParams.set('last_event_id', String(lastEventId))
  }
  const source = new EventSource(url.toString(), { withCredentials: false })

  const dispatch = (e: MessageEvent) => {
    if (!e.data || e.data === 'undefined') return
    try {
      const data: TaskEventPayload = JSON.parse(e.data)
      onEvent({ ...data, id: Number(e.lastEventId) || data.id })
    } catch (err) {
      console.warn('failed to parse sse payload', err, e.data)
    }
  }

  source.onmessage = dispatch
  source.onerror = (err) => {
    onError?.(err)
    if (source.readyState === EventSource.CLOSED) {
      onClose?.()
    }
  }

  return {
    close() {
      source.close()
    },
  }
}

export function notifyStreamError(message: string) {
  ElMessage.error(message || '任务连接中断')
}
