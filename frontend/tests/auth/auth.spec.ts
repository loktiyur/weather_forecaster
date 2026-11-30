import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, type Router } from 'vue-router'

import App from '@/App.vue'
import { useAuthStore } from '@/features/auth/store'
import * as api from '@/shared/api/client'
import { ApiError } from '@/shared/api/client'
import { createAppI18n } from '@/shared/i18n'
import { createAppRouter } from '@/router'

import { ANNA, currentWeather, forecast, PRAGUE } from '../fixtures'

vi.mock('@/shared/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/shared/api/client')>()
  return {
    ...actual,
    getMe: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    updatePreferences: vi.fn(),
    onUnauthorized: vi.fn(), // records the router's handler, so a test can run it
    getCurrentWeather: vi.fn(),
    getForecast: vi.fn(),
    searchLocations: vi.fn(),
  }
})

const getMe = vi.mocked(api.getMe)
const login = vi.mocked(api.login)
const register = vi.mocked(api.register)
const logout = vi.mocked(api.logout)

let router: Router
let pinia: ReturnType<typeof createPinia>
let mounted: VueWrapper | null = null

async function mountAt(url: string, language: api.Language = 'en'): Promise<VueWrapper> {
  pinia = createPinia()
  router = createAppRouter(pinia, createMemoryHistory())
  await router.push(url)
  // Attached to the page, so focus and clicks outside the menu behave as in a browser.
  const host = document.body.appendChild(document.createElement('div'))
  mounted = mount(App, {
    attachTo: host,
    global: { plugins: [pinia, router, createAppI18n(language)] },
  })
  await flushPromises()
  return mounted
}

/** Opens the account menu from the avatar in the header. */
async function openMenu(wrapper: VueWrapper) {
  await wrapper.get('.avatar-button').trigger('click')
  await flushPromises()
}

async function fillAndSubmit(wrapper: VueWrapper, email: string, password: string) {
  await wrapper.get('#email').setValue(email)
  await wrapper.get('#password').setValue(password)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
}

const path = () => router.currentRoute.value.fullPath

beforeEach(() => {
  getMe.mockResolvedValue(null)
  login.mockResolvedValue(ANNA)
  register.mockResolvedValue(ANNA)
  logout.mockResolvedValue()
  // A user with nothing saved gets the browser's choices saved on login (preferences sync).
  vi.mocked(api.updatePreferences).mockImplementation(async (changes) => ({
    units: null,
    language: null,
    ...changes,
  }))
  vi.mocked(api.getCurrentWeather).mockResolvedValue(currentWeather(PRAGUE))
  vi.mocked(api.getForecast).mockResolvedValue(forecast(PRAGUE, 3))
  vi.mocked(api.searchLocations).mockResolvedValue([PRAGUE])
})

afterEach(() => {
  mounted?.unmount()
  mounted = null
  document.body.innerHTML = ''
  localStorage.clear()
})

describe('header', () => {
  it('offers a guest to log in, coming back to the current page', async () => {
    const wrapper = await mountAt('/?city=Prague&country=CZ')

    const link = wrapper.get('.user-menu a')
    expect(link.text()).toBe('Log in')
    // The whole page, with both parameters, survives the trip through `next`.
    expect(router.resolve(link.attributes('href')!).query.next).toBe('/?city=Prague&country=CZ')
    expect(getMe).toHaveBeenCalledOnce()
  })

  it('shows the logged-in user as an avatar with a menu', async () => {
    getMe.mockResolvedValue(ANNA)
    const wrapper = await mountAt('/')

    const avatar = wrapper.get('.avatar-button')
    expect(avatar.text()).toContain('A') // the email's first letter
    expect(avatar.attributes('aria-label')).toBe('Account menu: anna@example.com')
    expect(avatar.attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)

    await openMenu(wrapper)

    expect(avatar.attributes('aria-expanded')).toBe('true')
    expect(wrapper.get('.menu .email').text()).toBe('anna@example.com')
    const items = wrapper.findAll('[role="menuitem"]').map((item) => item.text())
    expect(items).toEqual(['👤 Account', '↪ Log out'])
  })

  it('logs out from the menu', async () => {
    getMe.mockResolvedValue(ANNA)
    const wrapper = await mountAt('/')
    await openMenu(wrapper)

    await wrapper.get('[role="menuitem"]:last-child').trigger('click')
    await flushPromises()

    expect(logout).toHaveBeenCalledOnce()
    expect(wrapper.get('.user-menu a').text()).toBe('Log in')
    expect(path()).toBe('/') // a public page stays open
  })

  it('treats an unreachable server as a guest', async () => {
    getMe.mockRejectedValue(new ApiError(0, 'NETWORK_ERROR', 'down'))
    const wrapper = await mountAt('/')

    expect(wrapper.get('.user-menu a').text()).toBe('Log in')
  })

  it('shows the menu in the interface language', async () => {
    const wrapper = await mountAt('/', 'uk')

    expect(wrapper.get('.user-menu a').text()).toBe('Увійти')
  })
})

