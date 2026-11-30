<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { useAuthStore } from '@/features/auth/store'

/**
 * The header's account part. Guests: a "Log in" button. Logged in: an avatar (the email's
 * first letter) that opens a small menu with the email, Account and Log out.
 */
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const open = ref(false)
const root = ref<HTMLElement | null>(null)
const toggle = ref<HTMLButtonElement | null>(null)
const menu = ref<HTMLElement | null>(null)

const initial = computed(() => auth.user?.email.charAt(0).toUpperCase() ?? '')

// Back to this page after logging in; not from the login and register pages themselves.
const loginLink = computed(() => {
  const onAuthPage = route.name === 'login' || route.name === 'register'
  return { name: 'login', query: onAuthPage ? route.query : { next: route.fullPath } }
})

function items(): HTMLElement[] {
  return Array.from(menu.value?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])
}

async function openMenu(): Promise<void> {
  open.value = true
  await nextTick()
  items()[0]?.focus()
}

function closeMenu({ returnFocus = false } = {}): void {
  if (!open.value) return
  open.value = false
  if (returnFocus) toggle.value?.focus()
}

function onToggle(): void {
  if (open.value) closeMenu()
  else void openMenu()
}

/** Keyboard use as in any menu: arrows move, Esc closes, Tab leaves it. */
function onMenuKeydown(event: KeyboardEvent): void {
  const all = items()
  const current = all.indexOf(document.activeElement as HTMLElement)
  if (event.key === 'Escape') {
    event.preventDefault()
    closeMenu({ returnFocus: true })
  } else if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    const step = event.key === 'ArrowDown' ? 1 : -1
    all[(current + step + all.length) % all.length]?.focus()
  } else if (event.key === 'Tab') {
    closeMenu()
  }
}

function onDocumentPointerDown(event: Event): void {
  if (open.value && !root.value?.contains(event.target as Node)) closeMenu()
}

async function logout(): Promise<void> {
  closeMenu()
  await auth.logout()
  // A page that needs a login cannot stay open without one.
  if (route.meta.requiresAuth) await router.push('/')
}

// Following a link (Account) or any other navigation closes the menu.
watch(
  () => route.fullPath,
  () => closeMenu(),
)

onMounted(() => {
  void auth.ensureLoaded()
  document.addEventListener('pointerdown', onDocumentPointerDown)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', onDocumentPointerDown))
</script>

<template>
  <!-- Nothing until the first /me answers, so a logged-in user never sees "Log in" flash. -->
  <div v-if="auth.ready" ref="root" class="user-menu">
    <div v-if="auth.user" class="account-menu" @keydown="onMenuKeydown">
      <button
        ref="toggle"
        type="button"
        class="avatar-button"
        aria-haspopup="menu"
        :aria-expanded="open"
        aria-controls="account-menu"
        :aria-label="t('auth.menuFor', { email: auth.user.email })"
        :title="auth.user.email"
        @click="onToggle"
      >
        <span class="avatar" aria-hidden="true">{{ initial }}</span>
        <span class="caret" aria-hidden="true">▾</span>
      </button>

      <div v-if="open" id="account-menu" ref="menu" class="menu" role="menu">
        <p class="email" :title="auth.user.email">{{ auth.user.email }}</p>
        <RouterLink :to="{ name: 'account' }" role="menuitem" class="item">
          <span class="icon" aria-hidden="true">👤</span> {{ t('auth.account') }}
        </RouterLink>
        <button type="button" role="menuitem" class="item" @click="logout">
          <span class="icon" aria-hidden="true">↪</span> {{ t('auth.logout') }}
        </button>
      </div>
    </div>

    <RouterLink v-else :to="loginLink" class="login-button">{{ t('auth.login') }}</RouterLink>
  </div>
</template>

<style scoped>
.user-menu,
.account-menu {
  position: relative;
  display: inline-flex;
}

/* Guest: an outlined button, the same shape as the language picker next to it. */
.login-button {
  padding: 6px 14px;
  font-size: 0.9rem;
  font-weight: 600;
  color: var(--text);
  text-decoration: none;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
}

.login-button:hover {
  border-color: var(--accent);
}

.avatar-button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px 3px 3px;
  font: inherit;
  color: var(--text);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 999px;
  cursor: pointer;
}

.avatar-button:hover,
.avatar-button[aria-expanded='true'] {
  border-color: var(--accent);
}

.avatar {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  font-size: 0.85rem;
  font-weight: 700;
  color: var(--on-accent);
  background: var(--accent);
  border-radius: 50%;
}

.caret {
  font-size: 0.75rem;
  color: var(--text-muted);
}

.login-button:focus-visible,
.avatar-button:focus-visible,
.item:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 1px;
}

.menu {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  z-index: 10;
  min-width: 220px;
  max-width: min(320px, 100vw - 32px);
  padding: 6px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: var(--shadow);
}

.email {
  margin: 0 0 6px;
  padding: 6px 10px 10px;
  overflow: hidden;
  font-size: 0.85rem;
  color: var(--text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
  border-bottom: 1px solid var(--border);
}

.item {
  display: flex;
  gap: 8px;
  align-items: center;
  width: 100%;
  padding: 8px 10px;
  font: inherit;
  font-size: 0.95rem;
  color: var(--text);
  text-align: left;
  text-decoration: none;
  background: transparent;
  border: none;
  border-radius: calc(var(--radius) - 4px);
  cursor: pointer;
}

/* One width for all icons, so the labels line up whatever the emoji's own width. */
.icon {
  flex: none;
  width: 1.4em;
  text-align: center;
}

.item:hover,
.item:focus-visible {
  background: var(--surface-muted);
}
</style>
