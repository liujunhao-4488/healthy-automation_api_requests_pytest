<script setup>
/* ============================================================
   AppShell.vue · 应用外壳
   ------------------------------------------------------------
   静态版把「顶部移动条 + 左侧导航 + 用户区」抄在每个 html 里，
   现在抽成一处：所有登录后的页面都套在这个布局里。

   左侧导航的高亮不再手动加 .is-active，而是看路由的 meta.nav，
   所以详情页（/recipes/1）也能让「食谱库」保持高亮。
   ============================================================ */
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'
import { recipesApi, notificationsApi, healthApi, goalApi } from '@/services/api'
import { confirmDialog } from '@/composables/useConfirm'
import SvgIcon from './SvgIcon.vue'
import UserAvatar from './UserAvatar.vue'

const route = useRoute()
const router = useRouter()
const store = useAppStore()

/** 移动端抽屉是否打开 */
const menuOpen = ref(false)

/**
 * 登录后同步一次「我收藏了哪些食谱」。
 * 收藏的真源在后端（/recipe/collect/list），本地 recipeCollectIds 只是页面用的缓存。
 * 放在 AppShell 里而不是每个页面各自拉，是因为所有登录后页面都套这层壳，一次覆盖全站。
 */
onMounted(async () => {
  if (!store.isLoggedIn) return
  const res = await recipesApi.collected()
  if (res.code === 200) store.setCollectIds(res.data.map((r) => r.id))

  // 通知角标也依赖真实列表，进站时同步一次
  const notifRes = await notificationsApi.list()
  if (notifRes.code === 200) store.setNotifications(notifRes.data)

  /* 健康档案 / 饮食目标是全站推荐的基础，放在外壳里统一拉一次。
     ------------------------------------------------------------
     以前各页面各自拉、拉不到就沿用本地缓存，而缓存初始值是 DB.health
     那套假人数据（29 岁 / 165cm），新用户会看到不属于自己的体重与热量。
     现在统一走 store 的 apply*Remote：
       · 后端有数据 → 覆盖并标记已填
       · 后端返回 null（确实没填过）→ 清空并标记未填，页面显示空态
       · 请求失败（code !== 200）→ 不动本地缓存，避免网络抖动清空数据
     顺序不能换：goal 的 currentWeight 要用 health 的体重兜底。 */
  const healthRes = await healthApi.get()
  if (healthRes.code === 200) store.applyHealthRemote(healthRes.data)

  const goalRes = await goalApi.get()
  if (goalRes.code === 200) store.applyGoalRemote(goalRes.data)
})

/** 导航分组，照抄静态版结构 */
const navGroups = [
  {
    label: '我的健康',
    items: [
      { nav: 'home', to: '/', icon: 'home', text: '首页' },
      { nav: 'health', to: '/health', icon: 'heart-pulse', text: '健康档案' },
      { nav: 'goal', to: '/goal', icon: 'target', text: '饮食目标' },
      { nav: 'record', to: '/record', icon: 'notebook', text: '饮食记录' }
    ]
  },
  {
    label: '内容与工具',
    items: [
      { nav: 'recipes', to: '/recipes', icon: 'book-open', text: '食谱库' },
      { nav: 'ingredients', to: '/ingredients', icon: 'apple', text: '食材库' },
      { nav: 'knowledge', to: '/knowledge', icon: 'news', text: '健康知识' },
      { nav: 'assistant', to: '/assistant', icon: 'sparkles', text: 'AI 助手' }
    ]
  },
  {
    label: '账户',
    items: [
      { nav: 'account', to: '/account', icon: 'user', text: '个人中心', badge: true }
    ]
  }
]

/**
 * 头像统一交给 UserAvatar 组件处理（有图用图、无图退回首字）。
 * 用户区已移到右上角，不再需要首字/角色文案变量。
 */
const isActive = (item) => route.meta.nav === item.nav

