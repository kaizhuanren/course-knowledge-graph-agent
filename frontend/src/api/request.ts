import axios, { type AxiosError, type AxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'

const baseURL = (import.meta.env.VITE_API_BASE || '') + '/api'
const client = axios.create({
  baseURL,
  timeout: 60000,
})

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

interface ApiErrorBody {
  error?: { code?: string; message?: string }
  detail?: string | { code?: string; message?: string }
}

client.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const status = error.response?.status
    const body = error.response?.data
    const message =
      body?.error?.message ||
      (typeof body?.detail === 'string' ? body.detail : body?.detail?.message) ||
      error.message ||
      '请求失败'

    if (status === 401) {
      ElMessage.warning('登录已过期，请重新登录')
      localStorage.removeItem('access_token')
      localStorage.removeItem('current_user')
      if (!location.pathname.startsWith('/login')) {
        const redirect = encodeURIComponent(location.pathname + location.search)
        location.replace(`/login?redirect=${redirect}`)
      }
    } else if (status && status >= 400) {
      ElMessage.error(message)
    }
    return Promise.reject(error)
  },
)

type HttpClient = {
  get<T>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  put<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  patch<T>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  delete<T>(url: string, config?: AxiosRequestConfig): Promise<T>
}

export const http: HttpClient = {
  get: <T>(url: string, config?: AxiosRequestConfig) => client.get<T>(url, config).then((response) => response.data),
  post: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) => client.post<T>(url, data, config).then((response) => response.data),
  put: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) => client.put<T>(url, data, config).then((response) => response.data),
  patch: <T>(url: string, data?: unknown, config?: AxiosRequestConfig) => client.patch<T>(url, data, config).then((response) => response.data),
  delete: <T>(url: string, config?: AxiosRequestConfig) => client.delete<T>(url, config).then((response) => response.data),
}

export function apiErrorMessage(err: unknown, fallback = '操作失败'): string {
  const ax = err as AxiosError<ApiErrorBody>
  return (
    ax?.response?.data?.error?.message ||
    (typeof ax?.response?.data?.detail === 'string' ? ax.response.data.detail : '') ||
    ax?.message ||
    fallback
  )
}
