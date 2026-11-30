/**
 * Typed access to the backend REST API.
 *
 * Paths, query parameters and response shapes come from `schema.d.ts`, which is generated
 * from the backend's OpenAPI schema (`npm run generate:api`). A changed backend model shows
 * up here as a type error instead of a runtime surprise.
 */
import createClient from 'openapi-fetch'

import type { components, paths } from './schema'

type Schemas = components['schemas']
export type CurrentWeatherResponse = Schemas['CurrentWeatherResponse']
export type ForecastResponse = Schemas['ForecastResponse']
export type DailyForecastDay = Schemas['DailyForecastDay']
export type Location = Schemas['Location']
export type Units = Schemas['Units']
export type Language = Schemas['Language']
export type User = Schemas['UserResponse']
export type Preferences = Schemas['Preferences']
type ErrorResponse = Schemas['ErrorResponse']

/** Every failed call ends up as an ApiError carrying the backend's error `code`. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    /** For `VALIDATION_ERROR`: the fields that failed, e.g. `['password']`. */
    readonly fields: readonly string[] = [],
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

// Called when the API answers 401 to a request that needs a login: the login has expired or
// was ended elsewhere. Set once by the app shell (router.ts), which knows where to send the user.
let unauthorizedHandler: (() => void) | null = null

export function onUnauthorized(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

// Same origin as the page: the Vite dev server (development) or nginx (full stack)
// forwards /api to the backend.
const client = createClient<paths>({
  baseUrl: globalThis.location?.origin ?? '',
  // Look `fetch` up on every call instead of capturing it once at import time, so it can be
  // replaced (tests, polyfills, instrumentation) after this module has loaded.
  fetch: (request) => globalThis.fetch(request),
})

function isErrorResponse(body: unknown): body is ErrorResponse {
  return typeof body === 'object' && body !== null && 'error' in body
}

interface CallOptions {
  /** false where 401 is an ordinary answer (logging in, asking who is logged in). */
  notifyUnauthorized?: boolean
}

async function call<T>(
  request: () => Promise<{ data?: T; error?: unknown; response: Response }>,
  { notifyUnauthorized = true }: CallOptions = {},
): Promise<T> {
  let result
  try {
    result = await request()
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server. Check your connection.')
  }
  const { data, error, response } = result
  if (data !== undefined) return data
  if (response.status === 401 && notifyUnauthorized) unauthorizedHandler?.()
  if (isErrorResponse(error)) {
    const fields = (error.error.details ?? []).map((detail) => detail.field)
    throw new ApiError(response.status, error.error.code, error.error.message, fields)
  }
  throw new ApiError(response.status, 'HTTP_ERROR', `Request failed (HTTP ${response.status}).`)
}

/** By `id` (exactly one place, any language) or by `city` (+ `country`, `region`). */
export interface WeatherQuery {
  id?: number
  city?: string
  country?: string
  /** First-level region (a state, ...): picks one of several same-name places in a country. */
  region?: string
  lang: Language
  units: Units
}

export function getCurrentWeather(query: WeatherQuery): Promise<CurrentWeatherResponse> {
  return call(() => client.GET('/api/v1/weather/current', { params: { query } }))
}

export function getForecast(query: WeatherQuery & { days: number }): Promise<ForecastResponse> {
  return call(() => client.GET('/api/v1/weather/forecast', { params: { query } }))
}

export async function searchLocations(
  q: string,
  limit = 5,
  lang: Language = 'en',
): Promise<Location[]> {
  const body = await call(() =>
    client.GET('/api/v1/locations/search', { params: { query: { q, limit, lang } } }),
  )
  return body.results
}

// --- Accounts (the login is an httpOnly cookie: the browser sends it, scripts never see it) ---

export interface Credentials {
  email: string
  password: string
}

/** The logged-in user, or null for a guest. */
export async function getMe(): Promise<User | null> {
  try {
    return await call(() => client.GET('/api/v1/me'), { notifyUnauthorized: false })
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

/** Creates the account and logs in (the API sets the cookie). */
export function register(credentials: Credentials): Promise<User> {
  return call(() => client.POST('/api/v1/auth/register', { body: credentials }), {
    notifyUnauthorized: false,
  })
}

export function login(credentials: Credentials): Promise<User> {
  return call(() => client.POST('/api/v1/auth/login', { body: credentials }), {
    notifyUnauthorized: false,
  })
}

export async function logout(): Promise<void> {
  // 204 No Content: there is no body to return, only the status to check.
  let response: Response
  try {
    ;({ response } = await client.POST('/api/v1/auth/logout'))
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server. Check your connection.')
  }
  if (!response.ok) {
    throw new ApiError(response.status, 'HTTP_ERROR', `Request failed (HTTP ${response.status}).`)
  }
}

/** Saves the fields given (`null` removes a choice); answers with all saved preferences. */
export function updatePreferences(changes: Preferences): Promise<Preferences> {
  return call(() => client.PATCH('/api/v1/me/preferences', { body: changes }))
}
