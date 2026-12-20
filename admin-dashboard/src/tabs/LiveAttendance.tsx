import { useState, useEffect, useCallback } from 'react'
import { AttendanceRecord, BRANCHES } from '../types'

const API = '' // same-origin via Vite proxy so the login cookie is sent
const POLL_MS = 4000

function fmt(iso: string | null) {
  if (!iso) return '—'
  return new Date(iso).toLocaleTimeString('en-BD', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

interface KpiCardProps {
  label: string
  value: number
  accent: string
}

function KpiCard({ label, value, accent }: KpiCardProps) {
  return (
    <div className={`bg-gray-900 border ${accent} rounded-xl p-5 flex flex-col gap-1`}>
      <span className="text-xs text-gray-400 uppercase tracking-wider">{label}</span>
      <span className="text-3xl font-bold text-white">{value}</span>
    </div>
  )
}

export default function LiveAttendance() {
  const [records, setRecords] = useState<AttendanceRecord[]>([])
  const [search, setSearch] = useState('')
  const [branchFilter, setBranchFilter] = useState('')
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)
  const [error, setError] = useState<string | null>(null)

  const fetchData = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/attendance/today`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data: AttendanceRecord[] = await res.json()
      setRecords(data)
      setLastUpdated(new Date())
      setError(null)
    } catch (e) {
      setError('Could not reach backend – retrying…')
    }
  }, [])

  useEffect(() => {
    fetchData()
    const id = setInterval(fetchData, POLL_MS)
    return () => clearInterval(id)
  }, [fetchData])

  const filtered = records.filter((r) => {
    const matchSearch =
      r.full_name.toLowerCase().includes(search.toLowerCase()) ||
      r.erp_emp_code.toLowerCase().includes(search.toLowerCase())
    const matchBranch = branchFilter ? r.branch_name === branchFilter : true
    return matchSearch && matchBranch
  })

  const countFor = (branch: string) =>
    records.filter((r) => r.branch_name === branch).length

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Total Present Today" value={records.length} accent="border-blue-800" />
        <KpiCard label="Starbase Dhaka" value={countFor('Starbase Dhaka')} accent="border-purple-800" />
        <KpiCard label="Coal & Coffee" value={countFor('Coal and Coffee')} accent="border-amber-800" />
        <KpiCard label="Skyfall" value={countFor('Skyfall')} accent="border-teal-800" />
      </div>

      {/* Controls */}
      <div className="flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between">
        <div className="flex gap-3 flex-1">
          <input
            type="text"
            placeholder="Search name or ERP code…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-blue-500 flex-1 max-w-xs"
          />
          <select
            value={branchFilter}
            onChange={(e) => setBranchFilter(e.target.value)}
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-blue-500"
          >
            <option value="">All Branches</option>
            {BRANCHES.map((b) => (
              <option key={b} value={b}>{b}</option>
            ))}
          </select>
        </div>
        <div className="text-xs text-gray-500">
          {error ? (
            <span className="text-red-400">{error}</span>
          ) : lastUpdated ? (
            <>Updated {lastUpdated.toLocaleTimeString()}</>
          ) : (
            'Loading…'
          )}
        </div>
      </div>

      {/* Table */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-800 text-gray-400 text-xs uppercase tracking-wider">
            <tr>
              {['ERP Code', 'Name', 'Branch', 'First In', 'Last Out', 'Detections'].map((h) => (
                <th key={h} className="px-4 py-3 text-left">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-800">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-gray-500">
                  {records.length === 0 ? 'No attendance data for today yet.' : 'No matches found.'}
                </td>
              </tr>
            ) : (
              filtered.map((r) => (
                <tr key={r.erp_emp_code} className="hover:bg-gray-800/50 transition-colors">
                  <td className="px-4 py-3 font-mono text-blue-400">{r.erp_emp_code}</td>
                  <td className="px-4 py-3 font-medium text-white">{r.full_name}</td>
                  <td className="px-4 py-3">
                    <span className="bg-gray-800 px-2 py-0.5 rounded text-gray-300 text-xs">
                      {r.branch_name}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-green-400">{fmt(r.first_in)}</td>
                  <td className="px-4 py-3 text-orange-400">{fmt(r.last_out)}</td>
                  <td className="px-4 py-3 text-gray-300">{r.total_detections}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

