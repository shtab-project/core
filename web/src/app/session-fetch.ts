const authFailures = new Set([
  'Login required', 'Token expired', 'Token revoked', 'Invalid token', 'Войдите в Shtab',
])

function loginPath(location: Pick<Location, 'pathname' | 'search' | 'hash'>) {
  const { pathname, search, hash } = location
  const next = new URLSearchParams({ next: pathname + search + hash })
  return `/login?${next}`
}

export function pathAfterLogin(search: string) {
  const next = new URLSearchParams(search).get('next')
  if (!next?.startsWith('/') || next.startsWith('//') || /[\\\r\n\t]/.test(next)) return '/'
  const url = new URL(next, window.location.origin)
  if (url.origin !== window.location.origin || url.pathname.startsWith('//')
    || /^\/login\/?$/i.test(url.pathname)
    || url.pathname.startsWith('/api/auth/')) return '/'
  return url.href
}

async function needsLogin(response: Response) {
  if (response.status !== 401) return false
  const body: { detail?: unknown } | null = await response.clone().json().catch(() => null)
  return typeof body?.detail === 'string' && authFailures.has(body.detail)
}

/** Core and independently loaded plugins use the same cookie session. */
export function installSessionFetch() {
  const fetch = window.fetch.bind(window)
  let refreshing: Promise<boolean> | undefined
  let generation = 0
  let redirecting = false

  function refreshTokens() {
    // A refresh token may be used once. Concurrent requests share the same renewal.
    refreshing ??= fetch('/api/auth/refresh', { method: 'POST' }).then((response) => {
      if (response.ok) generation += 1
      return response.ok
    }).catch(() => false).finally(() => { refreshing = undefined })
    return refreshing
  }

  window.fetch = async (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input, window.location.href)
    if (url.origin !== window.location.origin || !url.pathname.startsWith('/api/')
      || url.pathname.startsWith('/api/auth/')) return fetch(input, init)

    const request = new Request(input, init)
    const sentInGeneration = generation
    let response = await fetch(request.clone())
    if (!(await needsLogin(response))) return response

    if (!redirecting && (sentInGeneration !== generation || await refreshTokens())) {
      response = await fetch(request)
      if (!(await needsLogin(response))) return response
    }

    // The login and invite pages intentionally make requests before a session exists.
    if (!redirecting && !/^\/(login|invite)\/?$/i.test(window.location.pathname)) {
      redirecting = true
      window.location.replace(loginPath(window.location))
    }
    return response
  }
}
