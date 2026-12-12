import { AppHeader } from './components/AppHeader'
import { Operations } from './pages/Operations'

export default function App() {
  return (
    <div className="min-h-screen bg-ground text-ink">
      <AppHeader />
      <main>
        <Operations />
      </main>
    </div>
  )
}
