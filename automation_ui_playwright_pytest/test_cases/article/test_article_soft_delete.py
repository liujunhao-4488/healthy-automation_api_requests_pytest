# test_cases/article/test_article_soft_delete.py
# 文章逻辑删除（软删）专项
#
# 这组用例是「硬删 → 软删」改造的回归网。为什么值得单独一个文件：
#   两种删除的**失效模式完全不同**。硬删出事是"删不掉"（撞外键，报错可见）；
#   软删出事是"删了但还看得见" —— 少一个查询带 deleted_at IS NULL，
#   那篇文章就继续出现在列表/搜索/推荐里，而且**接口照样返回 200**，
#   页面不报错、没人投诉，只能靠人肉翻到才发现。
#   所以这里的断言重心不是"删除成功"，而是"所有读路径都看不见它了"。
#
# ── 三类断言，互相不能替代 ─────────────────────────────────────
#   ① 读接口：列表 / 搜索 / 详情都查不到        → 面向用户的行为
#   ② 写接口：不能往已删文章上挂新数据，也不能把它改活 → "删除"是不是假动作
#   ③ 数据库：deleted_at 真的置位、子表没被连坐  → 接口层根本观测不到
#      只做 ①② 的话，「删除到底改了哪张表」是黑盒，改成物理删也照样绿；
#      只做 ③ 的话，库里对了但漏了一个查询没过滤，用户照样看得见。
#
# ── 数据卫生 ──────────────────────────────────────────────────
#   逻辑删除的行不会自己消失，所以每条用例都挂 cleanup.article，
#   它在 teardown 里做两件事：走接口软删（顺带验权限）+ 直连库物理清（收尸）。

from urllib.parse import quote

import pytest

from common import db
from common.auth_state import ensure_user
from common.cleanup import admin_token, api
from common.seed import seed_article
from pages.my_articles_page import MyArticlesPage

# 模块导入时探一次：CI 上 MySQL 必然在，本地可能没开。
# 不开时只跳过「仅 DB 可观测」的两条，其余用例照跑。
DB_OK = db.available()


@pytest.fixture(scope="module")
def other_account():
    """第二个普通用户 —— 点赞/收藏/越权恢复的对照组。"""
    return ensure_user("autotest_secondary@example.com", "123456", "autotest_secondary")


# ---------------- 接口小封装 ----------------

def _code(resp):
    body = resp.json() if resp.text else {}
    return body.get("code"), str(body.get("message") or "")


def _must_ok(pair, what="前置动作"):
    code, message = pair
    assert code == 200, f"{what}失败：{message}"
    return message


def _delete(aid, token):
    return _code(api("DELETE", f"/article/delete/{aid}", token))


def _restore(aid, token):
    return _code(api("PUT", f"/article/restore/{aid}", token))


def _like(aid, token):
    return _code(api("POST", f"/article/like/{aid}", token))


def _collect(aid, token):
    return _code(api("POST", f"/article/collect/{aid}", token))


def _comment(aid, token, text):
    return _code(api("POST", f"/article/comment/{aid}", token, {"content": text}))


def _detail(aid, token):
    """详情读取。

    token 是**必填**，不给默认值 —— 不带 token 时后端回 401，而 401 同样是
    「非 200」，会让「已删除所以看不见」的断言假通过（它压根没走到查询那一步）。
    实测踩过：一条用例因此红在"前置失败"，另一条会绿得毫无意义。
    """
    return _code(api("GET", f"/article/detail/{aid}", token))


def _list_titles(token, page_size=200):
    resp = api("GET", f"/article/list?page=1&pageSize={page_size}", token)
    body = resp.json() if resp.text else {}
    items = ((body.get("data") or {}).get("list") or [])
    return [str(item.get("title") or "") for item in items]


def _search_titles(keyword, token, page_size=50):
    resp = api(
        "GET",
        f"/article/search?keyword={quote(str(keyword))}&page=1&pageSize={page_size}",
        token,
    )
    body = resp.json() if resp.text else {}
    items = ((body.get("data") or {}).get("list") or [])
    return [str(item.get("title") or "") for item in items]


