import { http } from './request'
import type { TokenOut, UserOut } from '@/types/api'

export interface LoginPayload {
  username: string
  password: string
}

export interface RegisterPayload {
  username: string
  password: string
  email?: string
  full_name?: string
}

export function login(payload: LoginPayload) {
  return http.post<TokenOut>('/auth/login', payload)
}

export function register(payload: RegisterPayload) {
  return http.post<UserOut>('/auth/register', payload)
}

export function logout() {
  return http.post<{ message: string }>('/auth/logout')
}

export function me() {
  return http.get<UserOut>('/auth/me')
}
