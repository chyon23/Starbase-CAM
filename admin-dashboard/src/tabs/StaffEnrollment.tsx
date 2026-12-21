import { useState, useRef, useEffect, useCallback } from 'react'
import { BRANCHES, Branch } from '../types'

const API = '' // same-origin via Vite proxy so the login cookie is sent

const ANGLE_PROMPTS = [
  '1. Front — look straight at the camera',
  '2. Slight Left — turn ~15° left',
  '3. Slight Right — turn ~15° right',
  '4. Chin Up — tilt head slightly up',
  '5. Chin Down — tilt head slightly down',
]

interface CapturedPhoto {
  blob: Blob
  dataUrl: string
  angle: string
}

export default function StaffEnrollment() {
  const [erpCode, setErpCode] = useState('')
  const [fullName, setFullName] = useState('')
  const [branch, setBranch] = useState<Branch>('Starbase Dhaka')
  const [photos, setPhotos] = useState<CapturedPhoto[]>([])
  const [consent, setConsent] = useState(false)
  const [status, setStatus] = useState<{ type: 'success' | 'error'; msg: string } | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [webcamActive, setWebcamActive] = useState(false)
  const [webcamError, setWebcamError] = useState<string | null>(null)

  const videoRef = useRef<HTMLVideoElement>(null)
  const streamRef = useRef<MediaStream | null>(null)

  const nextAngle = ANGLE_PROMPTS[photos.length] ?? null

  // Start webcam
  const startWebcam = useCallback(async () => {
    setWebcamError(null)
    try {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop())
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: 'user' },
      })
      streamRef.current = stream
      setWebcamActive(true)
    } catch (err: any) {
      console.error('Camera error:', err)
      setWebcamActive(false)
      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        setWebcamError('Camera permission blocked by browser. Please click the camera icon in Chrome URL bar and select "Always allow", then refresh.')
      } else {
        setWebcamError(`Webcam error (${err.name || 'Unavailable'}): Please ensure no other app is using the camera.`)
      }
    }
  }, [])

  // Attach stream to video element whenever videoRef or webcamActive updates
  useEffect(() => {
    if (webcamActive && streamRef.current && videoRef.current) {
      videoRef.current.srcObject = streamRef.current
      videoRef.current.play().catch((e) => console.warn('Video play error:', e))
    }
  }, [webcamActive])

  // Stop webcam on unmount
  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop())
    }
  }, [])

  const captureFrame = () => {
    if (!videoRef.current || !nextAngle) return
    const canvas = document.createElement('canvas')
    canvas.width = videoRef.current.videoWidth
    canvas.height = videoRef.current.videoHeight
    canvas.getContext('2d')!.drawImage(videoRef.current, 0, 0)
    canvas.toBlob((blob) => {
      if (!blob) return
      const dataUrl = canvas.toDataURL('image/jpeg')
      setPhotos((prev) => [...prev, { blob, dataUrl, angle: nextAngle }])
    }, 'image/jpeg', 0.92)
  }

  const removePhoto = (idx: number) => {
    setPhotos((prev) => prev.filter((_, i) => i !== idx))
  }

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? [])
    files.forEach((file, i) => {
      const angle = ANGLE_PROMPTS[photos.length + i] ?? `angle_${photos.length + i + 1}`
      const reader = new FileReader()
      reader.onload = (ev) => {
        setPhotos((prev) => [
          ...prev,
          { blob: file, dataUrl: ev.target!.result as string, angle },
        ])
      }
      reader.readAsDataURL(file)
    })
    e.target.value = ''
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setStatus(null)
    if (photos.length < 3) {
      setStatus({ type: 'error', msg: 'Please capture or upload at least 3 photos.' })
      return
    }
    if (!erpCode.trim() || !fullName.trim()) {
      setStatus({ type: 'error', msg: 'ERP Code and Full Name are required.' })
      return
    }
    if (!consent) {
      setStatus({ type: 'error', msg: 'Confirm the employee has given consent before enrolling.' })
      return
    }

    setSubmitting(true)
    const fd = new FormData()
    fd.append('erp_emp_code', erpCode.trim())
    fd.append('full_name', fullName.trim())
    fd.append('branch_name', branch)
    fd.append('consent', 'true')
    photos.forEach((p, i) => fd.append('photos', p.blob, `angle_${i + 1}.jpg`))

    try {
      const res = await fetch(`${API}/api/enroll`, { method: 'POST', body: fd })
      const data = await res.json()
      if (!res.ok) {
        throw new Error(data.detail ?? `HTTP ${res.status}`)
      }
      setStatus({
        type: 'success',
        msg: `✅ ${data.full_name} enrolled successfully with ${data.embeddings_stored} embeddings.`,
      })
      setErpCode('')
      setFullName('')
      setPhotos([])
      setConsent(false)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err)
      setStatus({ type: 'error', msg: `❌ Enrollment failed: ${msg}` })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="max-w-2xl space-y-6">
      <h2 className="text-lg font-semibold text-white">Staff Enrollment</h2>

      <form onSubmit={handleSubmit} className="space-y-5">
        {/* Employee Details */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-gray-300 uppercase tracking-wider">Employee Details</h3>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-gray-400 mb-1">ERP Employee Code *</label>
              <input
                value={erpCode}
                onChange={(e) => setErpCode(e.target.value)}
                placeholder="e.g. EMP-001"
                required
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
              />
            </div>
            <div>
              <label className="block text-xs text-gray-400 mb-1">Full Name *</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Ahmed Rafi"
                required
                className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white placeholder-gray-500 focus:outline-none focus:border-blue-500"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs text-gray-400 mb-1">Branch *</label>
            <select
              value={branch}
              onChange={(e) => setBranch(e.target.value as Branch)}
              className="w-full bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-white focus:outline-none focus:border-blue-500"
            >
              {BRANCHES.map((b) => (
                <option key={b} value={b}>{b}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Webcam / Photo Capture */}
        <div className="bg-gray-900 border border-gray-800 rounded-xl p-5 space-y-4">
          <h3 className="text-sm font-medium text-gray-300 uppercase tracking-wider">
            Face Photos ({photos.length}/5 captured)
          </h3>

          {/* Angle guide */}
          <div className="flex flex-wrap gap-2">
            {ANGLE_PROMPTS.map((a, i) => (
              <span
                key={i}
                className={`text-xs px-2 py-1 rounded-full border ${
                  i < photos.length
                    ? 'bg-green-900/40 border-green-700 text-green-400'
                    : i === photos.length
                    ? 'bg-blue-900/40 border-blue-600 text-blue-300 animate-pulse'
                    : 'bg-gray-800 border-gray-700 text-gray-500'
                }`}
              >
                {a.split('—')[0].trim()}
              </span>
            ))}
          </div>

          {/* Webcam preview */}
          {!webcamActive ? (
            <button
              type="button"
              onClick={startWebcam}
              className="w-full py-3 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-sm font-medium transition-colors"
            >
              📷 Start Webcam
            </button>
          ) : (
            <div className="space-y-3">
              <div className="relative rounded-lg overflow-hidden bg-black">
                <video ref={videoRef} className="w-full rounded-lg" muted playsInline />
                {nextAngle && (
                  <div className="absolute bottom-3 left-0 right-0 text-center">
                    <span className="bg-black/70 text-white text-xs px-3 py-1 rounded-full">
                      {nextAngle}
                    </span>
                  </div>
                )}
              </div>
              {nextAngle && photos.length < 5 ? (
                <button
                  type="button"
                  onClick={captureFrame}
                  className="w-full py-2.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-sm font-medium transition-colors"
                >
                  📸 Capture Angle {photos.length + 1}
                </button>
              ) : (
                <p className="text-xs text-green-400 text-center">
                  ✅ All angles captured. You can submit.
                </p>
              )}
            </div>
          )}

          {webcamError && (
            <p className="text-xs text-amber-400">{webcamError}</p>
          )}

          {/* File upload fallback */}
          <div>
            <label className="block text-xs text-gray-400 mb-1">
              Or upload photos (3–5 required)
            </label>
            <input
              type="file"
              accept="image/*"
              multiple
              onChange={handleFileUpload}
              disabled={photos.length >= 5}
              className="text-xs text-gray-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:text-xs file:bg-gray-700 file:text-gray-200 hover:file:bg-gray-600"
            />
          </div>

          {/* Thumbnails */}
          {photos.length > 0 && (
            <div className="flex flex-wrap gap-3">
              {photos.map((p, i) => (
                <div key={i} className="relative group">
                  <img
                    src={p.dataUrl}
                    alt={p.angle}
                    className="w-20 h-20 object-cover rounded-lg border border-gray-700"
                  />
                  <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/60 rounded-lg">
                    <button
                      type="button"
                      onClick={() => removePhoto(i)}
                      className="text-xs text-red-400 font-medium"
                    >
                      ✕ Remove
                    </button>
                  </div>
                  <span className="absolute bottom-1 left-0 right-0 text-center text-[10px] text-white/80">
                    {i + 1}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <label className="flex items-start gap-3 text-sm text-gray-300">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-blue-600"
          />
          <span>
            The employee has given consent for their face photos to be stored and used for
            attendance.
          </span>
        </label>

        {/* Status feedback */}
        {status && (
          <div
            className={`rounded-lg px-4 py-3 text-sm ${
              status.type === 'success'
                ? 'bg-green-900/40 border border-green-700 text-green-300'
                : 'bg-red-900/40 border border-red-700 text-red-300'
            }`}
          >
            {status.msg}
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="w-full py-3 bg-blue-600 hover:bg-blue-500 disabled:opacity-50 disabled:cursor-not-allowed text-white rounded-lg text-sm font-semibold transition-colors"
        >
          {submitting ? 'Enrolling…' : '✅ Enroll Employee'}
        </button>
      </form>
    </div>
  )
}

