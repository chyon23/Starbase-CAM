/**
 * AISearch.tsx – Semantic AI Search + Live "Who's Where" panel
 *
 * Uses:
 *  GET /api/search/activity?q=...  → semantic CLIP vector search
 *  GET /api/activity/live          → last 60s activity events by zone
 */

import { useState, useEffect, useCallback } from 'react'
import { ActivityEvent } from '../types'

const API = '' // same-origin via Vite proxy so the login cookie is sent
const ZONES = ['Entrance', 'Desk Area', 'Seating Area', 'Back Area', 'General Area']

// ─── Helpers ────────────────────────────────────────────────────────────────
function fmtTime(iso: string) {
  try {
    return new Date(iso).toLocaleTimeString('en-BD', { hour: '2-digit', minute: '2-digit' })
  } catch {
    return iso
  }
}

function SnapshotImg({ url }: { url: string | null }) {
  if (!url) return (
    <div className="w-full h-28 bg-gray-800 rounded flex items-center justify-center text-gray-600 text-2xl">👤</div>
  )
  return (
    <img
      src={`${API}${url}`}
      alt="snapshot"
      className="w-full h-28 object-cover rounded bg-gray-800"
      onError={(e) => { (e.target as HTMLImageElement).style.display = 'none' }}
    />
  )
}

// ─── Activity Card ───────────────────────────────────────────────────────────
function ActivityCard({ evt }: { evt: ActivityEvent }) {
  const conf = Math.round(evt.confidence * 100)
  const isKnown = evt.detected_name !== 'Unknown'
  return (
    <div className="bg-gray-800 border border-gray-700 rounded-lg overflow-hidden hover:border-blue-600 transition-colors">
      <SnapshotImg url={evt.snapshot_url} />
      <div className="p-3 space-y-1">
        <p className={`font-semibold text-sm truncate ${isKnown ? 'text-blue-300' : 'text-gray-400'}`}>
          {isKnown ? '🧑 ' : '👤 '}{evt.detected_name}
        </p>
        <p className="text-xs text-yellow-300 truncate">🏷 {evt.activity_label}</p>
        <p className="text-xs text-gray-400">📍 {evt.zone_name}</p>
        {evt.objects_detected?.length > 0 && (
          <p className="text-xs text-green-400 truncate">🔎 {evt.objects_detected.join(', ')}</p>
        )}
        <div className="flex justify-between text-xs text-gray-500 pt-1">
          <span>{fmtTime(evt.event_time)}</span>
          <span className={`${conf >= 70 ? 'text-green-400' : 'text-orange-400'}`}>{conf}%</span>
        </div>
        {evt.score !== undefined && (
          <div className="mt-1 h-1 bg-gray-700 rounded-full overflow-hidden">
            <div className="h-1 bg-blue-500 rounded-full" style={{ width: `${Math.round(evt.score * 100)}%` }} />
          </div>
        )}
      </div>
    </div>
  )
}

