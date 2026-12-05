const RUNTIME_ENV = (typeof window !== 'undefined' && window.__SYMOS_ENV__) || {}
const API_BASE = RUNTIME_ENV.apiUrl || ''
const API_PREFIX = `${API_BASE}/api`
const TOKEN_KEY = 'symos_token'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : 'Error de la API')
    this.status = status
    this.detail = detail
  }
}

function buildQuery(params) {
  if (!params) return ''
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    search.append(key, value)
  })
  const query = search.toString()
  return query ? `?${query}` : ''
}

async function handleResponse(response) {
  if (response.status === 401) {
    setToken(null)
    window.dispatchEvent(new CustomEvent('symos:unauthorized'))
    throw new ApiError(401, 'Sesión expirada. Inicie sesión nuevamente.')
  }
  const contentType = response.headers.get('content-type') || ''
  if (!response.ok) {
    let detail = `Error ${response.status}`
    if (contentType.includes('application/json')) {
      const body = await response.json().catch(() => null)
      if (body?.detail) {
        detail = Array.isArray(body.detail)
          ? body.detail.map((item) => `${item.loc?.slice(1).join('.') || ''}: ${item.msg}`).join(' · ')
          : body.detail
      }
    }
    throw new ApiError(response.status, detail)
  }
  if (response.status === 204) return null
  if (contentType.includes('application/json')) return response.json()
  return response
}

export const api = {
  async request(path, { method = 'GET', body, params, formData } = {}) {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    let payload
    if (formData) {
      payload = formData
    } else if (body !== undefined) {
      headers['Content-Type'] = 'application/json'
      payload = JSON.stringify(body)
    }
    const response = await fetch(`${API_PREFIX}${path}${buildQuery(params)}`, {
      method,
      headers,
      body: payload,
    })
    return handleResponse(response)
  },
  get(path, params) {
    return api.request(path, { params })
  },
  post(path, body) {
    return api.request(path, { method: 'POST', body })
  },
  patch(path, body) {
    return api.request(path, { method: 'PATCH', body })
  },
  del(path) {
    return api.request(path, { method: 'DELETE' })
  },
  upload(path, file) {
    const data = new FormData()
    data.append('file', file)
    return api.request(path, { method: 'POST', formData: data })
  },
  async blob(path) {
    const headers = {}
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
    const response = await fetch(`${API_PREFIX}${path}`, { headers })
    if (!response.ok) throw new ApiError(response.status, 'No se pudo descargar el archivo')
    return response.blob()
  },
  publicVerify(token, sig) {
    return fetch(`${API_PREFIX}/public/verify/${encodeURIComponent(token)}${buildQuery({ sig })}`).then(
      async (response) => {
        const body = await response.json().catch(() => ({}))
        if (!response.ok) throw new ApiError(response.status, body.detail || 'Código no válido')
        return body
      },
    )
  },
}

export async function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
