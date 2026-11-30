<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import LanguageSelect from '@/shared/components/LanguageSelect.vue'
import UnitsToggle from '@/shared/components/UnitsToggle.vue'
import { useUnits } from '@/shared/composables/useUnits'
import { dateLocale } from '@/shared/i18n'

import { useAuthStore } from '@/features/auth/store'

// Only reachable when logged in (`meta.requiresAuth`, checked by the router guard).
const { t, locale } = useI18n()
const router = useRouter()
const auth = useAuthStore()
// The same shared values as the header and the search page; the sync saves every change.
const units = useUnits()

const memberSince = computed(() => {
  const created = auth.user?.created_at
  if (!created) return ''
  return new Intl.DateTimeFormat(dateLocale(locale.value), { dateStyle: 'long' }).format(
    new Date(created),
  )
})

async function logout(): Promise<void> {
  await auth.logout()
  await router.push('/')
}
</script>

<template>
  <section v-if="auth.user" class="card account">
    <h1>{{ t('auth.accountTitle') }}</h1>
    <p>{{ t('auth.signedInAs', { email: auth.user.email }) }}</p>
    <p class="muted">{{ t('auth.memberSince', { date: memberSince }) }}</p>

    <h2>{{ t('auth.preferences') }}</h2>
    <p class="muted hint">{{ t('auth.preferencesHint') }}</p>
    <dl class="preferences">
      <dt>{{ t('units.label') }}</dt>
      <dd><UnitsToggle v-model="units" /></dd>
      <dt>{{ t('app.language') }}</dt>
      <dd><LanguageSelect /></dd>
    </dl>

    <button type="button" class="logout" @click="logout">{{ t('auth.logout') }}</button>
  </section>
</template>

<style scoped>
.account {
  max-width: 520px;
  margin: 24px auto 0;
}

h1 {
  margin: 0 0 12px;
  font-size: 1.4rem;
}

h2 {
  margin: 24px 0 4px;
  font-size: 1.1rem;
}

.hint {
  margin: 0 0 12px;
  font-size: 0.9rem;
}

.preferences {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 12px 16px;
  align-items: center;
  margin: 0 0 24px;
}

.preferences dt {
  font-weight: 600;
}

.preferences dd {
  margin: 0;
}

.logout {
  padding: 10px 16px;
  font: inherit;
  font-weight: 600;
  color: var(--text);
  background: var(--surface-muted);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  cursor: pointer;
}
</style>