describe('account menu', () => {
  beforeEach(() => {
    getMe.mockResolvedValue(ANNA)
  })

  it('focuses the first item and moves with the arrow keys', async () => {
    const wrapper = await mountAt('/')
    await openMenu(wrapper)
    const [account, logoutItem] = wrapper.findAll('[role="menuitem"]').map((i) => i.element)

    expect(document.activeElement).toBe(account)
    await wrapper.get('.menu').trigger('keydown', { key: 'ArrowDown' })
    expect(document.activeElement).toBe(logoutItem)
    await wrapper.get('.menu').trigger('keydown', { key: 'ArrowDown' }) // wraps around
    expect(document.activeElement).toBe(account)
    await wrapper.get('.menu').trigger('keydown', { key: 'ArrowUp' })
    expect(document.activeElement).toBe(logoutItem)
  })

  it('closes with Escape and gives the focus back to the avatar', async () => {
    const wrapper = await mountAt('/')
    await openMenu(wrapper)

    await wrapper.get('.menu').trigger('keydown', { key: 'Escape' })

    expect(wrapper.find('[role="menu"]').exists()).toBe(false)
    expect(document.activeElement).toBe(wrapper.get('.avatar-button').element)
  })

  it('closes on a click outside, but not on a click inside', async () => {
    const wrapper = await mountAt('/')
    await openMenu(wrapper)

    wrapper.get('.menu .email').element.dispatchEvent(new Event('pointerdown', { bubbles: true }))
    await flushPromises()
    expect(wrapper.find('[role="menu"]').exists()).toBe(true)

    document.body.dispatchEvent(new Event('pointerdown', { bubbles: true }))
    await flushPromises()
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)
  })

  it('closes when the avatar is clicked again or Tab leaves it', async () => {
    const wrapper = await mountAt('/')
    await openMenu(wrapper)
    await openMenu(wrapper) // the same button toggles
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)

    await openMenu(wrapper)
    await wrapper.get('.menu').trigger('keydown', { key: 'Tab' })
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)
  })

  it('opens the account page and closes', async () => {
    const wrapper = await mountAt('/')
    await openMenu(wrapper)

    await wrapper.get('[role="menuitem"]').trigger('click')
    await flushPromises()

    expect(path()).toBe('/account')
    expect(wrapper.find('[role="menu"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Logged in as anna@example.com')
  })
})

describe('logging in', () => {
  it('logs in and returns to `next`', async () => {
    const wrapper = await mountAt('/login?next=/%3Fcity%3DPrague')

    await fillAndSubmit(wrapper, '  anna@example.com ', 'correct horse')

    expect(login).toHaveBeenCalledWith({ email: 'anna@example.com', password: 'correct horse' })
    expect(path()).toBe('/?city=Prague')
    expect(wrapper.get('.avatar-button').attributes('title')).toBe('anna@example.com')
  })

  it('never trims the password', async () => {
    const wrapper = await mountAt('/login')

    await fillAndSubmit(wrapper, 'anna@example.com', '  correct horse  ')

    expect(login).toHaveBeenCalledWith({ email: 'anna@example.com', password: '  correct horse  ' })
  })

  it('goes to the start page when `next` points to another site', async () => {
    const wrapper = await mountAt('/login?next=//evil.example')

    await fillAndSubmit(wrapper, 'anna@example.com', 'correct horse')

    expect(path()).toBe('/')
  })

  it('explains a wrong password and stays on the form', async () => {
    login.mockRejectedValue(new ApiError(401, 'UNAUTHORIZED', 'Wrong email or password.'))
    const wrapper = await mountAt('/login')

    await fillAndSubmit(wrapper, 'anna@example.com', 'wrong horse')

    expect(wrapper.get('[role="alert"]').text()).toBe('Wrong email or password.')
    expect(path()).toBe('/login')
  })

  it('cannot be submitted empty', async () => {
    const wrapper = await mountAt('/login')

    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()
    await wrapper.get('form').trigger('submit')
    expect(login).not.toHaveBeenCalled()
  })

  it('keeps `next` when switching to the register form', async () => {
    const wrapper = await mountAt('/login?next=/account')

    expect(wrapper.get('.switch a').attributes('href')).toBe('/register?next=/account')
  })
})

