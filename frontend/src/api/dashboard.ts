import { http } from './request'
import type { DashboardOut } from '@/types/api'

export function getDashboard() {
  return http.get<DashboardOut>('/dashboard')
}
