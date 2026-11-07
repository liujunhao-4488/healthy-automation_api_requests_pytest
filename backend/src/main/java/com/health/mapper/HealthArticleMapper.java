package com.health.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.health.entity.HealthArticle;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

import java.util.List;

/**
 * 文章表访问层。
 *
 * 这里所有手写 SQL 都显式带 `deleted_at IS NULL`。原因有两条：
 *
 * 1）**@TableLogic 对这些注解 SQL 不生效**。MyBatis-Plus 的逻辑删除只改写
 *    BaseMapper 自带的 selectById / selectList / updateById / deleteById，
 *    手写的 @Select 不在改写范围内 —— 一旦误以为"加了注解就万事大吉"，
 *    分类页、标签页、热门、最新这四个入口就会把已删文章继续吐给前端。
 *    这是软删最经典的漏点，宁可每处都写一遍让它显式可见。
 *
 * 2）**这个项目本来就不该用 @TableLogic**。它是全局拦截，对"公开视图"
 *    （看不到已删）正好，但本系统需要三种视角：
 *      · 公开：已删不可见        —— 本文件这几个方法
 *      · 本人：能看到自己已删的  —— getArticlesByUserId（不加条件）
 *      · 管理：能看到全部        —— getAllArticles（不加条件）
 *    全局拦截会把后两种也拦死，绕过它（InterceptorIgnore / 手写 SQL）
 *    比一开始就手写更绕。
 *
 * 新增查询方法时，先问一句：这是公开视角吗？是就带 deleted_at IS NULL。
 */
@Mapper
public interface HealthArticleMapper extends BaseMapper<HealthArticle> {

    @Select("SELECT * FROM health_article " +
        "WHERE status = 1 AND deleted_at IS NULL AND category = #{category} " +
        "ORDER BY publish_date DESC, create_time DESC")
    List<HealthArticle> selectByCategory(@Param("category") String category);

    @Select("SELECT * FROM health_article " +
        "WHERE status = 1 AND deleted_at IS NULL AND tags LIKE CONCAT('%', #{tag}, '%') " +
        "ORDER BY publish_date DESC, create_time DESC")
    List<HealthArticle> selectByTag(@Param("tag") String tag);

    @Select("SELECT * FROM health_article " +
        "WHERE status = 1 AND deleted_at IS NULL " +
        "ORDER BY read_count DESC, like_count DESC, publish_date DESC " +
        "LIMIT #{limit}")
    List<HealthArticle> selectHotArticles(@Param("limit") int limit);

    @Select("SELECT * FROM health_article " +
        "WHERE status = 1 AND deleted_at IS NULL " +
        "ORDER BY publish_date DESC, create_time DESC " +
        "LIMIT #{limit}")
    List<HealthArticle> selectLatestArticles(@Param("limit") int limit);
}
