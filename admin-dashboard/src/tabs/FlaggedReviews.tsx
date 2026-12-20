import { useState, useEffect, useCallback } from 'react'
import { FlaggedReview } from '../types'

const API = '' // same-origin via Vite proxy so the login cookie is sent

function ConfidenceBadge({ value }: { value: number }) {
  const pct = Math.round(value * 100)
  const color =
    pct >= 60 ? 'bg-amber-900/40 border-amber-700 text-amber-400' : 'bg-gray-800 border-gray-700 text-gray-400'
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full border ${color}`}>
      {pct}% confidence
    </span>
  )
}

export default function FlaggedReviews() {
  const [reviews, setReviews] = useState<FlaggedReview[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [resolving, setResolving] = useState<Record<number, boolean>>({})

  const fetchReviews = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/reviews/pending`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data: FlaggedReview[] = await res.json()
      setReviews(data)
      setError(null)
    } catch {
      setError('Failed to load pending reviews.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchReviews()
  }, [fetchReviews])

  const resolve = async (id: number, action: 'approve' | 'reject') => {
    setResolving((prev) => ({ ...prev, [id]: true }))
    try {
      const res = await fetch(`${API}/api/reviews/${id}/resolve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      })
      if (!res.ok) {
        const data = await res.json()
        throw new Error(data.detail ?? `HTTP ${res.status}`)
      }
      // Remove from list optimistically
      setReviews((prev) => prev.filter((r) => r.id !== id))
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err)
      alert(`Failed to resolve review: ${msg}`)
    } finally {
      setResolving((prev) => ({ ...prev, [id]: false }))
    }
  }

  if (loading) {
    return <div className="text-gray-400 text-sm">Loading pending reviews…</div>
  }

  if (error) {
    return (
      <div className="bg-red-900/30 border border-red-800 text-red-400 rounded-lg p-4 text-sm">
        {error}
        <button onClick={fetchReviews} className="ml-3 underline">Retry</button>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold text-white">
          Flagged Reviews
          {reviews.length > 0 && (
            <span className="ml-2 bg-amber-900/40 border border-amber-700 text-amber-400 text-xs px-2 py-0.5 rounded-full">
              {reviews.length} pending
            </span>
          )}
        </h2>
        <button
          onClick={fetchReviews}
          className="text-xs text-gray-400 hover:text-white transition-colors"
        >
          ↻ Refresh
        </button>
      </div>

      {reviews.length === 0 ? (
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-10 text-center text-gray-500 text-sm">
          🎉 No pending reviews — all clear!
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {reviews.map((r) => (
            <div
              key={r.id}
              className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden flex flex-col"
            >
              {/* Snapshot */}
              <div className="bg-black aspect-video flex items-center justify-center overflow-hidden">
                {r.snapshot_url ? (
                  <img
                    src={`${API}${r.snapshot_url}`}
                    alt="Face snapshot"
                    className="w-full h-full object-cover"
                    onError={(e) => {
                      ;(e.currentTarget as HTMLImageElement).src =
                        'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg"/>'
                    }}
                  />
                ) : (
                  <span className="text-gray-600 text-4xl">🖼️</span>
                )}
              </div>

              {/* Info */}
              <div className="p-4 flex flex-col gap-3 flex-1">
                <div className="space-y-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-white text-sm">
                      {r.full_name ?? 'Unknown'}
                    </span>
                    <ConfidenceBadge value={r.confidence} />
                  </div>
                  {r.erp_emp_code && (
                    <p className="text-xs font-mono text-blue-400">{r.erp_emp_code}</p>
                  )}
                  {r.branch_name && (
                    <p className="text-xs text-gray-400">{r.branch_name}</p>
                  )}
                </div>
                <div className="text-xs text-gray-500 space-y-0.5">
                  <p>Camera: <span className="text-gray-300">{r.camera_id}</span></p>
                  <p>
                    Captured:{' '}
                    <span className="text-gray-300">
                      {new Date(r.captured_at).toLocaleString('en-BD')}
                    </span>
                  </p>
                </div>

                {/* Actions */}
                <div className="flex gap-2 mt-auto pt-2">
                  <button
                    onClick={() => resolve(r.id, 'approve')}
                    disabled={resolving[r.id]}
                    className="flex-1 py-2 bg-green-700 hover:bg-green-600 disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold rounded-lg transition-colors"
                  >
                    {resolving[r.id] ? '…' : '✅ Approve Punch'}
                  </button>
                  <button
                    onClick={() => resolve(r.id, 'reject')}
                    disabled={resolving[r.id]}
                    className="flex-1 py-2 bg-red-800 hover:bg-red-700 disabled:opacity-50 disabled:cursor-not-allowed text-white text-xs font-semibold rounded-lg transition-colors"
                  >
                    {resolving[r.id] ? '…' : '✕ Reject'}
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

