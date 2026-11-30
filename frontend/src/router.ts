import type { Pinia } from 'pinia'
import { createRouter, createWebHistory, type RouterHistory } from 'vue-router'

import AccountPage from '@/features/auth/pages/AccountPage.vue'
import AuthPage from '@/features/auth/pages/AuthPage.vue'
import { safeNext } from '@/features/auth/next'
import { useAuthStore } from '@/features/auth/store'
import PlacesPage from '@/features/weather/pages/PlacesPage.vue'
import SearchPage from '@/features/weather/pages/SearchPage.vue'
import { onUnauthorized } from '@/shared/api/client'

declare module 'vue-router' {
  interface RouteMeta {
    /** Guests are sent to /login?next=<this page>. */
    requiresAuth?: boolean
    /** Logged-in users are sent on to `next` (or the start page): no second login. */
    guestOnly?: boolean
  }
}

/** `pinia`: the store the guard reads; passed in, because the first navigation can run before
 * the app has installed its plugins (tests push a route before mounting). */
export function createAppRouter(pinia: Pinia, history: RouterHistory = createWebHistory()) {
  const router = createRouter({
    history,
    routes: [
      { path: '/', name: 'search', component: SearchPage },
      // Every place matching a name (/places?q=Odessa), to pick the one that was meant.
      { path: '/places', name: 'places', component: PlacesPage },
      {
        path: '/login',
        name: 'login',
        component: AuthPage,
        props: { mode: 'login' },
        meta: { guestOnly: true },
      },
      {
        path: '/register',
        name: 'register',
        component: AuthPage,
        props: { mode: 'register' },
        meta: { guestOnly: true },
      },
      { path: '/account', name: 'account', component: AccountPage, meta: { requiresAuth: true } },
      // Unknown paths go back to the search page instead of a blank screen.
      { path: '/:pathMatch(.*)*', redirect: '/' },
    ],
  })

  router.beforeEach(async (to) => {
    const auth = useAuthStore(pinia)
    if (!to.meta.requiresAuth && !to.meta.guestOnly) {
      // Public pages open at once; the header shows the user when /me answers.
      void auth.ensureLoaded()
      return true
    }
    await auth.ensureLoaded()
    if (to.meta.requiresAuth && !auth.isLoggedIn) {
      return { name: 'login', query: { next: to.fullPath } }
    }
    if (to.meta.guestOnly && auth.isLoggedIn) return safeNext(to.query.next)
    return true
  })

  // The API answered 401 to a call that needs a login: it expired, or ended elsewhere.
  onUnauthorized(() => {
    useAuthStore(pinia).forget()
    const current = router.currentRoute.value
    // Public pages keep working for guests; a page that needs the login asks for it again.
    if (current.meta.requiresAuth) {
      void router.push({ name: 'login', query: { next: current.fullPath } })
    }
  })

  return router
}
