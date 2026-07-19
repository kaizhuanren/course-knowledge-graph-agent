import { http } from './request'
import type { AdminUserCreate, AdminUserUpdate, UserOut } from '@/types/api'

export function listUsers(params: { keyword?: string; role?: string; is_active?: boolean } = {}) {
  return http.get<UserOut[]>('/users', { params })
}

export function createUser(payload: AdminUserCreate) {
  return http.post<UserOut>('/users', payload)
}

export function updateUser(id: number, payload: AdminUserUpdate) {
  return http.put<UserOut>(`/users/${id}`, payload)
}

export function activateUser(id: number) {
  return http.post<UserOut>(`/users/${id}/activate`)
}

export function deactivateUser(id: number) {
  return http.post<UserOut>(`/users/${id}/deactivate`)
}

export function resetUserPassword(id: number, newPassword: string) {
  return http.post<{ message: string }>(`/users/${id}/reset-password`, { new_password: newPassword })
}