// ─── Live Zone Panel ─────────────────────────────────────────────────────────
function LivePanel() {
  const [liveEvents, setLiveEvents] = useState<ActivityEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [lastUpdate, setLastUpdate] = useState<string>('')

  const fetchLive = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/activity/live?limit=100`)
      if (r.ok) {
        const data = await r.json()
        setLiveEvents(data)
        setLastUpdate(new Date().toLocaleTimeString())
      }
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchLive()
    const id = setInterval(fetchLive, 10_000)
    return () => clearInterval(id)
  }, [fetchLive])

  // Group by zone
  const byZone: Record<string, ActivityEvent[]> = {}
  ZONES.forEach(z => { byZone[z] = [] })
  liveEvents.forEach(e => {
    const z = e.zone_name in byZone ? e.zone_name : 'General Area'
    byZone[z].push(e)
  })

  return (
    <div className="mb-8">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-lg font-semibold text-white flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-green-400 animate-pulse" />
          Live — Who&apos;s Where
        </h2>
        {lastUpdate && <span className="text-xs text-gray-500">Updated {lastUpdate}</span>}
      </div>

      {loading ? (
        <p className="text-gray-500 text-sm">Loading…</p>
      ) : liveEvents.length === 0 ? (
        <div className="bg-gray-800/50 rounded-lg p-6 text-center text-gray-500 text-sm border border-dashed border-gray-700">
          No activity detected in last 60 seconds. Start the Vision Worker to see live data.
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {ZONES.filter(z => byZone[z].length > 0).map(zone => (
            <div key={zone} className="bg-gray-800 border border-gray-700 rounded-lg p-3">
              <p className="text-xs font-semibold text-gray-300 mb-2 uppercase tracking-wide">{zone}</p>
              {byZone[zone].map((e, i) => (
                <div key={i} className="text-xs py-1 border-b border-gray-700 last:border-0">
                  <span className={e.detected_name !== 'Unknown' ? 'text-blue-300' : 'text-gray-400'}>
                    {e.detected_name}
                  </span>
                  <span className="text-gray-500 ml-1">· {e.activity_label}</span>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ─── Main AI Search Tab ──────────────────────────────────────────────────────
export default function AISearch() {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<ActivityEvent[]>([])
  const [searching, setSearching] = useState(false)
  const [searched, setSearched] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const doSearch = async () => {
    if (!query.trim()) return
    setSearching(true)
    setError(null)
    setSearched(false)
    try {
      const r = await fetch(`${API}/api/search/activity?q=${encodeURIComponent(query.trim())}&limit=24`)
      if (!r.ok) throw new Error(`Server error ${r.status}`)
      const data = await r.json()
      setResults(data.results || [])
      setSearched(true)
    } catch (e) {
      setError(String(e))
    } finally {
      setSearching(false)
    }
  }

  const EXAMPLE_QUERIES = [
    'holding coffee', 'sitting at desk', 'standing near entrance',
    'using laptop', 'with cell phone', 'unknown person'
  ]

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-white mb-1">🔍 AI Surveillance Search</h1>
        <p className="text-sm text-gray-400">
          Search naturally — &quot;who is holding coffee?&quot; or &quot;person sitting at desk&quot;.
          Powered by CLIP semantic embeddings.
        </p>
      </div>

      {/* Search bar */}
      <div className="flex gap-2">
        <input
          type="text"
          value={query}
          onChange={e => setQuery(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && doSearch()}
          placeholder='e.g. "holding coffee" or "standing near entrance"'
          className="flex-1 bg-gray-800 border border-gray-600 text-white rounded-lg px-4 py-3 text-sm focus:outline-none focus:border-blue-500 placeholder-gray-500"
        />
        <button
          onClick={doSearch}
          disabled={searching || !query.trim()}
          className="px-6 py-3 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg text-sm font-semibold transition-colors"
        >
          {searching ? '⏳ Searching…' : '🔍 Search'}
        </button>
      </div>

      {/* Example queries */}
      <div className="flex flex-wrap gap-2">
        <span className="text-xs text-gray-500">Try:</span>
        {EXAMPLE_QUERIES.map(q => (
          <button
            key={q}
            onClick={() => { setQuery(q); }}
            className="text-xs bg-gray-800 border border-gray-700 hover:border-blue-500 text-gray-300 hover:text-blue-300 px-2.5 py-1 rounded-full transition-colors"
          >
            {q}
          </button>
        ))}
      </div>

      {/* Error */}
      {error && (
        <div className="bg-red-900/30 border border-red-700 text-red-300 rounded-lg p-3 text-sm">
          ⚠️ {error}
        </div>
      )}

      {/* Search results */}
      {searched && (
        <div>
          <p className="text-sm text-gray-400 mb-3">
            {results.length > 0
              ? `Found ${results.length} result${results.length > 1 ? 's' : ''} for "${query}"`
              : `No results found for "${query}". Try starting the Vision Worker first.`}
          </p>
          {results.length > 0 && (
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
              {results.map(evt => <ActivityCard key={evt.id} evt={evt} />)}
            </div>
          )}
        </div>
      )}

      {/* Divider */}
      <div className="border-t border-gray-800 pt-6">
        <LivePanel />
      </div>
    </div>
  )
}
