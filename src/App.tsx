import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter as Router, Routes, Route, Link, useNavigate } from 'react-router-dom'
import { useCounterStore, useUserStore } from './store'
import { useLiveQuery } from 'dexie-react-hooks'
import { db } from './db'
import Settings from './components/Settings'
import CameraTest from './components/CameraTest'
import AddItemForm from './components/AddItemForm'
import CapturePreview from './components/CapturePreview'
import ItemDetail from './components/ItemDetail'
import EditItem from './components/EditItem'
import { v4 as uuidv4 } from 'uuid'
import { DEFAULT_ITEM_SIZE } from './itemSize'

const queryClient = new QueryClient()

const Home = () => {
  const navigate = useNavigate()
  const { count, inc } = useCounterStore()
  const { language } = useUserStore()
  
  const items = useLiveQuery(() => db.items.toArray())

  const deleteItem = async (id: string) => {
    await db.items.delete(id)
  }

  const addItem = async () => {
    await db.items.add({
      id: uuidv4(),
      creationTime: Date.now(),
      name: `Sample Item ${items?.length || 0}`,
      owner: 'me',
      description: 'Sample item',
      size: DEFAULT_ITEM_SIZE,
      photo: '', // Base64 placeholder
      tags: ['sample', 'new'],
      color: 'blue',
      material: 'cotton',
      purchaseDate: Date.now(),
      purchasePrice: 19.99
    })
  }

  return (
    <div className="min-h-screen bg-slate-50 p-4 md:p-8">
      <div className="max-w-6xl mx-auto space-y-8">
        <header className="flex justify-between items-center bg-white p-6 rounded-2xl shadow-sm border border-slate-100">
          <div>
            <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">Saccus</h1>
            <p data-test-id="home-language-display" className="text-slate-500 font-medium">Language: {language}</p>
          </div>
          <nav className="flex gap-6">
            <Link to="/" className="text-slate-600 font-semibold hover:text-blue-600 transition-colors">Home</Link>
            <Link data-test-id="settings-link" to="/settings" className="text-slate-600 font-semibold hover:text-blue-600 transition-colors">Settings</Link>
          </nav>
        </header>

        <main className="space-y-8">
          {/* Top Actions Grid */}
          <div className="grid md:grid-cols-2 gap-8">
            <section className="bg-white p-6 rounded-2xl shadow-sm border border-slate-100 space-y-4">
              <h2 className="text-xl font-bold text-slate-800">Quick Actions</h2>
              <div className="grid grid-cols-2 gap-4">
                <button 
                  onClick={inc}
                  className="bg-blue-50 hover:bg-blue-100 text-blue-700 font-bold py-3 px-4 rounded-xl transition-all active:scale-95"
                >
                  Count: {count}
                </button>
                <button 
                  onClick={addItem}
                  className="bg-green-50 hover:bg-green-100 text-green-700 font-bold py-3 px-4 rounded-xl transition-all active:scale-95"
                >
                  + Add Sample
                </button>
                <Link 
                  to="/add-item"
                  data-test-id="add-manually-link"
                  className="col-span-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold py-3 px-4 rounded-xl transition-all active:scale-95 text-center flex items-center justify-center gap-2"
                >
                  <span>✍️</span> Add Manually
                </Link>
              </div>
            </section>

            <CameraTest />
          </div>

          {/* Items Gallery */}
          <section className="space-y-6">
            <div className="flex justify-between items-end">
              <h2 className="text-2xl font-bold text-slate-800">Your Belongings</h2>
              <span className="text-slate-400 font-medium">{items?.length || 0} items total</span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
              {items?.map(item => (
                <div 
                  key={item.id} 
                  onClick={() => navigate(`/item/${item.id}`)}
                  data-test-id={`item-card-${item.id}`}
                  className="group bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden hover:shadow-md transition-all duration-300 cursor-pointer active:scale-95"
                >
                  <div className="aspect-square bg-slate-100 relative overflow-hidden">
                    {item.photo ? (
                      <img 
                        src={item.photo} 
                        alt={item.name} 
                        className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500" 
                      />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center text-slate-300">
                        <span className="text-4xl">📦</span>
                      </div>
                    )}
                    <button 
                      onClick={(e) => {
                        e.stopPropagation();
                        if (confirm('Delete this item?')) deleteItem(item.id);
                      }}
                      className="absolute top-2 right-2 p-2 bg-white/90 hover:bg-red-500 hover:text-white rounded-full shadow-sm opacity-0 group-hover:opacity-100 transition-all duration-200"
                    >
                      <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                      </svg>
                    </button>
                  </div>
                  <div className="p-3 space-y-2">
                    <h3 data-test-id={`item-name-${item.id}`} className="font-bold text-slate-800 truncate text-sm">{item.name}</h3>
                    {item.description && (
                      <p data-test-id={`item-description-${item.id}`} className="text-[11px] text-slate-500 line-clamp-2 leading-snug">
                        {item.description}
                      </p>
                    )}
                    
                    <div className="flex flex-wrap gap-1">
                      {item.tags.map(tag => (
                        <span key={tag} className="text-[9px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded-md uppercase font-bold tracking-wider">
                          {tag}
                        </span>
                      ))}
                    </div>

                    <div className="grid grid-cols-2 gap-y-1 gap-x-2 text-[10px] border-t border-slate-50 pt-2">
                      <div className="flex flex-col">
                        <span className="text-slate-400 font-medium uppercase tracking-tighter">Size</span>
                        <span data-test-id={`item-size-${item.id}`} className="text-slate-700 font-semibold truncate">{item.size || 'N/A'}</span>
                      </div>
                      <div className="flex flex-col">
                        <span className="text-slate-400 font-medium uppercase tracking-tighter">Color</span>
                        <span data-test-id={`item-color-${item.id}`} className="text-slate-700 font-semibold truncate capitalize">{item.color || 'N/A'}</span>
                      </div>
                      <div className="flex flex-col">
                        <span className="text-slate-400 font-medium uppercase tracking-tighter">Material</span>
                        <span className="text-slate-700 font-semibold truncate capitalize">{item.material || 'N/A'}</span>
                      </div>
                      <div className="flex flex-col">
                        <span className="text-slate-400 font-medium uppercase tracking-tighter">Weight</span>
                        <span data-test-id={`item-weight-${item.id}`} className="text-slate-700 font-semibold">{item.weight ? `${item.weight} kg` : 'N/A'}</span>
                      </div>
                      <div className="flex flex-col">
                        <span className="text-slate-400 font-medium uppercase tracking-tighter">Price</span>
                        <span data-test-id={`item-price-${item.id}`} className="text-slate-700 font-semibold">${item.purchasePrice?.toFixed(2) || '0.00'}</span>
                      </div>
                    </div>
                    
                    <div className="text-[9px] text-slate-300 font-medium pt-1">
                      {new Date(item.purchaseDate).toLocaleDateString()}
                    </div>
                  </div>
                </div>
              ))}
            </div>
            
            {items?.length === 0 && (
              <div data-test-id="empty-state" className="text-center py-20 bg-white rounded-3xl border-2 border-dashed border-slate-200">
                <p className="text-slate-400 font-medium text-lg">No items found. Start by taking a photo!</p>
              </div>
            )}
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
