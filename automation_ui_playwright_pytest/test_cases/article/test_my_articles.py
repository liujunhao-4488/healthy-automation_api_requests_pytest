# test_cases/article/test_my_articles.py
# 我的文章 —— 用户自助查看 / 删除自己发布的 UGC
#
# 这组用例对应的是一次**缺陷闭环**：
#   原先 /article/delete 硬性 @requireAdmin，普通用户没有任何撤回自己内容的通道；
#   而管理员那条删除路径本身也是坏的 —— 文章被评论 / 点赞 / 收藏 / 阅读记录
#   四张表以 ON DELETE RESTRICT 引用，deleteById 直接撞外键，只能靠"下架"兜底。
#   2026-11-08 补了 user_id 归属 + 级联清理 + 作者可删，这组用例就是它的回归网。
#
# ── 为什么"删除"这件事必须写三条用例 ──────────────────────────
#   删除是典型的三态操作：点了确认 → 真删；点了取消 → 什么都没发生；
#   别人来点 → 被拒。只测"删成功"的话，一个把 confirm 直接 resolve(true) 的
#   回归（取消按钮失效）会静默通过 —— 用户点取消，文章照样没了。
#
# ── 越权为什么只能在接口层验 ──────────────────────────────────
#   "我的文章"页只列自己的内容，UI 上根本不存在"删别人文章"的入口 ——
#   这是设计正确，但也意味着水平越权在页面上**无法触发**。
#   越权是服务端该守的边界，所以这条用例直接打接口，用第二个真实账号当对照组。
#
# 数据卫生：业务已改为**逻辑删除**（后端只把 deleted_at 置非空，子表一行不动），
#   所以 cleanup.article 是两步 —— 接口软删（顺带验证「作者可删」这条权限）
#   + 直连库物理清（收尸）。只做接口那一步的话，跑一次就在库里攒一批
#   「UI自动化测试-...」的已删文章，比以前的硬删更难收拾。

import re

import pytest

from common.auth_state import ensure_user
from common.cleanup import admin_token, api
from common.seed import seed_article
from pages.article_detail_page import ArticleDetailPage
from pages.my_articles_page import MyArticlesPage


@pytest.fixture(scope="module")
def other_account():
    """第二个普通用户 —— 越权 / 归属类用例的对照组。

    module 级：登录一次（约 80ms）给本文件所有用例共用。
    账号是固定的，已注册就直接登录，不会每跑一次往库里堆一个新用户。
    """
    return ensure_user(
        "autotest_secondary@example.com",
        "123456",
        "autotest_secondary",
    )


def _unpublish(article_id):
    """用管理员把文章下架（status=0）。

    只传 id + status：MyBatis-Plus 的 updateById 会跳过 null 字段，
    不会把 title/content 这些没传的列冲成空 —— 这点和 POST /save 不同，
    后者是整条 insert，少一个字段就真少一个字段。
    """
    resp = api("PUT", "/article/update", admin_token(), {"id": article_id, "status": 0})
    body = resp.json() if resp.text else {}
    assert body.get("code") == 200, f"前置下架失败：HTTP {resp.status_code} {resp.text[:200]}"


