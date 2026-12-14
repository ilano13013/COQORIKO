/*! COQORIKO — « Moteur pour votre site » : widget de recherche.
 *
 * À coller dans une page du site :
 *   <div id="coqoriko"></div>
 *   <script src="https://VOTRE-INSTANCE/widget.js" data-cle="cq_…" defer></script>
 *
 * Options (attributs du <script>) :
 *   data-cle          clé de l'espace (obligatoire)
 *   data-cible        sélecteur CSS de l'emplacement (défaut : #coqoriko)
 *   data-placeholder  texte du champ (défaut : « Rechercher sur le site »)
 *   data-param        paramètre d'adresse lu au chargement (défaut : q) ; « non » pour l'ignorer
 *
 * Aucun cookie, aucun stockage local, aucun service tiers : seules les requêtes de recherche
 * partent vers l'instance COQORIKO qui sert ce fichier.
 */
(function () {
  'use strict'
  var script = document.currentScript || document.querySelector('script[data-cle][src*="widget.js"]')
  if (!script) return
  var cle = script.getAttribute('data-cle') || ''
  var base = new URL(script.src, location.href).origin
  var sel = script.getAttribute('data-cible') || '#coqoriko'
  var placeholder = script.getAttribute('data-placeholder') || 'Rechercher sur le site'
  var param = script.getAttribute('data-param') || 'q'
  var api = base + '/api/site/' + encodeURIComponent(cle)

  function el(tag, cls, text) {
    var e = document.createElement(tag)
    if (cls) e.className = cls
    if (text !== undefined && text !== null) e.textContent = text
    return e
  }
  function segs(parent, segments, fallback) {
    if (!segments || !segments.length) { parent.textContent = fallback || ''; return }
    segments.forEach(function (s) { parent.appendChild(s.h ? el('mark', '', s.t) : document.createTextNode(s.t)) })
  }
  function crumbs(url) {
    try {
      var u = new URL(url)
      var parts = u.pathname.split('/').filter(Boolean).slice(0, 3).map(function (p) {
        try { p = decodeURIComponent(p) } catch (e) { /* tel quel */ }
        return p.replace(/\.(html?|php|aspx?)$/, '')
      })
      return [u.host.replace(/^www\./, '')].concat(parts).join(' › ')
    } catch (e) { return url }
  }
  function date(ts) {
    if (!ts) return ''
    return new Date(ts * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
  }

  var CSS = [
    ':host{all:initial;display:block;font:inherit;color:inherit;--c:#002395}',
    '*{box-sizing:border-box}',
    '[hidden]{display:none!important}',
    '.w{font-family:inherit;font-size:16px;line-height:1.5;color:inherit}',
    'form{display:flex;gap:8px;margin:0 0 12px}',
    'input{flex:1;min-width:0;font:inherit;padding:10px 14px;border:1px solid rgba(100,116,139,.55);border-radius:10px;background:transparent;color:inherit}',
    'input:focus{outline:2px solid var(--c);outline-offset:1px;border-color:var(--c)}',
    'button{font:inherit;font-weight:600;padding:10px 16px;border:0;border-radius:10px;background:var(--c);color:#fff;cursor:pointer}',
    'button:focus-visible{outline:2px solid var(--c);outline-offset:2px}',
    'button.more{display:block;margin:8px auto 0;background:transparent;color:var(--c);border:1px solid var(--c)}',
    '.st{font-size:14px;opacity:.75;margin:4px 0 8px}',
    '.fix a{color:var(--c);cursor:pointer;text-decoration:underline}',
    'ol{list-style:none;margin:0;padding:0}',
    'li{margin:0 0 18px}',
    '.u{font-size:13px;opacity:.7;overflow-wrap:anywhere}',
    '.t{display:inline-block;font-size:18px;font-weight:600;color:var(--c);text-decoration:none;margin:2px 0}',
    '.t:hover,.t:focus{text-decoration:underline}',
    '.s{font-size:14px;margin:0;opacity:.9}',
    '.d{opacity:.7}',
    'mark{background:transparent;color:inherit;font-weight:700}',
    '.by{font-size:12px;opacity:.65;margin-top:10px;text-align:right}',
    '.by a{color:inherit}',
    '.by b{font-weight:700}',
    '.err{color:#b42318}',
  ].join('')

  function mount() {
    var host = document.querySelector(sel)
    if (!host) { host = el('div'); script.parentNode.insertBefore(host, script.nextSibling) }
    var root = host.attachShadow ? host.attachShadow({ mode: 'open' }) : host
    var style = el('style'); style.textContent = CSS; root.appendChild(style)
    var w = el('div', 'w'); root.appendChild(w)

    var form = el('form'); form.setAttribute('role', 'search')
    var input = el('input'); input.type = 'search'; input.name = 'q'; input.placeholder = placeholder
    input.setAttribute('aria-label', placeholder); input.maxLength = 500; input.autocomplete = 'off'
    var btn = el('button', '', 'Rechercher'); btn.type = 'submit'
    form.appendChild(input); form.appendChild(btn); w.appendChild(form)
    var status = el('div', 'st'); status.setAttribute('aria-live', 'polite'); w.appendChild(status)
    var fix = el('div', 'st fix'); w.appendChild(fix)
    var list = el('ol'); w.appendChild(list)
    var more = el('button', 'more', 'Résultats suivants'); more.type = 'button'; more.hidden = true; w.appendChild(more)
    var by = el('div', 'by'); by.appendChild(document.createTextNode('Recherche propulsée par '))
    var link = el('a'); link.href = base + '/'; link.target = '_blank'; link.rel = 'noopener'
    link.appendChild(el('b', '', 'coqoriko.')); by.appendChild(link); w.appendChild(by)

    var state = { q: '', page: 1, busy: false }

    fetch(api + '/config').then(function (r) { return r.ok ? r.json() : null }).then(function (c) {
      if (c && /^#[0-9a-fA-F]{6}$/.test(c.couleur || '')) {
        host.style.setProperty('--c', c.couleur)
        w.style.setProperty('--c', c.couleur)
      }
    }).catch(function () { /* couleur par défaut */ })

    function render(data, append) {
      if (!append) list.textContent = ''
      fix.textContent = ''
      var alt = data.corrected_query || data.suggested_query
      if (alt) {
        fix.appendChild(document.createTextNode(data.corrected_query ? 'Résultats pour ' : 'Vouliez-vous dire : '))
        var a = el('a', '', alt); a.tabIndex = 0
        a.addEventListener('click', function () { input.value = alt; run(alt, 1) })
        a.addEventListener('keydown', function (e) { if (e.key === 'Enter') { input.value = alt; run(alt, 1) } })
        fix.appendChild(a)
      }
      data.results.forEach(function (r) {
        var li = el('li')
        li.appendChild(el('div', 'u', crumbs(r.url)))
        var t = el('a', 't'); t.href = r.url; segs(t, r.title_segments, r.title); li.appendChild(t)
        var p = el('p', 's')
        var d = date(r.date)
        if (d) { p.appendChild(el('span', 'd', d + ' — ')) }
        var sn = el('span'); segs(sn, r.snippet_segments, r.snippet); p.appendChild(sn)
        li.appendChild(p)
        list.appendChild(li)
      })
      var shown = list.children.length
      status.textContent = data.total
        ? (data.total > 1 ? data.total.toLocaleString('fr-FR') + ' résultats' : '1 résultat')
        : 'Aucun résultat pour « ' + data.query + ' ».'
      more.hidden = !(shown < data.total && data.results.length === data.per_page && data.page < 50)
    }

    function run(q, page) {
      q = (q || '').trim()
      if (!q || state.busy) return
      state.busy = true; state.q = q; state.page = page
      if (page === 1) status.textContent = 'Recherche…'
      var url = api + '/search?q=' + encodeURIComponent(q) + '&page=' + page
      fetch(url, { credentials: 'omit', referrerPolicy: 'no-referrer' }).then(function (r) {
        if (r.status === 429) throw new Error('Trop de recherches pour le moment. Réessayez un peu plus tard.')
        if (r.status === 403 || r.status === 404) {
          return r.json().catch(function () { return {} }).then(function (j) {
            throw new Error(j.detail || 'Espace de recherche indisponible.')
          })
        }
        if (!r.ok) throw new Error('La recherche est momentanément indisponible.')
        return r.json()
      }).then(function (data) {
        render(data, page > 1)
        if (param !== 'non' && page === 1 && window.history && history.replaceState) {
          try { var u = new URL(location.href); u.searchParams.set(param, q); history.replaceState(history.state, '', u) } catch (e) { /* ignoré */ }
        }
      }).catch(function (e) {
        var msg = e instanceof TypeError ? 'La recherche est momentanément indisponible.' : (e.message || 'Erreur de recherche.')
        status.textContent = ''; status.appendChild(el('span', 'err', msg))
      }).then(function () { state.busy = false })
    }

    form.addEventListener('submit', function (e) { e.preventDefault(); run(input.value, 1) })
    more.addEventListener('click', function () { run(state.q, state.page + 1) })

    if (param !== 'non') {
      var initial = new URLSearchParams(location.search).get(param)
      if (initial) { input.value = initial; run(initial, 1) }
    }
  }

  if (!cle) { console.warn('COQORIKO : attribut data-cle manquant sur le script du widget.'); return }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount)
  else mount()
})()
