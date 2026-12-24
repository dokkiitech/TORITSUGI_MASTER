import { HugeiconsIcon } from '@hugeicons/react'
import {
  Add01Icon,
  ArrowLeft02Icon,
  CancelCircleIcon,
  CheckmarkCircle02Icon,
  Clock01Icon,
  Copy01Icon,
  CrownIcon,
  Delete02Icon,
  DiscordIcon,
  FingerPrintIcon,
  HelpCircleIcon,
  Logout03Icon,
  PencilEdit02Icon,
  PlugSocketIcon,
  RefreshIcon,
  SentIcon,
  SlackIcon,
} from '@hugeicons/core-free-icons'
import { Field, FieldLabel } from '@ui-sdk/react/field'
import { useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

import { api, ApiError, type Account, type ClientCheck, type AgendaDay, type AgendaEntry, type Format, type Passkey, type Webhook } from '@/api'
import { usePasswordFields } from '@/auth'
import { GlassActionButton, GlassButton, GlassTabs } from '@/components/liquid-glass'
import { Checkbox } from '@/components/liquid-glass/controls/Checkbox'
import { Switch } from '@/components/liquid-glass/controls/Switch'
import { GlassDateReel } from '@/components/liquid-glass/glass-date-reel'
import {
  GlassDialog,
  GlassDialogClose,
  GlassDialogContent,
  GlassDialogDescription,
  GlassDialogFooter,
  GlassDialogTitle,
  GlassDialogTrigger,
} from '@/components/liquid-glass/glass-dialog'
import { GlassInput, GlassInputError } from '@/components/liquid-glass/glass-input'
import {
  GlassPopover,
  GlassPopoverClose,
  GlassPopoverContent,
  GlassPopoverDescription,
  GlassPopoverTitle,
  GlassPopoverTrigger,
} from '@/components/liquid-glass/glass-popover'
import { GlassSelect } from '@/components/liquid-glass/glass-select'
import { sweepFrom, sweepPage } from '@/components/liquid-glass/glass-sweep'
import { toast } from '@/components/liquid-glass/glass-toast'
import { activityText, BRIEF, clock, describe, nameOf, nextSync, SYNC_INTERVALS, SYNC_WINDOWS, SYNCED, useAppState, useData } from '@/data'
import { format, isLang, languageOptions, LOCALES, useI18n } from '@/i18n'
import { screenMiddle, WAVE_BLUE } from '@/tour'
import { Dot, Panel, PageTitle, StatusPill } from '@/ui'

const BLUE = 'bg-[#2f5bd3] text-white'
const deviceZone = () => Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'

async function connectGoogle(onError: (error: unknown) => void) {
  try {
    location.assign(await api.connectGoogle())
  } catch (error) {
    onError(error)
  }
}

function LanguageSelect({ announce = false }: { announce?: boolean }) {
  const { t, lang, setLang } = useI18n()
  const { act } = useData()
  return (
    <GlassSelect
      label={t.settings.language}
      className="w-full sm:w-72"
      value={lang}
      onValueChange={(value) => {
        if (!isLang(value)) return
        setLang(value)
        const next = LOCALES[value]
        void act(() => api.saveSettings({ language: value }), announce ? `${next.messages.settings.language}: ${next.name}` : undefined)
      }}
      options={languageOptions}
    />
  )
}

function TranslationInvite() {
  const { t } = useI18n()
  return (
    <p className="mt-3 px-1 text-[13px] text-neutral-500">
      {t.settings.translate}{' '}
      <a className="text-[#2f5bd3] underline-offset-2 hover:underline dark:text-[#7c9cf0]" href={`${REPOSITORY}/blob/development/CONTRIBUTING.md#translations`}
        target="_blank" rel="noopener noreferrer">{t.settings.translateLink}</a>
    </p>
  )
}

const REPOSITORY = 'https://github.com/dokkiitech/TORITSUGI_MASTER'

const PENDING_UPDATE = 'toritsugi.update'

type PendingUpdate = { target: string; until: number; known?: string[] }

function readPending(): PendingUpdate | null {
  try {
    const pending = JSON.parse(localStorage.getItem(PENDING_UPDATE) ?? 'null') as PendingUpdate | null
    if (pending?.target) return pending
  } catch {
    return null
  }
  localStorage.removeItem(PENDING_UPDATE)
  return null
}

function UpdateNotice() {
  const { t } = useI18n()
  const state = useAppState()
  const { reload } = useData()
  const version = state.version
  const [pending, setPending] = useState(readPending)
  const canUpdate = Boolean(version?.update_available && version.can_update)
  const done = Boolean(pending && version && version.current === pending.target)
  const updating = Boolean(pending && !done)

  useEffect(() => {
    if (!updating || !pending) return
    let live = true
    const stop = (error?: string) => {
      localStorage.removeItem(PENDING_UPDATE)
      setPending(null)
      if (error) toast.error(format(t.overview.updateFailed, { reason: error }))
    }
    const watch = async () => {
      while (live && Date.now() < pending.until) {
        await new Promise((resolve) => setTimeout(resolve, 5000))
        if (!live) return
        const next = await reload().catch(() => null)
        if (!live) return
        if (next?.version?.current === pending.target) {
          location.reload()
          return
        }
        const status = await api.updateStatus().catch(() => null)
        if (live && status && !status.running && status.status !== 'UPDATE_COMPLETE') {
          stop(status.reason ?? status.status)
          return
        }
      }
      if (live) stop()
    }
    void watch()
    return () => { live = false }
  }, [updating, pending, reload, t])

  const start = async () => {
    if (!version?.latest) return
    try {
      await api.startUpdate()
      const next = { target: version.latest, until: Date.now() + 45 * 60_000, known: Object.keys(t.news) }
      localStorage.setItem(PENDING_UPDATE, JSON.stringify(next))
      setPending(next)
    } catch (error) {
      toast.error(describe(t, error))
    }
  }
  if (done && pending) {
    const dismiss = () => {
      localStorage.removeItem(PENDING_UPDATE)
      setPending(null)
    }
    const news = Object.entries(t.news).filter(([id]) => !pending.known?.includes(id))
    return (
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl bg-emerald-500/10 px-4 py-3 text-sm text-emerald-900 dark:text-emerald-200">
        <div className="min-w-0 flex-1 basis-60">
          <p className={news.length ? 'font-semibold' : undefined}>{format(t.overview.updated, { version: pending.target })}</p>
          {news.length > 0 && (
            <ul className="mt-1 list-disc space-y-1 pl-5">
              {news.map(([id, text]) => <li key={id}>{text}</li>)}
            </ul>
          )}
        </div>
        <span className="flex flex-wrap items-center gap-x-4 gap-y-2 font-semibold">
          <a className="underline-offset-2 hover:underline" href={`${REPOSITORY}/releases/tag/v${pending.target}`} target="_blank" rel="noopener noreferrer">{t.overview.whatsNew}</a>
          <button type="button" className="underline-offset-2 hover:underline" onClick={dismiss}>{t.overview.dismiss}</button>
        </span>
      </div>
    )
  }
  const latest = updating && pending ? pending.target : version?.latest
  if (!latest || !(updating || version?.update_available)) return null
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl bg-[#2f5bd3]/10 px-4 py-3 text-sm text-[#1e3a8a] dark:text-blue-200">
      <p className="min-w-0 flex-1 basis-60">
        {updating
          ? format(t.overview.updating, { latest })
          : format(t.overview.updateAvailable, { latest, current: version?.current ?? '' })}
      </p>
      <span className="flex flex-wrap items-center gap-x-4 gap-y-2 font-semibold">
        <a className="underline-offset-2 hover:underline" href={`${REPOSITORY}/releases/tag/v${latest}`} target="_blank" rel="noopener noreferrer">{t.overview.whatsNew}</a>
        {!canUpdate && !updating && (
          <a className="underline-offset-2 hover:underline" href={`${REPOSITORY}#update-and-uninstall`} target="_blank" rel="noopener noreferrer">{t.overview.howToUpdate}</a>
        )}
        {version && canUpdate && !updating && (
          <GlassDialog alert>
            <GlassDialogTrigger size="sm" material="tinted" className={BLUE}>{t.overview.updateNow}</GlassDialogTrigger>
            <GlassDialogContent>
              <GlassDialogTitle>{format(t.overview.updateTitle, { latest })}</GlassDialogTitle>
              <GlassDialogDescription>{format(t.overview.updateBody, { current: version.current })}</GlassDialogDescription>
              <GlassDialogFooter>
                <GlassDialogClose>{t.common.cancel}</GlassDialogClose>
                <GlassDialogClose variant="solid" onClick={() => void start()}>{t.overview.confirmUpdate}</GlassDialogClose>
              </GlassDialogFooter>
            </GlassDialogContent>
          </GlassDialog>
        )}
      </span>
    </div>
  )
}

function CheckForUpdates() {
  const { t } = useI18n()
  const { act } = useData()
  const [busy, setBusy] = useState(false)
  const check = async () => {
    setBusy(true)
    const next = await act(() => api.checkRelease())
    setBusy(false)
    if (!next?.version) return
    if (next.version.update_available && next.version.latest) {
      toast.success(format(t.settings.updateFound, { latest: next.version.latest }))
    } else {
      toast.success(t.settings.upToDate)
    }
  }
  return (
    <GlassButton disabled={busy} onClick={() => void check()}>
      {busy ? t.settings.checking : t.settings.checkForUpdates}
    </GlassButton>
  )
}

export function Overview() {
  const { t } = useI18n()
  const state = useAppState()
  const { reload } = useData()
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 15_000)
    return () => clearInterval(timer)
  }, [])
  const names = Object.fromEntries(state.accounts.map((a) => [a.calendar_id, nameOf(a)]))
  const times = state.webhooks.filter((w) => w.enabled).map((w) => w.time).sort()
  const stats = [
    { label: t.overview.nextSync, value: state.setup_complete && state.accounts.length >= 2 ? nextSync(state.settings.sync_every, state.settings.timezone, new Date(now)) : t.time.off },
    { label: t.overview.blocks, value: state.blocks },
    { label: t.overview.accounts, value: state.accounts.length },
    { label: t.overview.nextDigest, value: times[0] ?? t.time.off },
  ]
  const onError = (error: unknown) => toast.error(describe(t, error))
  const ready = state.setup_complete && state.accounts.length >= 2
  const syncNow = async () => {
    const before = state.sync.last_run
    const { queued } = await api.syncNow()
    if (queued) toast(t.overview.syncQueued, { duration: BRIEF })
    const until = Date.now() + 420_000
    while (Date.now() < until) {
      await new Promise((resolve) => setTimeout(resolve, 3000))
      const next = await reload()
      if (next.sync.last_run === before || next.sync.rerun_at) continue
      if (next.sync.last_error) throw new Error(format(t.overview.syncError, { error: next.sync.last_error }))
      const result = next.sync.last_result
      toast.success(t.overview.synced, { description: result ? format(t.overview.syncedDetail, { written: result.written, deleted: result.deleted }) : undefined, duration: SYNCED })
      return
    }
    toast(t.overview.syncSlow)
  }
  return (
    <>
      <PageTitle action={ready && (
        <GlassActionButton
          icon={<HugeiconsIcon icon={RefreshIcon} />}
          resetAfter={2500}
          pendingLabel={t.overview.syncing}
          successLabel={t.overview.synced}
          errorLabel={t.overview.syncNow}
          onAction={syncNow}
          onActionError={(error) => toast.error(error instanceof ApiError ? describe(t, error) : error instanceof Error ? error.message : describe(t, error))}
        >
          {t.overview.syncNow}
        </GlassActionButton>
      )}>{t.overview.title}</PageTitle>
      {state.sync.last_error && (
        <p className="mb-3 rounded-2xl bg-amber-500/12 px-4 py-3 text-sm text-amber-800 dark:text-amber-200">
          {format(t.overview.syncError, { error: state.sync.last_error })}
        </p>
      )}
      <UpdateNotice />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {stats.map((s) => (
          <Panel key={s.label}>
            <p className="text-[13px] text-neutral-500 dark:text-neutral-400">{s.label}</p>
            <p className="mt-1 text-3xl font-semibold tracking-tight text-neutral-900 tabular-nums dark:text-white">{s.value}</p>
          </Panel>
        ))}
      </div>
      <div className="mt-3 grid gap-3 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel title={t.overview.health} tour="overview">
          {state.accounts.length === 0 && <p className="text-sm text-neutral-500">{t.overview.noAccounts}</p>}
          <ul className="divide-y divide-black/5 dark:divide-white/10">
            {state.accounts.map((a) => (
              <li key={a.calendar_id} className="flex min-h-14 items-center gap-3 py-2">
                <Dot color={a.color} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-neutral-900 dark:text-white">{nameOf(a)}</p>
                  {a.label && <p className="truncate text-xs text-neutral-500">{a.calendar_id}</p>}
                </div>
                {a.status === 'ok' || a.status === null
                  ? <StatusPill ok>{t.overview.ok}</StatusPill>
                  : (
                    <GlassButton size="sm" material="tinted" className="bg-amber-500 text-white"
                      icon={<HugeiconsIcon icon={RefreshIcon} />} iconPosition="start" onClick={() => connectGoogle(onError)}>
                      {t.overview.reconnect}
                    </GlassButton>
                  )}
              </li>
            ))}
          </ul>
        </Panel>
        <Panel title={t.overview.activity}>
          {state.activity.length === 0 && <p className="text-sm text-neutral-500">{t.activity.empty}</p>}
          <ol className="space-y-3">
            {state.activity.slice(0, 8).map((e, i) => (
              <li key={e.at + e.kind + i} className="flex gap-3 text-sm">
                <span className="w-12 shrink-0 text-neutral-400 tabular-nums">{clock(e.at)}</span>
                <span className="min-w-0 break-words text-neutral-700 dark:text-neutral-300">{activityText(t, e, names)}</span>
              </li>
            ))}
          </ol>
        </Panel>
      </div>
    </>
  )
}

