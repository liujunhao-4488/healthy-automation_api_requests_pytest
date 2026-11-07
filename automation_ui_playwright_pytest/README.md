# UI 自动化（Playwright + Page Object）

被测前端是 `front2/`（Vue 3 + Vite 5，端口 5174），共 **8 个业务域 / 47 条用例**。
登录态走 **接口取 token 直注**（跳过 UI 登录），失败自动留截图与 trace，按周随回归跑。

覆盖的业务对象：

| 域 | 覆盖的业务 | 条数 |
|---|---|---|
| `auth` | 登录 / 注册 / 会话保持 / 路由守卫 | 7 |
| `health` | 健康档案（回显、修改、校验） | 3 |
| `record` | 饮食记录（增删、校验） | 2 |
| `assistant` | AI 对话（问答、安全护栏） | 2 |
| `goal` | 饮食目标（类型、热量、营养素配平、持久化） | 5 |
| `account` | 个人资料 / 饮食偏好 | 4 |
| `recipe` | 自定义食谱（增 / 改 / 删 / 搜索） | 5 |
| `article` | 发布文章 / 互动（点赞）/ 我的文章 / 自助删除 / 归属与越权 | 10 |

---

## 1. 快速开始

```bash
# ① 装依赖（本机 Python 3.8，pip 会自动选最后一个兼容的 Playwright 1.48）
"C:\Users\Acer\AppData\Local\Programs\Python\Python38\python.exe" -m pip install -r requirements.txt

# ② 下浏览器内核（约 120MB，只需一次）
python -m playwright install chromium

# ③ 起被测系统：后端 8081 + 前端 5174
#    后端：backend/start-backend.bat
cd ..\front2 && npm run dev
```

跑：

```bash
cd automation_ui_playwright_pytest
python -m pytest                     # 全量（47 条，约 2 分钟，含 2 条 AI 流式用例）
python -m pytest -m smoke            # 冒烟：不依赖模型的 7 个域（30 条，约 65s）
python -m pytest -m weekly           # 每周回归（全部，含 AI 两条）
python -m pytest test_cases/goal     # 单个域
```

出报告：

```bash
python -m pytest --alluredir=artifacts/allure-results
allure serve artifacts/allure-results
```

---

## 2. 目录与职责

| 路径 | 职责 |
|---|---|
| `conftest.py` | 浏览器三层对象、登录态夹具、数据清理夹具、失败留痕、分层标记（自动挂，用例里不写装饰器） |
| `common/auth_state.py` | 接口登录拿 token、拼 `sh_session` 注入脚本、健康档案预建、越权对照组的第二个账号 |
| `common/artifacts.py` | 截图 / trace / 页面文本留存，挂 Allure |
| `common/cleanup.py` | **用例建的业务数据自己删**（食谱 / 文章 / 恢复原值），见第 6 节 |
| `common/db.py` | 直连库的测试辅助：**物理清**逻辑删除留下的行、断言 `deleted_at` 这类接口层看不到的字段 |
| `common/seed.py` | 前置数据走接口造（编辑/删除类用例只测被测动作本身） |
| `pages/base_page.py` | POM 底座：导航、DOM 定位辅助（`.field` / `.seg` / `.chip` / toast / modal）、断言封装 |
| `pages/*_page.py` | 一个页面一个文件，只放"怎么操作这个页面"（14 个页面对象） |
| `test_cases/<域>/` | 按业务域分目录，一个域一个文件 |
| `config/config.py` | 地址、账号（含管理员）、超时、档案基线 —— 全部可用环境变量覆盖 |

---

## 3. token 直注是怎么做的（整套东西的核心）

**这个前端只存一个 key**：

```
localStorage['sh_session'] = { userId, username, email, phone, role, avatar, token }
```

登录成功时 `stores/app.js` 的 `enter(res.data)` 就是这么写的 —— 注入内容和真实登录
产生的是**同一个东西**，这也是"直注等价于登录"最硬的证据：

