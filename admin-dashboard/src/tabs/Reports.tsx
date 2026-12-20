/**
 * Reports.tsx – Attendance & Activity CSV export + summary view
 */
import { useState } from 'react'
import { BRANCHES } from '../types'

const API = '' // same-origin via Vite proxy so the login cookie is sent

function today() {
  return new Date().toISOString().slice(0, 10)
}
function monthStart() {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-01`
}

// ─── Download helper ─────────────────────────────────────────────────────────
async function downloadCSV(url: string, filename: string) {
  const r = await fetch(url)
  if (!r.ok) throw new Error(`Server error ${r.status}`)
  const blob = await r.blob()
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = filename
  a.click()
  URL.revokeObjectURL(a.href)
}

// ─── Summary card ────────────────────────────────────────────────────────────
function SummaryCard({ label, value, icon, color }: {
  label: string; value: string | number; icon: string; color: string
}) {
  return (
    <div className={`bg-gray-800 border ${color} rounded-lg p-4 flex items-center gap-4`}>
      <span className="text-3xl">{icon}</span>
      <div>
        <p className="text-xs text-gray-400 uppercase tracking-wide">{label}</p>
        <p className="text-2xl font-bold text-white">{value}</p>
      </div>
    </div>
  )
}

// ─── Attendance Report Panel ─────────────────────────────────────────────────
function AttendanceReport() {
  const [dateFrom, setDateFrom] = useState(monthStart())
  const [dateTo, setDateTo] = useState(today())
  const [branch, setBranch] = useState('')
  const [loading, setLoading] = useState(false)
  const [preview, setPreview] = useState<any[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const buildUrl = (fmt: string) => {
    const p = new URLSearchParams({ date_from: dateFrom, date_to: dateTo, fmt })
    if (branch) p.set('branch', branch)
    return `${API}/api/report/attendance?${p}`
  }

  const fetchPreview = async () => {
    setLoading(true); setError(null)
    try {
      const r = await fetch(buildUrl('json'))
      if (!r.ok) throw new Error(`Error ${r.status}`)
      const d = await r.json()
      setPreview(d.rows || [])
    } catch (e) { setError(String(e)) }
    finally { setLoading(false) }
  }

  const handleCSV = async () => {
    setLoading(true); setError(null)
    try {
      await downloadCSV(buildUrl('csv'), `attendance_${dateFrom}_${dateTo}.csv`)
    } catch (e) { setError(String(e)) }
    finally { setLoading(false) }
  }

  return (
    <div className="bg-gray-800/50 border border-gray-700 rounded-xl p-5 space-y-4">
      <h2 className="text-lg font-semibold text-white flex items-center gap-2">
        📋 Attendance Report
      </h2>

      {/* Filters */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div>
          <label className="text-xs text-gray-400 block mb-1">From</label>
          <input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)}
            className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
        </div>
        <div>
          <label className="text-xs text-gray-400 block mb-1">To</label>
          <input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)}
            className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
        </div>
        <div>
          <label className="text-xs text-gray-400 block mb-1">Branch</label>
          <select value={branch} onChange={e => setBranch(e.target.value)}
            className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500">
            <option value="">All Branches</option>
            {BRANCHES.map(b => <option key={b} value={b}>{b}</option>)}
          </select>
        </div>
        <div className="flex flex-col justify-end gap-2">
          <button onClick={fetchPreview} disabled={loading}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded text-sm font-medium">
            {loading ? '⏳' : '👁 Preview'}
          </button>
          <button onClick={handleCSV} disabled={loading}
            className="px-4 py-2 bg-green-700 hover:bg-green-600 disabled:opacity-50 text-white rounded text-sm font-medium">
            {loading ? '⏳' : '⬇️ Download CSV'}
          </button>
        </div>
      </div>

      {error && <p className="text-red-400 text-sm">⚠️ {error}</p>}

      {/* Preview table */}
      {preview !== null && (
        <div className="overflow-x-auto">
          <p className="text-xs text-gray-400 mb-2">{preview.length} records found</p>
          {preview.length === 0 ? (
            <p className="text-gray-500 text-sm text-center py-4">No attendance data for this period.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-gray-400 border-b border-gray-700">
                  <th className="pb-2 pr-4">Employee</th>
                  <th className="pb-2 pr-4">Branch</th>
                  <th className="pb-2 pr-4">Date</th>
                  <th className="pb-2 pr-4">First In</th>
                  <th className="pb-2 pr-4">Last Out</th>
                  <th className="pb-2">Detections</th>
                </tr>
              </thead>
              <tbody>
                {preview.map((r, i) => (
                  <tr key={i} className="border-b border-gray-800 hover:bg-gray-800/60">
                    <td className="py-2 pr-4 text-white font-medium">{r.full_name}</td>
                    <td className="py-2 pr-4 text-gray-300 text-xs">{r.branch_name}</td>
                    <td className="py-2 pr-4 text-gray-300">{r.work_date}</td>
                    <td className="py-2 pr-4 text-green-400">{r.first_in ? r.first_in.slice(11, 16) : '—'}</td>
                    <td className="py-2 pr-4 text-orange-400">{r.last_out ? r.last_out.slice(11, 16) : '—'}</td>
                    <td className="py-2 text-gray-400">{r.total_detections}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}

// ─── Activity Report Panel ───────────────────────────────────────────────────
function ActivityReport() {
  const [dateFrom, setDateFrom] = useState(today())
  const [dateTo, setDateTo] = useState(today())
  const [empName, setEmpName] = useState('')
  const [zone, setZone] = useState('')
  const [loading, setLoading] = useState(false)
  const [preview, setPreview] = useState<any[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const ZONES = ['Entrance', 'Desk Area', 'Seating Area', 'Back Area', 'General Area']

  const buildUrl = (fmt: string) => {
    const p = new URLSearchParams({ date_from: dateFrom, date_to: dateTo, fmt })
    if (empName) p.set('employee_name', empName)
    if (zone) p.set('zone', zone)
    return `${API}/api/report/activity?${p}`
  }

  const fetchPreview = async () => {
    setLoading(true); setError(null)
    try {
      const r = await fetch(buildUrl('json'))
      if (!r.ok) throw new Error(`Error ${r.status}`)
      const d = await r.json()
      setPreview(d.rows || [])
    } catch (e) { setError(String(e)) }
    finally { setLoading(false) }
  }

  const handleCSV = async () => {
    setLoading(true); setError(null)
    try {
      await downloadCSV(buildUrl('csv'), `activity_${dateFrom}_${dateTo}.csv`)
    } catch (e) { setError(String(e)) }
    finally { setLoading(false) }
  }

  return (
    <div className="bg-gray-800/50 border border-gray-700 rounded-xl p-5 space-y-4">
      <h2 className="text-lg font-semibold text-white flex items-center gap-2">
        🎯 Activity Report
      </h2>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <div>
          <label className="text-xs text-gray-400 block mb-1">From</label>
          <input type="date" value={dateFrom} onChange={e => setDateFrom(e.target.value)}
            className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
        </div>
        <div>
          <label className="text-xs text-gray-400 block mb-1">To</label>
          <input type="date" value={dateTo} onChange={e => setDateTo(e.target.value)}
            className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500" />
        </div>
        <div>
          <label className="text-xs text-gray-400 block mb-1">Employee</label>
          <input type="text" value={empName} onChange={e => setEmpName(e.target.value)}
            placeholder="Name filter…"
            className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500 placeholder-gray-500" />
        </div>
        <div>
          <label className="text-xs text-gray-400 block mb-1">Zone</label>
          <select value={zone} onChange={e => setZone(e.target.value)}
            className="w-full bg-gray-700 border border-gray-600 text-white rounded px-3 py-2 text-sm focus:outline-none focus:border-blue-500">
            <option value="">All Zones</option>
            {ZONES.map(z => <option key={z} value={z}>{z}</option>)}
          </select>
        </div>
        <div className="flex flex-col justify-end gap-2">
          <button onClick={fetchPreview} disabled={loading}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded text-sm font-medium">
            {loading ? '⏳' : '👁 Preview'}
          </button>
          <button onClick={handleCSV} disabled={loading}
            className="px-4 py-2 bg-green-700 hover:bg-green-600 disabled:opacity-50 text-white rounded text-sm font-medium">
            {loading ? '⏳' : '⬇️ Download CSV'}
          </button>
        </div>
      </div>

      {error && <p className="text-red-400 text-sm">⚠️ {error}</p>}

      {preview !== null && (
        <div className="overflow-x-auto">
          <p className="text-xs text-gray-400 mb-2">{preview.length} activity events found</p>
          {preview.length === 0 ? (
            <p className="text-gray-500 text-sm text-center py-4">No activity data. Start Vision Worker to generate data.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-gray-400 border-b border-gray-700">
                  <th className="pb-2 pr-4">Person</th>
                  <th className="pb-2 pr-4">Activity</th>
                  <th className="pb-2 pr-4">Zone</th>
                  <th className="pb-2 pr-4">Camera</th>
                  <th className="pb-2 pr-4">Confidence</th>
                  <th className="pb-2">Time</th>
                </tr>
              </thead>
              <tbody>
                {preview.map((r, i) => (
                  <tr key={i} className="border-b border-gray-800 hover:bg-gray-800/60">
                    <td className="py-2 pr-4 text-white font-medium">{r.detected_name}</td>
                    <td className="py-2 pr-4 text-yellow-300">{r.activity_label}</td>
                    <td className="py-2 pr-4 text-blue-300 text-xs">{r.zone_name}</td>
                    <td className="py-2 pr-4 text-gray-400 text-xs">{r.camera_id}</td>
                    <td className="py-2 pr-4 text-green-400">{Math.round(r.confidence * 100)}%</td>
                    <td className="py-2 text-gray-400 text-xs">{r.event_time?.slice(11, 19)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}

// ─── Main Reports Tab ────────────────────────────────────────────────────────
export default function Reports() {
  return (
    <div className="max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white mb-1">📊 Reports & Export</h1>
        <p className="text-sm text-gray-400">
          Download attendance and activity logs as CSV. Filter by date, branch, employee, or zone.
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <SummaryCard label="Quick Links" value="CSV Export" icon="⬇️" color="border-green-800" />
        <SummaryCard label="Format" value="CSV / JSON" icon="📄" color="border-blue-800" />
        <SummaryCard label="Max Rows" value="5,000" icon="📊" color="border-purple-800" />
        <SummaryCard label="Timezone" value="Asia/Dhaka" icon="🕐" color="border-orange-800" />
      </div>

      <AttendanceReport />
      <ActivityReport />
    </div>
  )
}
