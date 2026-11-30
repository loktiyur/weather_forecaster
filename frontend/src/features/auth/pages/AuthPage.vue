<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/shared/api/client'

import { safeNext } from '@/features/auth/next'
import { useAuthStore } from '@/features/auth/store'

/** One form for both: logging in and creating an account differ only in texts and the call. */
const props = defineProps<{ mode: 'login' | 'register' }>()
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const email = ref('')
const password = ref('') // never trimmed: the password is used exactly as typed
const submitting = ref(false)
const error = ref<ApiError | null>(null)

const isRegister = computed(() => props.mode === 'register')
const canSubmit = computed(() => email.value.trim() !== '' && password.value !== '')

async function submit(): Promise<void> {
  if (!canSubmit.value || submitting.value) return
  submitting.value = true
  error.value = null
  const credentials = { email: email.value.trim(), password: password.value }
  try {
    await (isRegister.value ? auth.register(credentials) : auth.login(credentials))
    await router.replace(safeNext(route.query.next))
  } catch (caught) {
    error.value = caught instanceof ApiError ? caught : new ApiError(0, 'UNKNOWN', String(caught))
  } finally {
    submitting.value = false
  }
}

/** Text per backend error code, in the interface language (the API's messages are English). */
const message = computed(() => {
  const failed = error.value
  if (!failed) return ''
  switch (failed.code) {
    case 'UNAUTHORIZED':
      return t('auth.errors.wrongCredentials')
    case 'CONFLICT':
      return t('auth.errors.emailTaken')
    case 'VALIDATION_ERROR':
      if (failed.fields.includes('email')) return t('auth.errors.invalidEmail')
      return isRegister.value
        ? t('auth.errors.passwordTooShort')
        : t('auth.errors.passwordRequired')
    case 'NETWORK_ERROR':
      return t('errors.network')
    default:
      return t('errors.unknown')
  }
})
</script>

<template>
  <section class="card auth">
    <h1>{{ isRegister ? t('auth.registerTitle') : t('auth.loginTitle') }}</h1>

    <form novalidate @submit.prevent="submit">
      <label for="email">{{ t('auth.email') }}</label>
      <input
        id="email"
        v-model="email"
        type="email"
        name="email"
        autocomplete="username"
        maxlength="254"
        required
      />

      <label for="password">{{ t('auth.password') }}</label>
      <input
        id="password"
        v-model="password"
        type="password"
        name="password"
        :autocomplete="isRegister ? 'new-password' : 'current-password'"
        maxlength="128"
        required
        :aria-describedby="isRegister ? 'password-rules' : undefined"
      />
      <p v-if="isRegister" id="password-rules" class="hint muted">{{ t('auth.passwordRules') }}</p>

      <p v-if="error" class="error" role="alert">
        {{ message }}
        <RouterLink
          v-if="error.code === 'CONFLICT'"
          :to="{ name: 'login', query: route.query }"
          class="switch-link"
        >
          {{ t('auth.login') }}
        </RouterLink>
      </p>

      <button type="submit" :disabled="!canSubmit || submitting">
        {{ submitting ? t('auth.submitting') : isRegister ? t('auth.register') : t('auth.login') }}
      </button>
    </form>

    <p class="switch muted">
      {{ isRegister ? t('auth.haveAccount') : t('auth.noAccount') }}
      <!-- Keeps `next`, so switching between the forms still returns to the same page. -->
      <RouterLink :to="{ name: isRegister ? 'login' : 'register', query: route.query }">
        {{ isRegister ? t('auth.login') : t('auth.register') }}
      </RouterLink>
    </p>
  </section>
</template>

<style scoped>
.auth {
  max-width: 420px;
  margin: 24px auto 0;
}

h1 {
  margin: 0 0 16px;
  font-size: 1.4rem;
}

form {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

label {
  margin-top: 8px;
  font-weight: 600;
}

input {
  padding: 12px 14px;
  font: inherit;
  color: var(--text);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.hint {
  margin: 0;
  font-size: 0.85rem;
}

.error {
  margin: 8px 0 0;
  padding: 10px 12px;
  color: var(--danger-text);
  background: var(--danger-bg);
  border: 1px solid var(--danger-border);
  border-radius: var(--radius);
}

.switch-link {
  margin-left: 4px;
  font-weight: 600;
  color: inherit;
}

button {
  margin-top: 14px;
  padding: 12px 18px;
  font: inherit;
  font-weight: 600;
  color: var(--on-accent);
  background: var(--accent);
  border: none;
  border-radius: var(--radius);
  cursor: pointer;
}

button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.switch {
  margin: 16px 0 0;
}
</style>
