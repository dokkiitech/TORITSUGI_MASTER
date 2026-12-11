import { mockApi } from '@/mock'
import { createPasskey, getPasskey } from '@/webauthn'

export type Lang = 'en' | 'ja'
export type Format = 'detailed' | 'list'

export type Account = {
  calendar_id: string
  label: string
  color: string
  status: 'ok' | 'expired' | 'error' | null
  error: string | null
  connected_at: string | null
  blocks: number
}

export type Webhook = {
  id: string
  service: 'discord' | 'slack'
  name: string
  url: string
  format: Format
  time: string
  enabled: boolean
  last_sent: string | null
}

export type Activity = { at: string; kind: string; [detail: string]: unknown }

export type Settings = {
  language: Lang
  timezone: string
  sync_every: number
  sync_days: number
  master: string | null
  private_sources: string[]
}

export type AppState = {
  settings: Settings
  google_client: { client_id: string } | null
  accounts: Account[]
  webhooks: Webhook[]
  sync: { last_run: string | null; last_result: Record<string, number> | null; last_error: string | null; busy_until?: string | null; rerun_at?: string | null }
  blocks: number
  activity: Activity[]
  setup_complete: boolean
  version?: { current: string; latest: string | null; update_available: boolean; can_update?: boolean }
  owner: string
  redirect_uri: string
  mcp_url: string
  apps: ConnectedApp[]
}

export type ConnectedApp = { id: string; client_name: string; redirect_host: string; created_at: string; last_used: string | null }

export type ConnectRequest = { client_id: string; redirect_uri: string; code_challenge: string; state?: string; scope?: string; resource?: string }

export type AgendaEntry = {
  start: string | null
  end: string | null
  all_day: boolean
  private: boolean
  title?: string
  tentative?: boolean
  unanswered?: boolean
  free?: boolean
  location?: string
  meet?: boolean
}

export type AgendaDay =
  | { date: string; total: number; sections: { calendar_id: string; name: string; events: AgendaEntry[]; error: string | null }[] }
  | { date: string; total: number; failed: number; events: AgendaEntry[] }

export type Passkey = { id: string; name: string; created_at: string | null }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message?: string) {
    super(message || code)
  }
}

export type UpdateStatus = { status: string; reason: string | null; running: boolean; updated_at: string | null }

export type SignInResult = 'ok' | 'new_password'

export type ClientCheck = { id: 'client' | 'redirect' | 'secret'; status: 'ok' | 'fail' | 'unknown'; code: string | null }

export interface Api {
  me(): Promise<{ email: string } | null>
  signIn(email: string, password: string): Promise<SignInResult>
  newPassword(password: string): Promise<void>
  passkeySignIn(): Promise<void>
  forgot(email: string): Promise<void>
  confirmForgot(email: string, code: string, password: string): Promise<void>
  signOut(): Promise<void>
  changePassword(current: string, password: string): Promise<void>
  passkeys(): Promise<Passkey[]>
  addPasskey(): Promise<void>
  deletePasskey(id: string): Promise<void>
  state(): Promise<AppState>
  saveSettings(patch: Partial<Settings>): Promise<AppState>
  saveGoogleClient(json: string): Promise<AppState>
  checkGoogleClient(): Promise<ClientCheck[]>
  connectGoogle(): Promise<string>
  renameAccount(id: string, label: string): Promise<AppState>
  disconnect(id: string): Promise<AppState>
  addWebhook(url: string, name: string): Promise<AppState>
  editWebhook(id: string, patch: Partial<Pick<Webhook, 'enabled' | 'format' | 'time' | 'name'>>): Promise<AppState>
  deleteWebhook(id: string): Promise<AppState>
  testWebhook(id: string): Promise<void>
  preview(format: Format): Promise<AgendaDay>
  completeSetup(): Promise<AppState>
  syncNow(): Promise<{ queued: boolean }>
  updateStatus(): Promise<UpdateStatus>
  checkRelease(): Promise<AppState>
  startUpdate(): Promise<UpdateStatus & { version: string }>
  connectClient(request: ConnectRequest): Promise<{ client_name: string; redirect_host: string }>
  approveConnect(request: ConnectRequest): Promise<{ redirect: string }>
  denyConnect(request: ConnectRequest): Promise<{ redirect: string }>
  disconnectApp(id: string): Promise<AppState>
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (method !== 'GET') headers['X-Toritsugi'] = '1'
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const response = await fetch(path, { method, headers, credentials: 'same-origin', body: body === undefined ? undefined : JSON.stringify(body) })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new ApiError(response.status, data.error ?? 'internal', data.message)
  return data as T
}

