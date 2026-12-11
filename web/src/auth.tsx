import { HugeiconsIcon } from '@hugeicons/react'
import { Cancel01Icon, CheckmarkCircle02Icon, FingerPrintIcon, Globe02Icon, Mail01Icon, SquareLock02Icon, Tick02Icon } from '@hugeicons/core-free-icons'
import { Field, FieldLabel } from '@ui-sdk/react/field'
import { useEffect, useMemo, useState, type ReactNode } from 'react'

import { api, type ConnectRequest, type SignInResult } from '@/api'
import { GlassActionButton, GlassButton } from '@/components/liquid-glass'
import { GlassInput, GlassInputError } from '@/components/liquid-glass/glass-input'
import { toast } from '@/components/liquid-glass/glass-toast'
import { describe } from '@/data'
import { format, useI18n } from '@/i18n'
import { Mark } from '@/ui'
import { passkeysSupported } from '@/webauthn'

const BLUE = 'bg-[#2f5bd3] text-white'

function AuthCard({ title, lead, children }: { title: string; lead: string; children: ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-md py-6 sm:py-12">
      <div className="rounded-3xl border border-black/5 bg-white/80 p-6 shadow-[0_1px_2px_rgba(0,0,0,0.04)] sm:p-8 dark:border-white/10 dark:bg-white/[0.04]">
        <Mark className="mb-5 size-10" />
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-900 [text-wrap:balance] dark:text-white">{title}</h1>
        <p className="mt-1.5 mb-6 text-sm leading-relaxed text-neutral-600 dark:text-neutral-300">{lead}</p>
        {children}
      </div>
    </div>
  )
}

const label = 'mb-2 block px-1 text-[13px] font-medium text-neutral-600 dark:text-neutral-300'

export function SignIn({ onSignedIn, onForgot }: { onSignedIn: (result: SignInResult) => void; onForgot: () => void }) {
  const { t } = useI18n()
  const a = t.auth.signIn
  const [busy, setBusy] = useState(false)
  const attempt = async (run: () => Promise<SignInResult>) => {
    setBusy(true)
    try {
      onSignedIn(await run())
    } catch (error) {
      toast.error(describe(t, error))
      setBusy(false)
    }
  }
  return (
    <AuthCard title={a.title} lead={a.lead}>
      {passkeysSupported() && (
        <>
          <GlassButton size="lg" material="tinted" className={`w-full ${BLUE}`} icon={<HugeiconsIcon icon={FingerPrintIcon} />} iconPosition="start"
            disabled={busy} onClick={() => void attempt(async () => { await api.passkeySignIn(); return 'ok' })}>
            {a.passkey}
          </GlassButton>
          <div className="my-6 flex items-center gap-3 text-xs text-neutral-400" aria-hidden>
            <span className="h-px flex-1 bg-black/10 dark:bg-white/10" />
            {a.or}
            <span className="h-px flex-1 bg-black/10 dark:bg-white/10" />
          </div>
        </>
      )}
      <form
        className="flex flex-col gap-5"
        onSubmit={(e) => {
          e.preventDefault()
          const form = new FormData(e.currentTarget)
          void attempt(() => api.signIn(String(form.get('email') ?? '').trim(), String(form.get('password') ?? '')))
        }}
      >
        <Field name="email" className="relative">
          <FieldLabel className={label}>{a.email}</FieldLabel>
          <GlassInput size="lg" type="email" required autoComplete="username webauthn" placeholder="you@example.com"
            start={<HugeiconsIcon icon={Mail01Icon} />} clearable={false} className="w-full" />
          <GlassInputError match="valueMissing">{a.emailMissing}</GlassInputError>
          <GlassInputError match="typeMismatch">{a.emailInvalid}</GlassInputError>
        </Field>
        <Field name="password" className="relative">
          <FieldLabel className={label}>{a.password}</FieldLabel>
          <GlassInput size="lg" type="password" required autoComplete="current-password"
            start={<HugeiconsIcon icon={SquareLock02Icon} />} clearable={false} className="w-full" />
          <GlassInputError match="valueMissing">{a.passwordMissing}</GlassInputError>
        </Field>
        <GlassButton size="lg" type="submit" className="w-full" disabled={busy}>{a.submit}</GlassButton>
      </form>
      <button type="button" onClick={onForgot} className="mt-4 w-full rounded-full py-1 text-center text-sm text-[#2f5bd3] hover:underline focus-visible:outline-2 focus-visible:outline-[#2f5bd3] dark:text-[#7c9cf0]">
        {t.auth.forgot.link}
      </button>
      <p className="mt-5 text-center text-xs leading-relaxed text-neutral-500">{a.firstTime}</p>
    </AuthCard>
  )
}

const RULES = {
  length: (p: string) => p.length >= 8,
  upper: (p: string) => /[A-Z]/.test(p),
  lower: (p: string) => /[a-z]/.test(p),
  number: (p: string) => /\d/.test(p),
  symbol: (p: string) => /[^A-Za-z0-9]/.test(p),
}

