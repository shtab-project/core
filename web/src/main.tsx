import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router/dom'
import './index.css'
import { router } from './app/router.tsx'
import { installSessionFetch } from './app/session-fetch.ts'
import { SessionProvider } from './app/session.tsx'
import { initializeTheme } from './app/theme.ts'

initializeTheme()
installSessionFetch()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <SessionProvider>
      <RouterProvider router={router} />
    </SessionProvider>
  </StrictMode>,
)