function Nickname({ account, onSave }: { account: Account; onSave: (label: string) => void }) {
  const { t } = useI18n()
  const [draft, setDraft] = useState(account.label)
  return (
    <GlassPopover onOpenChange={(open) => open && setDraft(account.label)}>
      <GlassPopoverTrigger aria-label={`${t.accounts.editNickname}: ${account.calendar_id}`} className="!h-8 w-8 !px-0">
        <HugeiconsIcon icon={PencilEdit02Icon} />
      </GlassPopoverTrigger>
      <GlassPopoverContent>
        <GlassPopoverTitle>{t.accounts.nickname}</GlassPopoverTitle>
        <GlassPopoverDescription>{t.accounts.nicknameLead}</GlassPopoverDescription>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault()
            const label = draft.trim()
            if (label !== account.label) onSave(label)
          }}
        >
          <Field name="nickname">
            <FieldLabel className="sr-only">{t.accounts.nickname}</FieldLabel>
            <GlassInput size="lg" value={draft} onValueChange={setDraft} placeholder={t.accounts.nicknamePlaceholder} maxLength={40} className="w-full" />
          </Field>
          <GlassPopoverClose variant="solid" type="submit">{t.common.done}</GlassPopoverClose>
        </form>
      </GlassPopoverContent>
    </GlassPopover>
  )
}

