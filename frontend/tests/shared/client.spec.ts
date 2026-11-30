import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  ApiError,
  getCurrentWeather,
  getForecast,
  getMe,
  login,
  logout,
  onUnauthorized,
  register,
  searchLocations,
  updatePreferences,
} from '@/shared/api/client'

import { ANNA, currentWeather, PRAGUE } from '../fixtures'

function respond(status: number, body: unknown, contentType = 'application/json') {
  const text = typeof body === 'string' ? body : JSON.stringify(body)
  const fetchMock = vi.fn(
    async (_request: Request) =>
      new Response(text, { status, headers: { 'content-type': contentType } }),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function requestedUrl(fetchMock: ReturnType<typeof respond>): URL {
  const request = fetchMock.mock.calls[0]?.[0]
  if (!request) throw new Error('fetch was not called')
  return new URL(request.url)
}

afterEach(() => {
  vi.unstubAllGlobals()
  onUnauthorized(null)
})

describe('API client', () => {
  it('returns the parsed body and sends the query parameters', async () => {
    const fetchMock = respond(200, currentWeather())

    const result = await getCurrentWeather({
      city: 'Prague',
      country: 'CZ',
      lang: 'uk',
      units: 'imperial',
    })

    expect(result.location.name).toBe('Prague')
    const url = requestedUrl(fetchMock)
    expect(url.pathname).toBe('/api/v1/weather/current')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      city: 'Prague',
      country: 'CZ',
      lang: 'uk',
      units: 'imperial',
    })
  })

  it('leaves out a missing country instead of sending "undefined"', async () => {
    const fetchMock = respond(200, currentWeather())

    await getForecast({ city: 'Prague', lang: 'en', units: 'metric', days: 7 })

    const params = requestedUrl(fetchMock).searchParams
    expect(params.has('country')).toBe(false)
    expect(params.get('days')).toBe('7')
  })

  it('unwraps the search results', async () => {
    respond(200, { results: [PRAGUE] })

    expect(await searchLocations('Prague', 3)).toEqual([PRAGUE])
  })

  it('turns the backend error format into an ApiError with its code', async () => {
    respond(404, { error: { code: 'CITY_NOT_FOUND', message: "No place found for 'X'." } })

    const error = await getCurrentWeather({ city: 'X', lang: 'en', units: 'metric' }).catch(
      (e: unknown) => e,
    )

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 404, code: 'CITY_NOT_FOUND' })
  })

  it('handles errors that are not in the backend format', async () => {
    respond(502, '<html>Bad gateway</html>', 'text/html')

    const error = await getCurrentWeather({ city: 'X', lang: 'en', units: 'metric' }).catch(
      (e: unknown) => e,
    )

    expect(error).toMatchObject({ status: 502, code: 'HTTP_ERROR' })
  })

  it('reports a network failure as NETWORK_ERROR', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Promise.reject(new TypeError('Failed to fetch'))),
    )

    const error = await getCurrentWeather({ city: 'X', lang: 'en', units: 'metric' }).catch(
      (e: unknown) => e,
    )

    expect(error).toMatchObject({ status: 0, code: 'NETWORK_ERROR' })
  })
})

const UNAUTHORIZED = { error: { code: 'UNAUTHORIZED', message: 'Log in to use this endpoint.' } }

describe('API client: accounts', () => {
  it('returns the logged-in user from /me', async () => {
    respond(200, ANNA)

    expect(await getMe()).toEqual(ANNA)
  })

  it('answers null for a guest, without reporting the 401', async () => {
    respond(401, UNAUTHORIZED)
    const handler = vi.fn()
    onUnauthorized(handler)

    expect(await getMe()).toBeNull()
    expect(handler).not.toHaveBeenCalled()
  })

  it('sends the credentials as JSON when logging in and registering', async () => {
    const fetchMock = respond(200, ANNA)

    await login({ email: 'anna@example.com', password: 'correct horse' })
    await register({ email: 'anna@example.com', password: 'correct horse' })

    const [loginRequest, registerRequest] = fetchMock.mock.calls.map(([request]) => request)
    expect(loginRequest?.method).toBe('POST')
    expect(new URL(loginRequest!.url).pathname).toBe('/api/v1/auth/login')
    expect(await loginRequest!.json()).toEqual({
      email: 'anna@example.com',
      password: 'correct horse',
    })
    expect(new URL(registerRequest!.url).pathname).toBe('/api/v1/auth/register')
  })

  it('reports a wrong password as UNAUTHORIZED, not as an expired login', async () => {
    respond(401, { error: { code: 'UNAUTHORIZED', message: 'Wrong email or password.' } })
    const handler = vi.fn()
    onUnauthorized(handler)

    const error = await login({ email: 'a@b.cz', password: 'x' }).catch((e: unknown) => e)

    expect(error).toMatchObject({ status: 401, code: 'UNAUTHORIZED' })
    expect(handler).not.toHaveBeenCalled()
  })

  it('reports a 401 from any other call to the unauthorized handler', async () => {
    respond(401, UNAUTHORIZED)
    const handler = vi.fn()
    onUnauthorized(handler)

    await getCurrentWeather({ city: 'Prague', lang: 'en', units: 'metric' }).catch(() => {})

    expect(handler).toHaveBeenCalledOnce()
  })

  it('keeps the names of the fields that failed validation', async () => {
    respond(422, {
      error: {
        code: 'VALIDATION_ERROR',
        message: 'Invalid request.',
        details: [{ field: 'password', location: 'body', message: 'too short' }],
      },
    })

    const error = await register({ email: 'a@b.cz', password: 'x' }).catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).fields).toEqual(['password'])
  })

  it('logs out with a 204 and no body', async () => {
    // A 204 has no body at all (`null`; even '' is refused by Response).
    const fetchMock = vi.fn(async (_request: Request) => new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(logout()).resolves.toBeUndefined()
    expect(new URL(fetchMock.mock.calls[0]![0].url).pathname).toBe('/api/v1/auth/logout')
  })

  it('reports a failed logout', async () => {
    respond(500, 'oops', 'text/plain')

    await expect(logout()).rejects.toMatchObject({ status: 500, code: 'HTTP_ERROR' })
  })

  it('reports an unreachable server when logging out', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(logout()).rejects.toMatchObject({ code: 'NETWORK_ERROR' })
  })
})

describe('API client: preferences', () => {
  it('sends only the changed fields with PATCH', async () => {
    const fetchMock = respond(200, { units: 'imperial', language: 'uk' })

    const saved = await updatePreferences({ units: 'imperial' })

    const request = fetchMock.mock.calls[0]![0]
    expect(request.method).toBe('PATCH')
    expect(new URL(request.url).pathname).toBe('/api/v1/me/preferences')
    expect(await request.json()).toEqual({ units: 'imperial' })
    expect(saved).toEqual({ units: 'imperial', language: 'uk' })
  })
})