export function usePasswordFields() {
  const { t } = useI18n()
  const a = t.auth.newPassword
  const [password, setPassword] = useState('')
  const [again, setAgain] = useState('')
  const met = Object.entries(RULES).map(([key, ok]) => ({ key: key as keyof typeof RULES, ok: ok(password) }))
  const mismatch = again.length > 0 && again !== password
  const ok = met.every((r) => r.ok) && again === password
  const fields = (
    <>
      <Field name="new-password">
        <FieldLabel className={label}>{a.password}</FieldLabel>
        <GlassInput size="lg" type="password" required autoComplete="new-password" value={password} onValueChange={setPassword}
          start={<HugeiconsIcon icon={SquareLock02Icon} />} clearable={false} className="w-full" />
      </Field>
      <ul className="grid grid-cols-1 gap-1.5 px-1 sm:grid-cols-2" aria-live="polite">
        {met.map(({ key, ok: passed }) => (
          <li key={key} className={`flex items-center gap-2 text-[13px] transition-colors ${passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-neutral-500'}`}>
            <HugeiconsIcon icon={passed ? Tick02Icon : Cancel01Icon} className="size-3.5" />
            {a.rules[key]}
          </li>
        ))}
      </ul>
      <Field name="confirm-password" invalid={mismatch}>
        <FieldLabel className={label}>{a.confirm}</FieldLabel>
        <GlassInput size="lg" type="password" required autoComplete="new-password" value={again} onValueChange={setAgain}
          start={<HugeiconsIcon icon={SquareLock02Icon} />} clearable={false} className="w-full" />
        {mismatch && <p className="mt-2 px-1 text-[13px] text-red-600 dark:text-red-400">{a.mismatch}</p>}
      </Field>
    </>
  )
  return { ok, fields, password }
}

export function NewPassword({ onDone }: { onDone: () => void }) {
  const { t } = useI18n()
  const a = t.auth.newPassword
  const { ok, fields, password } = usePasswordFields()
  const [busy, setBusy] = useState(false)
  return (
    <AuthCard title={a.title} lead={a.lead}>
      <form
        className="flex flex-col gap-5"
        onSubmit={async (e) => {
          e.preventDefault()
          if (!ok) return
          setBusy(true)
          try {
            await api.newPassword(password)
            onDone()
          } catch (error) {
            toast.error(describe(t, error))
            setBusy(false)
          }
        }}
      >
        {fields}
        <GlassButton size="lg" type="submit" material="tinted" className={`w-full ${BLUE}`} disabled={busy || !ok}>
          {a.submit}
        </GlassButton>
      </form>
    </AuthCard>
  )
}

export function ForgotPassword({ onDone, onBack }: { onDone: () => void; onBack: () => void }) {
  const { t } = useI18n()
  const a = t.auth.forgot
  const [email, setEmail] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const { ok, fields, password } = usePasswordFields()
  const back = (
    <button type="button" onClick={onBack} className="mt-5 w-full rounded-full py-1 text-center text-sm text-neutral-500 hover:text-neutral-900 focus-visible:outline-2 focus-visible:outline-[#2f5bd3] dark:hover:text-white">
      {a.back}
    </button>
  )
  const run = async (work: () => Promise<void>) => {
    setBusy(true)
    try {
      await work()
    } catch (error) {
      toast.error(describe(t, error))
    } finally {
      setBusy(false)
    }
  }
  if (email === null) {
    return (
      <AuthCard title={a.title} lead={a.lead}>
        <form
          className="flex flex-col gap-5"
          onSubmit={(e) => {
            e.preventDefault()
            const address = String(new FormData(e.currentTarget).get('email') ?? '').trim()
            void run(async () => {
              await api.forgot(address)
              setEmail(address)
            })
          }}
        >
          <Field name="email" className="relative">
            <FieldLabel className={label}>{t.auth.signIn.email}</FieldLabel>
            <GlassInput size="lg" type="email" required autoComplete="username" placeholder="you@example.com"
              start={<HugeiconsIcon icon={Mail01Icon} />} clearable={false} className="w-full" />
            <GlassInputError match="valueMissing">{t.auth.signIn.emailMissing}</GlassInputError>
            <GlassInputError match="typeMismatch">{t.auth.signIn.emailInvalid}</GlassInputError>
          </Field>
          <GlassButton size="lg" type="submit" material="tinted" className={`w-full ${BLUE}`} disabled={busy}>{a.send}</GlassButton>
        </form>
        {back}
      </AuthCard>
    )
  }
  return (
    <AuthCard title={a.sentTitle} lead={format(a.sentLead, { email })}>
      <form
        className="flex flex-col gap-5"
        onSubmit={(e) => {
          e.preventDefault()
          if (!ok) return
          const code = String(new FormData(e.currentTarget).get('code') ?? '').trim()
          void run(async () => {
            await api.confirmForgot(email, code, password)
            onDone()
          })
        }}
      >
        <Field name="code" className="relative">
          <FieldLabel className={label}>{a.code}</FieldLabel>
          <GlassInput size="lg" required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6}
            placeholder="123456" clearable={false} className="w-full font-mono tracking-[0.3em]" />
          <GlassInputError match="valueMissing">{a.codeMissing}</GlassInputError>
          <GlassInputError match="patternMismatch">{a.codeMissing}</GlassInputError>
        </Field>
        {fields}
        <GlassButton size="lg" type="submit" material="tinted" className={`w-full ${BLUE}`} disabled={busy || !ok}>{a.submit}</GlassButton>
      </form>
      {back}
    </AuthCard>
  )
}

