import { http } from './request'
import type { AuditLogOut, CallLogOut } from '@/types/api'

export function auditLogs() {
  return http.get<AuditLogOut[]>('/audit-logs')
}

export function callLogs() {
  return http.get<CallLogOut[]>('/call-logs')
}
