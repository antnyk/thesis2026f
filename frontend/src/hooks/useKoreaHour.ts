import { useEffect, useState } from 'react'
import { koreaNow } from '../time'
import type { KoreaHour } from '../time'

// How often to look at the clock. The hour only changes once an hour, but checking every
// half minute means the map moves to the next hour at most 30 seconds late
const CHECK_EVERY_MS = 30_000

// The current date and hour in Korea, updated when the hour changes
export function useKoreaHour(): KoreaHour {
  const [now, setNow] = useState(koreaNow)

  useEffect(() => {
    const timer = setInterval(() => {
      const next = koreaNow()
      // A new object only when the hour really changes, so nothing re-renders every 30 s
      setNow((current) => (current.date === next.date && current.hour === next.hour ? current : next))
    }, CHECK_EVERY_MS)
    return () => clearInterval(timer)
  }, [])

  return now
}
