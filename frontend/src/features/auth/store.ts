import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as api from '@/shared/api/client'
import type { Credentials, Preferences, User } from '@/shared/api/client'

/**
 * Who is logged in, for the whole app: the header, the pages and the router guard read it.
 *
 * The login itself is an httpOnly cookie the page cannot read, so the store asks the API
 * (`GET /me`) once when the app starts and keeps the answer.
 */
export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  /** True once the first `GET /me` has answered: before that, "guest" is not known yet. */
  const ready = ref(false)
  const isLoggedIn = computed(() => user.value !== null)

  let loading: Promise<void> | null = null

  /** Asks the API who is logged in, once; later calls wait for the same answer. */
  function ensureLoaded(): Promise<void> {
    loading ??= api
      .getMe()
      .then((me) => {
        user.value = me
      })
      .catch(() => {
        // Server unreachable: treat the visitor as a guest; the pages show their own errors.
        user.value = null
      })
      .finally(() => {
        ready.value = true
      })
    return loading
  }

  async function login(credentials: Credentials): Promise<void> {
    user.value = await api.login(credentials)
  }

  async function register(credentials: Credentials): Promise<void> {
    user.value = await api.register(credentials)
  }

  async function logout(): Promise<void> {
    await api.logout()
    user.value = null
  }

  /** Saves preference changes to the account and keeps the user's copy up to date. */
  async function savePreferences(changes: Preferences): Promise<void> {
    const saved = await api.updatePreferences(changes)
    if (user.value) user.value = { ...user.value, preferences: saved }
  }

  /** The login ended on the server side (expired): forget the user without calling the API. */
  function forget(): void {
    user.value = null
  }

  return { user, ready, isLoggedIn, ensureLoaded, login, register, logout, savePreferences, forget }
})