class TestSoftDeleteVisibility:
    """① 所有公开读路径都要看不见它。"""

    def test_已删除文章从列表和搜索里消失(self, account, cleanup, unique):
        """两个读入口分别验，因为它们走的是**不同**的 SQL 路径。

        列表（不带关键词）走 getArticlesByCategory → selectByCategory；
        搜索走 getPublishedArticles + 内存过滤。两条路径各有一处
        `deleted_at IS NULL`，漏掉任何一处，这里就会有一条红。

        前置断言"删之前它确实看得见"不能省：
          少了它，"删完看不见"在**功能压根没实现**的情况下也是绿的 ——
          文章从来没出现在列表里，断言照样过。
        """
        title = unique("软删不可见")
        aid = seed_article(account, title)
        cleanup.article(aid)

        assert title in _list_titles(account["token"]), (
            f"前置失败：刚发布的文章没出现在列表里，「删完看不见」就成了永真断言。"
        )
        assert title in _search_titles(title, account["token"]), (
            "前置失败：刚发布的文章搜不到"
        )

        _must_ok(_delete(aid, account["token"]), "删除")

        assert title not in _list_titles(account["token"]), (
            "文章已删除，却还出现在公开列表里 —— 列表查询漏了 deleted_at IS NULL"
        )
        assert title not in _search_titles(title, account["token"]), (
            "文章已删除，却还能被搜到 —— 搜索兜底查询漏了 deleted_at IS NULL"
        )

    def test_已删除文章详情打不开(self, account, cleanup, unique):
        """详情是最容易漏的一处：列表过滤了，但按 id 直查没过滤。

        这条必须独立存在：列表接口和详情接口是两套代码路径，
        "列表看不到"推不出"详情打不开" —— 用户拿着分享链接照样能进。
        """
        title = unique("软删详情")
        aid = seed_article(account, title)
        cleanup.article(aid)

        assert _detail(aid, account["token"])[0] == 200, "前置失败：新文章详情打不开"

        _must_ok(_delete(aid, account["token"]), "删除")

        code, message = _detail(aid, account["token"])
        assert code != 200, "文章已删除，详情接口却还能打开"
        assert "不存在" in message or "已删除" in message, (
            f"详情被拒了，但文案看不出原因：{message}"
        )


class TestSoftDeleteWrites:
    """② 已删文章不能被写入新关联，也不能被改活。"""

    def test_已删除文章不能被点赞和评论(
        self, account, other_account, cleanup, unique
    ):
        """别人不能在已删内容上留下新的行为数据。

        为什么用**另一个账号**来点：作者自己点赞自己删的文章，前端压根不会
        给入口；真正会走到这里的是"收藏夹里还留着链接"的用户 ——
        他手上的旧链接就是一条能打到后端的路径。

        不拦的后果不是报错，是**脏数据**：点赞行挂在已删文章上，
        like_count 涨了，而文章谁也看不见，这个计数再也不会有人对账。
        """
        title = unique("软删写入")
        aid = seed_article(account, title)
        cleanup.article(aid)

        _must_ok(_delete(aid, account["token"]), "删除")

        code, message = _like(aid, other_account["token"])
        assert code != 200, "已删除的文章还能被点赞"
        assert "不存在" in message or "已删除" in message, f"被拒原因不明：{message}"

        code, message = _comment(aid, other_account["token"], "删了还能评论？")
        assert code != 200, "已删除的文章还能被评论"
        assert "不存在" in message or "已删除" in message, f"被拒原因不明：{message}"

    def test_已删除文章不能被改活(self, account, cleanup, unique):
        """/article/update 对已删文章必须无效。

        这是软删特有的越权放大点：行还在库里，管理员（或任何拿到 update
        权限的路径）把它一保存，status/title 都写回去了 —— 但 deleted_at
        还是非空，于是它依然不可见，看起来"改成功了"。
        更糟的是：如果有人把 update 当成恢复手段，就会写出一条
        「标题变了、仍然看不见」的脏数据，谁也说不清它在什么状态。

        必须走 restore 才是恢复，所以 update 这里要明确拒绝。
        """
        title = unique("软删改活")
        aid = seed_article(account, title)
        cleanup.article(aid)

        _must_ok(_delete(aid, account["token"]), "删除")

        resp = api("PUT", "/article/update", admin_token(), {"id": aid, "title": title + "-改活"})
        code, message = _code(resp)
        assert code != 200, f"已删除的文章居然被 PUT 改动了：{message}"
        assert "已删除" in message or "不存在" in message, f"被拒原因不明：{message}"

        assert _detail(aid, account["token"])[0] != 200, "update 被拒了，但文章却重新可见了"

    def test_重复删除是幂等的(self, account, cleanup, unique):
        """删两次不该报错。

        用户侧很容易发生：点到两下、页面重试、两个标签页同时点。
        如果第二次返回「文章不存在」这种失败，前端会弹一个红 toast，
        用户以为没删掉，又再点一次 —— 而这行的状态其实早就是已删了。

        接口语义上「已删」是终态，重复到达终态应当成功。
        """
        title = unique("软删幂等")
        aid = seed_article(account, title)
        cleanup.article(aid)

        _must_ok(_delete(aid, account["token"]), "第一次删除")
        message = _must_ok(_delete(aid, account["token"]), "第二次删除")

        assert "已是删除" in message or "删除" in message, (
            f"第二次删除返回了意料之外的文案：{message}"
        )
        assert _detail(aid, account["token"])[0] != 200, "两次删除之后文章竟然还看得见"


