# pages/my_articles_page.py
# 我的文章（front2/src/views/MyArticlesView.vue）
#
# 这一页同时是「用户自助删除」的唯一入口，所以页面对象里唯一要小心的是
# **删除按钮必须精确到某一行**：
#   列表里每行都有一个「删除」，用 get_by_role("button", name="删除") 直接点
#   会命中第一行 —— 断言就变成"删掉了别的文章，然后说删成功"。
#   所以所有删除动作都从 row(title) 出发，而不是从 page 出发。
#
# 另一个坑：行内按钮叫「删除」，确认弹窗的确认按钮也叫「删除」（okText 传的就是它）。
#   两者同名，只能用作用域区分：行内按钮在 .my-row 里，确认按钮在 .overlay.open .modal 里。
#   BasePage.confirm_dialog() 已经把作用域限定在弹窗上，直接用它。

import re

from playwright.sync_api import expect

from config.config import EXPECT_TIMEOUT
from pages.base_page import BasePage


class MyArticlesPage(BasePage):
    path = "/my-articles"

    def expect_loaded(self, timeout=EXPECT_TIMEOUT):
        expect(self.page.get_by_role("heading", name="我的文章", exact=True)).to_be_visible(
            timeout=timeout
        )
        return self

    # ---------------- 列表 ----------------

    @property
    def rows(self):
        return self.page.locator(".my-row")

    def titles(self):
        return [t.strip() for t in self.page.locator(".my-title").all_inner_texts()]

    def has_title(self, title):
        """瞬时判断"列表里有没有这篇"。刷新后的等待用 expect_title / expect_title_gone。"""
        return any(title in t for t in self.titles())

    def expect_title(self, title, timeout=EXPECT_TIMEOUT):
        expect(self.page.locator(".my-title").filter(has_text=title).first).to_be_visible(
            timeout=timeout
        )
        return self

    def expect_title_gone(self, title, timeout=EXPECT_TIMEOUT):
        """等某条从列表里消失。

        用 to_have_count(0) 而不是 `assert not has_title()`：
        删除后列表是本地 splice + 重新渲染，裸断言会撞在重渲染的前一帧上。
        """
        expect(self.page.locator(".my-title").filter(has_text=title)).to_have_count(
            0, timeout=timeout
        )
        return self

    def expect_empty(self, timeout=EXPECT_TIMEOUT):
        expect(self.page.locator(".empty h4")).to_be_visible(timeout=timeout)
        return self

    def expect_count(self, n, timeout=EXPECT_TIMEOUT):
        """等列表稳定在 n 条。to_have_count 自带重试，比数完再断言稳。"""
        expect(self.rows).to_have_count(n, timeout=timeout)
        return self

    def row(self, title):
        """按标题圈定一行。

        用 `.my-title` 而不是 `get_by_role("link", name=title)`：
        已逻辑删除的那一行标题渲染成 `<span class="my-title gone-title">`
        （不给链接，因为详情接口对已删内容返回「不存在」），
        用 link 角色定位会对已删行直接匹配不到 —— 而"验证已删除的行还在、
        还能点恢复"恰恰要操作它。

        has_text 是子串匹配，标题由 unique() 生成带时间戳，不会误命中别的行。
        """
        return self.rows.filter(has=self.page.locator(".my-title", has_text=title)).first

    def status_of(self, title):
        """读某行的状态文案（已发布 / 已下架 / 已删除）。"""
        return self.row(title).locator(".my-status").inner_text().strip()

    def expect_status(self, title, text, timeout=EXPECT_TIMEOUT):
        """等某行状态文案变成指定值。

        删除/恢复之后列表是就地改状态、不重新拉取，裸读 inner_text 会撞在
        重渲染的前一帧上，所以用 expect 的重试机制等它稳定。
        """
        expect(self.row(title).locator(".my-status")).to_have_text(text, timeout=timeout)
        return self

    # ---------------- 删除 ----------------

    def open_delete(self, title):
        """点某行的「删除」，只弹确认框，还没真删。"""
        self.row(title).get_by_role("button", name=re.compile("删除")).click()
        expect(self.page.locator(".overlay.open .modal")).to_be_visible(timeout=EXPECT_TIMEOUT)
        return self

    def delete(self, title):
        """删除并等确认框关掉。

        确认框的确认按钮文案就是「删除」（okText），和行内按钮同名 ——
        confirm_dialog 限定在 .overlay.open .modal 内，不会点错。
        """
        self.open_delete(title)
        self.confirm_dialog(ok_text="删除")
        return self

    def cancel_delete(self, title):
        """弹了确认框但点「取消」—— 用于验证"取消等于什么都没发生"。"""
        self.open_delete(title)
        self.page.locator(".overlay.open .modal").last.get_by_role(
            "button", name=re.compile("^取消$")
        ).click()
        expect(self.page.locator(".overlay.open .modal")).to_be_hidden(timeout=EXPECT_TIMEOUT)
        return self

    # ---------------- 恢复 ----------------

    def restore(self, title):
        """点某行的「恢复」，撤销一次逻辑删除。

        恢复按钮只在**已删除**的行上出现（未删的行是「删除」+「查看」），
        所以能点下去本身就说明这行处于已删除态 —— 这是状态判断的间接证据，
        断言时不必额外读一遍 class。

        按钮文案在请求中是「恢复中…」，用非精确匹配兼容两种状态。
        """
        self.row(title).get_by_role("button", name=re.compile("恢复")).click()
        return self
