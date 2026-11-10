import { useEffect, useState } from 'react'

export type FetchState<T> =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; data: T }

// Fetches something once when the page opens, for data that doesn't change while the page is open
// (stations, lines). The first request after a quiet spell can take several seconds (Cloud Run starting up)
export function useFetchOnce<T>(fetcher: (signal: AbortSignal) => Promise<T>): FetchState<T> {
  const [state, setState] = useState<FetchState<T>>({ status: 'loading' })

  useEffect(() => {
    // Cancels the request if the component goes away before it finishes
    // (React's StrictMode runs effects twice in development)
    const controller = new AbortController()
    fetcher(controller.signal)
      .then((data) => setState({ status: 'ready', data }))
      .catch((error: Error) => {
        if (error.name !== 'AbortError') setState({ status: 'error', message: error.message })
      })
    return () => controller.abort()
    // The fetchers are plain module functions that never change, so this runs once
  }, [fetcher])

  return state
}
