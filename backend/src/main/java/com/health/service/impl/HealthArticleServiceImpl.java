package com.health.service.impl;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.baomidou.mybatisplus.core.conditions.update.UpdateWrapper;
import com.health.entity.ArticleComment;
import com.health.entity.HealthArticle;
import com.health.entity.UserDietPreference;
import com.health.entity.UserArticleCollect;
import com.health.entity.UserArticleLike;
import com.health.entity.UserReadRecord;
import com.health.mapper.ArticleCommentMapper;
import com.health.mapper.HealthArticleMapper;
import com.health.mapper.UserArticleCollectMapper;
import com.health.mapper.UserArticleLikeMapper;
import com.health.mapper.UserDietPreferenceMapper;
import com.health.mapper.UserReadRecordMapper;
import com.health.service.HealthArticleService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.stream.Collectors;

@Service
public class HealthArticleServiceImpl implements HealthArticleService {

    @Autowired
    private HealthArticleMapper healthArticleMapper;

    @Autowired
    private UserReadRecordMapper userReadRecordMapper;

    @Autowired
    private UserDietPreferenceMapper userDietPreferenceMapper;

    @Autowired
    private UserArticleLikeMapper userArticleLikeMapper;

    @Autowired
    private ArticleCommentMapper articleCommentMapper;

    @Autowired
    private UserArticleCollectMapper userArticleCollectMapper;

    /**
     * 管理视角：全部文章，含草稿与已逻辑删除的。
     * 只给运营统计用（/article/admin/collect-stats），不能拿去当公开列表。
     */
    @Override
    public List<HealthArticle> getAllArticles() {
        return healthArticleMapper.selectList(new QueryWrapper<HealthArticle>().orderByDesc("publish_date", "create_time"));
    }

    @Override
    public HealthArticle getArticleById(Long id) {
        return findVisible(id);
    }

    /**
     * 详情。已删除与不存在一律返回 null —— 包括作者本人。
     *
     * 为什么作者也看不到自己已删的文章详情：链接一旦被分享出去，
     * 「作者能看到、别人看不到」会让"已删除"变成薛定谔的状态；
     * 作者要看自己的已删内容，入口在「我的文章」列表（带已删除标记 + 恢复按钮），
     * 那里依赖的是 getArticlesByUserId，不走这里。
     */
    @Override
    public HealthArticle getHealthArticleById(Long id, Long userId) {
        return findVisible(id);
    }

    @Override
    public List<HealthArticle> getArticlesByCategory(String category) {
        if (category == null || category.trim().isEmpty()) {
            return getPublishedArticles();
        }
        return healthArticleMapper.selectByCategory(category.trim());
    }

    @Override
    public List<HealthArticle> getArticlesByUserId(Long userId) {
        if (userId == null) {
            return new ArrayList<>();
        }
        // 不加 status 条件：用户要看得到自己已下架（草稿）的文章，否则撤回后就"消失得找不到了"
        return healthArticleMapper.selectList(
            new QueryWrapper<HealthArticle>()
                .eq("user_id", userId)
                .orderByDesc("create_time")
        );
    }

    @Override
    public List<HealthArticle> getHealthArticles(String category, Integer page, Integer pageSize) {
        List<HealthArticle> articles = getArticlesByCategory(category);
        return paginate(articles, page, pageSize);
    }

    @Override
    public List<HealthArticle> getArticlesByTag(String tag) {
        if (tag == null || tag.trim().isEmpty()) {
            return getPublishedArticles();
        }
        return healthArticleMapper.selectByTag(tag.trim());
    }

    @Override
    public List<HealthArticle> getHotArticles(int limit) {
        return healthArticleMapper.selectHotArticles(limit);
    }

    @Override
    public List<HealthArticle> getLatestArticles(int limit) {
        return healthArticleMapper.selectLatestArticles(limit);
    }

    @Override
    public List<HealthArticle> searchArticles(String keyword) {
        return filterByKeyword(getPublishedArticles(), keyword);
    }

    @Override
    public List<HealthArticle> searchHealthArticles(String keyword, Integer page, Integer pageSize) {
        return paginate(searchArticles(keyword), page, pageSize);
    }

    @Override
    public HealthArticle saveArticle(HealthArticle article) {
        prepareArticle(article);
        healthArticleMapper.insert(article);
        return healthArticleMapper.selectById(article.getId());
    }

