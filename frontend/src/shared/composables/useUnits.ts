import { defineStore, storeToRefs } from 'pinia'
import { ref, watch, type Ref } from 'vue'

import type { Units } from '@/shared/api/client'

const STORAGE_KEY = 'weather-forecaster:units'

function readStoredUnits(): Units {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    return stored === 'imperial' ? 'imperial' : 'metric'
  } catch {
    // Storage can be blocked (private mode, strict settings): fall back to the default.
    return 'metric'
  }
}

// A store, so every page and the account sync share one value (a plain `ref` per call would
// not), and each app (and each test) starts with its own.
const useUnitsStore = defineStore('units', () => {
  const units = ref<Units>(readStoredUnits())
  watch(units, (value) => {
    try {
      localStorage.setItem(STORAGE_KEY, value)
    } catch {
      // Not being able to remember the choice is not an error worth showing.
    }
  })
  return { units }
})

/** Metric / imperial choice, shared by the whole app and remembered in this browser. */
export function useUnits(): Ref<Units> {
  return storeToRefs(useUnitsStore()).units
}
