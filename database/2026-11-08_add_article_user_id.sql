-- ============================================================
-- 2026-11-08 迁移：给 health_article 补上 user_id（发布者）
-- ------------------------------------------------------------
-- 背景（做「我的文章 + 自助删除」时发现的问题）：
--   文章表只有 author（varchar 署名），没有指向 user 的外键。
--   而 publish 接口允许用户自定义 author，所以 author 既不能当归属判据
--   （改个署名就能认领别人的文章），也没法写「按用户查我的文章」。
--
--   连带结论：原来的 DELETE /article/delete/{id} 只能硬性 requireAdmin，
--   普通用户没有任何撤回自己 UGC 的通道 —— 发错一篇只能找管理员。
--
-- 本迁移只加列，不回填：加列之前发布的文章 user_id 保持 NULL，
--   后端删除权限判定里保留了「author == 本人用户名」的退化分支来兼容这批数据。
--   若要把历史文章按署名认领，可执行文件末尾的 UPDATE（先确认署名与用户名一一对应）。
--
-- 使用方式（脚本里不用 USE，执行时指定库名）：
--   mysql -uroot -p health_diet      < 2026-11-08_add_article_user_id.sql
--   mysql -uroot -p health_diet_test < 2026-11-08_add_article_user_id.sql
--
-- 脚本幂等：列/索引已存在会被跳过，可重复执行。
-- 注意：CI 建库走 schema.sql（已含该列），不执行本脚本。
-- ============================================================

DROP PROCEDURE IF EXISTS `sp_add_article_user_id`;

DELIMITER $$
CREATE PROCEDURE `sp_add_article_user_id`()
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.COLUMNS
                 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'health_article'
                   AND COLUMN_NAME = 'user_id') THEN
    ALTER TABLE `health_article`
      ADD COLUMN `user_id` bigint DEFAULT NULL COMMENT '发布者用户id；加列前的历史文章为空' AFTER `author`;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM information_schema.STATISTICS
                 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'health_article'
                   AND INDEX_NAME = 'idx_health_article_user') THEN
    ALTER TABLE `health_article`
      ADD KEY `idx_health_article_user` (`user_id`);
  END IF;
END$$
DELIMITER ;

CALL `sp_add_article_user_id`();
DROP PROCEDURE IF EXISTS `sp_add_article_user_id`;

-- 可选：把历史文章按署名认领到用户。
-- user.username 是唯一索引，所以署名能对上就一定只对应一个人；
-- 署名对不上任何用户名的（如「平台编辑部」）保持 NULL，只有管理员能删。
-- UPDATE health_article a
--   JOIN user u ON u.username = a.author
--    SET a.user_id = u.id
--  WHERE a.user_id IS NULL;

-- 验证：
-- SHOW COLUMNS FROM health_article LIKE 'user_id';
-- SHOW INDEX FROM health_article WHERE Key_name = 'idx_health_article_user';
