import { HugeiconsIcon } from '@hugeicons/react'
import { DashboardSquare01Icon, Notification03Icon, Settings01Icon, UserMultipleIcon } from '@hugeicons/core-free-icons'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import { api, type SignInResult } from '@/api'
import { AddPasskey, Connect, ForgotPassword, NewPassword, pendingConnect, rememberConnect, SignIn } from '@/auth'
import { GlassToaster, toast } from '@/components/liquid-glass/glass-toast'
import { BRIEF, DataProvider, describe, useData } from '@/data'
import { I18n, initialLang, isLang, LOCALES, saveLang, type Lang } from '@/i18n'
import { Accounts, Notifications, Overview, Settings, Setup } from '@/screens'
import { Tour, TOUR_PAGES } from '@/tour'
import { Mark } from '@/ui'

const pages = ['overview', 'accounts', 'notifications', 'preferences', 'setup', 'sign-in', 'new-password', 'add-passkey', 'reset-password', 'connect', 'loading'] as const
type Page = (typeof pages)[number]
const signedOutPages: readonly Page[] = ['sign-in', 'new-password', 'reset-password']
const bare: readonly Page[] = ['setup', 'sign-in', 'new-password', 'add-passkey', 'reset-password', 'connect', 'loading']
const icons = { overview: DashboardSquare01Icon, accounts: UserMultipleIcon, notifications: Notification03Icon, preferences: Settings01Icon }

function readHash() {
  const [name, query = ''] = location.hash.slice(1).split('?')
  return { page: (pages.includes(name as Page) ? name : null) as Page | null, params: new URLSearchParams(query) }
}