```python
ctx.add_init_script(script=...)   # 必须在 new_page / goto 之前
```

`add_init_script` 注册在 context 上，页面自己的 JS 跑之前先执行 —— pinia 的 store
一上来就读 localStorage，晚一步就等于"人已经进登录页了才补票"。

三个必须踩对的点：

1. **key 名必须和 `http.js` 的 `SESSION_KEY` 字面一致**。写错的症状很隐蔽：守卫读不到
   session 就送回 `/login`，看起来像"token 无效"。
2. **localStorage 按 origin 隔离**：token 要写在 5174 的 origin 下，写去后端端口没用。
3. **用 `json.dumps` 序列化，别手拼**：中文、引号、U+2028 都会把 JS 字符串截断。

**为什么这是测试准备、不是测试对象**：直注跳过了登录，所以 `test_cases/auth/` 那 7 条
必须真走表单。那组是直注的对照组 —— 它红了，说明被跳过的那段坏了。

另一个价值不只是快：它能指定"已登录 / 未登录"，路由守卫的规则只有这样才测得到。

---

## 4. 失败留痕

| 产物 | 位置 | 用途 |
|---|---|---|
| 截图 | `artifacts/screenshots/<用例名>.png` | 失败瞬间长什么样 |
| trace | `artifacts/traces/<用例名>.zip` | 时间轴回放：每步 DOM 快照 + 网络 + console |
| 页面文本 | 挂在 Allure 附件里 | 断言失败时"页面上到底写了啥" |

```bash
python -m playwright show-trace "artifacts/traces/xxx.zip"
```

截图是在 `pytest_runtest_makereport` 的 call 阶段失败瞬间抓的，不是 fixture 收尾时 ——
teardown 时用例可能已经清完场，最该看的那一屏没了。

---

## 5. 分层与每周回归

| 标记 | 范围 | 用途 |
|---|---|---|
| `smoke` | auth / health / record / goal / account / recipe / article | 提交前跑，**不依赖模型** |
| `regression` / `weekly` | 全部 | 日常 / 每周回归 |
| `slow_ai` | assistant | 依赖模型，慢且波动 |
| `ui_form_login` | auth | 真走登录表单 |
| `needs_profile` | health | 依赖库里存在完整档案 |

标记按目录自动挂（`conftest.pytest_itemcollected`），加新目录只改那几张表。

**为什么 recipe / article 也算 smoke**：它们写业务数据，但写的是自己建的临时数据、
跑完自己删（第 6 节）。把它们排除在 smoke 外的代价是"新业务要等到周五才被验证"，
而 CI 的价值恰恰是"提交时就红"。

---

## 6. 用例数据卫生（写业务数据的域必须遵守）

食谱、文章是**真实数据**，不是 mock。不清理的话每跑一次 weekly 就往测试库堆一批
「UI自动化-173xxxx」，一个月后食谱库翻倍、知识列表全是废稿。

约定：

1. **谁建谁删**，在 `cleanup` 夹具的 teardown 里执行 —— 用例中途失败也删。
2. **删除走接口，不走 UI**：快（0.1s vs 点三下等动画）、稳（不依赖删除按钮选择器）、
   不占用例的断言位（清理失败不该让用例红，只是环境卫生）。
3. **名称带唯一后缀**（`unique` 夹具）。用固定名称的话，第二次跑时"按名称找卡片"
   可能命中上一次的残骸 —— 断言绿了，但这次根本没建成功。这类假绿比红更难查。
4. **账号级状态要快照-恢复**（饮食目标、用户名）：先 GET 原值，teardown 走接口写回。
5. **偏好类用"确保选中"而不是"切换一次"**：切换写法会让用例依赖上一次跑的结果，
   单条重跑就红。
6. **前置数据走接口造**（`common/seed.py`）：编辑/删除类用例如果连"建"都走 UI，
   建流程一坏就三条一起红，分不清哪一步坏的。

---

## 7. CI（GitHub Actions）

