import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api, getToken, setToken } from './api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const loadProfile = useCallback(async () => {
    if (!getToken()) {
      setUser(null)
      setLoading(false)
      return null
    }
    try {
      const profile = await api.get('/auth/me')
      setUser(profile)
      return profile
    } catch {
      setUser(null)
      setToken(null)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadProfile()
    const onUnauthorized = () => setUser(null)
    window.addEventListener('symos:unauthorized', onUnauthorized)
    return () => window.removeEventListener('symos:unauthorized', onUnauthorized)
  }, [loadProfile])

  const login = useCallback(async (email, password) => {
    const response = await api.post('/auth/login', { email, password })
    setToken(response.access_token)
    setUser(response.user)
    return response.user
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout')
    } catch {
      /* la sesión se cierra igual en el cliente */
    }
    setToken(null)
    setUser(null)
  }, [])

  const hasPermission = useCallback(
    (code) => {
      if (!user) return false
      const permissions = user.permissions || []
      if (permissions.includes('*')) return true
      if (Array.isArray(code)) return code.some((item) => permissions.includes(item))
      return permissions.includes(code)
    },
    [user],
  )

  const value = useMemo(
    () => ({ user, loading, login, logout, hasPermission, refresh: loadProfile }),
    [user, loading, login, logout, hasPermission, loadProfile],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth debe usarse dentro de AuthProvider')
  return context
}
