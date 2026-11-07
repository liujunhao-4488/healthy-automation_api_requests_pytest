<script setup>
/* ============================================================
   MyArticlesView.vue · 我的文章
   ------------------------------------------------------------
   为什么要有这一页：
     发布文章（/knowledge/new）早就通了，但发出去之后**没有回看和撤回的入口**。
     用户想删掉自己发错的一篇，只能去求管理员 —— 而那个管理员删除接口
     本身也删不掉（被评论/点赞/阅读记录的外键挡住）。

   数据来源：GET /article/my
     · 只含当前登录用户的内容，且**包含已下架**，所以下架之后还能在这里找回；
     · 归属由后端按 user_id 判定，不看 author 署名 ——
       author 是用户可自定义的署名，拿它判归属等于改个名字就能删别人的文章。

   删除：DELETE /article/delete/{id}（作者本人或管理员）
     后端会先清 article_comment / user_article_like / user_article_collect /
     user_read_record 再删主表，所以删除是彻底的、不可恢复 —— 确认弹窗里写清楚。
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

const published = computed(() => list.value.filter((a) => a.status !== 0).length)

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
    '删除后无法恢复，这篇的评论、点赞、收藏与阅读记录也会一并清除。确定删除「' +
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
  // 只从本地列表摘掉，不整页重载：重载会打断滚动位置，也会让刚删的那行闪一下
  list.value = list.value.filter((a) => a.id !== article.id)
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
          已发布 {{ published }} 篇 · 共 {{ list.length }} 篇（含已下架）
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
        <span class="small muted">删除后不可恢复</span>
      </div>
      <div class="card-bd">
        <p v-if="loading" class="small muted">加载中…</p>

        <div v-else-if="!list.length" class="empty">
          <div class="empty-ico"><SvgIcon name="news" /></div>
          <h4>还没有发布过文章</h4>
          <p>去知识库写一篇，发布后会出现在这里。</p>
        </div>

        <div v-else class="my-list">
          <div v-for="a in list" :key="a.id" class="my-row">
            <div class="my-main">
              <RouterLink class="my-title" :to="'/knowledge/' + a.id">{{ a.title }}</RouterLink>
              <div class="my-meta">
                <span class="tag">{{ a.cat }}</span>
                <span>{{ a.date }}</span>
                <span>{{ a.views }} 阅读</span>
                <span>{{ a.likes }} 赞</span>
                <span class="my-status" :class="{ off: a.status === 0 }">
                  {{ a.status === 0 ? '已下架' : '已发布' }}
                </span>
              </div>
            </div>
            <div class="my-ops">
              <RouterLink class="btn btn-outline btn-sm" :to="'/knowledge/' + a.id">
                <SvgIcon name="eye" />查看
              </RouterLink>
              <button
                class="btn btn-danger btn-sm"
                :disabled="deleting === a.id"
                @click="remove(a)"
              >
                <SvgIcon name="trash" />{{ deleting === a.id ? '删除中…' : '删除' }}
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
.my-ops {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: none;
}
</style>