class TestSoftDeleteData:
    """③ 只有数据库能看到的证据。"""

    @pytest.mark.skipif(not DB_OK, reason="数据库不可用，无法断言 deleted_at 是否落库")
    def test_删除只置标记_不物理删行(self, account, cleanup, unique):
        """「逻辑删除」的字面验证：行还在，deleted_at 非空。

        这条不能从接口验 —— 接口回 200 只证明它**答应了**，
        改回物理删也照样 200。要证明是软删，只能看表。
        """
        title = unique("软删标记")
        aid = seed_article(account, title)
        cleanup.article(aid)

        before = db.article_row(aid)
        assert before is not None, f"前置失败：库里查不到刚建的文章（库名={db.db_name()}）"
        assert before["deleted_at"] is None, "新发布的文章 deleted_at 不该有值"

        _must_ok(_delete(aid, account["token"]), "删除")

        after = db.article_row(aid)
        assert after is not None, (
            "文章行被物理删掉了 —— 逻辑删除不该动主表。"
            "如果是有意改回硬删，这组用例的前提就变了，需要同步删掉本文件。"
        )
        assert after["deleted_at"] is not None, (
            "接口返回了删除成功，但 deleted_at 还是 NULL —— 标记没落库，"
            "那所有读路径的过滤都不会生效"
        )

    @pytest.mark.skipif(not DB_OK, reason="数据库不可用，无法断言子表是否被连坐")
    def test_删除不抹掉别人的点赞收藏评论(
        self, account, other_account, cleanup, unique
    ):
        """**这组里最重要的一条**：作者删文，不能连坐别人的行为数据。

        一条点赞记录同时被两端引用 —— 按 user_id 是「我赞过的」，
        按 article_id 是这篇文章的 like_count。它有主人两个，
        作者只拥有文章那一半，无权清掉用户那一半。

        硬删时代的实现是"先删四张子表再删主表"，于是：
          · 用户的收藏列表里那条记录凭空消失，没有任何提示；
          · 「我赞过的」历史一起没了；
          · 而且这些损失**不可逆**。
        改成软删后子表一行不动，这条用例就是防止有人再"优化"回去。
        """
        title = unique("软删连坐")
        aid = seed_article(account, title)
        cleanup.article(aid)

        _must_ok(_like(aid, other_account["token"]), "点赞")
        _must_ok(_collect(aid, other_account["token"]), "收藏")
        _must_ok(_comment(aid, other_account["token"], "留个脚印"), "评论")

        before = db.child_counts(aid)
        assert before["user_article_like"] >= 1, f"前置失败：点赞行没写进去 {before}"
        assert before["user_article_collect"] >= 1, f"前置失败：收藏行没写进去 {before}"

        _must_ok(_delete(aid, account["token"]), "删除")

        after = db.child_counts(aid)
        assert after == before, (
            f"删文章把别人的行为数据一起清掉了：\n  删除前 {before}\n  删除后 {after}\n"
            "这正是改成逻辑删除要解决的问题 —— 点赞/收藏记录属于用户，不属于文章。"
        )

        row = db.article_row(aid)
        assert int(row["like_count"] or 0) >= 1, (
            f"文章的 like_count 被清零了（{row['like_count']}），子表和聚合数对不上"
        )


class TestSoftDeleteRestore:
    """撤销删除：这是软删对用户的唯一价值所在。"""

    def test_恢复后重新可见且互动数据完好(
        self, user_page, account, other_account, cleanup, unique
    ):
        """删 → 恢复的完整闭环，三段都验。

        为什么非要有恢复：
          只有后端软删、前端不给恢复入口的话，用户视角和硬删**完全一样**
          （删了就再也找不回来），逻辑删除退化成一个只对 DBA 有意义的功能。

        为什么验点赞数：
          恢复如果实现成"把行改成未删"但顺带清了子表，文章回来、赞没了 ——
          用户会觉得自己被偷了数据。所以恢复后必须连互动一起验。
        """
        title = unique("软删恢复")
        aid = seed_article(account, title)
        cleanup.article(aid)
        _must_ok(_like(aid, other_account["token"]), "点赞")

        page = MyArticlesPage(user_page).open()
        page.expect_loaded()
        page.expect_title(title)

        page.delete(title)
        page.expect_status(title, "已删除")
        assert _detail(aid, account["token"])[0] != 200, "前置失败：删了之后详情还能打开"

        page.restore(title)
        page.expect_status(title, "已发布")

        detail = api("GET", f"/article/detail/{aid}", account["token"]).json() or {}
        assert detail.get("code") == 200, f"点恢复后详情仍打不开：{detail}"
        like_count = (detail.get("data") or {}).get("likeCount")
        assert int(like_count or 0) >= 1, (
            f"恢复后点赞数变成了 {like_count} —— 恢复过程把别人的点赞清掉了"
        )

    def test_别人不能恢复我的文章(self, account, other_account, cleanup, unique):
        """水平越权（恢复方向）：能删才能恢复，权限必须同源。

        如果恢复只校验登录、不校验归属，那 B 拿着一篇 A 的已删文章 id
        就能把它重新推上线 —— 这比"删别人的文章"更隐蔽：
        内容作者是 A，却由 B 决定它何时重新公开。
        """
        title = unique("软删越权恢复")
        aid = seed_article(account, title)
        cleanup.article(aid)
        _must_ok(_delete(aid, account["token"]), "删除")

        code, message = _restore(aid, other_account["token"])
        assert code != 200, "别人居然能恢复我的文章"
        assert "无权" in message, f"被拒了，但不是我预期的拒绝原因：{message}"

        assert _detail(aid, account["token"])[0] != 200, "越权恢复被拒了，文章却真的重新上线了"
