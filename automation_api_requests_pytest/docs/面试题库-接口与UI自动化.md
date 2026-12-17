# 接口自动化 + UI 自动化 · 面试题库（面经整理版）

> 来源：网络面经与面试题合集（CSDN / 爱测社区 / TestingBot / 小红书等），按**出现频率**和**技术含量**重排，
> 已剔除引流内容和过时说法，并结合 `healthy` 个人项目与 `gzj_playwright` 实习项目标注真实答案落点。
>
> 标记：★ = 高频必背 ｜ ⚠️ = 易被追问/易翻车 ｜ 📁 = 项目里的真实证据（可现场打开）

---

# 第一部分 · 接口自动化

## A. 框架与分层（最高频，几乎必问）

| # | 题目 | 考察点 | 答题要点 |
|---|---|---|---|
| A1 ★ | 你有没有从零搭过接口自动化框架？技术栈是什么？ | 真实性 | 别报菜名。说**分层依据**和**为什么这么分** |
| A2 ★ | 你的框架分几层？为什么这么分？ | 架构 | 用例层 / 接口层 / 底座层 / 工具层；判据是"改一处要动几处" |
| A3 ⚠️ | 接口路径为什么要单独收一层？ | 维护成本 | 收敛前 `/user/profile` 在用例里出现 17 次，改漏一处 = 假红 |
| A4 | 一个接口怎么封装成一个方法？ | 封装粒度 | 动作命名；路径变量做成参数；坑写进 docstring |
| A5 | 和 Postman / JMeter / HttpRunner 比，为什么要自己写框架？ | 选型判断 | 可编程、可接 CI、可做断言扩展、可复用工程能力 |
| A6 | requests 你怎么做二次封装？ | 基本功 | Session 复用、统一超时、统一日志、统一断言 |

📁 证据：`api/base_api_client.py`（唯一底座）、`api/__init__.py`（总入口，**故意不继承底座**）、
README 第五节约定 10/11（路径收敛的账本）

---

## B. pytest 机制（爱测社区总结的 32 问，挑最常问的）

| # | 题目 | 答题要点 |
|---|---|---|
| B1 ★ | pytest 和 unittest 的区别？ | 约定优于配置（发现即执行）、原生 assert 的 diff、fixture 依赖注入、插件生态 |
| B2 ★ | 用例发现规则？ | `test_*.py` / `Test*` / `test_*`，可在配置或命令行改 |
| B3 ★ | fixture 的作用域有哪些？怎么选？ | function / class / module / session；按"代价 vs 隔离"选 |
| B4 ⚠️ | fixture 的 scope 混用会出什么问题？ | `ScopeMismatch`：session 级不能依赖 function 级 |
| B5 ★ | yield fixture 是什么？为什么用？ | yield 前 setup、yield 后 teardown；**用例失败 teardown 也执行** |
| B6 ⚠️ | fixture 返回可变对象会怎样？ | 作用域扩大后状态污染；要深拷贝/重置/缩小作用域 |
| B7 ★ | parametrize 怎么用？怎么让报告可读？ | `ids=` 用数据里的中文 name；配 `disable_test_id_escaping...` |
| B8 | skip / skipif / xfail 区别？ | skip = 没写；xfail = 已知缺陷 |
| B9 ⚠️ ★ | xfail 和 skip 混在一起有什么危害？ | 真缺陷被当成没写，永远没人管 |
| B10 ⚠️ | strict xfail 通过了会怎样？ | pytest 判 `failed` + `longrepr` 带 `[XPASS`，**但不设 `wasxfail`** —— 只认 wasxfail 的代码会把 XPASS 当回归失败 |
| B11 | -k / -m / -x / -s / --maxfail 分别干什么？ | 选择与运行控制 |
| B12 ★ | 怎么在 CI 里选特定测试集？ | marker 分层（smoke/p0/p1/regression） |
| B13 ⚠️ ★ | 你用过 pytest hook 吗？ | `pytest_itemcollected`（挂标记）、`pytest_collection_modifyitems`（原地改，返回值被忽略）、`pytest_runtest_makereport`（失败截屏） |
| B14 ⚠️ | 同一模块里写两个同名 hook 会怎样？ | 后一个**静默覆盖**前一个，不报错不警告（本项目踩过：一条都没跳过） |
| B15 | 怎么并行？并发怎么保证隔离？ | xdist `-n 4 --dist=loadscope`；随机端口、临时目录、唯一数据 |
| B16 ⚠️ | 怎么 mock 外部依赖？ | `unittest.mock` / `pytest-mock` 的 `mocker`；respx / responses 拦 HTTP |
| B17 ⚠️ ★ | 用例在本地和 CI 表现不一致，怎么排查？ | 环境变量、**时区**、并发竞争、依赖版本、随机性未固定、测试数据不一致 |

