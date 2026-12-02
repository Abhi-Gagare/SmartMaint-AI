export async function postAuth(path: string, payload: unknown, timeoutMs?: number): Promise<Record<string, unknown>> {
  let response: Response
  const controller = timeoutMs ? new AbortController() : undefined
  const timeout = timeoutMs ? window.setTimeout(() => controller?.abort(), timeoutMs) : undefined
  try {
    response = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload), signal: controller?.signal })
  } catch {
    if (controller?.signal.aborted) throw new Error('Sign in is taking too long. Please check that the backend and database are running, then try again.')
    throw new Error('Cannot connect to the authentication service. Please make sure the backend is running and try again.')
  } finally {
    if (timeout !== undefined) window.clearTimeout(timeout)
  }
  let data: unknown
  try { data = await response.json() } catch { data = null }
  const body = data && typeof data === 'object' && !Array.isArray(data) ? data as Record<string, unknown> : null
  if (!response.ok) {
    if (typeof body?.detail === 'string') throw new Error(body.detail)
    if (response.status === 502 || response.status === 503 || response.status === 504) throw new Error('The authentication service is unavailable. Please check that the backend is running and try again.')
    throw new Error(`The authentication request failed (HTTP ${response.status}). Please try again.`)
  }
  if (!body) throw new Error('The authentication service returned an unexpected response. Please check the server and try again.')
  return body
}
