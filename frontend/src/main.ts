import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import HomeView from './views/HomeView.vue'
import './styles/main.css'
import './lib/prefs'

const INFO = ['mission', 'independance', 'confidentialite', 'cgu', 'mentions-legales', 'classement', 'robot', 'signalements']
const FORMS = ['dereferencement', 'parametres', 'webmaster']

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: HomeView },
    { path: '/recherche', component: () => import('./views/SearchView.vue') },
    { path: '/ai', component: () => import('./views/AiView.vue') },
    { path: '/console', component: () => import('./views/ConsoleView.vue') },
    { path: '/pour-votre-site', component: () => import('./views/OffreView.vue') },
    { path: '/site/:cle', component: () => import('./views/SiteView.vue'), props: true },
    ...INFO.map((slug) => ({ path: `/${slug}`, component: () => import('./views/InfoView.vue'), props: { slug } })),
    ...FORMS.map((slug) => ({ path: `/${slug}`, component: () => import('./views/FormsView.vue'), props: { slug } })),
    { path: '/:p(.*)*', component: () => import('./views/InfoView.vue'), props: { slug: '404' } },
  ],
  scrollBehavior: () => ({ top: 0 }),
})
router.afterEach((to) => { if (to.path === '/') document.title = 'COQORIKO — Cherchez librement.' })

createApp(App).use(router).mount('#app')