function Shell({ lang, setLang }: { lang: Lang; setLang: (lang: Lang) => void }) {
  const t = LOCALES[lang].messages
  const { state, setState, reload } = useData()
  const [page, setPage] = useState<Page>('loading')
  const [tour, setTour] = useState<number | null>(null)
  const [setupStep, setSetupStep] = useState(() => {
    const { page: wanted, params } = readHash()
    return params.get('connected') || (params.get('error') && wanted === 'setup') ? 2 : 0
  })

  const go = useCallback((next: Page, replace = true) => {
    setPage(next)
    history[replace ? 'replaceState' : 'pushState'](null, '', `#${next}`)
  }, [])

  const enter = useCallback(async (preferred?: Page | null) => {
    const next = await reload()
    if (isLang(next.settings.language) && next.settings.language !== lang) setLang(next.settings.language)
    if (pendingConnect()) return go('connect')
    if (!next.setup_complete) return go('setup')
    go(preferred && !bare.includes(preferred) ? preferred : 'overview')
  }, [reload, go, lang, setLang])

  const booted = useRef(false)
  useEffect(() => {
    if (booted.current) return
    booted.current = true
    const { page: wanted, params } = readHash()
    if (wanted === 'connect') rememberConnect(params)
    const connected = params.get('connected')
    const error = params.get('error')
    if (connected) {
      toast.success(t.accounts.connectedToast, { description: connected, duration: BRIEF })
    }
    if (error) {
      toast.error((t.errors as Record<string, string>)[error] ?? error)
    }
    api.me().then((me) => {
      if (!me) return go(wanted && signedOutPages.includes(wanted) ? wanted : 'sign-in')
      return enter(wanted)
    }).catch((err) => toast.error(describe(t, err)))
  }, [enter, go, t])

  useEffect(() => {
    const sync = () => {
      const { page: wanted } = readHash()
      if (wanted && wanted !== page && !bare.includes(wanted) && state?.setup_complete) setPage(wanted)
    }
    addEventListener('hashchange', sync)
    return () => removeEventListener('hashchange', sync)
  }, [page, state])

  const tourStep = (step: number) => {
    setTour(step)
    go(TOUR_PAGES[step])
  }
  const signedIn = (result: SignInResult) => (result === 'new_password' ? go('new-password') : void enter())
  const signOut = async () => {
    await api.signOut().catch(() => undefined)
    setTour(null)
    go('sign-in')
  }
  const ready = state !== null && !bare.includes(page)

  return (
    <div className="grid min-h-dvh grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(0,1fr)] bg-[#f4f5f8] bg-[radial-gradient(60rem_40rem_at_10%_-10%,rgba(47,91,211,0.16),transparent_60%),radial-gradient(50rem_36rem_at_100%_110%,rgba(232,85,61,0.13),transparent_60%)] text-neutral-900 dark:bg-[#0d0f14] dark:bg-[radial-gradient(60rem_40rem_at_10%_-10%,rgba(47,91,211,0.30),transparent_60%),radial-gradient(50rem_36rem_at_100%_110%,rgba(232,85,61,0.18),transparent_60%)] dark:text-neutral-100">
      <header className="flex h-16 min-w-0 items-center gap-3 px-4 sm:px-6">
        <a href={ready ? '#overview' : undefined} className="flex items-center gap-2.5">
          <Mark className="size-8" />
          <span className="leading-tight">
            <span className="block text-[15px] font-semibold">{t.product}</span>
            <span className="hidden text-[11px] text-neutral-500 sm:block">{t.tagline}</span>
          </span>
        </a>
      </header>

      {page === 'loading' && <main className="grid place-items-center px-4 text-sm text-neutral-500">{t.common.loading}</main>}
      {page === 'sign-in' && (
        <main className="px-4 sm:px-6">
          <SignIn onSignedIn={signedIn} onForgot={() => go('reset-password')} />
        </main>
      )}
      {page === 'reset-password' && (
        <main className="px-4 sm:px-6">
          <ForgotPassword
            onBack={() => go('sign-in')}
            onDone={() => {
              toast.success(t.auth.forgot.changed, { description: t.auth.forgot.changedLead, duration: 4000 })
              go('sign-in')
            }}
          />
        </main>
      )}
      {page === 'new-password' && (
        <main className="px-4 sm:px-6">
          <NewPassword onDone={() => go('add-passkey')} />
        </main>
      )}
      {page === 'add-passkey' && (
        <main className="px-4 sm:px-6">
          <AddPasskey onDone={() => void enter()} />
        </main>
      )}
      {page === 'connect' && (
        <main className="px-4 sm:px-6">
          <Connect onCancel={() => void enter()} />
        </main>
      )}
      {page === 'setup' && state && (
        <main className="min-w-0 px-4 py-6 sm:px-6 sm:py-10">
          <Setup
            initialStep={setupStep}
            onDone={() => {
              setState({ ...state, setup_complete: true })
              void reload()
              tourStep(0)
            }}
          />
        </main>
      )}
      {ready && (
        <div className="grid min-h-0 content-start gap-3 px-4 pb-6 sm:px-6 md:grid-cols-[220px_minmax(0,1fr)]">
          <nav aria-label="Main" className="grid min-w-0 grid-cols-4 gap-1 self-start md:flex md:flex-col">
            {(['overview', 'accounts', 'notifications', 'preferences'] as const).map((p) => (
              <a
                key={p}
                href={`#${p}`}
                aria-current={page === p ? 'page' : undefined}
                className={`flex min-w-0 flex-col items-center gap-1 rounded-2xl px-1 py-2 text-center text-[11px] transition-colors md:flex-row md:gap-2.5 md:px-3.5 md:py-2.5 md:text-left md:text-sm ${page === p
                  ? 'bg-white font-semibold shadow-sm dark:bg-white/10'
                  : 'text-neutral-600 hover:bg-black/5 dark:text-neutral-400 dark:hover:bg-white/5'}`}
              >
                <HugeiconsIcon icon={icons[p]} className="size-[18px]" />
                <span className="max-w-full truncate">{t.nav[p]}</span>
              </a>
            ))}
          </nav>
          <main className={`min-w-0 py-2 ${tour === null ? '' : 'pb-64'}`}>
            {page === 'overview' && <Overview />}
            {page === 'accounts' && <Accounts />}
            {page === 'notifications' && <Notifications />}
            {page === 'preferences' && <Settings onRerunSetup={() => { setSetupStep(0); go('setup') }} onSignOut={() => void signOut()} />}
          </main>
        </div>
      )}
      {tour !== null && ready && <Tour step={tour} onStep={tourStep} onEnd={() => { setTour(null); go('overview') }} />}
    </div>
  )
}

export default function App() {
  const [lang, setLangState] = useState<Lang>(initialLang)
  const i18n = useMemo(() => {
    const setLang = (next: Lang) => {
      saveLang(next)
      setLangState(next)
    }
    return { t: LOCALES[lang].messages, lang, setLang }
  }, [lang])
  useEffect(() => {
    document.documentElement.lang = lang
    document.title = i18n.t.product
  }, [lang, i18n.t])
  const signedOut = useCallback(() => {
    history.replaceState(null, '', '#sign-in')
    location.reload()
  }, [])
  return (
    <I18n.Provider value={i18n}>
      <DataProvider onSignedOut={signedOut}>
        <Shell lang={lang} setLang={i18n.setLang} />
      </DataProvider>
      <GlassToaster aria-label={i18n.t.notifications.title} title={i18n.t.notifications.title} maxVisible={5} />
    </I18n.Provider>
  )
}
