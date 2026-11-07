-- ============================================================
-- 2026-11-08 迁移：health_article 改为逻辑删除（加 deleted_at）
-- ------------------------------------------------------------
-- 背景（做「用户自助删除」时发现的建模问题）：
--   一条 user_article_like 同时被两端引用 —— 按 user_id 查出「我赞过的」，
--   按 article_id 数出这篇文章的 like_count。它有两个锚点，不是文章的私有财产。
--   原实现物理删除文章并连带清掉 comment / like / collect / read_record，
--   等于替别的用户删了他自己的行为痕迹：
--     · 「我的收藏」里的条目凭空消失，不给任何提示
--     · 「我赞过的」历史一起没了
--     · 作者误删无法挽回
--   这些都是产品可见的损失，而清掉它们几乎不省空间。改为逻辑删除。
--
-- 为什么用 datetime 而不是 is_deleted tinyint：
--   1. 留下删除时间，才能支撑「保留 N 天后物理清理」这类策略；
--   2. 排查问题时能看到「什么时候被谁删的」（配合审计表），布尔值给不了信息；
--   3. 与表内既有 create_time / update_time / publish_date 风格一致。
--   判断方式统一为 deleted_at IS NULL（未删）/ IS NOT NULL（已删）。
--
-- 为什么不复用 status：
--   status 的 0 已经有确定语义（草稿）。若把 2 当作「已删除」，
--   「我的文章」里草稿和已删除就混在一个值域里，前端没法区分、后端没法只查草稿。
--   删除时**不改 status**，保留原值，恢复时才不会把一篇草稿恢复成已发布。
--
-- 为什么这里不加索引：
--   已删数据是极少数，deleted_at 区分度极低，单列索引基本不会被优化器选中。
--   公开读都是 status = 1 AND deleted_at IS NULL，真要优化也是上复合索引
--   (status, deleted_at)，而这需要等数据量到十万级才有意义。当前表 139 行，先不加。
--
-- 使用方式（脚本里不用 USE，执行时指定库名）：
--   mysql -uroot -p health_diet      < 2026-11-08_add_article_soft_delete.sql
--   mysql -uroot -p health_diet_test < 2026-11-08_add_article_soft_delete.sql
--
-- 脚本幂等：列已存在会被跳过，可重复执行。
-- 注意：CI 建库走 schema.sql（已含该列），不执行本脚本。
-- ============================================================

DROP PROCEDURE IF EXISTS `sp_add_article_deleted_at`;

DELIMITER $$
CREATE PROCEDURE `sp_add_article_deleted_at`()
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.COLUMNS
                 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'health_article'
                   AND COLUMN_NAME = 'deleted_at') THEN
    ALTER TABLE `health_article`
      ADD COLUMN `deleted_at` datetime DEFAULT NULL
      COMMENT '逻辑删除时间；非空即已删除，公开列表/搜索/详情都不再返回'
      AFTER `status`;
  END IF;
END$$
DELIMITER ;

CALL `sp_add_article_deleted_at`();
DROP PROCEDURE IF EXISTS `sp_add_article_deleted_at`;

-- 不回填：加列前的所有文章 deleted_at 为 NULL，即视为未删除。

-- 验证：
-- SHOW COLUMNS FROM health_article LIKE 'deleted_at';
-- SELECT COUNT(*) AS 已删文章数 FROM health_article WHERE deleted_at IS NOT NULL;
