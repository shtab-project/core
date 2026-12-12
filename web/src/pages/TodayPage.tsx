import { createElement, useCallback, useEffect, useRef, useState } from 'react'
import type { PluginUI, PluginWidget } from '../api.ts'
import { usePluginModule, usePlugins } from '../app/plugins.tsx'
import { PluginLoading } from './PluginPage.tsx'
import './today.css'

/** Widgets report how much of their daily routine is done with this event. */
export const ROUTINE_PROGRESS = 'shtab:routine-progress'

type Progress = { done: number; total: number }
type Card = PluginWidget & { plugin: PluginUI; key: string }

const isCount = (value: unknown): value is number => Number.isInteger(value) && (value as number) >= 0

function readProgress(event: Event): Progress | null {
  if (!(event instanceof CustomEvent)) return null
  const { done, total } = (event.detail ?? {}) as Record<string, unknown>
  return isCount(done) && isCount(total) && done <= total ? { done, total } : null
}

const todayLabel = () => new Date().toLocaleDateString('ru-RU', {
  weekday: 'long', day: 'numeric', month: 'long',
})

export function TodayPage() {
  const { plugins, loading, error, reload } = usePlugins()
  const [progress, setProgress] = useState<ReadonlyMap<string, Progress>>(new Map())
  const report = useCallback((key: string, value: Progress | null) => setProgress((current) => {
    const next = new Map(current)
    if (value) next.set(key, value)
    else next.delete(key)
    return next
  }), [])

  const cards: Card[] = plugins.flatMap((plugin) => plugin.frontend.widgets
    .filter((widget) => widget.slot === 'today')
    .map((widget) => ({ ...widget, plugin, key: `${plugin.id}:${plugin.version}:${widget.element}` })))
    .sort((left, right) => left.order - right.order || left.plugin.name.localeCompare(right.plugin.name, 'ru'))

  const total = [...progress.values()].reduce(
    (sum, item) => ({ done: sum.done + item.done, total: sum.total + item.total }),
    { done: 0, total: 0 },
  )

  return (
    <section className="today-page">
      <header className="today-header">
        <div>
          <h1 className="account-heading">Сегодня</h1>
          <p className="today-date">{todayLabel()}</p>
        </div>
        {total.total > 0 && <div className="today-progress" role="status">
          <span>{total.done === total.total ? 'Всё на сегодня сделано' : `Сделано ${total.done} из ${total.total}`}</span>
          <progress max={total.total} value={total.done} />
        </div>}
      </header>

      {loading && <PluginLoading>Загружаем плагины…</PluginLoading>}
      {error && <div role="alert" className="today-empty">
        <p>Не удалось загрузить плагины: {error}</p>
        <button className="button" onClick={reload}>Повторить</button>
      </div>}
      {!loading && !error && !cards.length && <p className="today-empty">
        Здесь появятся ежедневные карточки плагинов: слова, задачи на день, привычки.
      </p>}

      <ul className="today-grid">
        {cards.map((card) => <li key={card.key} className="today-card">
          <TodayWidget card={card} onProgress={report} />
        </li>)}
      </ul>
    </section>
  )
}

function TodayWidget({ card, onProgress }: {
  card: Card
  onProgress: (key: string, value: Progress | null) => void
}) {
  const module = usePluginModule(card.plugin, card.element)
  const element = useRef<HTMLElement>(null)
  const { key } = card

  useEffect(() => {
    const node = element.current
    if (module.status !== 'ready' || !node) return
    const listener = (event: Event) => onProgress(key, readProgress(event))
    node.addEventListener(ROUTINE_PROGRESS, listener)
    return () => {
      node.removeEventListener(ROUTINE_PROGRESS, listener)
      onProgress(key, null)
    }
  }, [module.status, key, onProgress])

  if (module.status === 'loading') return <PluginLoading>{`Загружаем «${card.plugin.name}»…`}</PluginLoading>
  if (module.status === 'error') return <div role="alert" className="today-widget-error">
    <strong>{card.plugin.name}</strong>
    <p>{module.message}</p>
    <button className="button" onClick={module.retry}>Повторить</button>
  </div>
  return createElement(card.element, { ref: element })
}
