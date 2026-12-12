import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { api, errorMessage } from '../api.ts'
import { useSession } from '../app/session.tsx'
import { AuthCard } from '../components/AuthCard.tsx'

const MIN_PASSWORD_LENGTH = 10

/** Invite link: the person sets their own password and is signed in at once. */
export function InvitePage() {
  const { reload } = useSession()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const token = params.get('token')
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const tooShort = password.length > 0 && password.length < MIN_PASSWORD_LENGTH
  const mismatch = repeat.length > 0 && repeat !== password
  const ready = password.length >= MIN_PASSWORD_LENGTH && repeat === password

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!token || !ready) return
    setBusy(true)
    setError(null)
    try {
      await api.acceptInvite(token, password)
      await reload()
      navigate('/', { replace: true })
    } catch (error) {
      setError(errorMessage(error))
      setBusy(false)
    }
  }

  if (!token) {
    return (
      <AuthCard title="Ссылка неполная">
        <p className="auth-error">В адресе нет токена приглашения. Откройте ссылку целиком или попросите новую.</p>
        <Link className="auth-submit" to="/">На главную</Link>
      </AuthCard>
    )
  }

  return (
    <AuthCard title="Задайте пароль">
      <form className="auth-form" onSubmit={submit}>
        <div className="auth-fields">
          <input
            className="auth-input"
            type="password"
            placeholder="Новый пароль"
            aria-label="Новый пароль"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="new-password"
            maxLength={128}
            autoFocus
          />
          <input
            className="auth-input"
            type="password"
            placeholder="Повторите пароль"
            aria-label="Повторите пароль"
            value={repeat}
            onChange={(event) => setRepeat(event.target.value)}
            autoComplete="new-password"
            maxLength={128}
          />
          {tooShort && <p className="auth-error">Минимум {MIN_PASSWORD_LENGTH} символов</p>}
          {mismatch && <p className="auth-error">Пароли не совпадают</p>}
          {error && <p className="auth-error" role="alert">{error}</p>}
        </div>
        <hr className="auth-divider" />
        <button className="auth-submit" type="submit" disabled={busy || !ready}>
          Сохранить и войти
        </button>
      </form>
      <p className="auth-note">Ссылка работает один раз.</p>
    </AuthCard>
  )
}
