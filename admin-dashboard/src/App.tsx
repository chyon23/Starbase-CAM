import { useState, useEffect } from 'react'
import { Tab, SessionUser } from './types'
import Login from './Login'
import LiveAttendance from './tabs/LiveAttendance'
import EnrolledStaff from './tabs/EnrolledStaff'
import StaffEnrollment from './tabs/StaffEnrollment'
import FlaggedReviews from './tabs/FlaggedReviews'
import AISearch from './tabs/AISearch'
import Reports from './tabs/Reports'

const TABS: { id: Tab; label: string; icon: string; adminOnly?: boolean }[] = [
  { id: 'attendance', label: 'Live Attendance', icon: '📋' },
  { id: 'staff', label: 'Enrolled Staff', icon: '👥' },
  { id: 'enrollment', label: 'Enroll New', icon: '➕', adminOnly: true },
  { id: 'reviews', label: 'Flagged Reviews', icon: '🚩' },
  { id: 'ai-search', label: 'AI Search', icon: '🔍' },
  { id: 'reports', label: 'Reports', icon: '📊' },
]

export default function App() {
  const [activeTab, setActiveTab] = useState<Tab>('attendance')
  const [user, setUser] = useState<SessionUser | null>(null)
  const [checking, setChecking] = useState(true)

  useEffect(() => {
    fetch('/api/auth/me')
      .then((r) => (r.ok ? r.json() : null))
      .then(setUser)
      .catch(() => setUser(null))
      .finally(() => setChecking(false))
    const expired = () => setUser(null)
    window.addEventListener('auth:expired', expired)
    return () => window.removeEventListener('auth:expired', expired)
  }, [])

  const logout = async () => {
    await fetch('/api/auth/logout', { method: 'POST' }).catch(() => {})
    setUser(null)
    setActiveTab('attendance')
  }

  if (checking) return null
  if (!user) return <Login onLogin={setUser} />
  const tabs = TABS.filter((t) => !t.adminOnly || user.role === 'admin')

  return (
    <div className="min-h-screen flex flex-col">
      {/* Header */}
      <header className="bg-gray-900 border-b border-gray-800 px-6 py-4 flex items-center gap-4">
        <div className="flex items-center gap-3">
          <span className="text-2xl">🛰️</span>
          <div>
            <h1 className="text-lg font-bold text-white leading-tight">
              Starbase Vision Attendance
            </h1>
            <p className="text-xs text-gray-400">AI Workplace Intelligence System</p>
          </div>
        </div>
        <div className="ml-auto flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 bg-green-900/40 text-green-400 text-xs px-2.5 py-1 rounded-full border border-green-800">
            <span className="w-1.5 h-1.5 rounded-full bg-green-400 animate-pulse" />
            Live
          </span>
          <span className="text-xs text-gray-400 ml-3">
            {user.username} · {user.role}
          </span>
          <button
            onClick={logout}
            className="text-xs text-gray-400 hover:text-white border border-gray-700 hover:border-gray-500 rounded-lg px-2.5 py-1"
          >
            Log out
          </button>
        </div>
      </header>

      {/* Tab Bar */}
      <nav className="bg-gray-900 border-b border-gray-800 px-6">
        <div className="flex gap-1">
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setActiveTab(t.id)}
              className={`flex items-center gap-2 px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                activeTab === t.id
                  ? 'border-blue-500 text-blue-400'
                  : 'border-transparent text-gray-400 hover:text-gray-200 hover:border-gray-600'
              }`}
            >
              <span>{t.icon}</span>
              {t.label}
            </button>
          ))}
        </div>
      </nav>

      {/* Content */}
      <main className="flex-1 p-6">
        {activeTab === 'attendance' && <LiveAttendance />}
        {activeTab === 'staff' && <EnrolledStaff onGoToEnroll={() => setActiveTab('enrollment')} isAdmin={user.role === 'admin'} />}
        {activeTab === 'enrollment' && user.role === 'admin' && <StaffEnrollment />}
        {activeTab === 'reviews' && <FlaggedReviews />}
        {activeTab === 'ai-search' && <AISearch />}
        {activeTab === 'reports' && <Reports />}
      </main>
    </div>
  )
}

