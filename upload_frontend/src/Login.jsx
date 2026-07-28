import { useState } from 'react'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:5000'

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!username || !password) return
    setLoading(true)
    setError(null)

    try {
      const res = await axios.post(`${API_URL}/auth/login`, { username, password })
      onLogin(res.data.token, res.data.force_reset, res.data.is_admin)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{
      maxWidth: 400, margin: '100px auto', fontFamily: 'system-ui, sans-serif',
      padding: '0 20px',
    }}>
      <h1 style={{ marginBottom: 4 }}>📦 Exam Eval</h1>
      <p style={{ color: '#666', marginBottom: 24 }}>Sign in to continue</p>

      <form onSubmit={handleSubmit}>
        <input
          type="text"
          placeholder="Username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoFocus
          style={inputStyle}
        />
        <input
          type="password"
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          style={inputStyle}
        />
        <button
          type="submit"
          disabled={loading || !username || !password}
          style={{
            ...btnStyle,
            opacity: loading || !username || !password ? 0.6 : 1,
          }}
        >
          {loading ? 'Signing in…' : 'Sign In'}
        </button>
      </form>

      {error && (
        <div style={{ marginTop: 16, padding: 12, background: '#ffe6e6', borderRadius: 6 }}>
          ❌ {error}
        </div>
      )}
    </div>
  )
}

const inputStyle = {
  display: 'block',
  width: '100%',
  padding: '10px 12px',
  fontSize: 15,
  marginBottom: 12,
  border: '1px solid #ccc',
  borderRadius: 6,
  boxSizing: 'border-box',
}

const btnStyle = {
  padding: '10px 28px',
  fontSize: 16,
  cursor: 'pointer',
  background: '#1a73e8',
  color: '#fff',
  border: 'none',
  borderRadius: 6,
  width: '100%',
}