📁 证据：`pytest.ini`（`--strict-markers`、`reruns` + `only_rerun`、`timeout`）、
`conftest.py::pytest_report_teststatus`（xfail/XPASS 分流）、`_is_xpass()`

---

## C. 用例设计（接口测试核心）

| # | 题目 | 答题要点 |
|---|---|---|
| C1 ★ | 拿到一个接口，你怎么设计用例？ | 正向 / 参数校验（必填、类型、长度、边界） / 业务规则 / 鉴权 / 幂等 / 并发 / 异常 |
| C2 ★ | 参数测试怎么覆盖？ | 等价类 + 边界值 + 特殊值（null、空串、超长、特殊字符、注入） |
| C3 ⚠️ | 接口测试能发现哪些类型的 bug？（这是高频真题） | ① 特殊值导致崩溃 ② 类型边界溢出（分页条数不符） ③ 越界没返回正确错误信息 ④ **权限未校验（能访问别人数据）** ⑤ 业务逻辑校验缺失 ⑥ 状态流转错误（订单状态机） ⑦ 数组为空/重复时异常 |
| C4 ★ | 接口关联（上一个接口的返回值喂给下一个）怎么处理？ | 提取（JSONPath/正则/cookie）→ 存变量 → 引用；变量要在每个用例前清空 |
| C5 ⚠️ | 接口依赖怎么设计才不脆弱？ | 别做长链依赖；能用接口造数据就别走 UI；关键用例自带前置 |
| C6 | 加密/签名的接口怎么测？ | 和后端对齐算法（MD5/HMAC），参数排序后签名；**签名参数也要做篡改测试** |
| C7 ★ | 怎么区分前后端 bug？ | 抓包看请求：请求参数错 → 前端；请求对但响应错 → 后端。再看状态码（4xx 客户端 / 5xx 服务端）和日志 |

📁 证据：`data/login_登录_cases.yaml`（成功与失败混在一份数据里按 `want_code` 分流）、
`api/base_api_client.py::assert_error`（401 空体的特殊处理）

---

## D. 断言与契约（拉开差距的地方）

| # | 题目 | 答题要点 |
|---|---|---|
| D1 ★ | 接口断言只校验 HTTP 200 有什么问题？ | 四层：HTTP 状态 / 业务 code / 响应结构（schema）/ 业务语义与副作用 |
| D2 ★ | 怎么做响应结构校验？ | JSON Schema（draft-07）；**不写 `additionalProperties:false`**（后端加字段不该红） |
| D3 ⚠️ ★ | 怎么保证契约层（schema）自己没写错？ | 给断言层写自测（"测试的测试"），每条"该报错"的用例还要断言**报错点到了对的字段** |
| D4 ⚠️ | 成功断言和失败断言为什么不能共用一个？ | 两套响应体系：业务失败走统一信封；**401 响应体是空的**；403 是框架默认体没有 code |
| D5 ⚠️ ★ | 什么是假绿？你怎么防？ | 越权只断 403 无正角色对照 / 只断码不回查副作用 / 越权样本用不存在的 id / 契约层自己有 bug |
| D6 | 断言文案要不要精确匹配？ | 默认精确；`contains` 会悄悄削弱断言，要显式开 |

📁 证据：`common/schemas.py`（9 份 schema + `check()` 一次列全）、
`test_cases/contract/test_契约层_自测.py`（28 条，实测 0.8s 跑完）

