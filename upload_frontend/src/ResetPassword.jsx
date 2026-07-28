import { useState } from 'react'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:5000'

export default function ResetPassword({ token, onReset }) {
  const [newPassword, setNewPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!newPassword || !confirm) return
    if (newPassword !== confirm) {
      setError('Passwords do not match')
      return
    }
    if (newPassword.length < 6) {
      setError('Password must be at least 6 characters')
      return
    }

    setLoading(true)
    setError(null)

    try {
      const res = await axios.post(
        `${API_URL}/auth/reset-password`,
        { new_password: newPassword },
        { headers: { Authorization: `Bearer ${token}` } },
      )
      onReset(res.data.token)
    } catch (err) {
      setError(err.response?.data?.detail || err.message || 'Reset failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{
      maxWidth: 400, margin: '100px auto', fontFamily: 'system-ui, sans-serif',
      padding: '0 20px',
    }}>
      <h1 style={{ marginBottom: 4 }}>🔑 Reset Password</h1>
      <p style={{ color: '#666', marginBottom: 24 }}>
        Your admin-assigned password needs to be changed.
      </p>

      <form onSubmit={handleSubmit}>
        <input
          type="password"
          placeholder="New password"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          autoFocus
          style={inputStyle}
        />
        <input
          type="password"
          placeholder="Confirm new password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          style={inputStyle}
        />
        <button
          type="submit"
          disabled={loading || !newPassword || !confirm}
          style={{
            ...btnStyle,
            opacity: loading || !newPassword || !confirm ? 0.6 : 1,
          }}
        >
          {loading ? 'Resetting…' : 'Reset Password'}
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