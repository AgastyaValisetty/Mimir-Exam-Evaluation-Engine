import { useState } from 'react'
import Login from './Login'
import ResetPassword from './ResetPassword'
import UploadPage from './UploadPage'
import AdminPanel from './AdminPanel'

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem('token'))
  const [isAdmin, setIsAdmin] = useState(() => localStorage.getItem('is_admin') === 'true')
  const [forceReset, setForceReset] = useState(
    () => localStorage.getItem('force_reset') === 'true',
  )
  const [page, setPage] = useState('upload') // 'upload' | 'admin'

  const handleLogin = (newToken, needsReset, adminFlag) => {
    localStorage.setItem('token', newToken)
    localStorage.setItem('is_admin', String(adminFlag))
    setToken(newToken)
    setIsAdmin(adminFlag)
    if (needsReset) {
      localStorage.setItem('force_reset', 'true')
      setForceReset(true)
    } else {
      localStorage.removeItem('force_reset')
      setForceReset(false)
    }
  }

  const handleReset = (newToken) => {
    localStorage.setItem('token', newToken)
    localStorage.removeItem('force_reset')
    setToken(newToken)
    setForceReset(false)
  }

  const handleLogout = () => {
    localStorage.removeItem('token')
    localStorage.removeItem('is_admin')
    localStorage.removeItem('force_reset')
    setToken(null)
    setIsAdmin(false)
    setForceReset(false)
  }

  // ─── Unauthenticated → Login ────────────────────────────
  if (!token) return <Login onLogin={handleLogin} />

  // ─── First-time password reset gate ─────────────────────
  if (forceReset) return <ResetPassword token={token} onReset={handleReset} />

  // ─── Authenticated → Upload / Admin ─────────────────────
  return (
    <>
      {isAdmin && (
        <div style={{
          display: 'flex', gap: 0, borderBottom: '1px solid #ddd',
          background: '#fafafa', padding: '0 20px',
        }}>
          <Tab active={page === 'upload'} onClick={() => setPage('upload')}>
            📤 Upload
          </Tab>
          <Tab active={page === 'admin'} onClick={() => setPage('admin')}>
            🛡️ Admin
          </Tab>
        </div>
      )}
      {page === 'admin'
        ? <AdminPanel token={token} onLogout={handleLogout} />
        : <UploadPage token={token} onLogout={handleLogout} />
      }
    </>
  )
}

// ─── Tab component ─────────────────────────────────────────
function Tab({ active, onClick, children }) {
  return (
    <button
      onClick={onClick}
      style={{
        padding: '10px 20px', fontSize: 14, cursor: 'pointer',
        border: 'none', borderBottom: active ? '2px solid #1a73e8' : '2px solid transparent',
        background: active ? '#fff' : 'transparent',
        color: active ? '#1a73e8' : '#666',
        fontWeight: active ? 600 : 400,
      }}
    >
      {children}
    </button>
  )
}