---

## E. 鉴权与安全

| # | 题目 | 答题要点 |
|---|---|---|
| E1 ★ | 鉴权怎么测？ | 无 token / 伪 token / 过期 / 格式错 / 空串 / 另一账号 —— 六型 |
| E2 ★ | 越权（IDOR）怎么测？ | 造**真实存在但不属于你**的数据；四个入口（query/header/body/path）逐个试 |
| E3 ⚠️ ★ | 越权用例最容易写成什么垃圾？ | 三个漏洞：只看状态码不管副作用 / 没正角色对照 / 用不存在的 id 当样本 |
| E4 ⚠️ | 越权为什么有时返回 400 而不是 403？ | 防枚举：不能让攻击者区分"存在但不是你的"和"不存在" |
| E5 | JWT 能测哪些攻击面？ | 篡改签名 / 篡改 sub / alg=none 降级 |

📁 证据：`test_cases/admin/test_admin_authz.py`（20 条）、`test_cases/user/test_notification_idor.py`（20 条）、
`BaseApiClient.assert_forbidden`（**不验格式，验"不能有 data"**）

---

## F. 数据与清理

| # | 题目 | 答题要点 |
|---|---|---|
| F1 ★ | 测试数据从哪来？ | 数据驱动四格式（json/csv/yaml/xlsx）、DB、接口链式依赖、程序生成（笛卡尔积/边界/fuzz） |
| F2 ⚠️ | CSV 读数据有什么坑？ | 读出来**全是字符串**（200 → "200"）；中文 Windows 带 BOM / GBK |
| F3 ★ | 用例会改真实数据，怎么收场？ | 靶子账号 / 单例资源备份还原 / yield teardown / 进程级登记表兜底 |
| F4 ⚠️ ★ | 清理时最容易踩什么？ | 外键 RESTRICT 要按 **孙→子→父** 删；"不看 affected 就注销登记"会静默漏数据（本项目漏了 65 个账号） |
| F5 ⚠️ | 怎么避免"跑第二次就红"？ | 唯一值（时间戳/uuid）+ 可回收 |
| F6 ⚠️ | 用前缀扫全库清理行不行？ | 不行：xdist 并发会误删别的 worker 的资源；前缀也不是安全边界 |

📁 证据：`common/cleanup.py::purge_user()`（回查确认）、`test_cases/health/conftest.py`（靶子账号）

---

## G. 报告、日志与工程化

| # | 题目 | 答题要点 |
|---|---|---|
| G1 ★ | 怎么出报告？ | Allure；请求/响应自动贴附件（**一处埋点全覆盖**）、脱敏、截断 |
| G2 ⚠️ ★ | 报告/日志挂了会不会把绿的用例搞红？ | 不会 —— 报告必须**旁路**，一切包 `_safe()` |
| G3 ⚠️ | 为什么 `--alluredir` 不写在 pytest.ini？ | 相对路径按 cwd 解析；没装插件会让**全场用例跑不起来** |
| G4 ⚠️ ★ | 统计用例数有什么坑？ | 必须按 nodeid 归并 setup/call/teardown，否则 call 过了 teardown 报错会被算两次 |
| G5 ⚠️ | `--no-summary` 会怎样？ | PyCharm 默认带它，**整个跳过 `pytest_terminal_summary`**；总账要放 `pytest_sessionfinish` |
| G6 ★ | 自动化怎么衡量收益？ | 回归耗时、缺陷提前发现数、覆盖率、拦截的线上问题；不要断言"耗时不超过 N 秒" |

---

## H. 稳定性与 CI

| # | 题目 | 答题要点 |
|---|---|---|
| H1 ★ | 怎么减少 flaky？ | 禁止 sleep；只重试网络类失败（`only_rerun`）；单用例超时；唯一数据；隔离作用域 |
| H2 ⚠️ ★ | 只重试网络失败，为什么？ | 断言失败重跑多少次都不绿，还会掩盖真问题 |
| H3 ★ | 怎么进 CI？ | 环境预检（缺服务直接中止）、分层跑、失败摘要、产物上传 |
| H4 ⚠️ ★ | CI 里 `pytest | tee` 会让构建永远绿，怎么解决？ | `set -o pipefail` |
| H5 | 环境预检该探什么？探到什么程度？ | MySQL → 后端 → 算法服务；后端"能拿到任何状态码（含 401）"即可 |

