import { watch } from 'vue'

import { useAuthStore } from '@/features/auth/store'
import type { Preferences } from '@/shared/api/client'
import { useUnits } from '@/shared/composables/useUnits'
import { useLanguage } from '@/shared/i18n'

/**
 * Keeps units and language in step with the account (call once, in the app shell).
 *
 * Guests: the choices stay in this browser only (localStorage), as before. When someone logs
 * in, or the page opens already logged in, the saved choices win; a choice the account has
 * never made is taken from this browser and saved, so nothing jumps back to a default. While
 * logged in, every change is saved to the account, so it follows the user to other devices.
 * Logging out keeps the last values in the browser.
 */
export function usePreferenceSync(): void {
  const auth = useAuthStore()
  const units = useUnits()
  const language = useLanguage()

  async function save(changes: Preferences): Promise<void> {
    try {
      await auth.savePreferences(changes)
    } catch {
      // The choice still applies in this browser. An expired login (401) has already logged
      // the user out through the API client's handler; anything else is retried next change.
    }
  }

  // The user's id changes on login, registration and the first /me, never on a preference save.
  watch(
    () => auth.user?.id,
    async (id) => {
      const saved = auth.user?.preferences
      if (!id || !saved) return
      const missing: Preferences = {}
      if (saved.units) units.value = saved.units
      else missing.units = units.value
      if (saved.language) language.value = saved.language
      else missing.language = language.value
      if (Object.keys(missing).length > 0) await save(missing)
    },
    { immediate: true },
  )

  // Changes made while logged in. Applying a saved value above also lands here, but then it
  // equals the account's copy and nothing is sent.
  watch(units, (value) => {
    if (auth.user && auth.user.preferences.units !== value) void save({ units: value })
  })
  watch(language, (value) => {
    if (auth.user && auth.user.preferences.language !== value) void save({ language: value })
  })
}
