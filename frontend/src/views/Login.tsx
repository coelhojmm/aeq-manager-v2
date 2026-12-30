import { useState, type FormEvent } from 'react'
import { api, ApiError, type Me } from '../api'

export function Login({ onLogin }: { onLogin: (me: Me) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      onLogin(await api.login(username, password))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sem ligação ao servidor')
    } finally {
      setBusy(false)
      setPassword('')
    }
  }

  return (
    <div className="page" style={{ maxWidth: 420, paddingTop: 96 }}>
      <form className="card" onSubmit={submit} aria-label="Iniciar sessão" style={{ gap: 14 }}>
        <div className="eyebrow">AEQ Manager 2.0</div>
        <h1 style={{ margin: 0, fontSize: '1.375rem' }}>Iniciar sessão</h1>
        <label className="fld">Utilizador
          <input className="in" autoComplete="username" value={username}
            onChange={e => setUsername(e.target.value)} required />
        </label>
        <label className="fld">Palavra-passe
          <input className="in" type="password" autoComplete="current-password" value={password}
            onChange={e => setPassword(e.target.value)} required />
        </label>
        {error && <div className="err" role="alert">{error}</div>}
        <button className="btn" type="submit" disabled={busy}>{busy ? 'A entrar…' : 'Entrar'}</button>
      </form>
    </div>
  )
}