    @Override
    public HealthArticle updateArticle(HealthArticle article) {
        HealthArticle existing = article.getId() == null ? null : healthArticleMapper.selectById(article.getId());
        if (existing == null) {
            return null;
        }
        // 已删除的文章不允许被 PUT 改活。否则「删除」就成了假动作：
        // 作者删完、随手再保存一次就重新上线了。
        // 恢复必须走 restoreArticle，那条路径有独立的权限校验，语义也明确。
        if (existing.isDeleted()) {
            return null;
        }
        if (article.getPublishDate() == null) {
            article.setPublishDate(existing.getPublishDate());
        }
        if (article.getStatus() == null) {
            article.setStatus(existing.getStatus());
        }
        if ((article.getSummary() == null || article.getSummary().trim().isEmpty()) && article.getContent() != null) {
            String content = article.getContent().trim().replaceAll("\\s+", " ");
            article.setSummary(content.length() > 120 ? content.substring(0, 120) : content);
        }
        healthArticleMapper.updateById(article);
        return healthArticleMapper.selectById(article.getId());
    }

    /**
     * 逻辑删除文章：只置 deleted_at，子表一行不动。
     *
     * ## 为什么推翻了上一版的物理删
     *
     * 上一版是物理删 + 先清四张子表，注释里写的理由是「软删要在每个查询处补
     * 条件，漏一处就等于没删干净」。这个理由站不住 —— 漏一处是**工程收口**
     * 问题，靠 findVisible() 单一入口 + Mapper 里显式写 deleted_at IS NULL
     * 就能兜住，代价是一次审查，而不是放弃软删。
     *
     * 而物理删的代价是真实且不可逆的产品损失：
     *   · 一条点赞记录同时被两端引用 —— 按 user_id 是用户的「我赞过的」，
     *     按 article_id 是这篇文章的 like_count。它有两个锚点，不是文章的
     *     私有财产，作者无权替别人抹掉自己的行为痕迹；
     *   · 作者删文会连带清掉别人的收藏与点赞，用户侧是**静默消失**，
     *     连「内容已删除」的提示都没有，「我的收藏」里条目凭空不见；
     *   · 误删不可挽回。
     *
     * 顺带解决的一个老问题：四张子表 ON DELETE RESTRICT 导致「管理员也删不掉
     * 文章」（缺陷 #3）。不删主表行，外键就永远不会被触发，这个缺陷自然消失，
     * 不再需要「下架兜底」。
     *
     * ## 两个刻意的选择
     *
     * 1）不改 status。status=0 是「草稿」，把删除态塞进这个字段会让前端分不清
     *    两者，恢复时还会把一篇草稿恢复成已发布。
     * 2）重复删除返回 true（幂等）。调用方关心的是「最终已删」，
     *    不是「这次有没有真的改动一行」。
     */
    @Transactional
    @Override
    public boolean deleteArticle(Long id) {
        if (id == null) {
            return false;
        }
        HealthArticle existing = healthArticleMapper.selectById(id);
        if (existing == null) {
            return false;
        }
        if (existing.isDeleted()) {
            return true;
        }
        HealthArticle patch = new HealthArticle();
        patch.setId(id);
        patch.setDeletedAt(new Date());
        return healthArticleMapper.updateById(patch) > 0;
    }

    /**
     * 恢复一篇被逻辑删除的文章。
     *
     * 这里有一个 MyBatis-Plus 的坑：updateById 默认只更新**非 null** 字段
     * （NOT_NULL 策略），所以 `patch.setDeletedAt(null)` 不会生成 `deleted_at = NULL`，
     * 语句里压根不会有这一列，恢复看起来"执行成功"但数据没变。
     * 必须用 UpdateWrapper 显式 set，才能把列写回 NULL。
     *
     * 恢复时用的是原始 status —— 删除时没动 status，所以草稿恢复后仍是草稿。
     */
    @Transactional
    @Override
    public boolean restoreArticle(Long id) {
        if (id == null) {
            return false;
        }
        HealthArticle existing = healthArticleMapper.selectById(id);
        if (existing == null || !existing.isDeleted()) {
            return false;
        }
        healthArticleMapper.update(null, new UpdateWrapper<HealthArticle>()
            .eq("id", id)
            .set("deleted_at", null));
        return true;
    }