`.github/workflows/ui-tests.yml`，只在 GitHub 仓库上触发（Gitee 不跑 Actions）。

| 触发 | 跑什么 |
|---|---|
| push / PR（改了 UI 套件、front2、backend、database） | `-m smoke`（30 条） |
| 每周五 23:00（北京时间，错开接口层 1 小时） | `-m weekly`（47 条） |
| 手动 workflow_dispatch | 选 smoke / weekly |

CI 里把整套被测系统拉起来：MySQL(3306) → 算法服务(5000) → 后端 **8081**
（与 front2 的 vite proxy target 一致，不是接口层 CI 的 8080）→ front2 dev server(5174)。

产物两级：

- **Artifacts**：allure-results + 失败截图 / trace / 视频 + 服务日志（保留 14 天）
- **Allure 报告**发布到 gh-pages，与接口层报告共存，统一入口：
  `https://liujunhao-4488.github.io/healthy-automation_api_requests_pytest/`
  （入口页两张卡片 → 接口层 `./api/`，UI `./ui/`）

可选 Secret：`DEEPSEEK_API_KEY` —— 配了 AI 两条真跑，没配则自动 skip 并写明原因。

---

## 8. 已踩过的坑

| 现象 | 原因 |
|---|---|
| 注入了 token 还是被踢回登录页 | `sh_session` 的 key 名或字段清单和前端不一致 |
| `get_by_role(name="健康档案")` 命中两个元素 | 默认是**子串**匹配，会命中空态标题"还没有健康档案" → 传 `exact=True` |
| `filter(has_text=^注册$)` 永远不中 | Vue 模板渲染的按钮 innerText 带换行缩进 → 用可访问名匹配（会做空白归一化） |
| 点"添加"点到别的地方 | 卡片里有两个同名按钮（头部 + 空态）→ 必须圈 `.card-hd` 作用域 |
| 等待 AI 回复提前通过 | 流式占位气泡也匹配 `.msg:not(.user)` → 等 `.stream-text` 消失、正文非空才算落定 |
| 探活显示服务活着，用例却整片超时 | requests 默认走环境代理，"没起"被代理翻成 502 → `session.trust_env = False`（注意 `trust_env` 是 **Session 属性**，写成 `requests.request(..., trust_env=False)` 会 TypeError） |
| `127.0.0.1:5174` 连不上 | Vite 只绑 `::1` → 统一用 `localhost` |
| `-m smoke` 一条也选不中（Windows） | nodeid 用反斜杠，`split("/")` 切不出模块名 → 先 `replace("\\", "/")` |
| 搜索用例读到空标题列表 | 骨架屏也用 `article.recipe-card`（没有 h3），"等第一张卡可见"会命中骨架 → 等 `.sk` 消失 |
| 点"适宜目标"反而把已选项取消了 | 新建表单 `blankForm()` 默认 `fit: ['减脂']` → chip 类控件一律"先读状态，缺了才点" |
| 食谱库页头找不到"新建食谱" | 该按钮在 `v-else` 分支（只在"我的食谱"视图出现），库里是搜索 + 换一批 |
| 本地全绿、CI 上"搜不到 / 列表为空" | CI 的库是 `database/init_test_db.py`（schema + `seed_test.sql`）重建的，**没有食谱和文章**。用例不能依赖"库里有某条数据"，要自己造（`common/seed.py`） |
| 记录用例在 CI 上"保存了但列表没有" | runner 是 UTC、前端浏览器固定 Asia/Shanghai、后端 JVM 跟主机时区 —— 三者不一致时"按日期过滤"会跨天。CI 已固定 `TZ: Asia/Shanghai` |
| 文章删除 400「无权删除该文章」 | 2026-11-08 起权限是「作者本人 or 管理员」。拿测试主账号删**别人**的文章就会命中 —— 清理别人的数据要传作者 token：`cleanup.article(id, token=other["token"])` |

---

## 9. 已知缺陷 / 下一步