export function AddPasskey({ onDone }: { onDone: () => void }) {
  const { t } = useI18n()
  const a = t.auth.passkey
  return (
    <AuthCard title={a.title} lead={a.lead}>
      <div className="mb-6 grid place-items-center rounded-2xl bg-[#2f5bd3]/8 py-8 text-[#2f5bd3] dark:bg-[#7c9cf0]/10 dark:text-[#7c9cf0]">
        <HugeiconsIcon icon={FingerPrintIcon} className="size-14" />
      </div>
      <div className="flex flex-col items-stretch gap-3">
        {passkeysSupported() && (
          <GlassActionButton
            size="lg"
            material="tinted"
            className={BLUE}
            pendingLabel={a.registering}
            successLabel={a.registered}
            onAction={async () => {
              await api.addPasskey()
              setTimeout(onDone, 900)
            }}
            onActionError={(error) => toast.error(describe(t, error))}
          >
            {a.register}
          </GlassActionButton>
        )}
        <GlassButton size="lg" onClick={onDone}>{a.later}</GlassButton>
      </div>
      <p className="mt-5 text-xs leading-relaxed text-neutral-500">{a.note}</p>
    </AuthCard>
  )
}

const CONNECT = 'toritsugi.connect'

export function rememberConnect(params: URLSearchParams) {
  const request = Object.fromEntries(['client_id', 'redirect_uri', 'code_challenge', 'state', 'scope', 'resource']
    .filter((k) => params.get(k)).map((k) => [k, params.get(k)]))
  sessionStorage.setItem(CONNECT, JSON.stringify(request))
}

export const pendingConnect = () => sessionStorage.getItem(CONNECT) !== null

export function Connect({ onCancel }: { onCancel: () => void }) {
  const { t } = useI18n()
  const c = t.connect
  const request = useMemo<ConnectRequest | null>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(CONNECT) ?? 'null')
    } catch {
      return null
    }
  }, [])
  const [client, setClient] = useState<{ client_name: string; redirect_host: string } | null>(null)
  const [invalid, setInvalid] = useState(!request)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (request) api.connectClient(request).then(setClient).catch(() => setInvalid(true))
  }, [request])
  const answer = async (run: (r: ConnectRequest) => Promise<{ redirect: string }>) => {
    if (!request) return
    setBusy(true)
    try {
      const { redirect } = await run(request)
      sessionStorage.removeItem(CONNECT)
      location.assign(redirect)
    } catch (error) {
      toast.error(describe(t, error))
      setBusy(false)
    }
  }
  if (invalid) {
    return (
      <AuthCard title={c.invalidTitle} lead={c.invalid}>
        <GlassButton size="lg" className="w-full" onClick={() => { sessionStorage.removeItem(CONNECT); onCancel() }}>{c.home}</GlassButton>
      </AuthCard>
    )
  }
  if (!client) return <p className="py-16 text-center text-sm text-neutral-500">{t.common.loading}</p>
  return (
    <AuthCard title={format(c.title, { app: client.client_name })} lead={format(c.lead, { app: client.client_name })}>
      <p className={label}>{c.returnsTo}</p>
      <div className="mb-2 flex items-center gap-2 rounded-2xl bg-black/5 px-4 py-3 dark:bg-white/10">
        <HugeiconsIcon icon={Globe02Icon} className="size-4 shrink-0 text-neutral-500" />
        <code className="min-w-0 font-semibold break-all text-[15px] text-neutral-900 dark:text-white">{client.redirect_host}</code>
      </div>
      <p className="mb-6 px-1 text-[13px] text-neutral-500">{format(c.returnsToLead, { app: client.client_name })}</p>
      <p className={label}>{c.can}</p>
      <ul className="mb-4 flex flex-col gap-2 px-1 text-sm text-neutral-700 dark:text-neutral-200">
        {[c.read, c.status].map((line) => (
          <li key={line} className="flex gap-2">
            <HugeiconsIcon icon={CheckmarkCircle02Icon} className="mt-0.5 size-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
            {line}
          </li>
        ))}
      </ul>
      <p className="mb-6 px-1 text-sm text-neutral-600 dark:text-neutral-300">{c.cannot}</p>
      <div className="flex flex-col gap-2 sm:flex-row-reverse">
        <GlassButton size="lg" material="tinted" className={`w-full sm:flex-1 ${BLUE}`} disabled={busy} onClick={() => void answer(api.approveConnect)}>{c.allow}</GlassButton>
        <GlassButton size="lg" className="w-full sm:flex-1" disabled={busy} onClick={() => void answer(api.denyConnect)}>{c.deny}</GlassButton>
      </div>
    </AuthCard>
  )
}