    @Transactional
    @Override
    public UserReadRecord recordArticleRead(Long userId, Long articleId, Integer readDuration, Integer scrollPercent) {
        UserReadRecord existingRecord = userReadRecordMapper.selectByUserIdAndArticleId(userId, articleId);
        int safeReadDuration = sanitizeReadDuration(readDuration);
        int safeScrollPercent = sanitizeScrollPercent(scrollPercent);
        int isFinished = isReadFinished(articleId, safeReadDuration, safeScrollPercent) ? 1 : 0;

        if (existingRecord != null) {
            existingRecord.setReadTime(new Date());
            existingRecord.setReadDuration(Math.max(safeReadDuration, safeInteger(existingRecord.getReadDuration())));
            existingRecord.setScrollPercent(Math.max(safeScrollPercent, safeInteger(existingRecord.getScrollPercent())));
            existingRecord.setIsFinished(Math.max(isFinished, safeInteger(existingRecord.getIsFinished())));
            userReadRecordMapper.updateById(existingRecord);
            syncArticleStats(articleId);
            return existingRecord;
        }

        UserReadRecord record = new UserReadRecord();
        record.setUserId(userId);
        record.setArticleId(articleId);
        record.setReadTime(new Date());
        record.setReadDuration(safeReadDuration);
        record.setScrollPercent(safeScrollPercent);
        record.setIsFinished(isFinished);
        userReadRecordMapper.insert(record);
        syncArticleStats(articleId);
        return record;
    }

    @Transactional
    @Override
    public UserReadRecord recordArticleRead(Long userId, Long articleId) {
        return recordArticleRead(userId, articleId, null, null);
    }

    @Override
    public List<Map<String, Object>> getUserReadHistory(Long userId, int limit) {
        List<UserReadRecord> records = userReadRecordMapper.selectByUserId(userId, limit);
        List<Map<String, Object>> articles = new ArrayList<>();

        for (UserReadRecord record : records) {
            // 已删文章的阅读记录不再展示：详情已经 404，留一条点不开的条目只会让用户困惑。
            // 记录本身保留（那是用户自己的行为数据），只是不在列表里出现。
            HealthArticle article = findVisible(record.getArticleId());
            if (article != null) {
                Map<String, Object> item = new HashMap<>();
                item.put("article", article);
                item.put("readTime", record.getReadTime());
                item.put("readDuration", safeInteger(record.getReadDuration()));
                item.put("scrollPercent", safeInteger(record.getScrollPercent()));
                item.put("finished", Integer.valueOf(1).equals(record.getIsFinished()));
                articles.add(item);
            }
        }

        return articles;
    }

    @Override
    public List<HealthArticle> getRecommendedArticles(Long userId, Integer limit) {
        List<HealthArticle> articles = getPublishedArticles();
        if (articles.isEmpty()) {
            return new ArrayList<>();
        }

        UserDietPreference preference = null;
        if (userId != null) {
            preference = userDietPreferenceMapper.selectOne(
                new QueryWrapper<UserDietPreference>().eq("user_id", userId).last("LIMIT 1")
            );
        }

        Map<Long, UserReadRecord> readRecordMap = loadRecentReadRecords(userId, 20);
        final UserDietPreference finalPreference = preference;
        final String readPreferenceText = buildReadPreferenceText(readRecordMap);
        final Set<Long> readArticleIds = readRecordMap.keySet();
        articles.sort(
            Comparator.comparingDouble(
                (HealthArticle article) -> scoreArticle(article, finalPreference, readPreferenceText, readArticleIds.contains(article.getId()))
            ).reversed()
        );
        articles.forEach(article -> article.setRecommendReason(
            buildRecommendReason(article, finalPreference, readPreferenceText, readArticleIds.contains(article.getId()))
        ));
        if (limit == null || limit <= 0) {
            return articles;
        }
        return new ArrayList<>(articles.subList(0, Math.min(limit, articles.size())));
    }

    @Override
    public void syncArticleStats(Long articleId) {
        if (articleId == null) {
            return;
        }

        HealthArticle article = healthArticleMapper.selectById(articleId);
        if (article == null) {
            return;
        }

        QueryWrapper<UserArticleLike> likeWrapper = new QueryWrapper<>();
        likeWrapper.eq("article_id", articleId);

        QueryWrapper<ArticleComment> commentWrapper = new QueryWrapper<>();
        commentWrapper.eq("article_id", articleId).eq("is_deleted", 0);

        article.setReadCount(userReadRecordMapper.selectReadCountByArticleId(articleId));
        article.setLikeCount(Math.toIntExact(userArticleLikeMapper.selectCount(likeWrapper)));
        article.setCommentCount(Math.toIntExact(articleCommentMapper.selectCount(commentWrapper)));
        healthArticleMapper.updateById(article);
    }

    /**
     * 公开可见的文章：已发布 且 未删除。
     * 分类、标签、搜索三处的兜底查询都走它，改这里等于同时改这三处。
     */
    private List<HealthArticle> getPublishedArticles() {
        return healthArticleMapper.selectList(
            new QueryWrapper<HealthArticle>()
                .eq("status", 1)
                .isNull("deleted_at")
                .orderByDesc("publish_date", "create_time")
        );
    }

