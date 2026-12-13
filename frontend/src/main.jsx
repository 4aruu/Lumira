import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import DemoScreen from './components/DemoScreen.jsx'

// /?demo is the scripted visit the landing page shows inside its phone.
const isDemo = new URLSearchParams(window.location.search).has('demo')

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {isDemo ? <DemoScreen /> : <App />}
  </StrictMode>,
)