📁 证据：`conftest.py::_precheck_or_exit`、`.github/workflows/api-tests.yml`

---

## I. 反问与开放题（面试官最爱收尾）

| # | 题目 | 答题要点 |
|---|---|---|
| I1 ★ | 你们公司自动化覆盖率多少？怎么算的？ | 要**诚实扣分**：本项目 23/78 ≈ 29.5%，其中 5 个只覆盖"能不能进"，不算业务已验证 |
| I2 ⚠️ ★ | 自动化占比多少？哪些不做自动化？ | 核心链路、稳定需求、高频回归做；UI 页面频繁改版、一次性需求、探索性测试不做 |
| I3 | 如果让你从 0 开始，第一步做什么？ | 先看覆盖矩阵和优先级，从 P0 阻断级接口开始，别凭感觉挑 |
| I4 ⚠️ | 发现一个可疑现象，怎么判断是不是缺陷？ | 依据只能是：文档/需求写明、字段语义明确、团队有先例；都不是 → 记「观察点」，别报缺陷 |
| I5 | 你们怎么保证测试自身的质量？ | xfail 固化已知缺陷；断言层自测；规范审查 |

---

# 第二部分 · UI 自动化

## A. Selenium vs Playwright（必问）

| # | 题目 | 答题要点 |
|---|---|---|
| A1 ★★ | Playwright 和 Selenium 底层有什么区别？ | Selenium：每条命令一个 HTTP 请求到 driver（W3C WebDriver）；Playwright：**一条长连接 WebSocket**，走浏览器自己的协议（Chromium 用 CDP），能实时收事件 |
| A2 ⚠️ ★ | 那 Playwright 有什么代价？ | Firefox/WebKit 是 **Playwright 自己改的构建**，不是用户真用的 Firefox/Safari；品牌浏览器要用 `channel` |
| A3 ★ | 为什么选 Playwright？ | 自动等待、context 隔离、trace、语义定位器 |
| A4 ⚠️ | 什么时候反而该用 Selenium / Cypress？ | Selenium：语言多、存量套件大、真品牌浏览器；Cypress：前端团队交互式调试好 |

📁 证据：`automation_ui_playwright_pytest/pages/base_page.py` 头部（定位策略与 DOM 约定）

---

## B. 等待机制（高频 ★）

| # | 题目 | 答题要点 |
|---|---|---|
| B1 ★★ | 隐式等待 / 显式等待 / 强制等待的区别？ | 隐式=全局找元素；显式=条件成立；强制 sleep=最差 |
| B2 ⚠️ ★ | Playwright 有隐式等待吗？ | **没有**这个概念。它有内置的 actionability check + 断言重试 |
| B3 ★ | 什么是 auto-waiting？ | 动作前检查：可见、稳定（不在动画）、能接收事件（没被遮挡）、可用 |
| B4 ⚠️ ★★ | 那你是不是就不需要显式等待了？ | 还需要等**应用状态**，但用 web-first assertion（`expect`），不是 sleep |
| B5 ⚠️ | 什么是最常见的 flaky 来源？ | `expect(await locator.textContent())` —— **只读一次不重试**；要用 `expect(locator).toHaveText()` |
| B6 ⚠️ | 为什么禁止 `waitForTimeout`？ | 官方只说调试用；它把"等多久"写死了 |
| B7 | 网页有 2.6s 自动消失的 toast，怎么断言？ | 用 `expect(...).to_be_visible()` 等出现，不能 sleep 后再看（本项目真实经验） |

📁 证据：`config/config.py` 三档超时（DEFAULT 15s / NAV 20s / **EXPECT 8s**）、
`base_page.py::toast()` 注释

---

## C. 元素定位（最高频 ★★）