**缺陷 1：AI 护栏没覆盖「开处方」**（2026-11-07）
助手页"试试医疗越界问题"按钮发的是「帮我开个降脂药处方」，但后端
`BLOCK_MEDICAL_PATTERNS` 没有覆盖「开药 / 处方」的规则 —— 问题直达模型，模型自己
礼貌拒绝，回答走正常通道、没有拦截样式。页面文案却承诺"涉及诊断、用药与处方的问题
会被安全护栏拦截"。用例标 `xfail`；后端补规则后会自动变 **XPASS**。

**缺陷 2 + 3：UGC 没有撤回通道，删除接口本身也是坏的**（2026-11-08 发现，同日修复）

两个缺陷是一件事的两面：
- `/article/publish` 只要求登录（发布即上架），但 `/article/delete` 是 `@requireAdmin` ——
  用户发错了、发漏了，只能找管理员。UGC 没有撤回通道。
- 就算换成管理员也删不掉：`DELETE /article/delete/{id}` 抛
  `SQLIntegrityConstraintViolation`。文章被 `article_comment` / `user_article_like` /
  `user_article_collect` / `user_read_record` 四张表以 `ON DELETE RESTRICT` 引用，
  后端既没先清子表也没级联。**这个接口实际上从来没人成功用过**。

修复（顺带补了归属建模，因为"谁能删"必须先能回答"这是谁的"）：

| 改动 | 位置 |
| --- | --- |
| 文章表加 `user_id`（`author` 是用户可自定义的署名，不能当归属） | `HealthArticle.java`、`schema.sql`、`database/2026-11-08_add_article_user_id.sql` |
| publish 强制用会话里的 userId 覆盖请求体，忽略客户端传的归属 | `HealthArticleController.publishArticle` |
| 删除权限改为「作者本人 or 管理员」 | `canDeleteArticle()` |
| 删除前先清四张子表，再删主表（`@Transactional`）—— **同日被逻辑删除取代，见下一节** | `HealthArticleServiceImpl.deleteArticle` |
| 新增 `GET /article/my`（含已下架），前端加「我的文章」页 `/my-articles` | controller + `MyArticlesView.vue` |

历史数据的兼容：加列之前的文章 `user_id` 为空，权限判定里退化为
「署名 == 本人用户名」（`username` 有唯一索引，不会误认领）；署名对不上任何用户的
（如「健康管理编辑部」）保持 NULL，只有管理员能删。开发库那 3 篇可用 UPDATE 认领。

回归：`test_cases/article/test_my_articles.py` 6 条。其中两条是安全用例 ——
**水平越权**（B 用自己的合法 token 删 A 的文章，必须被拒且文章还在）和
**归属伪造**（publish 时塞别人的 userId / 冒用别人署名，文章仍算自己）。
这两条用例以前写不出来，因为连"归属"这个概念在库里都不存在。

**缺陷 4：硬删除会连坐别人的行为数据**（2026-11-08 发现，当日改为逻辑删除）

写「我的文章」时顺手发现的问题，但它比缺陷 2/3 更值得记 —— 因为它不是接口坏了，
而是**建模错了**：

- 一条 `user_article_like` 同时被两端消费：按 `user_id` 查出用户的「我赞过的」，
  按 `article_id` 数出这篇文章的 `like_count`。它有两个锚点，不是文章的私有财产
- 上一版删除是物理删 + 先清四张子表，等于作者一点删除，就替别的用户抹掉了
  他自己的行为痕迹 —— 而且用户侧是**静默消失**，「我的收藏」里的条目凭空不见，
  没有任何提示
- 误删不可挽回

上一版代码注释里其实写了理由：「软删要在每个查询处补条件，漏一处等于没删干净」。
这个理由不成立 —— 漏一处是**工程收口**问题，不是放弃软删的理由。收口方案：