function Disconnect({ account }: { account: Account }) {
  const { t } = useI18n()
  const { act } = useData()
  return (
    <GlassDialog alert>
      <GlassDialogTrigger size="sm">{t.accounts.remove}</GlassDialogTrigger>
      <GlassDialogContent>
        <GlassDialogTitle>{format(t.accounts.removeTitle, { name: nameOf(account) })}</GlassDialogTitle>
        <GlassDialogDescription>{t.accounts.removeBody}</GlassDialogDescription>
        <GlassDialogFooter>
          <GlassDialogClose>{t.common.cancel}</GlassDialogClose>
          <GlassDialogClose variant="solid" onClick={() => void act(() => api.disconnect(account.calendar_id), `${t.accounts.removed}: ${nameOf(account)}`)}>
            {t.accounts.confirmRemove}
          </GlassDialogClose>
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  )
}

export function Accounts() {
  const { t } = useI18n()
  const { act } = useData()
  const state = useAppState()
  const { master, private_sources: privateSources } = state.settings
  const onError = (error: unknown) => toast.error(describe(t, error))
  return (
    <>
      <PageTitle lead={t.accounts.lead}>{t.accounts.title}</PageTitle>
      <Panel
        title={t.accounts.title}
        action={(
          <GlassButton material="tinted" className={BLUE} icon={<HugeiconsIcon icon={Add01Icon} />} iconPosition="start"
            onClick={() => connectGoogle(onError)}>
            {t.accounts.add}
          </GlassButton>
        )}
      >
        {state.accounts.length === 0 && <p className="text-sm text-neutral-500">{t.accounts.empty}</p>}
        <ul className="divide-y divide-black/5 dark:divide-white/10">
          {state.accounts.map((a) => (
            <li key={a.calendar_id} className="flex min-h-16 flex-wrap items-center gap-x-3 gap-y-2 py-3">
              <Dot color={a.color} />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm font-medium text-neutral-900 dark:text-white">
                  {nameOf(a)}
                  {a.calendar_id === master && (
                    <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#e8553d]/12 px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap text-[#c2402b] dark:text-[#ff8a73]">
                      <HugeiconsIcon icon={CrownIcon} className="size-3" />
                      {t.accounts.master}
                    </span>
                  )}
                </p>
                {a.label && <p className="truncate text-xs text-neutral-500">{a.calendar_id}</p>}
              </div>
              <div className="flex w-full items-center gap-2 pl-5 sm:w-auto sm:pl-0">
                {a.status === 'ok' || a.status === null
                  ? <StatusPill ok>{t.overview.ok}</StatusPill>
                  : (
                    <button type="button" onClick={() => connectGoogle(onError)} className="rounded-full focus-visible:outline-2 focus-visible:outline-[#2f5bd3]">
                      <StatusPill ok={false}>{t.overview.expired} · {t.overview.reconnect}</StatusPill>
                    </button>
                  )}
                <span className="flex-1 sm:hidden" />
                <Nickname
                  account={a}
                  onSave={(label) => void act(() => api.renameAccount(a.calendar_id, label), `${t.accounts.nickname}: ${label || a.calendar_id}`)}
                />
                <Disconnect account={a} />
              </div>
            </li>
          ))}
        </ul>
      </Panel>
      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <Panel title={t.accounts.master} lead={t.accounts.masterLead} tour="accounts">
          <GlassSelect
            label={t.accounts.masterField}
            className="w-full"
            value={master ?? ''}
            onValueChange={(id) => {
              const account = state.accounts.find((a) => a.calendar_id === id)
              void act(() => api.saveSettings({ master: id || null }), `${t.accounts.masterField}: ${account ? nameOf(account) : t.accounts.masterNone}`)
            }}
            options={[
              ...state.accounts.map((a) => ({ value: a.calendar_id, label: a.label ? `${a.label} · ${a.calendar_id}` : a.calendar_id })),
              { value: '', label: t.accounts.masterNone },
            ]}
          />
        </Panel>
        <Panel title={t.accounts.private} lead={t.accounts.privateLead}>
          <div className="flex flex-col gap-3">
            {state.accounts.filter((a) => a.calendar_id !== master).map((a) => (
              <Checkbox
                key={a.calendar_id}
                label={a.label ? `${a.label} (${a.calendar_id})` : a.calendar_id}
                checked={privateSources.includes(a.calendar_id)}
                onChange={(on) => {
                  const next = on ? [...privateSources, a.calendar_id] : privateSources.filter((s) => s !== a.calendar_id)
                  void act(() => api.saveSettings({ private_sources: next }), `${t.accounts.private}: ${nameOf(a)} ${on ? t.common.on : t.common.off}`)
                }}
              />
            ))}
          </div>
        </Panel>
      </div>
    </>
  )
}