const enc = encodeURIComponent

const httpApi: Api = {
  async me() {
    try {
      return await call<{ email: string }>('GET', '/api/me')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null
      throw error
    }
  },
  async signIn(email, password) {
    const result = await call<{ ok?: boolean; challenge?: string }>('POST', '/api/auth/sign-in', { email, password })
    return result.challenge === 'new_password' ? 'new_password' : 'ok'
  },
  async newPassword(password) {
    await call('POST', '/api/auth/new-password', { password })
  },
  async passkeySignIn() {
    const { options } = await call<{ options: Record<string, unknown> }>('POST', '/api/auth/passkey/options', {})
    await call('POST', '/api/auth/passkey/verify', { credential: await getPasskey(options) })
  },
  async forgot(email) {
    await call('POST', '/api/auth/forgot', { email })
  },
  async confirmForgot(email, code, password) {
    await call('POST', '/api/auth/forgot/confirm', { email, code, password })
  },
  async signOut() {
    await call('POST', '/api/auth/sign-out', {})
  },
  async changePassword(current, password) {
    await call('POST', '/api/auth/password', { current, password })
  },
  async passkeys() {
    return (await call<{ passkeys: Passkey[] }>('GET', '/api/auth/passkeys')).passkeys
  },
  async addPasskey() {
    const { options } = await call<{ options: Record<string, unknown> }>('POST', '/api/auth/passkeys/options', {})
    await call('POST', '/api/auth/passkeys', { credential: await createPasskey(options) })
  },
  async deletePasskey(id) {
    await call('DELETE', `/api/auth/passkeys/${enc(id)}`)
  },
  state: () => call('GET', '/api/state'),
  saveSettings: (patch) => call('PUT', '/api/settings', patch),
  saveGoogleClient: (json) => call('PUT', '/api/google-client', { json }),
  async checkGoogleClient() {
    return (await call<{ checks: ClientCheck[] }>('POST', '/api/google-client/check', {})).checks
  },
  async connectGoogle() {
    return (await call<{ url: string }>('POST', '/api/google/connect', {})).url
  },
  renameAccount: (id, label) => call('PATCH', `/api/accounts/${enc(id)}`, { label }),
  disconnect: (id) => call('DELETE', `/api/accounts/${enc(id)}`),
  addWebhook: (url, name) => call('POST', '/api/webhooks', { url, name }),
  editWebhook: (id, patch) => call('PATCH', `/api/webhooks/${enc(id)}`, patch),
  deleteWebhook: (id) => call('DELETE', `/api/webhooks/${enc(id)}`),
  async testWebhook(id) {
    await call('POST', `/api/webhooks/${enc(id)}/test`, {})
  },
  async preview(format) {
    return (await call<{ day: AgendaDay }>('GET', `/api/agenda/preview?format=${format}`)).day
  },
  completeSetup: () => call('POST', '/api/setup/complete', {}),
  syncNow: () => call('POST', '/api/sync', {}),
  updateStatus: () => call('GET', '/api/update'),
  checkRelease: () => call('POST', '/api/release/check', {}),
  startUpdate: () => call('POST', '/api/update', {}),
  connectClient: ({ client_id, redirect_uri }) => call('GET', `/api/connect/client?${new URLSearchParams({ client_id, redirect_uri })}`),
  approveConnect: (request) => call('POST', '/api/connect/approve', request),
  denyConnect: (request) => call('POST', '/api/connect/deny', request),
  disconnectApp: (id) => call('DELETE', `/api/connect/apps/${enc(id)}`),
}

export const isMock = import.meta.env.VITE_MOCK === '1'

export const api: Api = isMock ? mockApi : httpApi