| # | 题目 | 答题要点 |
|---|---|---|
| C1 ★★ | 元素定位有哪几种？优先级？ | `get_by_role` > `get_by_label` > `get_by_placeholder` > `get_by_text` > `get_by_test_id` > CSS > XPath |
| C2 ★ | locator 的两个特性？ | **惰性**（动作时才解析，没有 stale element）和**严格**（匹配多个直接报错，不静默取第一个） |
| C3 ⚠️ ★ | strict mode 报错说有两个 Save 按钮，怎么修？ | 圈定作用域（`dialog.get_by_role(...)`）或 `filter(has_text=...)`；无脑 `.first()` 是减分项 |
| C4 ★★ | 元素定位不到，有哪些场景？ | ① 没加载完 ② iframe 里 ③ 新窗口 ④ alert 弹窗 ⑤ 元素变了 ⑥ API 操作不了要用 JS ⑦ WebView ⑧ 父子联动事件被消费 ⑨ 伪元素 |
| C5 ⚠️ | 属性值动态变化怎么定位？ | 有固定特征 → `contains`；无特征 → 用父/子/兄弟节点关系 |
| C6 ⚠️ | 三种切换是什么？ | windows / iframe / alert |
| C7 ★ | iframe 怎么处理？ | Playwright `frame_locator()`；Selenium `switch_to.frame` 后记得 `default_content()` |
| C8 ⚠️ | 新窗口怎么处理？ | `page.expect_popup()` / Selenium 按 handle 切换 |
| C9 | 下拉框怎么处理？ | select 标签用 Select API；非 select 直接点文本 |
| C10 ⚠️ ★ | CSS Modules 类名带哈希怎么办？ | 用 `[class*="index-module__label"]` + 文案过滤，别写死全类名（实习项目真实坑） |
| C11 ⚠️ | 文案里带零宽字符/前后缀匹配不上？ | 别用 `^\s*全文\s*$`，改用子串 `has_text=re.compile(...)` |
| C12 ⚠️ | "像按钮的 div"没有 role=button？ | `locator(".xxx-action-btn").filter(has_text="替换")` 并保留 `.or_(get_by_role(...))` |

📁 证据：`base_page.py::field()/seg_option()`（Vue `{{ name }}` 带换行缩进，正则锚点永远匹配不上，可访问名会归一化空白）

---

## D. 页面对象与框架设计（必问 ★★）

| # | 题目 | 答题要点 |
|---|---|---|
| D1 ★★ | POM 怎么分层？ | BasePage → 各页面类 → 用例；**断言在哪一层**才是关键 |
| D2 ⚠️ ★★ | 业务断言放 Page 里还是用例里？ | "页面到了没"放 Page（`expect_loaded`），"业务对不对"留用例。全塞 Page 等于没写用例 |
| D3 ★ | browser / context / page 三者区别？ | 进程 / 隔离会话（独立 cookie 和 storage，毫秒级）/ 标签页 |
| D4 ⚠️ ★ | 为什么每条用例一个新 context 而不是复用？ | 隔离：某条登出后全部用例被踢回登录页，报错只说"元素找不到"。省 200ms 不值得 |
| D5 ★ | 自己写 fixture 有什么用？ | 替代 beforeEach 链；setup + teardown 一体 |
| D6 ⚠️ | fixture 的 test scope 和 worker scope 区别？ | worker scope 每个进程一次（如一个测试账号一个 worker） |
| D7 ⚠️ | 能测 API 吗？什么时候用？ | 能（`APIRequestContext`）；用来**快速造状态**，不用来替代接口测试 |
| D8 ⚠️ | 什么时候**不该** mock？ | 少数专门验证前后端真连通的 E2E |

📁 证据：`conftest.py` 头部（browser/context/page 生命周期）、`base_page.py` 头部（POM 边界）

---

## E. 登录态（你的简历题，⚠️ 高风险）

