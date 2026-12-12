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
    <div className="flex min-h-screen flex-col bg-ground text-ink ">
      <AppHeader path={path} />
      <main className="flex-1 lg:min-h-0">{path.startsWith('/operations') ? <Operations /> : <Overview />}</main>
    </div>
  )
}


function wardenSpotlight(event: PointerEvent) {
  if (!(event.target instanceof Element)) return;

  const panel = event.target.closest(
    'main section, main article, main .bg-white'
  );

  if (!(panel instanceof HTMLElement)) return;

  panel.classList.add('warden-spotlight');

  const rect = panel.getBoundingClientRect();

  panel.style.setProperty(
    '--mouse-x', `${event.clientX - rect.left}px`
  );

  panel.style.setProperty(
    '--mouse-y', `${event.clientY - rect.top}px`
  );
}

document.addEventListener('pointermove', wardenSpotlight);
