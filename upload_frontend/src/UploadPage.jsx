import { useState, useRef } from 'react'
import axios from 'axios'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:5000'
const CHUNK_SIZE = (import.meta.env.VITE_CHUNK_SIZE_MB || 100) * 1024 * 1024

export default function UploadPage({ token, onLogout }) {
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState(0)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const inputRef = useRef()

  const authHeaders = { Authorization: `Bearer ${token}` }

  const handleUpload = async () => {
    if (!file) return
    setUploading(true)
    setProgress(0)
    setResult(null)
    setError(null)

    try {
      const totalChunks = Math.ceil(file.size / CHUNK_SIZE)

      for (let i = 0; i < totalChunks; i++) {
        const start = i * CHUNK_SIZE
        const end = Math.min(start + CHUNK_SIZE, file.size)
        const blob = file.slice(start, end)

        const form = new FormData()
        form.append('file', blob, file.name)
        form.append('filename', file.name)
        form.append('chunk_index', String(i))
        form.append('total_chunks', String(totalChunks))

        await axios.post(`${API_URL}/upload-chunk/`, form, {
          headers: { ...authHeaders, 'Content-Type': 'multipart/form-data' },
        })

        setProgress(Math.round(((i + 1) / totalChunks) * 100))
      }

      setResult({ status: 'ok', filename: file.name })
    } catch (err) {
      if (err.response?.status === 401) {
        onLogout()
        return
      }
      setError(err.response?.data?.detail || err.message || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div style={{
      maxWidth: 500, margin: '60px auto', fontFamily: 'system-ui, sans-serif',
      padding: '0 20px',
    }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1 style={{ marginBottom: 8 }}>📦  EXAM EVAL</h1>
        <button onClick={onLogout} style={{
          background: 'none', border: '1px solid #ccc', borderRadius: 6,
          padding: '6px 14px', cursor: 'pointer', fontSize: 13,
        }}>
          Sign out
        </button>
      </div>
      <p style={{ color: '#666', marginBottom: 24 }}>
        Select a ZIP file — it will be chunked and uploaded to the server.
      </p>

      <input
        ref={inputRef}
        type="file"
        accept=".zip"
        onChange={(e) => setFile(e.target.files[0])}
        style={{ marginBottom: 12, display: 'block' }}
      />

      {file && (
        <p style={{ fontSize: 14, color: '#444', marginBottom: 12 }}>
          {file.name} — {(file.size / 1e6).toFixed(2)} MB
          &nbsp;({Math.ceil(file.size / CHUNK_SIZE)} chunk{Math.ceil(file.size / CHUNK_SIZE) > 1 ? 's' : ''})
        </p>
      )}

      <button
        onClick={handleUpload}
        disabled={!file || uploading}
        style={{
          padding: '10px 28px', fontSize: 16, cursor: uploading ? 'wait' : 'pointer',
          background: '#1a73e8', color: '#fff', border: 'none', borderRadius: 6,
        }}
      >
        {uploading ? `Uploading… ${progress}%` : 'Upload'}
      </button>

      {uploading && (
        <div style={{
          marginTop: 16, height: 8, width: '100%', background: '#e0e0e0', borderRadius: 4,
        }}>
          <div style={{
            height: 8, width: `${progress}%`, background: '#1a73e8', borderRadius: 4,
            transition: 'width 0.2s',
          }} />
        </div>
      )}

      {result && (
        <div style={{ marginTop: 20, padding: 12, background: '#e6ffe6', borderRadius: 6 }}>
          ✅ Upload successful!<br />
          <pre style={{ fontSize: 13 }}>{JSON.stringify(result, null, 2)}</pre>
        </div>
      )}

      {error && (
        <div style={{ marginTop: 20, padding: 12, background: '#ffe6e6', borderRadius: 6 }}>
          ❌ {error}
        </div>
      )}
    </div>
  )
}