function SendTime({ hook, onSave }: { hook: Webhook; onSave: (time: string) => void }) {
  const { t } = useI18n()
  const state = useAppState()
  const [draft, setDraft] = useState(hook.time)
  return (
    <GlassPopover onOpenChange={(open) => open && setDraft(hook.time)}>
      <GlassPopoverTrigger className="tabular-nums">
        <HugeiconsIcon icon={Clock01Icon} />
        {hook.time}
      </GlassPopoverTrigger>
      <GlassPopoverContent>
        <GlassPopoverTitle>{t.notifications.time}</GlassPopoverTitle>
        <GlassPopoverDescription>{t.notifications.timeLead}</GlassPopoverDescription>
        <GlassDateReel
          mode="time"
          aria-label={`${t.notifications.time}: ${hook.name}`}
          minuteStep={state.settings.sync_every as 5 | 10 | 15 | 30}
          value={draft}
          onValueChange={(time) => time && setDraft(time)}
        />
        <GlassPopoverClose variant="solid" onClick={() => draft !== hook.time && onSave(draft)}>
          {t.common.done}
        </GlassPopoverClose>
      </GlassPopoverContent>
    </GlassPopover>
  )
}

function Preview({ hook }: { hook: Webhook | undefined }) {
  const { t, lang } = useI18n()
  const [day, setDay] = useState<AgendaDay | null>(null)
  const [failedFormat, setFailedFormat] = useState<string | null>(null)
  const formatName = hook?.format
  useEffect(() => {
    if (!formatName) return
    let live = true
    api.preview(formatName)
      .then((d) => { if (live) { setDay(d); setFailedFormat(null) } })
      .catch(() => live && setFailedFormat(formatName))
    return () => { live = false }
  }, [formatName])
  if (!hook) return <p className="text-sm text-neutral-500">{t.notifications.previewEmpty}</p>
  if (failedFormat === formatName) return <p className="text-sm text-neutral-500">{t.notifications.previewError}</p>
  if (!day) return <p className="text-sm text-neutral-500">{t.common.loading}</p>
  const date = new Date(day.date + 'T00:00:00')
  const heading = '📅 ' + date.toLocaleDateString(lang === 'ja' ? 'ja-JP' : 'en-US', { month: 'numeric', day: 'numeric', weekday: 'short' })
  const when = (e: AgendaEntry) => (e.all_day ? (lang === 'ja' ? '終日' : 'All day') : `${e.start ?? ''}–${e.end ?? ''}`)
  const line = (e: AgendaEntry, i: number) => (
    <p key={i} className="mt-1"><span className="text-[#949ba4] tabular-nums">{when(e)}</span> {e.private ? (lang === 'ja' ? '予定あり（非公開）' : 'Busy (private)') : e.title || '—'}</p>
  )
  const slack = hook.service === 'slack'
  return (
    <div className={`rounded-xl p-4 font-sans text-[13px] ${slack ? 'bg-white text-neutral-800 ring-1 ring-black/10' : 'bg-[#313338] text-[#dbdee1]'}`}>
      <div className="flex gap-3">
        <div className="grid size-9 shrink-0 place-items-center rounded-full bg-[#2f5bd3] text-xs font-bold text-white">取</div>
        <div className="min-w-0 flex-1">
          <p className={`font-semibold ${slack ? 'text-neutral-900' : 'text-white'}`}>Toritsugi Master <span className={`ml-1 rounded px-1 text-[10px] ${slack ? 'bg-neutral-200' : 'bg-[#5865f2]'}`}>APP</span></p>
          <div className={`mt-1 rounded border-l-4 border-[#2f5bd3] p-3 ${slack ? 'bg-neutral-50' : 'bg-[#2b2d31]'}`}>
            <p className={`font-semibold ${slack ? 'text-neutral-900' : 'text-white'}`}>{heading}</p>
            {'sections' in day
              ? day.sections.map((s) => (
                <div key={s.calendar_id} className="mt-2">
                  <p className={`font-semibold ${slack ? 'text-neutral-900' : 'text-white'}`}>{s.name}{s.events.length ? ` (${s.events.length})` : ''}</p>
                  {s.error
                    ? <p className="mt-1 text-amber-500">⚠️ {s.error}</p>
                    : s.events.length ? s.events.map(line) : <p className="mt-1 text-[#949ba4]">{lang === 'ja' ? '予定なし' : 'No events'}</p>}
                </div>
              ))
              : day.events.map(line)}
          </div>
        </div>
      </div>
    </div>
  )
}

