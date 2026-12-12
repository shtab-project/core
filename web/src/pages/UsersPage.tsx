import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Navigate } from 'react-router'
import { api, errorMessage, type Invite, type User } from '../api.ts'
import { useMe } from '../app/session.tsx'
import { Icon } from '../components/Icon.tsx'
import { displayName, formatDate, initials } from '../format.ts'
import './account.css'

type Role = 'is_admin' | 'is_trusted' | 'is_active'

/** Список пользователей и их роли — только для администратора. */
export function UsersPage() {
  const { user: me } = useMe()
  if (!me.is_admin) return <Navigate to="/profile" replace />
  return <UsersList currentUserId={me.id} />
}

function UsersList({ currentUserId }: { currentUserId: string }) {
  const [users, setUsers] = useState<User[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [revision, setRevision] = useState(0)
  const [pendingUser, setPendingUser] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const [invite, setInvite] = useState<Invite | null>(null)
  const updating = useRef(false)

  useEffect(() => {
    let active = true
    api.users().then(
      (list) => { if (active) setUsers(list) },
      (cause) => { if (active) setError(errorMessage(cause)) },
    )
    return () => { active = false }
  }, [revision])

  async function toggle(user: User, role: Role) {
    if (updating.current) return
    if (role === 'is_active' && user.is_active && !window.confirm(
      `Отключить ${displayName(user)}? Вход будет запрещён, все сессии и токены MCP отзовутся.`,
    )) return
    updating.current = true
    setPendingUser(user.id)
    setError(null)
    try {
      const updated = await api.updateUser(user.id, { [role]: !user[role] })
      setUsers((list) => list?.map((item) => (item.id === updated.id ? updated : item)) ?? null)
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      updating.current = false
      setPendingUser(null)
    }
  }

  async function issueInvite(user: User) {
    if (updating.current) return
    if (user.last_login_at && !window.confirm(
      `Выдать ${displayName(user)} новую ссылку? Когда человек задаст по ней пароль, все его текущие сессии завершатся.`,
    )) return
    updating.current = true
    setPendingUser(user.id)
    setError(null)
    try {
      setInvite(await api.inviteUser(user.id))
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      updating.current = false
      setPendingUser(null)
    }
  }

  function created(result: Invite) {
    setUsers((list) => [...(list ?? []), result.user])
    setInvite(result)
    setAdding(false)
  }

  const search = query.trim().toLocaleLowerCase('ru')
  const visible = users?.filter((user) =>
    [displayName(user), user.username, `@${user.username}`, user.email ?? '']
      .some((value) => value.toLocaleLowerCase('ru').includes(search)),
  )

  return (
    <section className="account-page">
      <h1 className="account-heading">Пользователи</h1>
      <div className="account-panel directory-panel">
        <div className="directory-tools">
          <label className="directory-search">
            <Icon name="search" />
            <input type="search" aria-label="Найти пользователя" placeholder="Имя, логин или почта"
              value={query} onChange={(event) => setQuery(event.target.value)} />
          </label>
          {visible && <span className="directory-count" role="status">Показано {visible.length} из {users?.length}</span>}
          <button className="button" type="button" aria-expanded={adding} onClick={() => setAdding((value) => !value)}>
            {adding ? 'Отмена' : 'Добавить пользователя'}
          </button>
        </div>
        {adding && <AddUserForm onCreated={created} />}
        {invite && <InviteCard invite={invite} onClose={() => setInvite(null)} />}
        {error && <p className="directory-error" role="alert">{error}</p>}
        {!users ? (
          error ? <div className="directory-empty">
            <button className="button" type="button" onClick={() => {
              setError(null)
              setRevision((value) => value + 1)
            }}>Повторить</button>
          </div> : <p className="directory-empty" role="status">Загружаем пользователей…</p>
        ) : !visible?.length ? (
          <p className="directory-empty">{search ? 'Пользователи не найдены' : 'Пока нет пользователей'}</p>
        ) : (
          <div className="directory-table">
            <table>
              <thead>
                <tr>
                  <th>Пользователь</th>
                  <th>Админ</th>
                  <th>Доверенный</th>
                  <th>Доступ</th>
                  <th>Последний вход</th>
                  <th>Пароль</th>
                </tr>
              </thead>
              <tbody>
                {visible.map((user) => (
                  <tr key={user.id} aria-busy={pendingUser === user.id} data-inactive={user.is_active ? undefined : ''}>
                    <td className="directory-person">
                      <div className="directory-identity">
                        <span className="avatar" aria-hidden="true">{initials(user)}</span>
                        <div>
                          <strong>{displayName(user)}</strong>
                          {user.id === currentUserId && <span className="directory-self">Вы</span>}
                          <small>{user.email ?? `@${user.username}`}</small>
                        </div>
                      </div>
                    </td>
                    <td className="directory-role">
                      <span aria-hidden="true">Админ</span>
                      <Switch
                        checked={user.is_admin}
                        disabled={user.id === currentUserId || pendingUser !== null}
                        locked={user.id === currentUserId}
                        label={`Администратор: ${user.username}`}
                        onChange={() => void toggle(user, 'is_admin')}
                      />
                    </td>
                    <td className="directory-role">
                      <span aria-hidden="true">Доверенный</span>
                      <Switch
                        checked={user.is_trusted}
                        disabled={pendingUser !== null}
                        label={`Доверенный: ${user.username}`}
                        onChange={() => void toggle(user, 'is_trusted')}
                      />
                    </td>
                    <td className="directory-role">
                      <span aria-hidden="true">Доступ</span>
                      <Switch
                        checked={user.is_active}
                        disabled={user.id === currentUserId || pendingUser !== null}
                        locked={user.id === currentUserId}
                        label={`Доступ разрешён: ${user.username}`}
                        onChange={() => void toggle(user, 'is_active')}
                      />
                    </td>
                    <td className="directory-activity">
                      <span aria-hidden="true">Последний вход </span>{formatDate(user.last_login_at)}
                    </td>
                    <td className="directory-action">
                      <button
                        className="button secondary"
                        type="button"
                        disabled={!user.is_active || pendingUser !== null}
                        title={user.is_active ? 'Ссылка, по которой человек задаст пароль' : 'Сначала включите доступ'}
                        onClick={() => void issueInvite(user)}
                      >
                        {user.last_login_at ? 'Сбросить' : 'Ссылка'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}

function Switch(props: { checked: boolean; disabled?: boolean; locked?: boolean; label: string; onChange: () => void }) {
  return (
    <button
      className="switch"
      type="button"
      role="switch"
      aria-checked={props.checked}
      aria-label={props.label}
      disabled={props.disabled}
      title={props.locked ? 'Нельзя изменить свои права и доступ' : undefined}
      onClick={props.onChange}
    />
  )
}

function AddUserForm({ onCreated }: { onCreated: (invite: Invite) => void }) {
  const [username, setUsername] = useState('')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      onCreated(await api.createUser({
        username: username.trim(),
        name: name.trim(),
        email: email.trim() || null,
      }))
    } catch (error) {
      setError(errorMessage(error))
      setBusy(false)
    }
  }

  return (
    <form className="invite-form" onSubmit={submit}>
      <label className="field">
        Логин
        <input value={username} onChange={(event) => setUsername(event.target.value)}
          autoCapitalize="none" spellCheck={false} minLength={2} maxLength={150} autoFocus />
      </label>
      <label className="field">
        Имя
        <input value={name} onChange={(event) => setName(event.target.value)} maxLength={200} />
      </label>
      <label className="field">
        Почта (необязательно)
        <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} maxLength={254} />
      </label>
      <button className="button" type="submit" disabled={busy || username.trim().length < 2 || !name.trim()}>
        Создать и получить ссылку
      </button>
      {error && <p className="error" role="alert">{error}</p>}
    </form>
  )
}

function InviteCard({ invite, onClose }: { invite: Invite; onClose: () => void }) {
  const field = useRef<HTMLInputElement>(null)
  const [copied, setCopied] = useState(false)

  async function copy() {
    field.current?.select()
    try {
      await navigator.clipboard.writeText(invite.url)
      setCopied(true)
    } catch {
      // Not a secure page: the link stays selected, copy it by hand.
      setCopied(false)
    }
  }

  return (
    <div className="invite-card" role="status">
      <div>
        <strong>Ссылка для {displayName(invite.user)}</strong>
        <p>Передайте её человеку: по ней он сам задаст пароль. Работает один раз, 3 дня. Новая ссылка отменяет эту.</p>
      </div>
      <div className="invite-link">
        <input ref={field} readOnly value={invite.url} aria-label="Ссылка-приглашение"
          onFocus={(event) => event.currentTarget.select()} />
        <button className="button" type="button" onClick={() => void copy()}>
          {copied ? 'Скопировано' : 'Скопировать'}
        </button>
        <button className="button secondary" type="button" onClick={onClose}>Скрыть</button>
      </div>
    </div>
  )
}
