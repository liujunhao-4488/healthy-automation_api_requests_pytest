<script setup>
/* ============================================================
   MyArticlesView.vue · 我的文章
   ------------------------------------------------------------
   为什么要有这一页：
     发布文章（/knowledge/new）早就通了，但发出去之后**没有回看和撤回的入口**。
     用户想删掉自己发错的一篇，只能去求管理员 —— 而那个管理员删除接口
     本身也删不掉（被评论/点赞/阅读记录的外键挡住）。

   数据来源：GET /article/my
     · 只含当前登录用户的内容，**含已下架与已删除**，所以撤回之后还能在这里找回；
     · 归属由后端按 user_id 判定，不看 author 署名 ——
       author 是用户可自定义的署名，拿它判归属等于改个名字就能删别人的文章。

   删除 = 逻辑删除（DELETE /article/delete/{id}，作者本人或管理员）
     只把 health_article.deleted_at 置为非空，评论/点赞/收藏/阅读记录一行不动。
     为什么不做物理删：一条点赞记录同时被两端消费 —— 按 user_id 是用户的
     「我赞过的」，按 article_id 是这篇文章的 like_count。作者删文不该连带
     抹掉别人的行为痕迹，那在用户侧表现为「收藏凭空消失」且没有任何提示。

     代价是这行会一直留在库里，所以这一页必须提供**恢复**入口 ——
     否则「已删除」对用户就等于永久丢失，逻辑删除只剩留数据的作用。

     恢复：PUT /article/restore/{id}，权限与删除相同（作者本人或管理员）。
   ============================================================ */
import { ref, computed, onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import { articlesApi } from '@/services/api'
import { toast } from '@/composables/useToast'
import { confirmDialog } from '@/composables/useConfirm'
import SvgIcon from '@/components/SvgIcon.vue'

const list = ref([])
const loading = ref(true)
const deleting = ref('')
const restoring = ref('')

// 已删除的不计入「已发布」，否则数字和用户看到的列表对不上
const published = computed(() => list.value.filter((a) => !a.deleted && a.status !== 0).length)
const deletedCount = computed(() => list.value.filter((a) => a.deleted).length)

async function load() {
  loading.value = true
  const res = await articlesApi.my({ page: 1, pageSize: 100 })
  loading.value = false
  if (res.code !== 200) {
    toast(res.message, 'error')
    return
  }
  list.value = res.data.list
}

async function remove(article) {
  const ok = await confirmDialog(
    '删除后这篇会从知识库下架，评论、点赞、收藏等互动数据会保留。' +
      '你随时可以在这里点「恢复」。确定删除「' +
      article.title +
      '」吗？',
    { title: '删除文章', okText: '删除', danger: true }
  )
  if (!ok) return

  deleting.value = article.id
  const res = await articlesApi.remove(article.id)
  deleting.value = ''
  if (res.code !== 200) {
    toast(res.message, 'error')
    return
  }
  toast(res.message)
  // 就地标记，而不是从列表里摘掉：逻辑删除后这行仍然存在，
  // 用户要看得见它、也才有地方点恢复。整页重载会丢滚动位置、行还会闪一下。
  const item = list.value.find((a) => a.id === article.id)
  if (item) item.deleted = true
}

async function restore(article) {
  restoring.value = article.id
  const res = await articlesApi.restore(article.id)
  restoring.value = ''
  if (res.code !== 200) {
    toast(res.message, 'error')
    return
  }
  const item = list.value.find((a) => a.id === article.id)
  if (item) item.deleted = false
  toast('文章已恢复')
}

onMounted(load)
</script>

<template>
  <div class="page-shell">
    <header class="page-head reveal">
      <div>
        <p class="eyebrow">My Articles · 我的内容</p>
        <h1 class="page-title">我的文章</h1>
        <p class="page-sub">
          已发布 {{ published }} 篇<span v-if="deletedCount"> · 已删除 {{ deletedCount }} 篇</span>
          · 共 {{ list.length }} 篇
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn btn-outline" to="/knowledge">
          <SvgIcon name="chevron-left" />返回知识库
        </RouterLink>
        <RouterLink class="btn btn-primary" to="/knowledge/new">
          <SvgIcon name="plus" />发布文章
        </RouterLink>
      </div>
    </header>

    <section class="card reveal d1">
      <div class="card-hd">
        <h3>我发布的内容</h3>
        <span class="small muted">删除可在本页恢复</span>
      </div>
      <div class="card-bd">
        <p v-if="loading" class="small muted">加载中…</p>

        <div v-else-if="!list.length" class="empty">
          <div class="empty-ico"><SvgIcon name="news" /></div>
          <h4>还没有发布过文章</h4>
          <p>去知识库写一篇，发布后会出现在这里。</p>
        </div>

        <div v-else class="my-list">
          <div v-for="a in list" :key="a.id" class="my-row" :class="{ gone: a.deleted }">
            <div class="my-main">
              <!-- 已删除的不给链接：详情接口对已删内容返回「不存在」，点进去只会看到错误页 -->
              <RouterLink v-if="!a.deleted" class="my-title" :to="'/knowledge/' + a.id">
                {{ a.title }}
              </RouterLink>
              <span v-else class="my-title gone-title">{{ a.title }}</span>
              <div class="my-meta">
                <span class="tag">{{ a.cat }}</span>
                <span>{{ a.date }}</span>
                <span>{{ a.views }} 阅读</span>
                <span>{{ a.likes }} 赞</span>
                <span class="my-status" :class="{ off: a.status === 0, dead: a.deleted }">
                  {{ a.deleted ? '已删除' : a.status === 0 ? '已下架' : '已发布' }}
                </span>
              </div>
            </div>
            <div class="my-ops">
              <RouterLink
                v-if="!a.deleted"
                class="btn btn-outline btn-sm"
                :to="'/knowledge/' + a.id"
              >
                <SvgIcon name="eye" />查看
              </RouterLink>
              <button
                v-if="!a.deleted"
                class="btn btn-danger btn-sm"
                :disabled="deleting === a.id"
                @click="remove(a)"
              >
                <SvgIcon name="trash" />{{ deleting === a.id ? '删除中…' : '删除' }}
              </button>
              <button
                v-else
                class="btn btn-outline btn-sm"
                :disabled="restoring === a.id"
                @click="restore(a)"
              >
                <SvgIcon name="refresh" />{{ restoring === a.id ? '恢复中…' : '恢复' }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.my-list {
  display: flex;
  flex-direction: column;
}
.my-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 0;
  border-bottom: 1px solid var(--border);
}
.my-row:last-child {
  border-bottom: none;
  padding-bottom: 2px;
}
.my-row.gone {
  opacity: 0.6;
}
.my-main {
  min-width: 0;
}
.my-title {
  display: block;
  max-width: 560px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
  font-weight: 500;
  color: var(--text);
  text-decoration: none;
}
.my-title:hover {
  color: var(--green-700);
}
.my-title.gone-title {
  color: var(--text-3);
  text-decoration: line-through;
  cursor: default;
}
.my-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--text-3);
}
.my-status {
  color: var(--green-700);
}
.my-status.off {
  color: var(--text-3);
}
.my-status.dead {
  color: var(--danger, #c0392b);
}
.my-ops {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}
</style>
