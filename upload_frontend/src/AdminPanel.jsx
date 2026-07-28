import { useState, useEffect, useCallback } from 'react'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:5000'

export default function AdminPanel({ token, onLogout }) {
  const authHeaders = { Authorization: `Bearer ${token}` }

  const [users, setUsers] = useState([])
  const [loading, setLoading] = useState(true)

  // Create form
  const [newUsername, setNewUsername] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [createMsg, setCreateMsg] = useState(null)
  const [creating, setCreating] = useState(false)

  // Delete state
  const [deleting, setDeleting] = useState(null) // username being deleted

  // ─── Fetch users ──────────────────────────────────────────
  const fetchUsers = useCallback(async () => {
    setLoading(true)
    try {
      const res = await axios.get(`${API_URL}/auth/admin/users`, {
        headers: authHeaders,
      })
      setUsers(res.data.users)
    } catch (err) {
      if (err.response?.status === 401) onLogout()
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => { fetchUsers() }, [fetchUsers])

  // ─── Create user ──────────────────────────────────────────
  const handleCreate = async (e) => {
    e.preventDefault()
    if (!newUsername || !newPassword) return
    setCreating(true)
    setCreateMsg(null)

    try {
      const res = await axios.post(
        `${API_URL}/auth/admin/create-user`,
        { username: newUsername, password: newPassword },
        { headers: authHeaders },
      )
      setCreateMsg({ ok: true, text: `✅ Created "${res.data.username}"` })
      setNewUsername('')
      setNewPassword('')
      fetchUsers()
    } catch (err) {
      const detail = err.response?.data?.detail || 'Failed to create user'
      setCreateMsg({ ok: false, text: `❌ ${detail}` })
    } finally {
      setCreating(false)
    }
  }

  // ─── Delete user ──────────────────────────────────────────
  const handleDelete = async (username) => {
    if (!confirm(`Delete "${username}"? This cannot be undone.`)) return
    setDeleting(username)

    try {
      await axios.post(
        `${API_URL}/auth/admin/delete-user`,
        { username },
        { headers: authHeaders },
      )
      fetchUsers()
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to delete user')
    } finally {
      setDeleting(null)
    }
  }

  // ─── Render ───────────────────────────────────────────────
  return (
    <div style={{
      maxWidth: 700, margin: '40px auto', fontFamily: 'system-ui, sans-serif',
      padding: '0 20px',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 style={{ marginBottom: 8 }}>🛡️ Admin Panel</h1>
        <button onClick={onLogout} style={logoutBtnStyle}>
          Sign out
        </button>
      </div>

      {/* ── Create user form ── */}
      <div style={{ margin: '24px 0', padding: 20, background: '#f5f5f5', borderRadius: 8 }}>
        <h3 style={{ margin: '0 0 12px' }}>Create User</h3>
        <form onSubmit={handleCreate} style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <input
            type="text"
            placeholder="Username"
            value={newUsername}
            onChange={(e) => setNewUsername(e.target.value)}
            style={fieldStyle}
          />
          <input
            type="password"
            placeholder="Password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            style={fieldStyle}
          />
          <button
            type="submit"
            disabled={creating || !newUsername || !newPassword}
            style={primaryBtnStyle}
          >
            {creating ? 'Creating…' : 'Create'}
          </button>
        </form>
        {createMsg && (
          <p style={{ margin: '8px 0 0', fontSize: 14 }}>{createMsg.text}</p>
        )}
      </div>

      {/* ── User list ── */}
      <h3 style={{ marginBottom: 8 }}>Users</h3>
      {loading ? (
        <p style={{ color: '#888' }}>Loading…</p>
      ) : users.length === 0 ? (
        <p style={{ color: '#888' }}>No users found.</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 14 }}>
          <thead>
            <tr style={{ textAlign: 'left', borderBottom: '2px solid #ddd' }}>
              <th style={thStyle}>ID</th>
              <th style={thStyle}>Username</th>
              <th style={thStyle}>Admin</th>
              <th style={thStyle}>Force Reset</th>
              <th style={thStyle}>Created</th>
              <th style={thStyle}></th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} style={{ borderBottom: '1px solid #eee' }}>
                <td style={tdStyle}>{u.id}</td>
                <td style={tdStyle}>{u.username}</td>
                <td style={tdStyle}>{u.is_admin ? '✅' : '—'}</td>
                <td style={tdStyle}>{u.force_reset ? '⚠️ Yes' : '—'}</td>
                <td style={tdStyle}>{u.created_at?.split(' ')[0]}</td>
                <td style={tdStyle}>
                  <button
                    onClick={() => handleDelete(u.username)}
                    disabled={deleting === u.username || u.is_admin}
                    style={{
                      ...dangerBtnStyle,
                      opacity: u.is_admin ? 0.4 : 1,
                      cursor: u.is_admin ? 'not-allowed' : 'pointer',
                    }}
                    title={u.is_admin ? 'Cannot delete admin' : 'Delete user'}
                  >
                    {deleting === u.username ? '…' : 'Delete'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

// ─── Styles ────────────────────────────────────────────────
const thStyle = { padding: '8px 6px', fontSize: 12, textTransform: 'uppercase', color: '#666' }
const tdStyle = { padding: '10px 6px' }

const fieldStyle = {
  padding: '8px 10px', fontSize: 14, border: '1px solid #ccc', borderRadius: 6,
  flex: '1 1 180px', boxSizing: 'border-box',
}

const primaryBtnStyle = {
  padding: '8px 20px', fontSize: 14, cursor: 'pointer',
  background: '#1a73e8', color: '#fff', border: 'none', borderRadius: 6,
}

const dangerBtnStyle = {
  padding: '5px 14px', fontSize: 12, cursor: 'pointer',
  background: '#d32f2f', color: '#fff', border: 'none', borderRadius: 4,
}

const logoutBtnStyle = {
  background: 'none', border: '1px solid #ccc', borderRadius: 6,
  padding: '6px 14px', cursor: 'pointer', fontSize: 13,
}