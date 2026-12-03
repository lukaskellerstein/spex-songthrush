import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { errorText } from '../lib/errors'
import type { Loaded } from '../lib/hooks'
import { useLang } from '../lib/i18n'

export function ErrorNote({ error }: { error: unknown }) {
  const { lang } = useLang()
  if (!error) return null
  return (
    <p className="note note-error" role="alert">
      {errorText(error, lang)}
    </p>
  )
}

export function Note({ kind = 'info', children }: { kind?: 'info' | 'ok' | 'warn' | 'error'; children: ReactNode }) {
  return (
    <div className={`note note-${kind}`} role={kind === 'ok' ? 'status' : undefined}>
      {children}
    </div>
  )
}

/** Shows "loading" or the error until the data is there. */
export function Load<T>({ of, children }: { of: Loaded<T>; children: (data: T) => ReactNode }) {
  const { t } = useLang()
  if (of.error) {
    return (
      <div>
        <ErrorNote error={of.error} />
        <button type="button" onClick={of.reload}>
          {t('Zkusit znovu', 'Try again')}
        </button>
      </div>
    )
  }
  if (of.data === undefined) return <p className="muted">{t('Načítám…', 'Loading…')}</p>
  return <>{children(of.data)}</>
}

/** Runs one change at a time and keeps its result or error. */
export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [done, setDone] = useState<string | null>(null)
  const running = useRef(false)

  async function run(work: () => Promise<string | void>): Promise<boolean> {
    if (running.current) return false
    running.current = true
    setBusy(true)
    setError(null)
    setDone(null)
    try {
      const message = await work()
      setDone(message ?? null)
      return true
    } catch (e) {
      setError(e)
      return false
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  const feedback = (
    <>
      <ErrorNote error={error} />
      {done && <Note kind="ok">{done}</Note>}
    </>
  )
  return { busy, run, feedback }
}

/** A button that does one thing, after asking if `confirm` is given. */
export function ActionButton({
  action,
  children,
  confirm,
  kind,
  disabled,
}: {
  action: () => Promise<string | void>
  children: ReactNode
  confirm?: string
  kind?: 'primary' | 'danger'
  disabled?: boolean
}) {
  const { busy, run, feedback } = useAction()
  return (
    <span className="action">
      <button
        type="button"
        className={kind}
        disabled={busy || disabled}
        onClick={() => {
          if (!confirm || window.confirm(confirm)) void run(action)
        }}
      >
        {children}
      </button>
      {feedback}
    </span>
  )
}

/** A form with its own busy state and error. Fields are read by name. */
export function Form({
  onSubmit,
  submit,
  children,
  confirm,
  reset,
  className,
  secondary,
}: {
  onSubmit: (values: FormValues) => Promise<string | void>
  submit: string
  children?: ReactNode
  confirm?: string
  /** Empty the form after success. */
  reset?: boolean
  className?: string
  secondary?: ReactNode
}) {
  const { busy, run, feedback } = useAction()
  async function handle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    if (confirm && !window.confirm(confirm)) return
    const data = new FormData(form)
    const ok = await run(() => onSubmit(new FormValues(data)))
    if (ok && reset) form.reset()
  }
  return (
    <form onSubmit={handle} className={className ?? 'form'}>
      {children}
      <div className="buttons">
        <button type="submit" className="primary" disabled={busy}>
          {submit}
        </button>
        {secondary}
      </div>
      {feedback}
    </form>
  )
}

export class FormValues {
  constructor(readonly data: FormData) {}
  text = (name: string) => String(this.data.get(name) ?? '').trim()
  number = (name: string) => Number(this.text(name))
  checked = (name: string) => this.data.get(name) !== null
  all = (name: string) => this.data.getAll(name).map(String)
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="hint">{hint}</span>}
    </label>
  )
}

export function Check({
  label,
  ...props
}: { label: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="check">
      <input type="checkbox" {...props} />
      <span>{label}</span>
    </label>
  )
}

/** A button that opens a form below it. `children` gets a function that closes it. */
export function Expand({
  label,
  children,
  kind,
}: {
  label: string
  children: (close: () => void) => ReactNode
  kind?: 'primary' | 'danger'
}) {
  const [open, setOpen] = useState(false)
  const id = useId()
  return (
    <div className={open ? 'expand expand-open' : 'expand'}>
      <button type="button" className={kind} aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        {label} {open ? '▴' : '▾'}
      </button>
      {open && (
        <div className="expand-body" id={id}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  )
}

export function Table({ head, children, empty }: { head: string[]; children: ReactNode[]; empty?: string }) {
  const { t } = useLang()
  if (!children.length) return <p className="muted">{empty ?? t('Nic tu není.', 'Nothing here.')}</p>
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {head.map((h, i) => (
              <th key={i} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

export function Badge({ kind = 'plain', children }: { kind?: 'plain' | 'ok' | 'warn' | 'bad'; children: ReactNode }) {
  return <span className={`badge badge-${kind}`}>{children}</span>
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · Songthrush`
  }, [title])
}

export function Page({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  useTitle(title)
  return (
    <>
      <h1>{title}</h1>
      {intro && <p className="muted">{intro}</p>}
      {children}
    </>
  )
}

export function Card({ title, children, className }: { title?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className ?? ''}`}>
      {title && <h2>{title}</h2>}
      {children}
    </section>
  )
}
