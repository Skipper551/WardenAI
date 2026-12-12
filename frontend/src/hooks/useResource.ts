import { useCallback, useEffect, useRef, useState } from 'react'

export interface Resource<T> {
  data: T | undefined
  error: unknown
  loading: boolean
  reload: () => void
  updatedAt: number | null
}

/** Loads a backend resource and, with `pollMs`, refreshes it in the background. */
export function useResource<T>(load: () => Promise<T>, deps: unknown[] = [], pollMs?: number): Resource<T> {
  const [data, setData] = useState<T>()
  const [error, setError] = useState<unknown>(null)
  const [loading, setLoading] = useState(true)
  const [updatedAt, setUpdatedAt] = useState<number | null>(null)
  const [tick, setTick] = useState(0)
  const loader = useRef(load)
  useEffect(() => {
    loader.current = load
  })

  useEffect(() => {
    let alive = true
    const run = () =>
      loader
        .current()
        .then((value) => {
          if (!alive) return
          setData(value)
          setError(null)
          setUpdatedAt(Date.now())
        })
        .catch((e: unknown) => alive && setError(e))
        .finally(() => alive && setLoading(false))
    void run()
    const timer = pollMs ? window.setInterval(run, pollMs) : undefined
    return () => {
      alive = false
      if (timer) window.clearInterval(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, pollMs, tick])

  const reload = useCallback(() => setTick((t) => t + 1), [])
  return { data, error, loading, reload, updatedAt }
}
