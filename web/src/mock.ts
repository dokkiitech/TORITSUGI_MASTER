import { ApiError, type UpdateStatus, type Account, type ClientCheck, type AgendaDay, type Api, type AppState, type Passkey } from '@/api'

const wait = (ms = 450) => new Promise((resolve) => setTimeout(resolve, ms))
const iso = (minutesAgo = 0) => new Date(Date.now() - minutesAgo * 60_000).toISOString()

const SAMPLE: Account[] = [
  { calendar_id: 'aiko@example.com', label: 'Personal', color: '#2f5bd3', status: 'ok', error: null, connected_at: iso(90), blocks: 48 },
  { calendar_id: 'aiko@work.example.com', label: 'Work', color: '#e8553d', status: 'ok', error: null, connected_at: iso(80), blocks: 61 },
  { calendar_id: 'aiko@club.example.org', label: 'Club', color: '#1f9d6b', status: 'ok', error: null, connected_at: iso(70), blocks: 19 },
  { calendar_id: 'aiko@side.example.net', label: 'Side project', color: '#a855f7', status: 'expired', error: 'invalid_grant', connected_at: iso(60), blocks: 14 },
]

const MOCK_VERSION = 'toritsugi.mock.version'

const state: AppState = {
  settings: { language: 'en', timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC', sync_every: 5, sync_days: 90, master: null, private_sources: [] },
  google_client: null,
  accounts: [],
  webhooks: [
    { id: 'w1', service: 'discord', name: 'Nightly digest', url: 'https://discord.com/api/webhooks/1234…', format: 'detailed', time: '23:00', enabled: true, last_sent: null },
    { id: 'w2', service: 'slack', name: 'Team workspace', url: 'https://hooks.slack.com/services/T00…', format: 'list', time: '07:30', enabled: true, last_sent: null },
  ],
  sync: { last_run: iso(2), last_result: { written: 3, deleted: 1 }, last_error: null },
  blocks: 0,
  activity: [
    { at: iso(2), kind: 'sync', written: 3, deleted: 1, calendars: 4 },
    { at: iso(40), kind: 'sent', webhook: 'Nightly digest', service: 'discord' },
    { at: iso(85), kind: 'account_error', calendar_id: 'aiko@side.example.net', error: 'invalid_grant' },
    { at: iso(150), kind: 'connected', calendar_id: 'aiko@club.example.org' },
  ],
  setup_complete: false,
  version: { current: '20261211.2', latest: '20261212', update_available: true, can_update: true },
  owner: 'aiko@example.com',
  redirect_uri: 'https://d1a2b3c4example.cloudfront.net/oauth/callback',
  mcp_url: 'https://d1a2b3c4example.cloudfront.net/mcp',
  apps: [{ id: 'g1', client_name: 'Claude', redirect_host: 'claude.ai', created_at: iso(60 * 24 * 3), last_used: iso(30) }],
}

const updatedTo = sessionStorage.getItem(MOCK_VERSION)
if (updatedTo) state.version = { current: updatedTo, latest: updatedTo, update_available: false, can_update: true }

let update: UpdateStatus = { status: 'UPDATE_COMPLETE', reason: null, running: false, updated_at: iso(600) }
const MOCK_SESSION = 'toritsugi.mock.session'
let signedIn = sessionStorage.getItem(MOCK_SESSION) === '1'
let invited = !signedIn
const remember = (on: boolean) => {
  signedIn = on
  if (on) sessionStorage.setItem(MOCK_SESSION, '1')
  else sessionStorage.removeItem(MOCK_SESSION)
}
const passkeys: Passkey[] = []

const snapshot = (): AppState => {
  state.blocks = state.accounts.reduce((n, a) => n + a.blocks, 0)
  return structuredClone(state)
}

async function change(apply: () => void) {
  await wait()
  apply()
  return snapshot()
}

const day = (format: 'detailed' | 'list'): AgendaDay => {
  const date = new Date(Date.now() + 86_400_000).toISOString().slice(0, 10)
  const entries = [
    { start: '09:30', end: '10:30', all_day: false, private: false, title: 'Design review', location: 'Room 4' },
    { start: '12:00', end: '13:00', all_day: false, private: false, title: 'Lunch with Kenta' },
    { start: '15:00', end: '16:00', all_day: false, private: true },
    { start: '19:00', end: '21:00', all_day: false, private: false, title: 'Futsal practice', tentative: true },
  ]
  if (format === 'list') return { date, total: 3, failed: 0, events: entries.filter((e) => !e.private) }
  const names = state.accounts.slice(0, 3).map((a) => a.label || a.calendar_id)
  return {
    date,
    total: 4,
    sections: [
      { calendar_id: 'a', name: names[1] ?? 'Work', events: [entries[0], entries[2]], error: null },
      { calendar_id: 'b', name: names[0] ?? 'Personal', events: [entries[1]], error: null },
      { calendar_id: 'c', name: names[2] ?? 'Club', events: [entries[3]], error: null },
    ],
  }
}

export const mockApi: Api = {
  async me() {
    await wait(150)
    return signedIn ? { email: state.owner } : null
  },
  async signIn(_email, password) {
    await wait()
    if (!password) throw new ApiError(401, 'invalid_credentials')
    if (invited) return 'new_password'
    remember(true)
    return 'ok'
  },
  async newPassword() {
    await wait()
    invited = false
    remember(true)
  },
  async passkeySignIn() {
    await wait(700)
    if (invited) throw new ApiError(400, 'no_passkey')
    remember(true)
  },
  async forgot() {
    await wait()
  },
  async confirmForgot(_email, code) {
    await wait()
    if (!/^\d{6}$/.test(code)) throw new ApiError(400, 'invalid_code')
  },
  async signOut() {
    await wait(200)
    remember(false)
  },
  async changePassword() {
    await wait()
  },
  async passkeys() {
    await wait(200)
    return structuredClone(passkeys)
  },
  async addPasskey() {
    await wait(1200)
    passkeys.push({ id: `pk${passkeys.length + 1}`, name: 'iCloud Keychain', created_at: new Date().toISOString() })
  },
  async deletePasskey(id) {
    await wait()
    passkeys.splice(passkeys.findIndex((p) => p.id === id), 1)
  },
  async state() {
    await wait(250)
    return snapshot()
  },
  saveSettings: (patch) => change(() => Object.assign(state.settings, patch)),
  async saveGoogleClient(json) {
    await wait()
    let parsed
    try {
      parsed = JSON.parse(json)
    } catch {
      throw new ApiError(400, 'not_json')
    }
    if (parsed.installed) throw new ApiError(400, 'desktop_client')
    const web = parsed.web ?? parsed
    if (!web.client_id || !web.client_secret) throw new ApiError(400, 'missing_fields')
    state.google_client = { client_id: web.client_id }
    return snapshot()
  },
  async checkGoogleClient() {
    await wait(900)
    const id = state.google_client?.client_id ?? ''
    const checks: ClientCheck[] = [
      { id: 'client', status: 'ok', code: null },
      { id: 'redirect', status: id.startsWith('bad-redirect') ? 'fail' : 'ok', code: id.startsWith('bad-redirect') ? 'redirect_uri_mismatch' : null },
      { id: 'secret', status: 'ok', code: null },
    ]
    return checks
  },
  async connectGoogle() {
    await wait()
    const next = SAMPLE.find((a) => !state.accounts.some((b) => b.calendar_id === a.calendar_id)) ?? SAMPLE[0]
    const existing = state.accounts.find((a) => a.calendar_id === next.calendar_id)
    if (existing) existing.status = 'ok'
    else state.accounts.push({ ...next })
    return `#${state.setup_complete ? 'accounts' : 'setup'}?connected=${encodeURIComponent(next.calendar_id)}`
  },
  renameAccount: (id, label) => change(() => state.accounts.forEach((a) => { if (a.calendar_id === id) a.label = label })),
  disconnect: (id) => change(() => {
    state.accounts = state.accounts.filter((a) => a.calendar_id !== id)
    if (state.settings.master === id) state.settings.master = null
    state.settings.private_sources = state.settings.private_sources.filter((s) => s !== id)
  }),
  async addWebhook(url, name) {
    await wait()
    const service = /^https:\/\/(ptb\.|canary\.)?discord(app)?\.com\/api\/webhooks\//.test(url) ? 'discord'
      : /^https:\/\/hooks\.slack\.com\/(services|triggers)\//.test(url) ? 'slack' : null
    if (!service) throw new ApiError(400, 'invalid_webhook_url')
    state.webhooks.push({ id: `w${Date.now()}`, service, name, url: url.slice(0, 40) + '…', format: 'detailed', time: '21:00', enabled: true, last_sent: null })
    return snapshot()
  },
  editWebhook: (id, patch) => change(() => state.webhooks.forEach((w) => { if (w.id === id) Object.assign(w, patch) })),
  deleteWebhook: (id) => change(() => { state.webhooks = state.webhooks.filter((w) => w.id !== id) }),
  async testWebhook() {
    await wait(800)
  },
  async preview(format) {
    await wait(300)
    return day(format)
  },
  async connectClient({ client_id, redirect_uri }) {
    await wait(300)
    if (!client_id || !redirect_uri) throw new ApiError(400, 'invalid_connect_request')
    return { client_name: 'Claude', redirect_host: new URL(redirect_uri).host }
  },
  async approveConnect(request) {
    await wait()
    state.apps.unshift({ id: `g${Date.now()}`, client_name: 'Claude', redirect_host: new URL(request.redirect_uri).host, created_at: iso(), last_used: null })
    state.activity.unshift({ at: iso(), kind: 'app_connected', app: 'Claude' })
    return { redirect: '#overview' }
  },
  async denyConnect() {
    await wait(300)
    return { redirect: '#overview' }
  },
  disconnectApp: (id) => change(() => {
    const app = state.apps.find((a) => a.id === id)
    state.apps = state.apps.filter((a) => a.id !== id)
    if (app) state.activity.unshift({ at: iso(), kind: 'app_disconnected', app: app.client_name })
  }),
  async checkRelease() {
    await wait(600)
    return snapshot()
  },
  async updateStatus() {
    await wait(200)
    return update
  },
  async startUpdate() {
    await wait(400)
    const version = state.version?.latest ?? ''
    update = { status: 'UPDATE_IN_PROGRESS', reason: null, running: true, updated_at: iso() }
    setTimeout(() => {
      update = { status: 'UPDATE_COMPLETE', reason: null, running: false, updated_at: iso() }
      state.version = { current: version, latest: version, update_available: false, can_update: true }
      sessionStorage.setItem(MOCK_VERSION, version)
    }, 12_000)
    return { ...update, version }
  },
  async syncNow() {
    await wait(300)
    const queued = Boolean(state.sync.rerun_at)
    state.sync.rerun_at = iso()
    setTimeout(() => {
      state.sync.rerun_at = null
      state.sync = { last_run: iso(), last_result: { written: 2, deleted: 0 }, last_error: null }
      state.activity.unshift({ at: iso(), kind: 'sync', written: 2, deleted: 0, calendars: state.accounts.length })
    }, 2500)
    return { queued }
  },
  completeSetup: () => change(() => {
    if (state.accounts.length < 2) throw new ApiError(400, 'need_two_accounts')
    state.setup_complete = true
  }),
}
