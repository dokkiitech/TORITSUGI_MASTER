import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

import { api, ApiError, type Account, type Activity, type AppState } from '@/api'
import { toast } from '@/components/liquid-glass/glass-toast'
import { format, useI18n, type Messages } from '@/i18n'

export const SYNC_INTERVALS = [5, 10, 15, 30] as const
export const SYNC_WINDOWS = [30, 60, 90, 180] as const
export const BRIEF = 2000
export const SYNCED = 3000

export const nameOf = (account: Pick<Account, 'label' | 'calendar_id'>) => account.label || account.calendar_id

export function describe(t: Messages, error: unknown) {
  if (error instanceof ApiError) {
    const known = (t.errors as Record<string, string>)[error.code]
    return known ?? (error.message && error.message !== error.code ? error.message : t.errors.internal)
  }
  if (error instanceof DOMException && error.name === 'NotAllowedError') return t.errors.passkey_cancelled
  if (error instanceof TypeError) return t.errors.network
  return t.errors.internal
}

export function since(t: Messages, at: string | null, now = Date.now()) {
  if (!at) return t.time.never
  const minutes = Math.floor((now - new Date(at).getTime()) / 60_000)
  if (minutes < 1) return t.time.justNow
  if (minutes < 60) return format(t.time.minutes, { n: minutes })
  return format(t.time.hours, { n: Math.floor(minutes / 60) })
}

export function clock(at: string) {
  return new Date(at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
}

export function nextSync(every: number, timeZone: string, now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(now)
  const part = (type: string) => Number(parts.find((p) => p.type === type)?.value ?? 0)
  const minutes = ((Math.floor((part('hour') * 60 + part('minute')) / every) + 1) * every) % 1440
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
}

export function activityText(t: Messages, entry: Activity, names: Record<string, string>) {
  const template = (t.activity as Record<string, string>)[entry.kind]
  if (!template) return entry.kind
  const values: Record<string, string | number> = {}
  for (const [key, value] of Object.entries(entry)) {
    if (typeof value === 'string' || typeof value === 'number') values[key] = key === 'calendar_id' ? names[value as string] ?? value : value
  }
  return format(template, values)
}

type Data = {
  state: AppState | null
  setState: (state: AppState) => void
  reload: () => Promise<AppState>
  act: (run: () => Promise<AppState>, saved?: string) => Promise<AppState | null>
}

const DataContext = createContext<Data | null>(null)

export function DataProvider({ children, onSignedOut }: { children: ReactNode; onSignedOut: () => void }) {
  const { t } = useI18n()
  const [state, setState] = useState<AppState | null>(null)
  const reload = useCallback(async () => {
    const next = await api.state()
    setState(next)
    return next
  }, [])
  const act = useCallback(async (run: () => Promise<AppState>, saved?: string) => {
    try {
      const next = await run()
      setState(next)
      if (saved) toast.success(t.common.saved, { description: saved, duration: BRIEF })
      return next
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onSignedOut()
      toast.error(describe(t, error))
      return null
    }
  }, [t, onSignedOut])
  const value = useMemo(() => ({ state, setState, reload, act }), [state, reload, act])
  return <DataContext.Provider value={value}>{children}</DataContext.Provider>
}

export function useData() {
  const data = useContext(DataContext)
  if (!data) throw new Error('useData outside DataProvider')
  return data
}

export function useAppState() {
  const { state } = useData()
  if (!state) throw new Error('state not loaded')
  return state
}
