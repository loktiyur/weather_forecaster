import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, type Router } from 'vue-router'

import App from '@/App.vue'
import * as api from '@/shared/api/client'
import { ApiError, type Preferences, type User } from '@/shared/api/client'
import { createAppI18n } from '@/shared/i18n'
import { createAppRouter } from '@/router'

import { ANNA, currentWeather, forecast, PRAGUE } from '../fixtures'

vi.mock('@/shared/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/shared/api/client')>()
  return {
    ...actual,
    getMe: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    updatePreferences: vi.fn(),
    onUnauthorized: vi.fn(),
    getCurrentWeather: vi.fn(),
    getForecast: vi.fn(),
    searchLocations: vi.fn(),
  }
})

const getMe = vi.mocked(api.getMe)
const updatePreferences = vi.mocked(api.updatePreferences)
const getCurrentWeather = vi.mocked(api.getCurrentWeather)

let router: Router
let mounted: VueWrapper | null = null

/** A user with these saved preferences (null: never chosen). */
function anna(preferences: Preferences): User {
  return { ...ANNA, preferences: { units: null, language: null, ...preferences } }
}

/** Opens the app at `url`; `browser` is what this browser remembered before (localStorage). */
async function mountAt(url: string, browser: { units?: string; language?: string } = {}) {
  if (browser.units) localStorage.setItem('weather-forecaster:units', browser.units)
  if (browser.language) localStorage.setItem('weather-forecaster:language', browser.language)
  const pinia = createPinia()
  router = createAppRouter(pinia, createMemoryHistory())
  await router.push(url)
  mounted = mount(App, { global: { plugins: [pinia, router, createAppI18n()] } })
  await flushPromises()
  return mounted
}

const activeUnits = (wrapper: VueWrapper) =>
  wrapper.get('[role="radio"][aria-checked="true"]').text()
const lastWeatherUnits = () => getCurrentWeather.mock.calls.at(-1)?.[0].units

beforeEach(() => {
  getMe.mockResolvedValue(null)
  vi.mocked(api.logout).mockResolvedValue()
  updatePreferences.mockImplementation(async (changes) => ({
    units: null,
    language: null,
    ...changes,
  }))
  getCurrentWeather.mockResolvedValue(currentWeather(PRAGUE))
  vi.mocked(api.getForecast).mockResolvedValue(forecast(PRAGUE, 3))
  vi.mocked(api.searchLocations).mockResolvedValue([PRAGUE])
})

afterEach(() => {
  mounted?.unmount()
  mounted = null
  localStorage.clear()
})

describe('guests', () => {
  it('keep their choices in the browser and save nothing', async () => {
    const wrapper = await mountAt('/?city=Prague')

    await wrapper.get('[role="radio"]:last-child').trigger('click') // °F
    await flushPromises()

    expect(lastWeatherUnits()).toBe('imperial')
    expect(localStorage.getItem('weather-forecaster:units')).toBe('imperial')
    expect(updatePreferences).not.toHaveBeenCalled()
  })
})

describe('logging in', () => {
  it('applies the saved choices over the browser’s', async () => {
    getMe.mockResolvedValue(anna({ units: 'imperial', language: 'uk' }))

    const wrapper = await mountAt('/?city=Prague', { units: 'metric', language: 'en' })

    expect(activeUnits(wrapper)).toBe('°F')
    expect(lastWeatherUnits()).toBe('imperial')
    expect(document.documentElement.lang).toBe('uk')
    expect(wrapper.find('.avatar-button').exists()).toBe(true) // logged in
    expect(updatePreferences).not.toHaveBeenCalled() // nothing new to save
  })

  it('saves the browser’s choices the account has never made', async () => {
    getMe.mockResolvedValue(anna({}))

    await mountAt('/', { units: 'imperial', language: 'cs' })

    expect(updatePreferences).toHaveBeenCalledExactlyOnceWith({ units: 'imperial', language: 'cs' })
  })

  it('saves only the missing choice', async () => {
    getMe.mockResolvedValue(anna({ units: 'metric' }))

    await mountAt('/', { units: 'imperial', language: 'ru' })

    expect(updatePreferences).toHaveBeenCalledExactlyOnceWith({ language: 'ru' })
  })

  it('applies them when logging in through the form, without saving them back', async () => {
    // The app is already running here, as in a browser where /me answers after it started:
    // applying the saved values changes units and language, and that must not echo a PATCH.
    vi.mocked(api.login).mockResolvedValue(anna({ units: 'imperial', language: 'uk' }))
    const wrapper = await mountAt('/login?next=/%3Fcity%3DPrague', {
      units: 'metric',
      language: 'en',
    })

    await wrapper.get('#email').setValue('anna@example.com')
    await wrapper.get('#password').setValue('correct horse')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(activeUnits(wrapper)).toBe('°F')
    expect(lastWeatherUnits()).toBe('imperial')
    expect(document.documentElement.lang).toBe('uk')
    expect(updatePreferences).not.toHaveBeenCalled()
  })
})

describe('while logged in', () => {
  beforeEach(() => {
    getMe.mockResolvedValue(anna({ units: 'metric', language: 'en' }))
  })

  it('saves a units change from the search page', async () => {
    const wrapper = await mountAt('/?city=Prague')

    await wrapper.get('[role="radio"]:last-child').trigger('click')
    await flushPromises()

    expect(updatePreferences).toHaveBeenCalledExactlyOnceWith({ units: 'imperial' })
  })

  it('shows and saves the preferences on the account page', async () => {
    const wrapper = await mountAt('/account')

    expect(wrapper.text()).toContain('Preferences')
    expect(activeUnits(wrapper)).toBe('°C')

    await wrapper.get('.account select').setValue('cs')
    await flushPromises()

    expect(updatePreferences).toHaveBeenCalledExactlyOnceWith({ language: 'cs' })
    expect(wrapper.text()).toContain('Předvolby') // the page switched language
  })

  it('keeps a change in the browser when saving fails', async () => {
    updatePreferences.mockRejectedValue(new ApiError(0, 'NETWORK_ERROR', 'down'))
    const wrapper = await mountAt('/?city=Prague')

    await wrapper.get('[role="radio"]:last-child').trigger('click')
    await flushPromises()

    expect(activeUnits(wrapper)).toBe('°F')
    expect(localStorage.getItem('weather-forecaster:units')).toBe('imperial')
  })

  it('keeps the last choices after logging out, and stops saving', async () => {
    getMe.mockResolvedValue(anna({ units: 'imperial', language: 'en' }))
    const wrapper = await mountAt('/?city=Prague', { units: 'metric' })

    await wrapper.get('.avatar-button').trigger('click')
    await flushPromises()
    await wrapper.get('[role="menuitem"]:last-child').trigger('click')
    await flushPromises()
    await wrapper.get('[role="radio"]:first-child').trigger('click') // back to °C as a guest
    await flushPromises()

    expect(updatePreferences).not.toHaveBeenCalled()
    expect(activeUnits(wrapper)).toBe('°C')
    expect(localStorage.getItem('weather-forecaster:units')).toBe('metric')
  })
})