export function Notifications() {
  const { t } = useI18n()
  const { act } = useData()
  const state = useAppState()
  const [hidden, setHidden] = useState<string[]>([])
  const [url, setUrl] = useState('')
  const [name, setName] = useState('')
  const [nameMissing, setNameMissing] = useState({ empty: false, blank: false })
  const hooks = state.webhooks.filter((h) => !hidden.includes(h.id))
  const remove = (hook: Webhook) => {
    setHidden((ids) => [...ids, hook.id])
    let undone = false
    toast(t.notifications.removed, {
      description: hook.name,
      action: { label: t.notifications.undo, onAction: () => { undone = true; setHidden((ids) => ids.filter((id) => id !== hook.id)) } },
      onDismiss: () => {
        if (!undone) void act(() => api.deleteWebhook(hook.id)).then(() => setHidden((ids) => ids.filter((id) => id !== hook.id)))
      },
    })
  }
  const edit = (hook: Webhook, patch: Partial<Pick<Webhook, 'enabled' | 'format' | 'time'>>, saved: string) =>
    void act(() => api.editWebhook(hook.id, patch), `${hook.name}: ${saved}`)
  return (
    <>
      <PageTitle lead={t.notifications.lead}>{t.notifications.title}</PageTitle>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="flex flex-col gap-3">
          {hooks.map((h) => (
            <Panel
              key={h.id}
              title={(
                <span className="flex items-center gap-2">
                  <HugeiconsIcon icon={h.service === 'discord' ? DiscordIcon : SlackIcon} className="size-4" />
                  {h.service === 'discord' ? 'Discord' : 'Slack'} · {h.name}
                </span>
              )}
              inline
              lead={<span className="font-mono text-xs break-all">{h.url}</span>}
              action={<Switch label="" checked={h.enabled} onChange={(enabled) => edit(h, { enabled }, enabled ? t.common.on : t.common.off)} />}
            >
              <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
                <div className="flex items-center gap-3">
                  <span className="text-[13px] text-neutral-500">{t.notifications.format}</span>
                  <GlassTabs
                    aria-label={t.notifications.format}
                    value={h.format}
                    onValueChange={(value: Format) => edit(h, { format: value }, value === 'detailed' ? t.notifications.detailed : t.notifications.list)}
                    options={[
                      { value: 'detailed' as Format, label: t.notifications.detailed },
                      { value: 'list' as Format, label: t.notifications.list },
                    ]}
                  />
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-[13px] text-neutral-500">{t.notifications.time}</span>
                  <SendTime hook={h} onSave={(time) => edit(h, { time }, `${t.notifications.time} ${time}`)} />
                </div>
                <div className="ml-auto flex items-center gap-2">
                  <GlassButton
                    icon={<HugeiconsIcon icon={SentIcon} />}
                    iconPosition="start"
                    onClick={async () => {
                      try {
                        await api.testWebhook(h.id)
                        toast.success(t.notifications.testSent, { description: h.name, duration: BRIEF })
                      } catch (error) {
                        toast.error(describe(t, error))
                      }
                    }}
                  >
                    {t.notifications.test}
                  </GlassButton>
                  <GlassButton aria-label={`${t.notifications.remove}: ${h.name}`} className="w-10 !px-0"
                    icon={<HugeiconsIcon icon={Delete02Icon} />} onClick={() => remove(h)} />
                </div>
              </div>
            </Panel>
          ))}
          <Panel title={t.notifications.add} lead={t.notifications.nameHint} tour="notifications">
            <form
              className="flex flex-col gap-3"
              onSubmit={async (e) => {
                e.preventDefault()
                const added = await act(() => api.addWebhook(url.trim(), name.trim()), t.notifications.added)
                if (added) {
                  setUrl('')
                  setName('')
                }
              }}
            >
              <Field name="url">
                <FieldLabel className="mb-2 block px-1 text-[13px] text-neutral-500">{t.notifications.url}</FieldLabel>
                <GlassInput size="lg" type="url" required value={url} onValueChange={setUrl} placeholder="https://discord.com/api/webhooks/…" className="w-full" />
              </Field>
              <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
                <Field name="name" className="relative min-w-0 flex-1">
                  <FieldLabel className="mb-2 block px-1 text-[13px] text-neutral-500">{t.notifications.name}</FieldLabel>
                  <GlassInput size="lg" required pattern=".*\S.*" value={name} onValueChange={setName} maxLength={60} className="w-full" />
                  <GlassInputError match="valueMissing" onShownChange={(empty) => setNameMissing((m) => ({ ...m, empty }))}>{t.notifications.nameMissing}</GlassInputError>
                  <GlassInputError match="patternMismatch" onShownChange={(blank) => setNameMissing((m) => ({ ...m, blank }))}>{t.notifications.nameMissing}</GlassInputError>
                </Field>
                <GlassButton size="lg" type="submit" material="tinted" icon={<HugeiconsIcon icon={Add01Icon} />} iconPosition="start"
                  className={`${BLUE} transition-[margin] duration-200 sm:mt-0 ${nameMissing.empty || nameMissing.blank ? 'mt-9' : 'mt-0'}`}>
                  {t.notifications.add}
                </GlassButton>
              </div>
            </form>
          </Panel>
        </div>
        <Panel title={t.notifications.preview}>
          <Preview hook={hooks[0]} />
        </Panel>
      </div>
    </>
  )
}

