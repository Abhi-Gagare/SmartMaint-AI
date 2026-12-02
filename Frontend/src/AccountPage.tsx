import { useEffect, useState } from 'react'
import { postAuth } from './authApi'
import './auth.css'

type Account = { full_name: string; email: string; company: string }
export default function AccountPage() {
  const [account, setAccount] = useState<Account | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/auth/session', { credentials: 'same-origin', signal: controller.signal }).then(async response => {
      if (response.status === 401) { window.location.replace('/login'); return }
      if (!response.ok) throw new Error('Could not load your session. Please try again.')
      const data = await response.json()
      setAccount(data)
    }).catch(err => { if (err.name !== 'AbortError') setError('Could not load your session. Please check the backend and try again.') }).finally(() => setLoading(false))
    return () => controller.abort()
  }, [])
  const signOut = async () => { try { await postAuth('/api/auth/logout', {}); window.location.assign('/') } catch { setError('Could not sign out. Please try again.') } }
  return <div className="auth-page"><header className="auth-header"><a className="auth-logo" href="/">SmartMaint <b>AI</b></a><a className="auth-back" href="/">Back to website</a></header><main className="auth-main"><section className="auth-card" style={{width:'min(100%, 460px)'}}><div className="auth-card-heading"><span className="auth-eyebrow">YOUR ACCOUNT</span><h2>{account ? `Welcome, ${account.full_name}` : 'Your session'}</h2>{loading && <p>Loading your account…</p>}{account && <><p>{account.email}</p><p>{account.company}</p></>}</div>{error && <p className="auth-error" role="alert">{error}</p>}{account && <button className="auth-submit" type="button" onClick={signOut}>Sign out</button>}</section></main></div>
}