/* ---------------- 右上角用户菜单 ----------------
   对齐第一版前端的交互：右上角显示头像 + 名称 + 邮箱，
   鼠标 hover 展开下拉，内含「个人中心」「退出登录」。
   触屏没有 hover，所以补充了点击切换；点击页面其它地方自动收起。
   ---------------------------------------------------- */
const userMenuOpen = ref(false)
/** 悬停离开后延迟关闭，避免鼠标从按钮移向菜单的间隙里闪关 */
let menuCloseTimer = null

function openUserMenu() {
  clearTimeout(menuCloseTimer)
  userMenuOpen.value = true
}

function scheduleCloseUserMenu() {
  clearTimeout(menuCloseTimer)
  menuCloseTimer = setTimeout(() => {
    userMenuOpen.value = false
  }, 140)
}

/** 触屏设备用：点击头像区切换展开状态 */
function toggleUserMenu() {
  clearTimeout(menuCloseTimer)
  userMenuOpen.value = !userMenuOpen.value
}

/** 点击页面其它位置收起菜单 */
function onDocClick(e) {
  if (!e.target.closest?.('.app-user-menu')) {
    userMenuOpen.value = false
  }
}

onMounted(() => document.addEventListener('click', onDocClick))
onUnmounted(() => {
  document.removeEventListener('click', onDocClick)
  clearTimeout(menuCloseTimer)
})

function goAccount() {
  userMenuOpen.value = false
  router.push('/account')
}

async function onLogout() {
  userMenuOpen.value = false
  const ok = await confirmDialog('退出后需要重新登录，未提交的记录草稿将保留在本机。', {
    title: '退出登录',
    okText: '退出',
    danger: true
  })
  if (!ok) return
  store.logout()
  router.push('/login')
}

function closeMenu() {
  menuOpen.value = false
}
</script>

<template>
  <!-- 移动端顶栏 -->
  <header class="mobile-bar">
    <span class="brand-mark">
      <SvgIcon name="leaf" :stroke-width="1.6" />
    </span>
    <span class="brand-text">
      <strong>膳衡</strong>
      <small>SHANHENG</small>
    </span>
    <button class="mobile-menu-btn" aria-label="打开菜单" @click="menuOpen = true">
      <SvgIcon name="menu" />
    </button>
  </header>

  <!-- 左侧导航 -->
  <aside class="app-nav" :class="{ 'is-open': menuOpen }">
    <RouterLink class="brand" to="/" @click="closeMenu">
      <span class="brand-mark">
        <SvgIcon name="leaf" :stroke-width="1.6" />
      </span>
      <span class="brand-text">
        <strong>膳衡</strong>
        <small>SHANHENG · 健康饮食</small>
      </span>
    </RouterLink>

    <template v-for="group in navGroups" :key="group.label">
      <p class="nav-label">{{ group.label }}</p>
      <RouterLink
        v-for="item in group.items"
        :key="item.nav"
        class="nav-item"
        :class="{ 'is-active': isActive(item) }"
        :to="item.to"
        @click="closeMenu"
      >
        <SvgIcon :name="item.icon" />
        <span>{{ item.text }}</span>
        <span v-if="item.badge" class="nav-badge" :style="{ display: store.unreadCount ? 'grid' : 'none' }">
          {{ store.unreadCount }}
        </span>
      </RouterLink>
    </template>

    <!-- 用户信息与退出登录已移到右上角 hover 菜单 -->
  </aside>

  <!-- 移动端遮罩 -->
  <div class="nav-scrim" :class="{ 'is-open': menuOpen }" @click="closeMenu" />

  <main class="app-content">
    <!--
      右上角用户菜单（对齐第一版前端的交互）
      · 平时：头像 + 用户名 + 邮箱 + 下拉箭头
      · hover：展开下拉，含「个人中心」「退出登录」
      · 触屏：点击头像区同样能展开
    -->
    <div
      class="app-user-menu"
      :class="{ 'is-open': userMenuOpen }"
      @mouseenter="openUserMenu"
      @mouseleave="scheduleCloseUserMenu"
    >
      <button
        type="button"
        class="app-user"
        :aria-expanded="userMenuOpen ? 'true' : 'false'"
        aria-haspopup="true"
        @click.stop="toggleUserMenu"
      >
        <UserAvatar :src="store.session?.avatar || ''" :name="store.displayName" size="sm" />
        <span class="app-user-meta">
          <span class="app-user-name">{{ store.displayName }}</span>
          <span class="app-user-sub">{{ store.session?.email || '未设置邮箱' }}</span>
        </span>
        <SvgIcon name="chevron-down" class="app-user-arrow" />
      </button>

      <div v-show="userMenuOpen" class="app-user-dropdown" role="menu">
        <button type="button" class="app-user-item" role="menuitem" @click="goAccount">
          <SvgIcon name="user" />
          <span>个人中心</span>
        </button>
        <button type="button" class="app-user-item is-danger" role="menuitem" @click="onLogout">
          <SvgIcon name="logout" />
          <span>退出登录</span>
        </button>
      </div>
    </div>

    <div class="page-shell">
      <RouterView />
    </div>
  </main>
