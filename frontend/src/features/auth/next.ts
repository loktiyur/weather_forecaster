import type { LocationQueryValue } from 'vue-router'

/**
 * Where to go after logging in: the `next` query parameter, if it is a path inside this app.
 *
 * Anything else falls back to the start page, so a crafted link such as
 * `/login?next=//evil.example` cannot send the user to another site after they log in.
 */
export function safeNext(value: LocationQueryValue | LocationQueryValue[] | undefined): string {
  const next = Array.isArray(value) ? value[0] : value
  if (typeof next !== 'string' || !next.startsWith('/')) return '/'
  // "//host" and "/\host" are read by browsers as another host.
  if (next.startsWith('//') || next.startsWith('/\\')) return '/'
  return next
}
