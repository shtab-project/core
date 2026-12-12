import type { ReactNode } from 'react'
import { BrandMark } from './Brand.tsx'
import './auth.css'

/** Glass card for the screens before sign-in: login and invite. */
export function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="auth">
      <div className="auth-card">
        <span className="auth-mark">
          <BrandMark />
        </span>
        <h1 className="auth-title">{title}</h1>
        {children}
      </div>
    </section>
  )
}
