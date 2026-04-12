import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter as Router, Routes, Route, Link } from 'react-router-dom'
import { useCounterStore, useUserStore } from './store'
import { useLiveQuery } from 'dexie-react-hooks'
import { db } from './db'
import Settings from './components/Settings'
import CameraTest from './components/CameraTest'
import { v4 as uuidv4 } from 'uuid'

const queryClient = new QueryClient()

const Home = () => {
  const { count, inc } = useCounterStore()
  const { language } = useUserStore()
  
  const items = useLiveQuery(() => db.items.toArray())

  const addItem = async () => {
    await db.items.add({
      id: uuidv4(),
      creationTime: Date.now(),
      name: `Sample Item ${items?.length || 0}`,
      photo: '', // Base64 placeholder
      tags: ['sample', 'new'],
      color: 'blue',
      material: 'cotton',
      purchaseDate: Date.now(),
      purchasePrice: 19.99
    })
  }

  return (
    <div className="min-h-screen bg-slate-100 p-8">
      <div className="max-w-4xl mx-auto space-y-8">
        <header className="flex justify-between items-center bg-white p-6 rounded-xl shadow-sm">
          <div>
            <h1 className="text-3xl font-bold text-slate-900">Saccus App</h1>
            <p className="text-slate-500">Language: {language}</p>
          </div>
          <nav className="flex gap-4">
            <Link to="/" className="text-blue-600 font-medium hover:underline">Home</Link>
            <Link to="/settings" className="text-blue-600 font-medium hover:underline">Settings</Link>
          </nav>
        </header>

        <main className="grid md:grid-cols-2 gap-8">
          <section className="bg-white p-6 rounded-xl shadow-sm space-y-4">
            <h2 className="text-xl font-semibold">Zustand & Persisted State</h2>
            <div className="bg-slate-50 p-4 rounded-lg">
              <p className="text-2xl font-mono text-blue-600">Count: {count}</p>
            </div>
            <button 
              onClick={inc}
              className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2 px-4 rounded-lg transition-colors"
            >
              Increment Counter
            </button>
          </section>

          <section className="bg-white p-6 rounded-xl shadow-sm space-y-4">
            <h2 className="text-xl font-semibold">IndexedDB (Dexie)</h2>
            <button 
              onClick={addItem}
              className="w-full bg-green-600 hover:bg-green-700 text-white font-semibold py-2 px-4 rounded-lg transition-colors"
            >
              Add Sample Item
            </button>
            <div className="max-h-60 overflow-y-auto space-y-2">
              {items?.map(item => (
                <div key={item.id} className="p-2 border-b text-sm flex justify-between">
                  <span>{item.name}</span>
                  <span className="text-slate-400 font-mono text-xs">{item.id.slice(0,8)}</span>
                </div>
              ))}
              {items?.length === 0 && <p className="text-slate-400 italic">No items yet</p>}
            </div>
          </section>

          <section className="bg-white p-6 rounded-xl shadow-sm space-y-4">
            <CameraTest />
          </section>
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
        </Routes>
      </Router>
    </QueryClientProvider>
  )
}

const SettingsWrapper = () => (
  <div className="min-h-screen bg-slate-100 p-8">
    <div className="max-w-4xl mx-auto">
      <Link to="/" className="text-blue-600 mb-4 inline-block hover:underline">← Back Home</Link>
      <Settings />
    </div>
  </div>
)

export default App