    /**
     * 公开视角取单篇文章：不存在或已逻辑删除都返回 null。
     *
     * 这是软删的**唯一收口点**。审查"读路径漏没漏"只需一条命令：
     *   grep -n "healthArticleMapper.selectById" HealthArticleServiceImpl.java
     * 结果里只应出现在三种地方 —— 本人列表、管理统计、恢复/删除自身。
     * 其他任何地方用 selectById 取文章给读者看，都是漏拦。
     *
     * 已删与不存在返回同一个 null 是有意的：不向调用方泄露"这篇曾经存在过"。
     */
    private HealthArticle findVisible(Long id) {
        if (id == null) {
            return null;
        }
        HealthArticle article = healthArticleMapper.selectById(id);
        return (article == null || article.isDeleted()) ? null : article;
    }

    /** 含已删的取法：删除/恢复要判归属，已删的也得判得出来。别用在读者接口上。 */
    @Override
    public HealthArticle getArticleByIdIncludeDeleted(Long id) {
        return id == null ? null : healthArticleMapper.selectById(id);
    }

    private List<HealthArticle> filterByKeyword(List<HealthArticle> source, String keyword) {
        if (keyword == null || keyword.trim().isEmpty()) {
            return source;
        }

        String normalizedKeyword = keyword.trim().toLowerCase(Locale.ROOT);
        List<HealthArticle> result = new ArrayList<>();
        for (HealthArticle article : source) {
            String haystack = String.join(
                " ",
                normalize(article.getTitle()),
                normalize(article.getSummary()),
                normalize(article.getContent()),
                normalize(article.getCategory()),
                normalize(article.getTags()),
                normalize(article.getAuthor())
            );
            if (haystack.contains(normalizedKeyword)) {
                result.add(article);
            }
        }
        return result;
    }

    private List<HealthArticle> paginate(List<HealthArticle> source, Integer page, Integer pageSize) {
        int currentPage = page == null || page < 1 ? 1 : page;
        int size = pageSize == null || pageSize < 1 ? source.size() : pageSize;
        int start = (currentPage - 1) * size;
        if (start >= source.size()) {
            return new ArrayList<>();
        }
        int end = Math.min(start + size, source.size());
        return new ArrayList<>(source.subList(start, end));
    }

    private void prepareArticle(HealthArticle article) {
        if (article.getPublishDate() == null) {
            article.setPublishDate(new Date());
        }
        if (article.getStatus() == null) {
            article.setStatus(1);
        }
        if (article.getReadCount() == null) {
            article.setReadCount(0);
        }
        if (article.getLikeCount() == null) {
            article.setLikeCount(0);
        }
        if (article.getCommentCount() == null) {
            article.setCommentCount(0);
        }
        if ((article.getSummary() == null || article.getSummary().trim().isEmpty()) && article.getContent() != null) {
            String content = article.getContent().trim().replaceAll("\\s+", " ");
            article.setSummary(content.length() > 120 ? content.substring(0, 120) : content);
        }
    }

    private double scoreArticle(HealthArticle article, UserDietPreference preference, String readPreferenceText, boolean hasRead) {
        double score = article.getReadCount() == null ? 0 : article.getReadCount();
        score += article.getLikeCount() == null ? 0 : article.getLikeCount() * 1.5;
        score += article.getCommentCount() == null ? 0 : article.getCommentCount() * 1.2;
        score += matchTokens(normalizeArticleText(article), readPreferenceText, 6);

        if (hasRead) {
            score -= 18;
        }

        if (preference == null) {
            return score;
        }

        String text = normalizeArticleText(article);

        score += matchTokens(text, preference.getDietType(), 20);
        score += matchTokens(text, preference.getFavorites(), 12);
        score -= matchTokens(text, preference.getDislikes(), 8);
        score -= matchTokens(text, preference.getAllergies(), 10);
        return score;
    }

    private double matchTokens(String text, String source, double hitScore) {
        if (source == null || source.trim().isEmpty()) {
            return 0;
        }

        double score = 0;
        for (String token : source.replace("，", ",").replace("、", ",").split(",")) {
            String item = normalize(token);
            if (!item.isEmpty() && text.contains(item)) {
                score += hitScore;
            }
        }
        return score;
    }

