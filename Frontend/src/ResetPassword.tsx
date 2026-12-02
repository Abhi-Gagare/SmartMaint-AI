import { useEffect, useState, type FormEvent } from 'react'
import { Activity, ArrowLeft, Eye, EyeOff } from 'lucide-react'
import { postAuth } from './authApi'
import './auth.css'

export default function ResetPassword() {
  const [token] = useState(() => window.location.hash.slice(1))
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [visible, setVisible] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(false)

  useEffect(() => { window.history.replaceState(null, '', '/reset-password') }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    if (!token) { setError('This reset link is missing. Please request a new one.'); return }
    if (!(password.length >= 8 && password.length <= 128 && /[a-z]/.test(password) && /[A-Z]/.test(password) && /\d/.test(password) && /[^A-Za-z0-9]/.test(password))) {
      setError('Use 8 to 128 characters, including uppercase and lowercase letters, a number, and a special character.'); return
    }
    if (password !== confirm) { setError('Passwords do not match.'); return }
    setBusy(true)
    try {
      await postAuth('/api/auth/password-reset/confirm', { token, password })
      setPassword(''); setConfirm(''); setSuccess(true)
    } catch (err) { setError(err instanceof Error ? err.message : 'Unable to reset your password.') }
    finally { setBusy(false) }
  }

  return <div className="auth-page auth-page--forgot-password"><header className="auth-header"><a className="auth-logo" href="/"><span><Activity size={22}/></span>SmartMaint <b>AI</b></a><a className="auth-back" href="/"><ArrowLeft size={16}/> Back to website</a></header><main className="auth-main"><div className="auth-layout"><aside className="auth-aside"><div className="auth-aside-content"><span className="auth-eyebrow">ACCOUNT SECURITY</span><h1>Protect your workspace.</h1><p>Choose a strong password to keep your maintenance information secure.</p></div></aside><section className="auth-card" aria-labelledby="reset-title"><div className="auth-card-heading"><span className="auth-eyebrow">SMARTMAINT AI</span><h2 id="reset-title">{success ? 'Password updated' : 'Choose a new password'}</h2><p>{success ? 'Your password has been updated. Please sign in again.' : 'Enter a new password for your account.'}</p></div>{success ? <a className="auth-submit" href="/login">Go to sign in</a> : <form onSubmit={submit} noValidate><div className="auth-field"><label htmlFor="new-password">New password</label><div className="auth-input-wrap"><input id="new-password" type={visible ? 'text' : 'password'} autoComplete="new-password" value={password} onChange={e => setPassword(e.target.value)} aria-describedby="reset-guidance"/><button className="password-toggle" type="button" aria-label={visible ? 'Hide password' : 'Show password'} aria-pressed={visible} onClick={() => setVisible(!visible)}>{visible ? <EyeOff size={19}/> : <Eye size={19}/>}</button></div><p id="reset-guidance">Use 8 to 128 characters with uppercase and lowercase letters, a number and a special character.</p></div><div className="auth-field"><label htmlFor="confirm-password">Confirm password</label><div className="auth-input-wrap"><input id="confirm-password" type={visible ? 'text' : 'password'} autoComplete="new-password" value={confirm} onChange={e => setConfirm(e.target.value)}/></div></div>{error && <p className="auth-error" role="alert">{error}</p>}<button className="auth-submit" type="submit" disabled={busy || !token}>{busy ? 'Updating password...' : 'Update password'}</button>{!token && <p className="auth-error" role="alert">This reset link is missing. Please request a new one.</p>}<div className="auth-switch"><a href="/forgot-password">Request a new link</a></div></form>}</section></div></main></div>
}
