import { createElement, useEffect, useState } from 'react'
import { Navigate, useLocation } from 'react-router'
import type { PluginUI } from '../api.ts'
import { usePluginModule, usePlugins } from '../app/plugins.tsx'

export function PluginPage() {
  const { pathname } = useLocation()
  const { plugins, loading, error, reload } = usePlugins()
  const plugin = plugins.find((item) => item.frontend.pages.some((page) => page.path === pathname))
  const page = plugin?.frontend.pages.find((item) => item.path === pathname)

  if (loading) return <PluginLoading>Загружаем плагины…</PluginLoading>
  if (error) return <section role="alert">
    <h1 className="page-title">Не удалось загрузить плагины</h1>
    <p>{error}</p>
    <button className="button" onClick={reload}>Повторить</button>
  </section>
  if (!plugin || !page) return <Navigate to="/" replace />
  return <PluginElement key={`${plugin.id}:${plugin.version}:${page.element}`}
    plugin={plugin} element={page.element} />
}

function PluginElement({ plugin, element }: { plugin: PluginUI; element: string }) {
  const module = usePluginModule(plugin, element)

  if (module.status === 'loading') return <PluginLoading>{`Загружаем «${plugin.name}»…`}</PluginLoading>
  if (module.status === 'error') return <section role="alert">
    <h1 className="page-title">Не удалось открыть «{plugin.name}»</h1>
    <p>{module.message}</p>
    <button className="button" onClick={module.retry}>Повторить</button>
  </section>
  return createElement(element)
}

export function PluginLoading({ children }: { children: string }) {
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(true), 300)
    return () => window.clearTimeout(timer)
  }, [])

  return visible ? <p role="status">{children}</p> : null
}