function Passkeys() {
  const { t } = useI18n()
  const [keys, setKeys] = useState<Passkey[] | null>(null)
  const load = useCallback(() => api.passkeys().then(setKeys).catch(() => setKeys([])), [])
  useEffect(() => { void load() }, [load])
  return (
    <Panel title={t.settings.passkeys} lead={t.settings.passkeyLead}
      action={(
        <GlassButton icon={<HugeiconsIcon icon={FingerPrintIcon} />} iconPosition="start"
          onClick={async () => {
            try {
              await api.addPasskey()
              toast.success(t.settings.passkeyAdded, { duration: BRIEF })
              void load()
            } catch (error) {
              toast.error(describe(t, error))
            }
          }}>
          {t.settings.addPasskey}
        </GlassButton>
      )}
    >
      {keys?.length === 0 && <p className="text-sm text-neutral-500">{t.settings.passkeysEmpty}</p>}
      <ul className="divide-y divide-black/5 dark:divide-white/10">
        {keys?.map((k) => (
          <li key={k.id} className="flex min-h-12 items-center gap-3">
            <HugeiconsIcon icon={FingerPrintIcon} className="size-5 text-[#2f5bd3] dark:text-[#7c9cf0]" />
            <span className="min-w-0 flex-1 truncate text-sm text-neutral-800 dark:text-neutral-200">{k.name}</span>
            {k.created_at && <span className="text-xs text-neutral-500 tabular-nums">{format(t.settings.added, { date: new Date(k.created_at).toLocaleDateString() })}</span>}
            <RemovePasskey passkey={k} last={keys.length === 1} onRemoved={() => void load()} />
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function ConnectedApps() {
  const { t } = useI18n()
  const { act } = useData()
  const state = useAppState()
  const [copied, setCopied] = useState(false)
  return (
    <Panel title={t.settings.apps} lead={t.settings.appsLead}>
      <p className="mb-2 px-1 text-[13px] text-neutral-500">{t.settings.mcpUrl}</p>
      <div className="mb-4 flex flex-col items-stretch gap-2 sm:flex-row sm:items-center">
        <code className="min-w-0 flex-1 rounded-2xl break-all bg-black/5 px-4 py-3 text-[13px] dark:bg-white/10">{state.mcp_url}</code>
        <GlassButton icon={<HugeiconsIcon icon={copied ? CheckmarkCircle02Icon : Copy01Icon} />} iconPosition="start"
          onClick={() => {
            void navigator.clipboard?.writeText(state.mcp_url).catch(() => undefined)
            setCopied(true)
          }}>
          {copied ? t.settings.copied : t.settings.copy}
        </GlassButton>
      </div>
      {state.apps.length === 0 && <p className="text-sm text-neutral-500">{t.settings.appsEmpty}</p>}
      <ul className="divide-y divide-black/5 dark:divide-white/10">
        {state.apps.map((app) => (
          <li key={app.id} className="flex min-h-14 items-center gap-3 py-2">
            <HugeiconsIcon icon={PlugSocketIcon} className="size-5 shrink-0 text-[#2f5bd3] dark:text-[#7c9cf0]" />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm text-neutral-800 dark:text-neutral-200">{app.client_name} <span className="text-neutral-500">· {app.redirect_host}</span></span>
              <span className="block text-xs text-neutral-500 tabular-nums">
                {app.last_used
                  ? format(t.settings.lastUsed, { date: new Date(app.last_used).toLocaleDateString() })
                  : format(t.settings.connectedOn, { date: new Date(app.created_at).toLocaleDateString() })}
              </span>
            </span>
            <GlassButton size="sm" onClick={async () => {
              const next = await act(() => api.disconnectApp(app.id))
              if (next) toast.success(format(t.settings.appDisconnected, { app: app.client_name }), { duration: BRIEF })
            }}>{t.settings.disconnectApp}</GlassButton>
          </li>
        ))}
      </ul>
    </Panel>
  )
}

function RemovePasskey({ passkey, last, onRemoved }: { passkey: Passkey; last: boolean; onRemoved: () => void }) {
  const { t } = useI18n()
  const remove = async () => {
    try {
      await api.deletePasskey(passkey.id)
      toast.success(t.settings.passkeyRemoved, { description: passkey.name, duration: BRIEF })
      onRemoved()
    } catch (error) {
      toast.error(describe(t, error))
    }
  }
  return (
    <GlassDialog alert>
      <GlassDialogTrigger size="sm">{t.settings.removePasskey}</GlassDialogTrigger>
      <GlassDialogContent>
        <GlassDialogTitle>{format(t.settings.removePasskeyTitle, { name: passkey.name })}</GlassDialogTitle>
        <GlassDialogDescription>
          {t.settings.removePasskeyBody}
          {last && <><br /><br />{t.settings.removeLastPasskey}</>}
        </GlassDialogDescription>
        <GlassDialogFooter>
          <GlassDialogClose>{t.common.cancel}</GlassDialogClose>
          <GlassDialogClose variant="solid" onClick={() => void remove()}>{t.settings.confirmRemovePasskey}</GlassDialogClose>
        </GlassDialogFooter>
      </GlassDialogContent>
    </GlassDialog>
  )
}

function ChangePassword() {
  const { t } = useI18n()
  const { ok, fields } = usePasswordFields()
  const [current, setCurrent] = useState('')
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  if (!open) return <GlassButton onClick={() => setOpen(true)}>{t.settings.changePassword}</GlassButton>
  return (
    <form
      className="flex w-full flex-col gap-4"
      onSubmit={async (e) => {
        e.preventDefault()
        if (!ok) return
        setBusy(true)
        try {
          await api.changePassword(current, (new FormData(e.currentTarget).get('new-password') as string) ?? '')
          toast.success(t.settings.passwordChanged, { duration: BRIEF })
          setOpen(false)
        } catch (error) {
          toast.error(describe(t, error))
        } finally {
          setBusy(false)
        }
      }}
    >
      <Field name="current-password">
        <FieldLabel className="mb-2 block px-1 text-[13px] text-neutral-500">{t.settings.currentPassword}</FieldLabel>
        <GlassInput size="lg" type="password" required autoComplete="current-password" value={current} onValueChange={setCurrent} clearable={false} className="w-full" />
      </Field>
      {fields}
      <div className="flex justify-end gap-2">
        <GlassButton type="button" onClick={() => setOpen(false)}>{t.common.cancel}</GlassButton>
        <GlassButton type="submit" material="tinted" className={BLUE} disabled={busy || !ok}>{t.settings.save}</GlassButton>
      </div>
    </form>
  )
}

export function Settings({ onRerunSetup, onSignOut }: { onRerunSetup: () => void; onSignOut: () => void }) {
  const { t } = useI18n()
  const { act } = useData()
  const state = useAppState()
  const { sync_every: syncEvery, sync_days: syncDays, timezone } = state.settings
  const here = deviceZone()
  return (
    <>
      <PageTitle>{t.settings.title}</PageTitle>
      <div className="flex max-w-3xl flex-col gap-3">
        <Panel title={t.settings.interval} lead={t.settings.intervalLead}
          action={(
            <GlassTabs
              aria-label={t.settings.interval}
              value={String(syncEvery)}
              onValueChange={(minutes) => void act(() => api.saveSettings({ sync_every: Number(minutes) }), `${t.settings.interval}: ${format(t.settings.minutes, { count: minutes })}`)}
              options={SYNC_INTERVALS.map((m) => ({ value: String(m), label: format(t.settings.minutes, { count: m }) }))}
            />
          )}
        />
        <Panel title={t.settings.window} lead={t.settings.windowLead} tour="preferences"
          action={(
            <GlassTabs
              aria-label={t.settings.window}
              value={String(syncDays)}
              onValueChange={(d) => void act(() => api.saveSettings({ sync_days: Number(d) }), `${t.settings.window}: ${format(t.settings.days, { count: d })}`)}
              options={SYNC_WINDOWS.map((d) => ({ value: String(d), label: format(t.settings.days, { count: d }) }))}
            />
          )}
        />
        <Panel>
          <LanguageSelect announce />
          <TranslationInvite />
        </Panel>
        <Panel title={t.settings.timezone} lead={t.settings.timezoneLead}
          action={(
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-sm text-neutral-700 dark:text-neutral-300">{timezone}</span>
              {here !== timezone && (
                <GlassButton size="sm" onClick={() => void act(() => api.saveSettings({ timezone: here }), `${t.settings.timezone}: ${here}`)}>
                  {format(t.settings.useDevice, { tz: here })}
                </GlassButton>
              )}
            </div>
          )}
        />
        <ConnectedApps />
        <Passkeys />
        <Panel title={t.settings.signIn} lead={state.owner}>
          <div className="flex flex-wrap gap-2">
            <ChangePassword />
            <GlassButton icon={<HugeiconsIcon icon={Logout03Icon} />} iconPosition="start" onClick={onSignOut}>{t.settings.signOut}</GlassButton>
          </div>
        </Panel>
        {state.version && (
          <Panel title={t.settings.version} lead={format(t.settings.versionLead, { current: state.version.current })}
            action={state.version.current !== 'dev' && (
              <div className="flex flex-wrap gap-2">
                <CheckForUpdates />
                <GlassButton asChild>
                  <a href={`${REPOSITORY}/releases/tag/v${state.version.current}`} target="_blank" rel="noopener noreferrer">{t.settings.releaseNotes}</a>
                </GlassButton>
              </div>
            )}
          />
        )}
        <Panel title={t.settings.licenses} lead={t.settings.licensesLead}
          action={(
            <GlassButton asChild>
              <a href="./THIRD_PARTY_LICENSES.txt" target="_blank" rel="noopener">{t.settings.viewLicenses}</a>
            </GlassButton>
          )}
        />
        <Panel title={t.settings.danger} lead={t.settings.rerunLead} className="border-red-500/20"
          action={<GlassButton material="tinted" className="bg-red-600 text-white" onClick={onRerunSetup}>{t.settings.rerun}</GlassButton>}
        />
      </div>
    </>
  )
}

function ClientChecks({ checks, checking, onAgain }: { checks: ClientCheck[] | null; checking: boolean; onAgain: () => void }) {
  const { t } = useI18n()
  const words = t.setup.check
  const failed = checks?.some((c) => c.status === 'fail')
  const unsure = checks?.some((c) => c.status === 'unknown' && c.code)
  return (
    <section className="mt-5 rounded-2xl bg-black/[0.03] p-4 dark:bg-white/5" aria-live="polite" aria-busy={checking}>
      <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{words.title}</h3>
        <GlassButton size="sm" icon={<HugeiconsIcon icon={RefreshIcon} />} iconPosition="start" disabled={checking} onClick={onAgain}>
          {checking ? words.checking : words.again}
        </GlassButton>
      </header>
      {checks && (
        <ul className={`flex flex-col gap-3 transition-opacity ${checking ? 'opacity-50' : ''}`}>
          {checks.map((c) => {
            const icon = c.status === 'ok' ? CheckmarkCircle02Icon : c.status === 'fail' ? CancelCircleIcon : HelpCircleIcon
            const tone = c.status === 'ok' ? 'text-emerald-500' : c.status === 'fail' ? 'text-red-500' : 'text-neutral-400'
            const detail = c.status === 'ok' ? words.ok[c.id] : c.status === 'fail' ? words.fail[c.id]
              : c.code ? format(words.unknown, { code: c.code }) : words.waiting
            return (
              <li key={c.id} className="flex items-start gap-3">
                <HugeiconsIcon icon={icon} className={`mt-0.5 size-5 shrink-0 ${tone}`} />
                <div className="min-w-0">
                  <p className="text-sm font-medium">{words.names[c.id]}</p>
                  <p className="text-[13px] text-neutral-500">{detail}</p>
                </div>
              </li>
            )
          })}
        </ul>
      )}
      {checks && (failed || unsure) && (
        <p className="mt-3 text-[13px] text-neutral-500">{failed ? words.slow : words.unsure}</p>
      )}
    </section>
  )
}

export function Setup({ onDone, initialStep = 0 }: { onDone: () => void; initialStep?: number }) {
  const { t } = useI18n()
  const { act } = useData()
  const state = useAppState()
  const [step, setStep] = useState(initialStep)
  const [copied, setCopied] = useState(false)
  const [clientJson, setClientJson] = useState('')
  const [checks, setChecks] = useState<ClientCheck[] | null>(null)
  const [checking, setChecking] = useState(false)
  const keep = useRef<HTMLDivElement>(null)
  const clientRejected = checks?.some((c) => c.id === 'client' && c.status === 'fail')
  const last = t.setup.steps.length - 1
  const onError = (error: unknown) => toast.error(describe(t, error))
  const check = async () => {
    setChecking(true)
    try {
      const result = await api.checkGoogleClient()
      setChecks(result)
      return result
    } catch (error) {
      onError(error)
      return null
    } finally {
      setChecking(false)
    }
  }
  const next = async () => {
    if (step === 0) {
      if (state.settings.timezone !== deviceZone()) await act(() => api.saveSettings({ timezone: deviceZone() }))
      setStep(1)
      return
    }
    if (step === 1) {
      let fresh = !checks || checks.some((c) => c.status === 'fail')
      if (clientJson.trim()) {
        const saved = await act(() => api.saveGoogleClient(clientJson.trim()), t.setup.clientSaved)
        if (!saved) return
        setClientJson('')
        fresh = true
      } else if (!state.google_client) {
        toast.error(t.errors.no_google_client)
        return
      }
      const result = fresh ? await check() : checks
      if (!result || result.some((c) => c.status === 'fail')) return
      if (fresh && result.some((c) => c.status === 'unknown')) return
      if (fresh) toast.success(t.setup.check.passed, { duration: BRIEF })
      setStep(2)
    }
  }
  return (
    <div className="mx-auto w-full max-w-2xl">
      <PageTitle>{t.setup.title}</PageTitle>
      <ol className="mb-6 grid grid-cols-3 gap-2">
        {t.setup.steps.map((name, i) => (
          <li key={name} className="flex flex-col gap-2">
            <span className={`h-1 rounded-full transition-colors ${i <= step ? 'bg-[#2f5bd3]' : 'bg-black/10 dark:bg-white/15'}`} />
            <span className={`text-xs ${i === step ? 'font-semibold text-neutral-900 dark:text-white' : 'text-neutral-500'}`}>{i + 1}. {name}</span>
          </li>
        ))}
      </ol>
      <Panel className="p-6">
        {step === 0 && (
          <>
            <p className="mb-5 text-sm text-neutral-600 dark:text-neutral-300">{t.setup.languageLead}</p>
            <LanguageSelect />
            <TranslationInvite />
          </>
        )}
        {step === 1 && (
          <>
            <p className="mb-5 text-sm text-neutral-600 dark:text-neutral-300">{t.setup.oauthLead}</p>
            <p className="mb-2 px-1 text-[13px] text-neutral-500">{t.setup.redirect}</p>
            <div className="mb-5 flex flex-col items-stretch gap-2 sm:flex-row sm:items-center">
              <code className="min-w-0 flex-1 rounded-2xl break-all bg-black/5 px-4 py-3 text-[13px] dark:bg-white/10">{state.redirect_uri}</code>
              <GlassButton size="lg" icon={<HugeiconsIcon icon={copied ? CheckmarkCircle02Icon : Copy01Icon} />} iconPosition="start"
                onClick={() => {
                  void navigator.clipboard?.writeText(state.redirect_uri).catch(() => undefined)
                  setCopied(true)
                }}>
                {copied ? t.setup.copied : t.setup.copy}
              </GlassButton>
            </div>
            {state.google_client && (
              <p className={`mb-3 flex items-center gap-2 px-1 text-[13px] ${clientRejected ? 'text-red-600 dark:text-red-400' : 'text-emerald-700 dark:text-emerald-400'}`}>
                <HugeiconsIcon icon={clientRejected ? CancelCircleIcon : CheckmarkCircle02Icon} className="size-4 shrink-0" />
                <span className="min-w-0 break-all">{format(t.setup.clientRegistered, { id: state.google_client.client_id })}</span>
              </p>
            )}
            <label className="mb-2 block px-1 text-[13px] text-neutral-500" htmlFor="client-json">{t.setup.clientJson}</label>
            <textarea id="client-json" rows={5} placeholder={t.setup.clientJsonHint} value={clientJson} onChange={(e) => setClientJson(e.target.value)}
              className="w-full resize-none rounded-2xl border border-black/10 bg-white/60 p-4 font-mono text-[13px] outline-none focus:border-[#2f5bd3] dark:border-white/10 dark:bg-white/5" />
            {(checks || checking) && <ClientChecks checks={checks} checking={checking} onAgain={() => void check()} />}
          </>
        )}
        {step === 2 && (
          <>
            <p className="mb-5 text-sm text-neutral-600 dark:text-neutral-300">{t.setup.calendarsLead}</p>
            <ul className="mb-4 flex flex-col gap-2">
              {state.accounts.map((a) => (
                <li key={a.calendar_id} className="flex items-center gap-3 rounded-2xl bg-black/[0.03] px-4 py-3 dark:bg-white/5">
                  <Dot color={a.color} />
                  <span className="min-w-0 flex-1 truncate text-sm">{a.calendar_id}</span>
                  <HugeiconsIcon icon={CheckmarkCircle02Icon} className="size-5 shrink-0 text-emerald-500" />
                </li>
              ))}
            </ul>
            <GlassButton icon={<HugeiconsIcon icon={Add01Icon} />} iconPosition="start" onClick={() => connectGoogle(onError)}>{t.accounts.add}</GlassButton>
            {state.accounts.length < 2 && <p className="mt-3 px-1 text-[13px] text-neutral-500">{t.setup.needTwo}</p>}
          </>
        )}
        <footer className="mt-8 flex flex-wrap items-center justify-between gap-3">
          {step > 0
            ? <GlassButton size="lg" icon={<HugeiconsIcon icon={ArrowLeft02Icon} />} iconPosition="start" onClick={() => setStep(step - 1)}>{t.setup.back}</GlassButton>
            : <span />}
          {step < last
            ? <GlassButton size="lg" material="tinted" className={BLUE} onClick={() => void next()}>{t.setup.next}</GlassButton>
            : (
              <div ref={keep} data-sweep-keep="" className="ml-auto">
                <GlassActionButton
                  size="lg"
                  material="tinted"
                  className={BLUE}
                  disabled={state.accounts.length < 2}
                  pendingLabel={t.setup.starting}
                  successLabel={t.setup.started}
                  onAction={() => {
                    const work = api.completeSetup()
                    const change = () => flushSync(onDone)
                    const played = keep.current && sweepPage({
                      ...sweepFrom(keep.current, 'center'),
                      at: screenMiddle(),
                      under: null,
                      colors: WAVE_BLUE,
                      work,
                      change,
                    })
                    if (!played) void work.then(change)
                    work.catch(onError)
                    return work
                  }}
                >
                  {t.setup.start}
                </GlassActionButton>
              </div>
            )}
        </footer>
      </Panel>
    </div>
  )
}

