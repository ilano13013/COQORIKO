// Appliqué avant le rendu pour éviter un flash de thème (aucune donnée transmise : stockage local uniquement).
(function () {
  try {
    var t = localStorage.getItem('cq-theme')
    if (t !== 'light' && t !== 'dark') t = window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
    document.documentElement.dataset.theme = t
  } catch (e) { document.documentElement.dataset.theme = 'light' }
})()
