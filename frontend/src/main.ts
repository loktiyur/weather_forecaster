import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { createAppI18n } from './shared/i18n'
import { createAppRouter } from './router'
import './shared/styles/main.css'

const pinia = createPinia()
// Pinia first: the router guard reads the user store on the first navigation.
createApp(App).use(pinia).use(createAppRouter(pinia)).use(createAppI18n()).mount('#app')
