// Verificación de renderizado del SPA sin navegador: ejecuta el bundle real
// (dist/assets/bundle.js) dentro de jsdom y comprueba que React monte la
// interfaz de la ruta indicada.
//
// Uso:
//   node frontend/checks/render_check.mjs --route=/login
//   node frontend/checks/render_check.mjs --route=/ --token=<JWT> --expect="Panel principal"
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'
import { JSDOM } from 'jsdom'

const here = dirname(fileURLToPath(import.meta.url))
const dist = join(here, '..', 'dist', 'index.html')
const bundlePath = join(here, '..', 'dist', 'assets', 'bundle.js')

const args = Object.fromEntries(
  process.argv.slice(2).map((item) => {
    const [key, ...rest] = item.replace(/^--/, '').split('=')
    return [key, rest.join('=')]
  }),
)
const route = args.route || '/login'
const token = args.token || ''
const expect = args.expect || 'SYMOS'
const waitMs = Number(args.wait || 2500)

const html = readFileSync(dist, 'utf8').replace(
  '<script type="module" src="/assets/bundle.js"></script>',
  '',
)
const bundle = readFileSync(bundlePath, 'utf8')

const dom = new JSDOM(html, {
  url: `http://127.0.0.1:8000${route}`,
  runScripts: 'outside-only',
  pretendToBeVisual: true,
})

const { window } = dom
window.__SYMOS_ENV__ = { apiUrl: '', mode: 'producción' }
if (token) window.localStorage.setItem('symos_token', token)

window.matchMedia =
  window.matchMedia ||
  (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }))
window.ResizeObserver =
  window.ResizeObserver || class { observe() {} unobserve() {} disconnect() {} }
window.requestAnimationFrame = (callback) => setTimeout(() => callback(Date.now()), 0)
window.cancelAnimationFrame = (id) => clearTimeout(id)
window.scrollTo = () => {}
window.HTMLElement.prototype.scrollIntoView = () => {}

const originalFetch = globalThis.fetch
window.fetch = (input, init) => {
  const url =
    typeof input === 'string' && input.startsWith('/') ? `http://127.0.0.1:8000${input}` : input
  return originalFetch(url, init)
}

const errors = []
window.addEventListener('error', (event) => errors.push(String(event.error || event.message)))
window.addEventListener('unhandledrejection', (event) => errors.push(String(event.reason)))
window.onerror = (message) => errors.push(String(message))

const globals = ['window', 'document', 'navigator', 'HTMLElement', 'Element', 'Node', 'Event', 'CustomEvent', 'MutationObserver', 'ResizeObserver', 'IntersectionObserver', 'getComputedStyle', 'requestAnimationFrame', 'cancelAnimationFrame', 'localStorage', 'location', 'history', 'DOMParser', 'matchMedia']
const saved = {}
const assignGlobal = (key, value) => {
  try {
    Object.defineProperty(globalThis, key, { value, configurable: true, writable: true })
  } catch {
    /* propiedades no configurables */
  }
}
for (const key of globals) {
  saved[key] = globalThis[key]
  assignGlobal(key, key === 'window' ? window : window[key])
}
globalThis.fetch = window.fetch

let failure = 0
try {
  const dataUrl = `data:text/javascript;base64,${Buffer.from(bundle).toString('base64')}`
  await import(dataUrl)
  await new Promise((resolve) => setTimeout(resolve, waitMs))

  const root = window.document.getElementById('root')
  const text = (root?.textContent || '').replace(/\s+/g, ' ').trim()
  console.log(`ruta: ${route}`)
  console.log('root children:', root?.children.length)
  console.log('texto:', text.slice(0, 220))
  console.log('contiene esperado:', text.includes(expect))
  if (!text.includes(expect)) {
    failure = 1
    console.error(`FALLO: no se encontró "${expect}" en la interfaz`)
  }
  if (errors.length) {
    failure = 1
    console.error('Errores en tiempo de ejecución:')
    for (const error of errors.slice(0, 8)) console.error(' -', error)
  }
} catch (error) {
  failure = 1
  console.error('Excepción al ejecutar el bundle:', error)
} finally {
  for (const key of globals) {
    if (saved[key] === undefined) delete globalThis[key]
    else assignGlobal(key, saved[key])
  }
  globalThis.fetch = originalFetch
  dom.window.close()
}

console.log(failure === 0 ? 'RENDER OK' : 'RENDER FALLÓ')
process.exit(failure)