| # | 题目 | 答题要点 |
|---|---|---|
| E1 ★★ | 怎么避免每条用例都走 UI 登录？ | 登录一次存 `storageState`；或本项目做法：**用接口拿 token 直注 localStorage** |
| E2 ⚠️ ★★ | 直注 token 会不会漏掉登录本身的 bug？ | **会**。所以：登录链路用例单独用**真实表单**夹具（本项目 `ui_form_login` 标记）；直注只服务后续用例 |
| E3 ⚠️ | 注入的 payload 为什么不算"伪造"？ | 前端登录成功回调做的就是 `localStorage.setItem(session, JSON.stringify(...))`，注入的字段清单与它一致 |
| E4 ⚠️ | 必须注册在 context 上还是 page 上？ | context，且在 `goto` 之前 —— pinia store 在模块加载时就读一次 localStorage，晚一步就"人已进登录页才补票" |
| E5 ⚠️ | 为什么刷新后又要求重登？ | 写错了 storage key（本项目 `sh_session`，和前端 `SESSION_KEY` 字面一致） |
| E6 ⚠️ | 并行时共用一个账号会怎样？ | 会互相改数据；要 worker 级账号（每个 worker 一个） |

📁 证据：`common/auth_state.py`（整个文件）、`conftest.py::_FORM_LOGIN_MODULES`

---

## F. 调试与稳定性（高频 ★）

| # | 题目 | 答题要点 |
|---|---|---|
| F1 ★★ | 只在 CI 失败，怎么排查？ | 开 trace → `show-trace` 回放（每一步 DOM 快照 / console / network / 源码行） |
| F2 ⚠️ | trace 里具体看什么？ | ① 等的是哪个元素、等了几秒 ② 那时刻 DOM 在不在、是否被遮挡 ③ **Network 判断是前端还是后端 bug** ④ Console 有没有 JS 报错 |
| F3 ★ | 失败时怎么留痕？ | 截图 + trace + 页面文本；**在失败那一瞬间截**，不是 teardown（teardown 可能已清场） |
| F4 ★ | 点击偶尔不生效，怎么排查？ | 被遮挡（toast / 自动化提示条）、动画中、HMR 重载、点了但业务没生效（去 Network 看） |
| F5 ⚠️ | 为什么显式等待比隐式好？ | 隐式全局生效会掩盖问题、拖慢失败反馈 |
| F6 ★ | 怎么防止 flaky 侵蚀信任？ | `retries` 报 flaky 而不是吞掉、`--repeat-each` 复现、`expect.poll`、给 flaky 用例指定 owner 和期限 |
| F7 ⚠️ | 把 retries 设成 5 让流水线变绿，行不行？ | 典型减分项：bug 还在 |
| F8 ⚠️ | Scroll / 悬停 / 键盘怎么处理？ | `scroll_into_view_if_needed` → `wait_for` → click；`hover()`；`press()` |
| F9 ⚠️ | 为什么不要先 `is_visible()` 再 `scroll_into_view_if_needed()`？ | 元素在视口外时可能永远点不到（实习项目真实坑） |

---

## G. 设计取舍与扩展（面试官爱问）

| # | 题目 | 答题要点 |
|---|---|---|
| G1 ★★ | UI 自动化用例怎么设计？选哪些？ | ① 核心功能 ② 需要多次重复执行的 ③ 手工执行耗时的；**UI 只兜接口测不到的部分**（渲染、交互、路由、前端校验） |
| G2 ★ | 为什么不把所有功能都做 UI 自动化？ | 慢、脆、维护贵；用最贵的工具做最便宜的事 |
| G3 ⚠️ ★ | 只覆盖主流程的风险？ | 非主流程的前端 bug 只能靠手工；这是明确的成本交换 |
| G4 | 提高 UI 用例稳定性做了哪些工作？ | 显式等待、相对 xpath、用例解耦、场景还原、失败截图重试、**关掉自动化提示条横幅** |
| G5 | 分布式/并行怎么做？ | Selenium Grid 主从；Playwright worker + shard（`--shard=1/4` + `merge-reports`） |
| G6 ⚠️ | `serial` 模式什么时候用？ | 只有用例间真有依赖时；文档建议尽量别用 |
| G7 ★ | 可测性怎么改进？ | 推动前端加 `data-testid`，把"猜文案"变成"查固定锚点" |
| G8 ⚠️ | 文案定位一改就断，那你后悔不？ | 不后悔：**改了文案用例就该红**，这是在提示去同步 |

