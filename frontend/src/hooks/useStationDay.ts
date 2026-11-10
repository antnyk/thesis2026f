import { useEffect, useState } from 'react'
import { fetchStationDay } from '../api'
import type { StationDay } from '../api'

type StationDayState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; day: StationDay }

// Answers already fetched, by station and date, so opening the same station again is instant.
// Kept for as long as the page is open; a new day has a new key
const cache = new Map<string, StationDay>()

// One station's predictions for a whole day (/predict), fetched when its popup opens
export function useStationDay(stationId: number, date: string): StationDayState {
  const key = `${stationId} ${date}`
  const cached = cache.get(key)
  const [result, setResult] = useState<{ key: string; state: StationDayState } | null>(null)

  useEffect(() => {
    if (cache.has(key)) return
    const controller = new AbortController()
    fetchStationDay(stationId, date, controller.signal)
      .then((day) => {
        cache.set(key, day)
        setResult({ key, state: { status: 'ready', day } })
      })
      .catch((error: Error) => {
        if (error.name !== 'AbortError') setResult({ key, state: { status: 'error', message: error.message } })
      })
    return () => controller.abort()
  }, [stationId, date, key])

  if (cached) return { status: 'ready', day: cached }
  return result?.key === key ? result.state : { status: 'loading' }
}
