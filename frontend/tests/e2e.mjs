// Test de bout en bout de l'interface COQORIKO avec Playwright (navigateur Chromium).
// Prérequis : une instance COQORIKO qui a exploré les sites fictifs de test
// (scripts/dev.sh avec NO_VITE=1, ou `coqoriko serve` après `coqoriko crawl`).
// Usage : E2E_URL=http://127.0.0.1:8080 npm run test:e2e
import { createRequire } from 'node:module'
import assert from 'node:assert/strict'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const BASE = process.env.E2E_URL || 'http://127.0.0.1:8080'

const browser = await chromium.launch()
const page = await browser.newPage({ locale: 'fr-FR' })
const errors = []
page.on('pageerror', (e) => errors.push(e.message))
let passed = 0
async function step(name, fn) {
  await fn()
  passed++
  console.log('ok -', name)
}

try {
  await step('accueil : slogan et champ de recherche', async () => {
    await page.goto(BASE + '/')
    await page.getByText('Cherchez librement.').first().waitFor()
    assert.ok(await page.locator('input[type=search]').isVisible())
  })

  await step('autocomplétion à partir des titres indexés', async () => {
    await page.locator('input[type=search]').fill('voitu')
    await page.locator('[role=option]').first().waitFor({ timeout: 5000 })
    assert.ok((await page.locator('[role=option]').count()) > 0)
  })

  await step('recherche : résultat pertinent en tête', async () => {
    await page.locator('input[type=search]').fill('différence voiture hybride électrique')
    await page.keyboard.press('Enter')
    await page.waitForURL(/\/recherche\?q=/)
    const first = page.locator('ol.results h3.ttl a').first()
    await first.waitFor()
    assert.match(await first.innerText(), /hybride/i)
  })

  await step('opérateur site: et exclusion', async () => {
    await page.goto(BASE + '/recherche?q=' + encodeURIComponent('windows site:127.0.0.2:8702'))
    await page.locator('ol.results h3.ttl a').first().waitFor()
    const hrefs = await page.locator('ol.results h3.ttl a').evaluateAll((as) => as.map((a) => a.href))
    assert.ok(hrefs.length > 0 && hrefs.every((h) => h.includes('127.0.0.2:8702')), hrefs.join(' '))
  })

  await step('page interdite par robots.txt jamais affichée', async () => {
    await page.goto(BASE + '/recherche?q=' + encodeURIComponent('prive'))
    await page.waitForLoadState('networkidle')
    const hrefs = await page.locator('ol.results h3.ttl a').evaluateAll((as) => as.map((a) => a.href))
    assert.ok(hrefs.every((h) => !h.includes('/prive/')), hrefs.join(' '))
  })

  await step('correction orthographique proposée', async () => {
    await page.goto(BASE + '/recherche?q=' + encodeURIComponent('restau marseiile'))
    await page.locator('ol.results h3.ttl a').first().waitFor()
    assert.match(await page.locator('main').innerText(), /marseille/i)
  })

  await step('assistant IA : extraits avec citations', async () => {
    await page.goto(BASE + '/ai?q=' + encodeURIComponent('différence voiture hybride et électrique'))
    await page.getByText('[1]').first().waitFor({ timeout: 10000 })
  })

  await step('pages institutionnelles', async () => {
    for (const slug of ['confidentialite', 'independance', 'classement', 'robot']) {
      const r = await page.goto(BASE + '/' + slug)
      assert.equal(r.status(), 200)
      await page.locator('h1').first().waitFor()
    }
  })

  await step('console : connexion requise', async () => {
    await page.goto(BASE + '/console')
    await page.locator('input[type=password]').waitFor()
  })

  await step('aucune ressource tierce chargée', async () => {
    const hosts = new Set()
    const p2 = await browser.newPage()
    p2.on('request', (r) => hosts.add(new URL(r.url()).host))
    await p2.goto(BASE + '/recherche?q=wifi')
    await p2.waitForLoadState('networkidle')
    const base = new URL(BASE).host
    assert.deepEqual([...hosts].filter((h) => h !== base), [])
    await p2.close()
  })

  assert.deepEqual(errors, [], 'erreurs JavaScript : ' + errors.join('; '))
  console.log(`\n${passed} étapes réussies.`)
} finally {
  await browser.close()
}
