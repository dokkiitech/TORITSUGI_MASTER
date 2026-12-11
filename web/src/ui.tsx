import type { ReactNode } from 'react'

export function Panel({ title, lead, action, children, className = '', tour, inline = false }: {
  title?: ReactNode
  lead?: ReactNode
  action?: ReactNode
  children?: ReactNode
  className?: string
  tour?: string
  inline?: boolean
}) {
  return (
    <section data-tour={tour} className={`rounded-3xl border border-black/5 bg-white/75 p-5 shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/10 dark:bg-white/[0.04] ${className}`}>
      {(title || action) && (
        <header className={`mb-4 flex min-h-10 gap-3 ${inline ? 'items-start justify-between' : 'flex-col items-start sm:flex-row sm:items-center sm:justify-between'}`}>
          <div className="min-w-0">
            {title && <h2 className="text-[15px] font-semibold text-neutral-900 dark:text-white">{title}</h2>}
            {lead && <p className="mt-0.5 text-[13px] text-neutral-500 dark:text-neutral-400">{lead}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  )
}

export function PageTitle({ children, lead, action }: { children: ReactNode; lead?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-900 [text-wrap:balance] dark:text-white">{children}</h1>
        {lead && <p className="mt-1 text-sm text-neutral-500 dark:text-neutral-400">{lead}</p>}
      </div>
      {action}
    </div>
  )
}

export function Dot({ color }: { color: string }) {
  return <span className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: color }} />
}

export function StatusPill({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${ok
      ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
      : 'bg-amber-500/15 text-amber-700 dark:text-amber-300'}`}
    >
      <span className={`size-1.5 rounded-full ${ok ? 'bg-emerald-500' : 'bg-amber-500'}`} />
      {children}
    </span>
  )
}

export function Mark({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect x="2" y="6" width="17" height="22" rx="4.5" fill="#2f5bd3" />
      <rect x="6.5" y="3" width="2.5" height="5" rx="1.25" fill="#2f5bd3" />
      <rect x="13" y="6" width="17" height="22" rx="4.5" fill="#e8553d" />
      <rect x="23" y="3" width="2.5" height="5" rx="1.25" fill="#e8553d" />
      <rect x="8" y="14" width="16" height="6" rx="3" fill="#fff" />
    </svg>
  )
}