class TestMyArticles:
    def test_只显示自己发布的文章(self, user_page, account, other_account, cleanup, unique):
        """列表的边界：只含自己发的，别人的一条都不能混进来。

        为什么必须造两条（自己一条 + 别人一条）：
          只造自己的那篇，断言"它出现在列表里"是**永真**的 —— 哪怕后端
          把全站文章都返回了也照样绿。有对照组才能证明过滤真的生效。
        """
        mine = unique("我的文章")
        theirs = unique("别人的文章")

        my_id = seed_article(account, mine)
        cleanup.article(my_id)
        their_id = seed_article(other_account, theirs)
        cleanup.article(their_id, token=other_account["token"])

        page = MyArticlesPage(user_page).open()
        page.expect_loaded()
        page.expect_title(mine)

        assert not page.has_title(theirs), (
            f"别人的文章「{theirs}」出现在了我的列表里：{page.titles()}"
        )

    def test_已下架的文章仍然出现在我的文章里(
        self, user_page, account, cleanup, unique
    ):
        """自己下架（或草稿）的内容必须还能看到。

        这条是 /article/my 和 /article/list 分开的理由：
          list 是"对外可见的内容库"，只查 status=1；
          如果 my 复用它，用户下架一篇之后它就凭空消失，
          连"我发过什么"都查不到 —— 那等于撤回等于丢失。

        同时断言状态文案：只"能看见"不够，还得看得出它是已下架状态，
        否则用户以为文章还在线上。
        """
        title = unique("已下架文章")
        aid = seed_article(account, title)
        cleanup.article(aid)
        _unpublish(aid)

        page = MyArticlesPage(user_page).open()
        page.expect_loaded()
        page.expect_title(title)
        assert page.status_of(title) == "已下架", (
            f"状态显示为 {page.status_of(title)!r}，应该是「已下架」"
        )

    def test_删除后_列表标记为已删除_详情打不开(
        self, user_page, account, cleanup, unique
    ):
        """删除的主链路，三段都要验：

             ① 列表里那行**还在**，但状态变成「已删除」（不是消失）
             ② 标题不再是链接（点不进详情）
             ③ 直连详情页打不开（后端确实让它不可见了）

        ① 为什么是"还在"而不是"消失"：
          删除已改成逻辑删除，行保留是产品决策 —— 用户要能看见它、并能点恢复。
          如果这行直接消失，那就回到了硬删语义：用户再想撤销也无处可点。
          所以这里的断言方向和以前**相反**，是这次改造最容易被写错的地方。

        ② 只验 ①③ 的话，"标题还能点、点进去报错"这种半成品实现会漏过去。
        """
        title = unique("待删除文章")
        aid = seed_article(account, title)
        # 双保险：UI 删除万一失败，teardown 还会再删一次并物理清
        cleanup.article(aid)

        page = MyArticlesPage(user_page).open()
        page.expect_loaded()
        page.expect_title(title)

        page.delete(title)
        page.toast(re.compile("删除"))

        # ① 行还在，状态变了
        page.expect_title(title)
        page.expect_status(title, "已删除")

        # ② 已删行不该再有「查看」链接（详情对已删内容是「不存在」）
        assert page.row(title).get_by_role("link").count() == 0, (
            "已删除的行还留着链接，点进去只会看到「文章不存在」"
        )

        # ③ 后端层面确实不可见了
        ArticleDetailPage(user_page).open(aid).expect_missing()

    def test_取消删除_文章还在(self, user_page, account, cleanup, unique):
        """点「取消」必须等于什么都没发生。

        判据放在**刷新后仍然存在**：只断言当前 DOM 还在的话，
        一个"先乐观地从列表移除、再等接口"的实现也能过 ——
        而那种实现下用户点取消，文章其实已经被删了。
        """
        title = unique("取消删除文章")
        aid = seed_article(account, title)
        cleanup.article(aid)

        page = MyArticlesPage(user_page).open()
        page.expect_loaded()
        page.expect_title(title)

        page.cancel_delete(title)
        page.reload()
        page.expect_loaded()
        page.expect_title(title)

        # 后端也没动：详情页正常打得开，标题还是它
        detail = ArticleDetailPage(user_page).open(aid)
        detail.expect_loaded()
        assert detail.title() == title, "点了取消，文章的详情却变了/没了"


class TestArticleOwnership:
    def test_别的用户删不掉我的文章(self, account, other_account, cleanup, unique):
        """水平越权：B 拿着自己的合法 token 删 A 的文章，必须被拒。

        为什么这条只能打接口：见文件头 —— 页面上压根没有这个入口，
        越权是**服务端**要守的边界，UI 层测不到。

        两个断言缺一不可：
          · 被拒（不是 200）
          · 被拒之后文章**还在**（很多实现是"先删了再报无权"，等于白拦）
        """
        title = unique("越权保护")
        aid = seed_article(account, title)
        cleanup.article(aid)

        resp = api("DELETE", f"/article/delete/{aid}", other_account["token"])
        body = resp.json() if resp.text else {}

        assert body.get("code") != 200, f"别人居然删掉了我的文章：{body}"
        assert "无权" in str(body.get("message", "")), (
            f"被拒了，但不是我预期的拒绝原因（应该是「无权删除该文章」）：{body}"
        )

        check = api("GET", f"/article/detail/{aid}", account["token"])
        assert (check.json() or {}).get("code") == 200, "越权删除被拒了，文章却没保住"

    def test_发布时伪造归属无效_文章仍算自己(
        self, user_page, account, other_account, cleanup, unique
    ):
        """归属只认会话，不认请求体里的 userId，也不认 author 署名。

        为什么要专门测这个：
          publish 接收整个 HealthArticle 实体，userId 是其中一个可绑定的字段。
          如果后端不覆盖它，任何人发文章时带上别人的 userId，
          就能把内容挂到别人名下 —— 更糟的是"谁的名字谁背锅"，
          以及反过来"作者删不掉自己的文章"。

          author 同理：它是用户可自定义的署名。拿署名判归属的话，
          我把 author 写成你的用户名，就能删你的文章。

        验证方式（两段）：
          · 自己的「我的文章」里有它 —— 说明归属确实落在我身上；
          · B 调 /article/my 拿不到它 —— 说明没被记到 B 名下。
        """
        title = unique("归属校验")
        aid = seed_article(
            account,
            title,
            userId=other_account["userId"],
            author=other_account["username"],
        )
        cleanup.article(aid)

        page = MyArticlesPage(user_page).open()
        page.expect_loaded()
        page.expect_title(title)

        their_list = api("GET", "/article/my", other_account["token"]).json() or {}
        their_titles = [
            item.get("title") for item in ((their_list.get("data") or {}).get("list") or [])
        ]
        assert title not in their_titles, (
            f"文章被我发到了别人名下：请求体里塞的 userId / author 生效了。对方列表：{their_titles}"
        )