    private String buildRecommendReason(HealthArticle article, UserDietPreference preference, String readPreferenceText, boolean hasRead) {
        String text = normalizeArticleText(article);
        List<String> reasons = new ArrayList<>();

        if (preference != null) {
            String dietType = firstMatchedToken(text, preference.getDietType());
            if (!dietType.isEmpty()) {
                reasons.add("匹配你的饮食目标：" + dietType);
            }

            String favorite = firstMatchedToken(text, preference.getFavorites());
            if (!favorite.isEmpty()) {
                reasons.add("包含你偏好的内容：" + favorite);
            }
        }

        if (!firstMatchedToken(text, readPreferenceText).isEmpty()) {
            reasons.add("与你最近阅读的主题相近");
        }

        int heat = safeInteger(article.getReadCount()) + safeInteger(article.getLikeCount()) * 2 + safeInteger(article.getCommentCount());
        if (heat >= 20) {
            reasons.add("近期阅读和互动较高");
        }

        if (hasRead && reasons.isEmpty()) {
            reasons.add("你之前浏览过，可继续深入阅读");
        }

        if (reasons.isEmpty()) {
            if (article.getGoalType() != null && !article.getGoalType().trim().isEmpty()) {
                reasons.add("适合关注" + article.getGoalType().trim() + "的人群");
            } else if (article.getCategory() != null && !article.getCategory().trim().isEmpty()) {
                reasons.add("来自" + article.getCategory().trim() + "分类的精选内容");
            } else {
                reasons.add("根据热度和发布时间综合推荐");
            }
        }

        return reasons.stream().limit(2).collect(Collectors.joining("，"));
    }

    private String firstMatchedToken(String text, String source) {
        if (source == null || source.trim().isEmpty()) {
            return "";
        }

        for (String token : splitTokens(source)) {
            String item = normalize(token);
            if (!item.isEmpty() && text.contains(item)) {
                return token.trim();
            }
        }
        return "";
    }

    private String[] splitTokens(String source) {
        return source.replace("[", "")
            .replace("]", "")
            .replace("\"", "")
            .split("[,，、;；\\s]+");
    }

    private Map<Long, UserReadRecord> loadRecentReadRecords(Long userId, int limit) {
        if (userId == null) {
            return new HashMap<>();
        }

        return userReadRecordMapper.selectByUserId(userId, limit).stream()
            .filter(item -> item.getArticleId() != null)
            .collect(Collectors.toMap(UserReadRecord::getArticleId, item -> item, (left, right) -> left));
    }

    private String buildReadPreferenceText(Map<Long, UserReadRecord> readRecordMap) {
        if (readRecordMap.isEmpty()) {
            return "";
        }

        return readRecordMap.keySet().stream()
            .map(this::findVisible)
            .filter(Objects::nonNull)
            .sorted(Comparator.comparingInt((HealthArticle article) -> {
                UserReadRecord record = readRecordMap.get(article.getId());
                return safeInteger(record == null ? null : record.getIsFinished()) * 100 + safeInteger(record == null ? null : record.getReadDuration());
            }).reversed())
            .limit(8)
            .map(article -> String.join(
                ",",
                normalize(article.getCategory()),
                normalize(article.getTags()),
                normalize(article.getGoalType()),
                normalize(article.getSuitableFor())
            ))
            .collect(Collectors.joining(","));
    }

    private String normalizeArticleText(HealthArticle article) {
        return String.join(
            " ",
            normalize(article.getTitle()),
            normalize(article.getSummary()),
            normalize(article.getCategory()),
            normalize(article.getTags()),
            normalize(article.getContent()),
            normalize(article.getSuitableFor()),
            normalize(article.getGoalType())
        );
    }

    private boolean isReadFinished(Long articleId, int readDuration, int scrollPercent) {
        if (scrollPercent < 90) {
            return false;
        }

        HealthArticle article = healthArticleMapper.selectById(articleId);
        if (article == null) {
            return false;
        }

        int estimatedDuration = estimateReadingDuration(article);
        int finishThreshold = Math.max(15, (int) Math.ceil(estimatedDuration * 0.6));
        return readDuration >= finishThreshold;
    }

    private int estimateReadingDuration(HealthArticle article) {
        String content = String.join(
            "",
            normalize(article.getTitle()),
            normalize(article.getSummary()),
            normalize(article.getContent())
        );
        int textLength = content.replaceAll("\\s+", "").length();
        if (textLength <= 0) {
            return 15;
        }

        return Math.max(15, (int) Math.ceil(textLength / 5.0));
    }

    private int sanitizeReadDuration(Integer readDuration) {
        return Math.max(0, safeInteger(readDuration));
    }

    private int sanitizeScrollPercent(Integer scrollPercent) {
        return Math.max(0, Math.min(100, safeInteger(scrollPercent)));
    }

    private int safeInteger(Integer value) {
        return value == null ? 0 : value;
    }

    private String normalize(String text) {
        return text == null ? "" : text.trim().toLowerCase(Locale.ROOT);
    }
}
