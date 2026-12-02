import { postAuth } from './authApi'
import VerifyEmail from './VerifyEmail'
import { useState, type FormEvent } from 'react'
import { Activity, ArrowLeft, Eye, EyeOff, ShieldCheck } from 'lucide-react'
import './auth.css'

type Mode = 'login' | 'register' | 'forgot-password'
type Values = { company: string; name: string; email: string; password: string; confirm: string; terms: boolean; remember: boolean }
type Errors = Partial<Record<keyof Values, string>>
const empty: Values = { company: '', name: '', email: '', password: '', confirm: '', terms: false, remember: false }
const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export default function AuthPage({ mode }: { mode: Mode }) {
  const [values, setValues] = useState<Values>(empty)
  const [loginRole, setLoginRole] = useState('admin')
  const [errors, setErrors] = useState<Errors>({})
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirm, setShowConfirm] = useState(false)
  const [notice, setNotice] = useState(false)
  const [verification, setVerification] = useState(false)
  const [busy, setBusy] = useState(false)
  const [serverError, setServerError] = useState('')
  const [expires, setExpires] = useState(600)
  const isRegister = mode === 'register'
  const isForgot = mode === 'forgot-password'
  const rules = [values.password.length >= 8, /[a-z]/.test(values.password) && /[A-Z]/.test(values.password), /\d/.test(values.password), /[^A-Za-z0-9]/.test(values.password)]
  const update = (key: keyof Values, value: string | boolean) => {
    setValues(previous => ({ ...previous, [key]: value }))
    setErrors(previous => ({ ...previous, [key]: undefined }))
    setNotice(false)
  }
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const next: Errors = {}
    if (isRegister && !values.company.trim()) next.company = 'Enter your company name.'
    if (isRegister && !values.name.trim()) next.name = 'Enter your full name.'
    if (!values.email.trim()) next.email = 'Enter your email address.'
    else if (!emailPattern.test(values.email.trim())) next.email = 'Enter a valid email address.'
    if (!isForgot && !values.password) next.password = 'Enter your password.'
    else if (isRegister && !rules.every(Boolean)) next.password = 'Your password must meet all the requirements below.'
    if (isRegister && !values.confirm) next.confirm = 'Confirm your password.'
    else if (isRegister && values.password !== values.confirm) next.confirm = 'Passwords do not match.'
    if (isRegister && !values.terms) next.terms = 'Please accept the terms to continue.'
    setErrors(next)
    if (Object.keys(next).length) return
    if (isForgot) {
      setBusy(true); setServerError(''); setNotice(false)
      try {
        await postAuth('/api/auth/password-reset/request', { email: values.email.trim() })
        setNotice(true)
      } catch (error) { setServerError(error instanceof Error ? error.message : 'Unable to send the request. Please try again.') }
      finally { setBusy(false) }
      return
    }
    if (!isRegister) {
      setBusy(true); setServerError('')
      try {
        await postAuth('/api/auth/login', { email: values.email.trim(), password: values.password, remember: values.remember, role: loginRole }, 15000)
        setValues(previous => ({ ...previous, password: '' }))
        window.location.assign('/dashboard')
      } catch (error) { setServerError(error instanceof Error ? error.message : 'Unable to connect. Please try again.') }
      finally { setBusy(false) }
      return
    }
    setBusy(true); setServerError('')
    try {
      const data = await postAuth('/api/auth/register', { email: values.email.trim(), company: values.company.trim(), full_name: values.name.trim(), password: values.password, terms: values.terms })
      if (typeof data.expires_in !== 'number' || !Number.isFinite(data.expires_in) || data.expires_in <= 0) throw new Error('The authentication service returned an unexpected response. Please check the server and try again.')
      setExpires(data.expires_in); setVerification(true); setValues(previous => ({ ...previous, password: '', confirm: '' }))
    } catch (error) { setServerError(error instanceof Error ? error.message : 'Unable to connect. Please try again.') }
    finally { setBusy(false) }
  }
  const field = (key: 'company' | 'name' | 'email' | 'password' | 'confirm', label: string, options: { type?: string; autoComplete?: string; placeholder?: string } = {}) => {
    const isPassword = key === 'password' || key === 'confirm'
    const shown = key === 'password' ? showPassword : showConfirm
    const toggle = key === 'password' ? setShowPassword : setShowConfirm
    const describedBy = [errors[key] ? `${key}-error` : '', key === 'password' && isRegister ? 'password-guidance' : ''].filter(Boolean).join(' ') || undefined
    return <div className="auth-field"><label htmlFor={key}>{label}</label><div className="auth-input-wrap"><input id={key} name={key} type={isPassword ? (shown ? 'text' : 'password') : (options.type || 'text')} autoComplete={options.autoComplete} placeholder={options.placeholder} value={values[key]} onChange={event => update(key, event.target.value)} aria-invalid={!!errors[key]} aria-describedby={describedBy} />{isPassword && <button className="password-toggle" type="button" onClick={() => toggle(!shown)} aria-label={`${shown ? 'Hide' : 'Show'} ${label.toLowerCase()}`} aria-pressed={shown}>{shown ? <EyeOff size={19}/> : <Eye size={19}/>}</button>}</div>{errors[key] && <p className="auth-error" id={`${key}-error`}>{errors[key]}</p>}</div>
  }
  if (verification) return <VerifyEmail email={values.email.trim()} expires={expires} onRestart={() => { setVerification(false); setServerError('') }} />
  const title = isRegister ? 'Create your account' : isForgot ? 'Reset your password' : 'Welcome back'
  return <div className={`auth-page auth-page--${mode}`}><header className="auth-header"><a className="auth-logo" href="/" aria-label="SmartMaint AI home"><span><Activity size={22}/></span>SmartMaint <b>AI</b></a><a className="auth-back" href="/"><ArrowLeft size={16}/> Back to website</a></header><main className="auth-main"><div className="auth-layout"><aside className="auth-aside"><div className="auth-aside-content"><span className="auth-eyebrow">MAINTENANCE WORKSPACE</span><h1>Your maintenance work, in one place.</h1><p>Manage equipment, track work orders and stay connected with your team.</p><div className="auth-aside-note"><ShieldCheck size={23}/><span>A dedicated workspace for your maintenance team.</span></div></div></aside><section className="auth-card" aria-labelledby="auth-title"><div className="auth-card-heading"><span className="auth-eyebrow">SMARTMAINT AI</span><h2 id="auth-title">{title}</h2><p>{isRegister ? 'Create your organization and administrator account.' : isForgot ? 'Enter your email address to begin the password reset process.' : 'Enter your details to sign in to your account.'}</p></div><form onSubmit={submit} noValidate>{isRegister && <>{field('company', 'Company name', { autoComplete: 'organization', placeholder: 'Your company' })}{field('name', 'Full name', { autoComplete: 'name', placeholder: 'Your full name' })}</>}{mode === 'login' && <div className="auth-field"><label htmlFor="login-role">Sign in as</label><div className="auth-input-wrap"><select id="login-role" className="auth-role-select" value={loginRole} onChange={e => setLoginRole(e.target.value)}><option value="admin">Admin</option><option value="manager">Maintenance Manager</option><option value="technician">Technician</option><option value="viewer">Viewer</option></select></div></div>}{field('email', isRegister ? 'Work email' : 'Email address', { type: 'email', autoComplete: 'email', placeholder: 'you@company.com' })}{!isForgot && field('password', 'Password', { autoComplete: isRegister ? 'new-password' : 'current-password', placeholder: 'Enter your password' })}{isRegister && <><div className="password-guidance" id="password-guidance"><p>Password requirements:</p><ul>{['At least 8 characters', 'Uppercase and lowercase letters', 'At least one number', 'At least one special character'].map((text, i) => <li key={text} className={values.password && rules[i] ? 'met' : ''}>{text}</li>)}</ul></div>{field('confirm', 'Confirm password', { autoComplete: 'new-password', placeholder: 'Re-enter your password' })}<div className="auth-check-block"><label className="auth-check"><input type="checkbox" checked={values.terms} onChange={event => update('terms', event.target.checked)} aria-invalid={!!errors.terms} aria-describedby={errors.terms ? 'terms-error' : undefined}/><span>I accept the terms and conditions.</span></label>{errors.terms && <p className="auth-error" id="terms-error">{errors.terms}</p>}</div></>}{mode === 'login' && <div className="auth-options"><label className="auth-check"><input type="checkbox" checked={values.remember} onChange={event => update('remember', event.target.checked)}/><span>Remember me</span></label><a href="/forgot-password">Forgot password?</a></div>}{serverError && <p className="auth-error" role="alert">{serverError}</p>}<button className="auth-submit" type="submit" disabled={busy}>{busy ? (isRegister ? 'Sending code...' : isForgot ? 'Sending request...' : 'Signing in...') : isRegister ? 'Create account' : isForgot ? 'Continue' : 'Sign in'}</button>{notice && <div className="auth-notice" role="status">If an eligible account exists, a reset link will be sent to its email address. Please check your inbox and spam folder.</div>}</form><div className="auth-switch">{isRegister ? <>Already have an account? <a href="/login">Sign in</a></> : isForgot ? <>Remember your password? <a href="/login">Back to sign in</a></> : <>New to SmartMaint AI? <a href="/register">Create an account</a></>}</div></section></div></main><footer className="auth-footer">© {new Date().getFullYear()} SmartMaint AI. All rights reserved.</footer></div>
}