</template>

<style scoped>
/* ============================================================
   右上角用户菜单
   ------------------------------------------------------------
   位置：固定在内容区右上角（对应第一版前端的顶栏用户区）。
   .app-content 没有 position:relative，所以用 fixed 定位；
   移动端下移避开 mobile-bar。
   ============================================================ */
.app-user-menu {
  position: fixed;
  top: 18px;
  right: 26px;
  z-index: 60;
}

.app-user {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 6px 10px 6px 8px;
  border: 1px solid transparent;
  border-radius: 12px;
  background: var(--surface, #fff);
  cursor: pointer;
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
}

/* hover 才浮出卡片感，平时尽量不干扰页面 */
.app-user-menu:hover .app-user,
.app-user-menu.is-open .app-user {
  border-color: var(--border, #e3ece6);
  box-shadow: var(--shadow-sm, 0 2px 8px rgba(20, 60, 40, 0.08));
}

.app-user-meta {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.25;
  max-width: 160px;
}

.app-user-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--green-950, #123);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 160px;
}

.app-user-sub {
  font-size: 11px;
  color: var(--text-3, #8aa);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 160px;
}

.app-user-arrow {
  width: 14px;
  height: 14px;
  color: var(--text-3, #8aa);
  transition: transform 0.18s ease;
}

.app-user-menu.is-open .app-user-arrow {
  transform: rotate(180deg);
}

/* ---------------- 下拉面板 ---------------- */
.app-user-dropdown {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  min-width: 168px;
  padding: 6px;
  background: var(--surface, #fff);
  border: 1px solid var(--border, #e3ece6);
  border-radius: 12px;
  box-shadow: var(--shadow-lg, 0 12px 28px rgba(16, 48, 32, 0.14));
}

.app-user-item {
  display: flex;
  align-items: center;
  gap: 9px;
  width: 100%;
  padding: 9px 10px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--text-2, #345);
  font-size: 13px;
  text-align: left;
  cursor: pointer;
  transition: background 0.14s ease, color 0.14s ease;
}

.app-user-item:hover {
  background: var(--green-50, #eef6f1);
  color: var(--green-900, #14502f);
}

/* 退出登录用警示色区分，避免误点 */
.app-user-item.is-danger:hover {
  background: #fdf1ef;
  color: var(--clay-600, #b3432c);
}

.app-user-item :deep(svg) {
  width: 15px;
  height: 15px;
  flex: none;
}

/* ---------------- 响应式 ----------------
   移动端顶部有 mobile-bar，用户菜单下移并收窄，避免压住品牌区 */
@media (max-width: 960px) {
  .app-user-menu {
    top: 12px;
    right: 14px;
  }

  /* 窄屏只留头像和箭头，省空间 */
  .app-user-meta {
    display: none;
  }
}
</style>
