// Cache sem falhas: abre cada página do sitemap e confere que toda chamada GET à API sai do cache da borda.
// Serve para depois de um deploy, com o aquecimento concluído: uma rota que falta em api/warmup.py faz o primeiro
// visitante esperar o cálculo (em 15/12/2026, a das dimensões do EduCluster levou 48 s).
// Uso: npm install; npm run cache          (outro endereço: BASE_URL; outro navegador: CHROME_PATH)
import fs from 'node:fs'

import { chromium } from 'playwright-core'

const BASE = process.env.BASE_URL ?? 'https://enadex.org'
const CHROME = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/google-chrome',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].find((c) => c && fs.existsSync(c))
if (!CHROME) throw new Error('Chrome/Edge não encontrado: defina CHROME_PATH.')

const sitemap = await (await fetch(`${BASE}/sitemap.xml`)).text()
const paginas = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => new URL(m[1]).pathname)
if (paginas.length === 0) throw new Error(`Sem páginas em ${BASE}/sitemap.xml`)

const browser = await chromium.launch({ executablePath: CHROME, headless: true })
const enderecos = new Map() // endereço -> maior tempo (ms)
let falhas = 0
for (const pagina of paginas) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  const page = await ctx.newPage()
  const inicio = new Map()
  const chamadas = []
  page.on('request', (r) => inicio.set(r, Date.now()))
  page.on('response', (r) => {
    const url = new URL(r.url())
    // os /health têm cache de 15 s e vencem de propósito
    if (r.request().method() !== 'GET' || !url.pathname.startsWith('/api/') || url.pathname.endsWith('/health')) return
    const ms = Date.now() - inicio.get(r.request())
    chamadas.push({ url: url.pathname + url.search, status: r.status(), cache: r.headers()['x-cache'] ?? 'sem X-Cache', ms })
  })
  await page.goto(BASE + pagina, { waitUntil: 'networkidle', timeout: 90000 })
  await page.waitForTimeout(500)
  await ctx.close()
  for (const c of chamadas) enderecos.set(c.url, Math.max(c.ms, enderecos.get(c.url) ?? 0))
  const fora = chamadas.filter((c) => c.status !== 200 || !['HIT', 'STALE', 'UPDATING'].includes(c.cache))
  if (fora.length > 0) falhas++
  console.log(`${fora.length ? 'FAIL' : 'PASS'}  ${pagina}: ${chamadas.length} chamadas${fora.length ? '' : ', todas do cache'}`)
  for (const c of fora) console.log(`        ${c.cache} ${c.status} ${c.ms} ms ${c.url}`)
}
await browser.close()
const [lenta, ms] = [...enderecos].sort((a, b) => b[1] - a[1])[0]
console.log(`\n${paginas.length - falhas}/${paginas.length} páginas sem chamada fora do cache; ${enderecos.size} endereços; mais lento: ${ms} ms ${lenta}`)
process.exit(falhas ? 1 : 0)
