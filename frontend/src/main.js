import { createApp } from 'vue'
import App from './App.vue' // App is a root component that contains all other component
import router from './router'

createApp(App)
.use(router)
.mount('#app')
