import { describe, expect, it } from 'vitest'

import { safeNext } from '@/features/auth/next'

describe('safeNext', () => {
  it.each([
    ['/account', '/account'],
    ['/?city=Prague&units=imperial', '/?city=Prague&units=imperial'],
    [['/account', '/other'], '/account'],
  ])('keeps the in-app path %j', (value, expected) => {
    expect(safeNext(value)).toBe(expected)
  })

  it.each([
    undefined,
    null,
    '',
    'account',
    'https://evil.example/',
    '//evil.example',
    '/\\evil.example',
    'javascript:alert(1)',
  ])('falls back to the start page for %j', (value) => {
    expect(safeNext(value)).toBe('/')
  })
})
