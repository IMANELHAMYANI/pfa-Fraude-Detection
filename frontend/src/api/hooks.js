import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './client'

/** Charge une ressource de l'API et la recharge quand le chemin ou les paramètres changent. */
export function useApi(path, params, { enabled = true } = {}) {
  const [state, setState] = useState({ data: null, loading: !!path && enabled, error: null })
  const key = JSON.stringify([path, params])
  const seq = useRef(0)

  const load = useCallback(() => {
    if (!path || !enabled) return
    const n = ++seq.current
    setState((s) => ({ ...s, loading: true, error: null }))
    api(path, { params })
      .then((data) => n === seq.current && setState({ data, loading: false, error: null }))
      .catch((error) => n === seq.current && setState({ data: null, loading: false, error }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled])

  useEffect(() => { load() }, [load])
  return { ...state, reload: load, setData: (data) => setState((s) => ({ ...s, data })) }
}

/** Valeur « retardée » pour ne pas appeler l'API à chaque frappe. */
export function useDebounced(value, delay = 350) {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), delay); return () => clearTimeout(t) }, [value, delay])
  return v
}
