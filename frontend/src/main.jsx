import { StrictMode, Suspense, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import '@fontsource-variable/source-serif-4'
import '@fontsource-variable/source-serif-4/opsz-italic.css'
import './styles/placard.css'
import App from './App.jsx'
import DemoScreen from './components/DemoScreen.jsx'

const params = new URLSearchParams(window.location.search)
// /?demo is the scripted visit the landing page shows inside its phone.
const isDemo = params.has('demo')
// Development only: /?preview=dashboard shows screens that need a login, with sample data.
// The whole branch, and the file it loads, is left out of production builds.
const preview = import.meta.env.DEV ? params.get('preview') : null
const Preview = preview ? lazy(() => import('./dev/Preview.jsx')) : null

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {Preview ? (
      <Suspense fallback={null}><Preview screen={preview} /></Suspense>
    ) : isDemo ? <DemoScreen /> : <App />}
  </StrictMode>,
)
