import { useSyncExternalStore } from 'react'
import { AppHeader } from './components/AppHeader'
import { Operations } from './pages/Operations'
import { Overview } from './pages/Overview'

const subscribe = (cb: () => void) => {
  window.addEventListener('hashchange', cb)
  return () => window.removeEventListener('hashchange', cb)
}
const currentPath = () => window.location.hash.replace(/^#/, '') || '/'

export default function App() {
  const path = useSyncExternalStore(subscribe, currentPath)
  return (
    <div className="min-h-screen bg-ground text-ink">
      <AppHeader path={path} />
      <main>{path.startsWith('/operations') ? <Operations /> : <Overview />}</main>
    </div>
  )
}
