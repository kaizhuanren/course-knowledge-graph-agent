import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import * as authApi from '@/api/auth'
import type { Role, UserOut } from '@/types/api'

const TOKEN_KEY = 'access_token'
const USER_KEY = 'current_user'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref<UserOut | null>(loadUser())

  function loadUser(): UserOut | null {
    try {
      const raw = localStorage.getItem(USER_KEY)
      return raw ? (JSON.parse(raw) as UserOut) : null
    } catch {
      return null
    }
  }

  function persist() {
    if (token.value) localStorage.setItem(TOKEN_KEY, token.value)
    else localStorage.removeItem(TOKEN_KEY)
    if (user.value) localStorage.setItem(USER_KEY, JSON.stringify(user.value))
    else localStorage.removeItem(USER_KEY)
  }

  async function login(payload: authApi.LoginPayload) {
    const data = await authApi.login(payload)
    token.value = data.access_token
    user.value = data.user
    persist()
    return data
  }

  async function register(payload: authApi.RegisterPayload) {
    await authApi.register(payload)
    return login({ username: payload.username, password: payload.password })
  }

  async function fetchProfile() {
    if (!token.value) return null
    const data = await authApi.me()
    user.value = data
    persist()
    return data
  }

  function logout() {
    token.value = ''
    user.value = null
    persist()
  }

  const isLoggedIn = computed(() => Boolean(token.value))
  const role = computed<Role | null>(() => user.value?.role ?? null)
  const isAdmin = computed(() => role.value === 'admin')

  return { token, user, isLoggedIn, role, isAdmin, login, register, logout, fetchProfile }
})
