import { useEffect, useState } from 'react'
import { fetchNetwork } from '../api'
import type { NetworkHour } from '../api'
import { isRunning } from '../time'

type NetworkState =
  | { status: 'closed' } // 00:00-05:00, the metro doesn't run and the API has no predictions
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; network: NetworkHour }

// The predictions for every station at one hour, fetched again when the date or hour changes
export function useNetwork(date: string, hour: number): NetworkState {
  // The result together with the date and hour it was fetched for, so an old hour's answer
  // is never shown as the new hour's
  const [result, setResult] = useState<{ key: string; state: NetworkState } | null>(null)
  const key = `${date} ${hour}`
  const running = isRunning(hour)

  useEffect(() => {
    if (!running) return
    const controller = new AbortController()
    fetchNetwork(date, hour, controller.signal)
      .then((network) => setResult({ key, state: { status: 'ready', network } }))
      .catch((error: Error) => {
        if (error.name !== 'AbortError') setResult({ key, state: { status: 'error', message: error.message } })
      })
    return () => controller.abort()
  }, [date, hour, key, running])

  if (!running) return { status: 'closed' }
  return result?.key === key ? result.state : { status: 'loading' }
}