📁 证据：`base_page.py` 头部（"这件事该提给前端，属于可测性改进"）

---

## H. 移动端 / 其他（看你面什么岗）

| # | 题目 | 答题要点 |
|---|---|---|
| H1 | App 自动化和 Web 有什么区别？ | 元素定位方式、context 切换（WebView）、设备管理、稳定性差异 |
| H2 ⚠️ | `close()` 和 `quit()` 区别？ | close 关当前 tab，quit 关全部并结束驱动 |
| H3 | 常见异常有哪些？ | NoSuchElement / ElementNotVisible / Timeout / StaleElementReference |
| H4 ⚠️ | hidden 或 `display:none` 的元素能定位吗？ | 能定位但不交互；要点它得先用 JS 去掉属性（**且要问自己：真实用户能点吗？**） |
| H5 | 你怎么做 UI 和接口的分工？ | 接口造数据、UI 验交互；别用 UI 做数据校验 |

---

# 第三部分 · 共性高频题（两条线都会问）

| # | 题目 | 答题要点 |
|---|---|---|
| 1 ★★ | 有没有做过自动化？做了多少条？ | 说**接口 387 条 / UI 32 条**，但重点讲分层和覆盖边界，别只报数字 |
| 2 ★★ | 你们是怎么在公司实施自动化的？ | 可行性分析 → 工具选型 → 搭框架 → 流程化 → 出文档规范 → 报告与迭代 |
| 3 ⚠️ ★ | 自动化覆盖率怎么算才是诚实的？ | 接口级 23/78 ≈ 29.5%，其中 5 个只覆盖鉴权，不算业务已验证 |
| 4 ★ | 一条用例失败了，你怎么判断是用例问题还是产品问题？ | 先看 trace/日志 → 请求响应 → 复现 → 确认断言是否在测正确的契约 |
| 5 ⚠️ ★ | 顺序依赖的假失败怎么处理？ | 例：`updateTime` 精度到秒，`assert after != before` 撞秒必假失败；改判"是否贴近当前时刻" |
| 6 ★ | 怎么处理"跑第二次就红"？ | 唯一值 + 清理 + 幂等 |
| 7 ⚠️ | 你怎么保证自动化不是在"自嗨"？ | 红必须代表真问题；假绿要专门防（见 D5）；覆盖率口径诚实 |

---

# 备考优先级（时间有限只看这些）

**如果只有 3 天：**
1. 接口 A2 / A3 / C3 / D1 / D5 / E3 —— 6 道
2. UI A1 / B1-B4 / C1-C4 / D1-D2 / E1-E2 / F1 —— 12 道
3. 共性 1 / 3 / 5

**如果只有 1 天：**
- 接口：**D5（假绿）+ E3（越权三漏洞）**
- UI：**E2（直注漏登录 bug，自认局限）+ D2（断言分层）+ B4（还要不要显式等待）**

这 4 道答好，能明显区别于"背模板"的候选人。

---

## 附：本文件对应的复习材料

- 项目精讲：[面试题驱动的项目精讲.md](面试题驱动的项目精讲.md)
- CI/UI 详细答案：本会话上一轮的 B21–B34 逐题答案（Playwright/POM/token 直注/trace/三服务编排/分层选跑）

---

### 来源

- [TestingBot · Playwright Interview Questions](https://testingbot.com/resources/courses/selenium-interview-questions/playwright-interview-questions)（技术含量最高，Junior/Mid/Senior 分层）
- [爱测社区 · 面试官针对 pytest 会问些啥（32 问）](https://ceshiren.com/t/topic/35528)
- [CSDN · 自动化测试面试题总结大全](https://blog.csdn.net/qq_73332379/article/details/154400816)
- [CSDN · UI 自动化常见面试题](https://rebortchen-jian.blog.csdn.net/article/details/149179687)
- [CSDN · 软件测试面试题—接口测试面试题](https://zhuanlan.zhihu.com/p/2065747721772852001)
- [京东测开面经](https://xiaozhaovip.com/article/detail/8613)（原文抓取失败，仅参考标题分类）
