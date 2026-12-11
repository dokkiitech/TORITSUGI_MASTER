import { HugeiconsIcon } from '@hugeicons/react'
import { ArrowLeft02Icon, ArrowRight02Icon } from '@hugeicons/core-free-icons'
import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { flushSync } from 'react-dom'

import { followGlass, GlassButton } from '@/components/liquid-glass'
import { COHESION } from '@/components/liquid-glass/engine'
import { sweepFrom, sweepPage, warmSweep } from '@/components/liquid-glass/glass-sweep'
import { format, useI18n } from '@/i18n'
import { useData } from '@/data'

export const TOUR_PAGES = ['overview', 'accounts', 'notifications', 'preferences'] as const
export type TourPage = (typeof TOUR_PAGES)[number]

export const WAVE_BLUE = ['#1a3a8f', '#2f5bd3', '#7c9cf0', '#dfe7fd']
export const screenMiddle = () => ({ x: innerWidth / 2, y: innerHeight / 2 })
const TURN = {
  gather: 0, hold: 0, strike: 0, snap: 0, release: 1,
  wave: { travel: 2.4, rimFade: 1.6, hairlineLinger: 0.5, hairlineFade: 1.2, particleLife: 1.6 },
}
const GAP = 16

let webgl2: boolean | undefined
const canTurn = () => {
  webgl2 ??= !!document.createElement('canvas').getContext('webgl2')
  return webgl2 && !document.hidden && 'startViewTransition' in document && !matchMedia('(prefers-reduced-motion: reduce)').matches
}

function turn(control: HTMLElement, change: () => void): HTMLElement | null | false {
  const flushed = () => flushSync(change)
  if (!canTurn()) {
    flushed()
    return null
  }
  const from = sweepFrom(control, 'center')
  const played = sweepPage({
    ...from,
    at: screenMiddle(),
    under: null,
    colors: WAVE_BLUE,
    tune: TURN,
    work: Promise.resolve(),
    change: flushed,
  })
  return played ? (from.keep instanceof HTMLElement ? from.keep : null) : false
}

function whenFree(held: HTMLElement | null, done: () => void) {
  if (!held?.inert) return done()
  const watch = new MutationObserver(() => {
    if (held.inert && held.isConnected) return
    watch.disconnect()
    done()
  })
  watch.observe(held, { attributes: true, attributeFilter: ['inert'] })
}

function placeBy(target: Element | null, card: HTMLElement): CSSProperties {
  const w = card.offsetWidth
  const h = card.offsetHeight
  const foot = { left: (innerWidth - w) / 2, top: innerHeight - h - GAP }
  if (!target) return foot
  const r = target.getBoundingClientRect()
  const left = Math.min(Math.max(r.left + (r.width - w) / 2, GAP), innerWidth - w - GAP)
  const below = innerHeight - r.bottom
  const above = r.top
  if (below >= h + 2 * GAP && below >= above) return { left, top: r.bottom + GAP }
  if (above >= h + 2 * GAP) return { left, top: r.top - GAP - h }
  if (below >= h + 2 * GAP) return { left, top: r.bottom + GAP }
  return foot
}

export function Tour({ step, onStep, onEnd }: {
  step: number
  onStep: (step: number) => void
  onEnd: () => void
}) {
  const { t } = useI18n()
  const syncEvery = useData().state?.settings.sync_every ?? 5
  const steps = t.tour.steps
  const last = step === steps.length - 1
  const card = useRef<HTMLDivElement>(null)
  const [place, setPlace] = useState<CSSProperties | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => warmSweep(), [])
  useEffect(() => {
    const was = COHESION.on
    COHESION.on = false
    return () => {
      COHESION.on = was
    }
  }, [])

  useLayoutEffect(() => {
    const target = document.querySelector(`[data-tour="${TOUR_PAGES[step]}"]`)
    target?.setAttribute('data-tour-active', '')
    target?.scrollIntoView({ block: 'nearest' })
    const follow = () => {
      if (!card.current) return
      setPlace(placeBy(target, card.current))
      followGlass(card.current)
    }
    follow()
    const settle = new ResizeObserver(follow)
    for (const element of [document.body, target, card.current]) if (element) settle.observe(element)
    addEventListener('resize', follow)
    addEventListener('scroll', follow, true)
    return () => {
      target?.removeAttribute('data-tour-active')
      settle.disconnect()
      removeEventListener('resize', follow)
      removeEventListener('scroll', follow, true)
    }
  }, [step])

  const press = (control: HTMLElement, change: () => void) => {
    if (busy) return
    const held = turn(control, change)
    if (held === false) return
    setBusy(true)
    whenFree(held, () => setBusy(false))
  }

  return (
    <aside aria-label={t.tour.label} className="pointer-events-none fixed inset-0 z-40">
      <div
        ref={card}
        style={place ?? { visibility: 'hidden' }}
        className="pointer-events-auto absolute w-[min(28rem,calc(100vw-32px))] rounded-3xl border border-black/5 bg-white/95 p-5 shadow-[0_12px_40px_rgba(15,23,42,0.18)] transition-[top,left] duration-500 ease-[cubic-bezier(0.2,0.8,0.2,1)] motion-reduce:transition-none dark:border-white/10 dark:bg-[#171a22]/95"
      >
        <div className="mb-3 flex items-center justify-between gap-3">
          <span className="text-xs font-semibold tracking-wide text-[#2f5bd3] dark:text-[#7c9cf0]">
            {t.tour.label} · {step + 1} / {steps.length}
          </span>
          <ol className="flex gap-1.5" aria-hidden>
            {steps.map((s, i) => (
              <li key={s.title} className={`h-1.5 rounded-full transition-all ${i === step ? 'w-5 bg-[#2f5bd3]' : 'w-1.5 bg-black/15 dark:bg-white/20'}`} />
            ))}
          </ol>
        </div>
        <h2 className="text-lg font-semibold text-neutral-900 dark:text-white">{steps[step].title}</h2>
        <p className="mt-1 text-sm leading-relaxed text-neutral-600 dark:text-neutral-300">{format(steps[step].body, { minutes: syncEvery })}</p>
        <div className="mt-5 flex items-center gap-2">
          {last
            ? <span className="mr-auto" />
            : (
              <button type="button" onClick={onEnd} className="mr-auto rounded-full px-2 py-1 text-sm text-neutral-500 hover:text-neutral-900 focus-visible:outline-2 focus-visible:outline-[#2f5bd3] dark:hover:text-white">
                {t.tour.skip}
              </button>
            )}
          {step > 0 && (
            <GlassButton disabled={busy} icon={<HugeiconsIcon icon={ArrowLeft02Icon} />} iconPosition="start"
              onClick={(e) => press(e.currentTarget, () => onStep(step - 1))}>
              {t.tour.back}
            </GlassButton>
          )}
          <GlassButton disabled={busy} material="tinted" className="bg-[#2f5bd3] text-white"
            icon={last ? undefined : <HugeiconsIcon icon={ArrowRight02Icon} />}
            onClick={(e) => press(e.currentTarget, last ? onEnd : () => onStep(step + 1))}>
            {last ? t.tour.done : t.tour.next}
          </GlassButton>
        </div>
      </div>
    </aside>
  )
}
