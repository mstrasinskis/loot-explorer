import { useNetworkStatus } from '../hooks/useNetworkStatus'

const OfflineStatusBanner = () => {
  const isOnline = useNetworkStatus()

  if (isOnline) {
    return null
  }

  return (
    <div className="fixed inset-x-0 top-4 z-[70] px-4">
      <div
        data-test-id="offline-banner"
        aria-live="polite"
        className="mx-auto max-w-2xl rounded-2xl border border-amber-200 bg-amber-50/95 px-4 py-3 text-sm text-amber-900 shadow-lg backdrop-blur-sm"
      >
        <p className="font-semibold">Offline mode</p>
        <p className="text-amber-800">
          Saved items and settings stay available locally. Photo analysis needs an internet connection.
        </p>
      </div>
    </div>
  )
}

export default OfflineStatusBanner