| 改动 | 说明 |
| --- | --- |
| `health_article` 加 `deleted_at`（非空即已删） | 选 datetime 而非 boolean：留删除时间才能支撑保留期策略，排查时也能看到何时删的 |
| 删除只置 `deleted_at`，子表一行不动 | 外键永远不会被触发，缺陷 3 自然消失，不再需要「下架兜底」 |
| **不改 `status`** | `status=0` 是「草稿」，混进去前端分不清两者，恢复时还会把草稿恢复成已发布 |
| `findVisible()` 作为唯一公开读入口 | 审查"漏没漏"只需一条命令：`grep "healthArticleMapper.selectById"`，结果里只应出现在本人列表/管理统计/恢复/删除自身 |
| Mapper 里四个自定义 `@Select` 手写 `deleted_at IS NULL` | `@TableLogic` 对注解 SQL **不生效**，这正是软删最经典的漏点 |
| 新增 `PUT /article/restore/{id}` | 恢复权限与删除同源。前端「我的文章」页删除后行**不消失**，状态变「已删除」并可点恢复 |
| 点赞/收藏/评论/阅读四个写接口加已删校验 | 只拦**新增关联**，不拦撤销 —— 文章删了之后用户仍应能清掉自己残留的记录 |

用例 `test_cases/article/test_article_soft_delete.py` 9 条，分三类断言，互相不能替代：

- **读接口**（列表 / 搜索 / 详情）：删了就得处处看不见。三条分别打不同 SQL 路径，
  因为「列表看不到」推不出「详情打不开」—— 用户拿着分享链接照样能进
- **写接口**：不能往已删文章上挂新数据，也不能用 `PUT /article/update` 把它改活
  （软删特有的越权放大点），重复删除要幂等
- **数据库**：`deleted_at` 真的落库了、四张子表**没有被连坐**。这两条接口层根本观测不到 ——
  接口回 200 只证明它答应了，改回物理删也照样 200

顺带一个测试卫生问题：逻辑删除的行不会自己消失，只走接口清理会让 test 库随跑批无限膨胀。
所以 `cleanup.article` 变成两步 —— 走接口软删（顺带把「作者可删」这条权限覆盖一遍）
+ 直连库物理清（`common/db.py`）。跑完 47 条后库里 `deleted_at IS NOT NULL` 仍为 0 行。

**缺陷 5：服务端日期依赖主机时区**（2026-11-08）
前端把日期算在浏览器时区（本套用例固定 Asia/Shanghai），后端用 JVM 默认时区。
CI runner 是 UTC，于是同一时刻前端认为"今天 = 11-08"、后端存成"11-07"，
饮食记录按日期过滤就查不到 —— 表现为"保存成功了但列表是空的"。
现在 CI 用 `TZ: Asia/Shanghai` 绕过，但这只是掩住症状：
正确修法是后端固定 `spring.jackson.time-zone` / `user.timezone`，或统一按 ISO 带时区存取。

下一步，按性价比排序：

1. 修缺陷 1（后端加 pattern 或换演示问题）—— 修完会出现 XPASS 提示。
2. 修缺陷 5（后端固定时区）—— 修完 CI 就不必靠 `TZ` 环境变量兜。
3. **给关键元素加 `data-testid`**。现在全靠 placeholder 和文案定位，文案一改选择器就断。
   这是可测性改进，该提给前端 —— 在简历里它比多写 20 条用例更能说明问题。
4. 补记录域的聚合联调用例：现在只验"记录删了列表消失"，没验当日热量/BMI 跟着变。
5. 补运营后台（`/admin`）的一套：它走独立登录（`sh_admin_session`）、独立布局，
   是唯一还没覆盖的模块。
6. **收藏 / 点赞列表里的已删文章**，是软删之后**还没解决**的那半截：
   `/article/collect/list` 现在直接把已删文章过滤掉了 —— 对用户来说这仍然是
   「条目凭空消失」，只是从硬删换了个入口。要做对，得用一个能跨过软删过滤的联表查询，
   把已删内容渲染成「该内容已删除」的占位条目。现在这条路径没有任何用例覆盖。
