import { useState, type FormEvent } from 'react'
import { api, errorMessage, type Organization } from '../api.ts'
import { useSession } from '../app/session.tsx'
import { AuthCard } from '../components/AuthCard.tsx'

export function LoginPage({ organization }: { organization: Organization | null }) {
  const { reload } = useSession()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.login(username.trim(), password)
      await reload()
    } catch (error) {
      setError(errorMessage(error))
      setBusy(false)
    }
  }

  return (
    <AuthCard title={organization?.name ?? 'Shtab'}>
      <form className="auth-form" onSubmit={submit}>
        <div className="auth-fields">
          <input
            className="auth-input"
            placeholder="Логин"
            aria-label="Логин"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            maxLength={150}
            autoFocus
          />
          <input
            className="auth-input"
            type="password"
            placeholder="Пароль"
            aria-label="Пароль"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            maxLength={128}
          />
          {error && <p className="auth-error" role="alert">{error}</p>}
        </div>
        <hr className="auth-divider" />
        <button className="auth-submit" type="submit" disabled={busy || !username.trim() || !password}>
          Войти
        </button>
      </form>
      <p className="auth-note">Нет аккаунта? Попросите ссылку у администратора.</p>
    </AuthCard>
  )
}
