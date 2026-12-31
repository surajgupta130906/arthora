import { StrictMode, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import MailAction from './components/MailAction'

// Fragments never reach the web server. Remove the secret from browser
// history before React renders, and keep it out of persistent storage.
const match = /^#arthora-(verify|reset)=(.*)$/.exec(window.location.hash)
if (match) window.history.replaceState(null, '', window.location.pathname)

export function Root() {
  const [done, setDone] = useState(false)
  if (match && !done) {
    return <MailAction verify={match[1] === 'verify'} token={match[2]} onDone={() => setDone(true)} />
  }
  return <App initialWorkspace={!!match} />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
)
