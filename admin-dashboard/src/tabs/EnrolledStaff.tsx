/**
 * EnrolledStaff.tsx – Dedicated Directory Window for Enrolled Employees
 */
import { useState, useEffect, useCallback } from 'react'
import { Employee, BRANCHES } from '../types'

const API = '' // same-origin via Vite proxy so the login cookie is sent

interface EnrolledStaffProps {
  onGoToEnroll: () => void
  isAdmin: boolean
}

export default function EnrolledStaff({ onGoToEnroll, isAdmin }: EnrolledStaffProps) {
  const [employees, setEmployees] = useState<Employee[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [branchFilter, setBranchFilter] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [deactivatingId, setDeactivatingId] = useState<number | null>(null)

  const fetchEmployees = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch(`${API}/api/employees`)
      if (!res.ok) throw new Error(`Server returned ${res.status}`)
      const data = await res.json()
      setEmployees(data)
    } catch (err) {
      setError(String(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchEmployees()
  }, [fetchEmployees])

  const handleDeactivate = async (emp: Employee) => {
    if (!confirm(`Deactivate ${emp.full_name} (${emp.erp_emp_code})? Their face data and photos will be permanently erased. Attendance history is kept. To bring them back, enroll them again.`)) {
      return
    }
    setDeactivatingId(emp.id)
    try {
      const res = await fetch(`${API}/api/employees/${emp.id}/deactivate`, { method: 'POST' })
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail ?? `Server returned ${res.status}`)
      }
      await fetchEmployees()
    } catch (err) {
      alert(`Could not deactivate: ${err instanceof Error ? err.message : err}`)
    } finally {
      setDeactivatingId(null)
    }
  }

  // Filtered employees
  const filtered = employees.filter(e => {
    const matchSearch =
      e.full_name.toLowerCase().includes(search.toLowerCase()) ||
      e.erp_emp_code.toLowerCase().includes(search.toLowerCase())
    const matchBranch = !branchFilter || e.branch_name === branchFilter
    return matchSearch && matchBranch
  })

  return (
    <div className="max-w-6xl mx-auto space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2">
            <span>👥</span> Enrolled Employees Directory
          </h1>
          <p className="text-sm text-gray-400">
            View, search, and manage all staff registered in the face recognition database.
          </p>
        </div>
        {isAdmin && <button
          onClick={onGoToEnroll}
          className="inline-flex items-center gap-2 px-5 py-2.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-sm font-semibold transition-colors shadow-lg shadow-blue-900/30 self-start sm:self-auto"
        >
          <span>➕</span> Enroll New Employee
        </button>}
      </div>

      {/* Filter Toolbar */}
      <div className="bg-gray-900 border border-gray-800 rounded-xl p-4 flex flex-col sm:flex-row gap-3">
        <div className="flex-1 relative">
          <span className="absolute left-3.5 top-3 text-gray-400 text-sm">🔍</span>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name or ERP employee code..."
            className="w-full bg-gray-800 border border-gray-700 text-white rounded-lg pl-10 pr-4 py-2 text-sm focus:outline-none focus:border-blue-500 placeholder-gray-500"
          />
        </div>
        <div className="sm:w-60">
          <select
            value={branchFilter}
            onChange={(e) => setBranchFilter(e.target.value)}
            className="w-full bg-gray-800 border border-gray-700 text-white rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-blue-500"
          >
            <option value="">All Branches ({employees.length})</option>
            {BRANCHES.map((b) => {
              const count = employees.filter(e => e.branch_name === b).length
              return (
                <option key={b} value={b}>
                  {b} {count > 0 ? `(${count})` : ''}
                </option>
              )
            })}
          </select>
        </div>
        <button
          onClick={fetchEmployees}
          className="px-3 py-2 bg-gray-800 hover:bg-gray-700 border border-gray-700 text-gray-300 rounded-lg text-sm transition-colors"
          title="Refresh Directory"
        >
          🔄 Refresh
        </button>
      </div>

      {/* Error notification */}
      {error && (
        <div className="bg-red-900/40 border border-red-700 text-red-200 rounded-lg p-4 text-sm">
          ⚠️ {error}
        </div>
      )}

      {/* Employee List Grid */}
      {loading ? (
        <div className="text-center py-16 text-gray-500 space-y-3">
          <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto" />
          <p className="text-sm">Loading employee database...</p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="bg-gray-900/50 border border-dashed border-gray-800 rounded-xl p-12 text-center space-y-3">
          <span className="text-4xl">👤</span>
          <h3 className="text-base font-semibold text-white">No employees found</h3>
          <p className="text-sm text-gray-400 max-w-md mx-auto">
            {search || branchFilter
              ? 'No enrolled employees match your current search criteria.'
              : 'No employees have been enrolled yet. Click the button below to register the first employee.'}
          </p>
          {isAdmin && !search && !branchFilter && (
            <button
              onClick={onGoToEnroll}
              className="mt-2 inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-sm font-medium transition-colors"
            >
              ➕ Enroll First Staff
            </button>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((emp) => (
            <div
              key={emp.id}
              className="bg-gray-900 border border-gray-800 hover:border-gray-700 rounded-xl overflow-hidden transition-all shadow-md group flex flex-col justify-between"
            >
              <div className="p-5 space-y-4">
                <div className="flex items-start gap-4">
                  {/* Photo or Avatar */}
                  <div className="relative flex-shrink-0">
                    {emp.photo_url ? (
                      <img
                        src={`${API}${emp.photo_url}`}
                        alt={emp.full_name}
                        className="w-16 h-16 rounded-xl object-cover border border-gray-700 bg-gray-800"
                        onError={(e) => {
                          // Fallback to initials if photo fails to load
                          (e.target as HTMLElement).style.display = 'none'
                        }}
                      />
                    ) : (
                      <div className="w-16 h-16 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-800 flex items-center justify-center text-white font-bold text-xl shadow-inner">
                        {emp.full_name.slice(0, 2).toUpperCase()}
                      </div>
                    )}
                    <span
                      className={`absolute -bottom-1 -right-1 w-4 h-4 rounded-full border-2 border-gray-900 ${
                        emp.is_active ? 'bg-green-500' : 'bg-gray-500'
                      }`}
                      title={emp.is_active ? 'Active' : 'Inactive'}
                    />
                  </div>

                  {/* Info */}
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-xs font-mono font-semibold px-2 py-0.5 rounded bg-blue-900/40 text-blue-300 border border-blue-800 truncate">
                        {emp.erp_emp_code}
                      </span>
                      <span className={`text-xs font-medium flex items-center gap-1 ${emp.is_active ? 'text-green-400' : 'text-gray-400'}`}>
                        <span className={`w-1.5 h-1.5 rounded-full ${emp.is_active ? 'bg-green-400' : 'bg-gray-500'}`} />
                        {emp.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </div>
                    <h3 className="text-base font-bold text-white truncate mt-1 group-hover:text-blue-400 transition-colors">
                      {emp.full_name}
                    </h3>
                    <p className="text-xs text-gray-400 truncate flex items-center gap-1 mt-0.5">
                      <span>🏢</span> {emp.branch_name}
                    </p>
                  </div>
                </div>

                {/* Details Pill badges */}
                <div className="grid grid-cols-2 gap-2 pt-2 border-t border-gray-800/80">
                  <div className="bg-gray-800/50 rounded-lg p-2 text-center">
                    <p className="text-[10px] text-gray-500 uppercase tracking-wider">Face Vectors</p>
                    <p className="text-sm font-semibold text-gray-200 mt-0.5">
                      {emp.embedding_count} angles
                    </p>
                  </div>
                  <div className="bg-gray-800/50 rounded-lg p-2 text-center">
                    <p className="text-[10px] text-gray-500 uppercase tracking-wider">Detection Mode</p>
                    <p className={`text-sm font-semibold mt-0.5 ${emp.is_active ? 'text-green-400' : 'text-gray-400'}`}>
                      {emp.is_active ? 'High Accuracy' : 'Off'}
                    </p>
                  </div>
                </div>
              </div>

              {/* Card Footer Actions */}
              <div className="px-5 py-3 bg-gray-800/40 border-t border-gray-800 flex items-center justify-between">
                <span className="text-[11px] text-gray-500">
                  ID #{emp.id}
                </span>
                {isAdmin && emp.is_active && <button
                  onClick={() => handleDeactivate(emp)}
                  disabled={deactivatingId === emp.id}
                  className="text-xs text-red-400 hover:text-red-300 hover:bg-red-950/40 px-2.5 py-1 rounded transition-colors disabled:opacity-50"
                  title="Erase face data, keep attendance history"
                >
                  {deactivatingId === emp.id ? 'Deactivating...' : 'Deactivate'}
                </button>}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
