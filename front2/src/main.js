import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { setUnauthorizedHandler } from './services/http'
import { useAppStore } from './stores/app'
import { toast } from './composables/useToast'

// 全局设计系统：静态版的 styles.css 原样搬过来
import './styles/base.css'

const pinia = createPinia()
const app = createApp(App)
app.use(pinia).use(router)

/* ============================================================
   401 统一兜底：token 过期 → 清登录态 → 回登录页
   ------------------------------------------------------------
   放在这里而不是 http.js 里，是为了让 http.js 保持零依赖
   （它只发请求，不认识 store 也不认识 router，否则会循环依赖）。

   两端各回各的登录页，两个会话互不影响：
     · 用户接口 401   → 清 sh_session       → /login
     · 后台接口 401   → 清 sh_admin_session → /admin/login
   已经在登录页时只静默清理，不再弹提示、不再跳（否则会自己刷自己）。
   ============================================================ */
setUnauthorizedHandler(({ admin }) => {
  const store = useAppStore(pinia)
  const current = router.currentRoute.value
  const from = current.fullPath || '/'
  const targetName = admin ? 'admin-login' : 'login'

  if (admin) store.adminLogout()
  else store.logout()

  if (current.name === targetName) return

  toast('登录状态已过期，请重新登录', 'error')
  // 带上原地址，登录后能直接回到刚才那一页（由登录页自己校验合法性）
  router.replace({ name: targetName, query: from === '/' ? {} : { redirect: from } })
})

app.mount('#app')
