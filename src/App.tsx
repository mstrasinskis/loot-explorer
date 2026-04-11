import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { BrowserRouter as Router, Routes, Route, Link } from 'react-router-dom'
import { useStore } from './store'

const queryClient = new QueryClient()

const Home = () => {
  const { count, inc } = useStore()
  
  // Example query (using JSONPlaceholder just as a demo, no backend required for this project to build/run)
  const { data, isLoading } = useQuery({
    queryKey: ['placeholder'],
    queryFn: () => Promise.resolve({ title: 'React Static SPA Template' }),
  })

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-lg p-8 max-w-md w-full text-center">
        <h1 className="text-3xl font-bold text-slate-900 mb-4">
          {isLoading ? 'Loading...' : data?.title}
        </h1>
        <p className="text-slate-600 mb-6">
          A static SPA with Vite, React, Tailwind, Query, Zustand, and Router.
        </p>
        
        <div className="flex flex-col gap-4">
          <div className="bg-slate-50 p-4 rounded-lg">
            <p className="text-sm font-medium text-slate-500 uppercase mb-1">Zustand State</p>
            <p className="text-2xl font-mono text-blue-600">Count: {count}</p>
          </div>

          <button 
            onClick={inc}
            className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-2 px-4 rounded-lg transition-colors"
          >
            Increment Counter
          </button>

          <nav className="border-t border-slate-100 pt-4 flex justify-center gap-4">
            <Link to="/" className="text-blue-500 hover:underline">Home</Link>
            <Link to="/about" className="text-blue-500 hover:underline">About</Link>
          </nav>
        </div>
      </div>
    </div>
  )
}

const About = () => (
  <div className="min-h-screen bg-slate-100 flex flex-col items-center justify-center p-4">
    <div className="bg-white rounded-xl shadow-lg p-8 max-w-md w-full text-center">
      <h1 className="text-3xl font-bold text-slate-900 mb-4">About Page</h1>
      <p className="text-slate-600 mb-6">This is another route to show the router is working.</p>
      <Link to="/" className="text-blue-500 hover:underline">Back to Home</Link>
    </div>
  </div>
)

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Router>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/about" element={<About />} />
        </Routes>
      </Router>
    </QueryClientProvider>
  )
}

export default App
