import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter as Router, Routes, Route, Link, useNavigate } from 'react-router-dom'
import { CameraIcon, PencilSquareIcon, WrenchScrewdriverIcon } from '@heroicons/react/24/outline'
import Settings from './components/Settings'
import AddItemForm from './components/AddItemForm'
import CapturePreview from './components/CapturePreview'
import ItemDetail from './components/ItemDetail'
import EditItem from './components/EditItem'
import HomeItemList from './components/HomeItemList'
import { useCamera } from './hooks/useCamera'
import { fileToDataUrl, resizeImage } from './utils/imageUtils'

const queryClient = new QueryClient()

const Home = () => {
  const navigate = useNavigate()
  const { capturePhoto } = useCamera()

  const handleStartCapture = async () => {
    try {
      // Keep capture in direct click path for mobile browser camera permissions.
      const file = await capturePhoto()
      if (!file) return

      const sourcePhoto = await fileToDataUrl(file)
      const photoPreview = await resizeImage(sourcePhoto)
      navigate('/capture', { state: { photoPreview, sourcePhoto } })
    } catch (err) {
      console.error('Capture start error:', err)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 p-4 md:p-8">
      <div className="max-w-6xl mx-auto space-y-8">
        <main className="space-y-8">
          <section data-test-id="home-main-block" className="bg-white p-6 md:p-8 rounded-2xl shadow-sm border border-slate-100 space-y-6">
            <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">Saccus</h1>

            <div className="grid gap-3 sm:grid-cols-3">
              <button
                onClick={handleStartCapture}
                className="bg-blue-600 hover:bg-blue-700 text-white font-bold py-3 px-4 rounded-xl transition-all active:scale-95 text-center flex items-center justify-center gap-2 shadow-lg shadow-blue-100"
              >
                <CameraIcon className="h-5 w-5" aria-hidden="true" />
                Add by Photo
              </button>
              <Link
                to="/add-item"
                data-test-id="add-manually-link"
                className="bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold py-3 px-4 rounded-xl transition-all active:scale-95 text-center flex items-center justify-center gap-2"
              >
                <PencilSquareIcon className="h-5 w-5" aria-hidden="true" />
                Add Manually
              </Link>
              <Link
                data-test-id="settings-link"
                to="/settings"
                title="Settings"
                aria-label="Settings"
                className="bg-slate-900 hover:bg-slate-800 text-white font-bold py-3 px-4 rounded-xl transition-all active:scale-95 text-center flex items-center justify-center"
              >
                <WrenchScrewdriverIcon className="h-5 w-5" aria-hidden="true" />
              </Link>
            </div>
          </section>
          <HomeItemList />
        </main>
      </div>
    </div>
  )
}

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Router>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/settings" element={<SettingsWrapper />} />
          <Route path="/add-item" element={<AddItemWrapper />} />
          <Route path="/capture" element={<CapturePreview />} />
          <Route path="/item/:id" element={<ItemDetailWrapper />} />
          <Route path="/edit/:id" element={<EditItemWrapper />} />
        </Routes>
      </Router>
    </QueryClientProvider>
  )
}

const SettingsWrapper = () => (
  <div className="min-h-screen bg-slate-100 p-8">
    <div className="max-w-4xl mx-auto">
      <Link data-test-id="settings-back-home-link" to="/" className="text-blue-600 mb-4 inline-block hover:underline">← Back Home</Link>
      <Settings />
    </div>
  </div>
)

const AddItemWrapper = () => (
  <div className="min-h-screen bg-slate-50 p-4 md:p-8">
    <div className="max-w-4xl mx-auto">
      <Link to="/" className="text-blue-600 mb-6 inline-block hover:underline font-semibold flex items-center gap-2">
        <span>←</span> Back Home
      </Link>
      <AddItemForm />
    </div>
  </div>
)

const ItemDetailWrapper = () => (
  <div className="min-h-screen bg-slate-50 p-4 md:p-8">
    <ItemDetail />
  </div>
)

const EditItemWrapper = () => (
  <div className="min-h-screen bg-slate-50 p-4 md:p-8">
    <EditItem />
  </div>
)

export default App
