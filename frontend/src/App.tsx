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
    <div className="flex min-h-screen flex-col bg-ground text-ink lg:h-screen lg:min-h-0">
      <AppHeader path={path} />
      <main className="flex-1 lg:min-h-0">{path.startsWith('/operations') ? <Operations /> : <Overview />}</main>
    </div>
  )
}