describe('registering', () => {
  it('creates the account, is logged in and returns to `next`', async () => {
    const wrapper = await mountAt('/register?next=/account')

    await fillAndSubmit(wrapper, 'anna@example.com', 'correct horse')

    expect(register).toHaveBeenCalledWith({ email: 'anna@example.com', password: 'correct horse' })
    expect(path()).toBe('/account')
    expect(wrapper.text()).toContain('Logged in as anna@example.com')
  })

  it('shows the password rules', async () => {
    const wrapper = await mountAt('/register')

    expect(wrapper.get('#password-rules').text()).toContain('At least 8 characters')
    expect(wrapper.get('#password').attributes('autocomplete')).toBe('new-password')
  })

  it.each([
    [new ApiError(409, 'CONFLICT', 'exists'), 'An account with this email already exists.'],
    [new ApiError(422, 'VALIDATION_ERROR', 'bad', ['email']), 'Enter a valid email address.'],
    [new ApiError(422, 'VALIDATION_ERROR', 'bad', ['password']), 'The password needs at least 8'],
    [new ApiError(0, 'NETWORK_ERROR', 'down'), 'Cannot reach the server'],
    [new ApiError(500, 'INTERNAL_ERROR', 'oops'), 'Something went wrong'],
  ])('explains %s', async (error, text) => {
    register.mockRejectedValue(error)
    const wrapper = await mountAt('/register')

    await fillAndSubmit(wrapper, 'anna@example.com', 'correct horse')

    expect(wrapper.get('[role="alert"]').text()).toContain(text)
  })

  it('links an existing email to the login form', async () => {
    register.mockRejectedValue(new ApiError(409, 'CONFLICT', 'exists'))
    const wrapper = await mountAt('/register?next=/account')

    await fillAndSubmit(wrapper, 'anna@example.com', 'correct horse')

    expect(wrapper.get('[role="alert"] a').attributes('href')).toBe('/login?next=/account')
  })
})

describe('protected pages', () => {
  it('sends a guest from /account to the login form and back after logging in', async () => {
    const wrapper = await mountAt('/account')

    expect(path()).toBe('/login?next=/account')

    await fillAndSubmit(wrapper, 'anna@example.com', 'correct horse')

    expect(path()).toBe('/account')
    expect(wrapper.text()).toContain('Member since 23 November 2026')
  })

  it('does not show the login form to a logged-in user', async () => {
    getMe.mockResolvedValue(ANNA)
    await mountAt('/login?next=/account')

    expect(path()).toBe('/account')
  })

  it('leaves /account after logging out there', async () => {
    getMe.mockResolvedValue(ANNA)
    const wrapper = await mountAt('/account')

    await wrapper.get('.account .logout').trigger('click')
    await flushPromises()

    expect(logout).toHaveBeenCalledOnce()
    expect(path()).toBe('/')
  })
})

describe('an expired login (401 from the API)', () => {
  it('asks again for the login on a protected page', async () => {
    getMe.mockResolvedValue(ANNA)
    const wrapper = await mountAt('/account')

    // What the API client does when any call answers 401.
    triggerUnauthorized()
    await flushPromises()

    expect(path()).toBe('/login?next=/account')
    expect(useAuthStore(pinia).user).toBeNull()
    expect(wrapper.get('.user-menu a').text()).toBe('Log in')
  })

  it('only forgets the user on a public page', async () => {
    getMe.mockResolvedValue(ANNA)
    await mountAt('/?city=Prague')

    triggerUnauthorized()
    await flushPromises()

    expect(path()).toBe('/?city=Prague')
    expect(useAuthStore(pinia).isLoggedIn).toBe(false)
  })
})

/** Runs the handler the app's router registered with `onUnauthorized`, as the client would. */
function triggerUnauthorized(): void {
  const handler = vi.mocked(api.onUnauthorized).mock.calls.at(-1)?.[0]
  if (!handler) throw new Error('the router did not register an unauthorized handler')
  handler()
}
