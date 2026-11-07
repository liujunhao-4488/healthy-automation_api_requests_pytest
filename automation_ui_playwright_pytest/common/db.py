# common/db.py
# 作用：直连数据库的**测试辅助**，只做两件事 ——
#   1) 物理清理用例造的数据：业务改成逻辑删除之后，接口再也删不掉这些行了，
#      光靠 API 清理会让 test 库随跑批无限膨胀（跑一次加一批「UI自动化测试-...」）；
#   2) 断言只有数据库能看到的字段：deleted_at 到底有没有置位、
#      删文章时有没有把别人的点赞/收藏行误删掉。
#
# 刻意不做的事：
#   · **不用来造数据**。造数据一律走接口 —— 走 DB 造会绕过被测代码，
#     前置换成了"我自己塞进去的行"，用例就测不到 publish 的真实行为。
#   · **不替代接口断言**。面向用户的行为（列表有没有、详情打不打得开）
#     必须从接口/UI 验，DB 只看接口层观测不到的东西。
#
# 为什么允许 UI 用例直连库：
#   "deleted_at 有没有真的写进去"和"子表有没有被误删"这两件事，
#   在接口层**不可观测** —— 接口只回一句 200，到底改了哪张表得看表。
#   而且这是数据卫生命题：清理失败不该让用例红，它只是环境卫生。
#
# 库名必须和被考察的后端一致，否则会清错库：
#   · 本地：后端 8081 连的是 health_diet（application.yml 的 DB_NAME）
#   · CI：workflow 里 DB_NAME=health_diet_test
#   所以这里优先读环境变量，两条路径都自动对上，不写死。

import os

try:
    import pymysql
except ImportError:  # pragma: no cover - 环境没装时降级，不让整套 UI 用例 import 失败
    pymysql = None


def _env(*names, default=None):
    """按顺序取第一个非空环境变量。CI 用 DB_*，init_test_db.py 用 AUTOTEST_DB_*，两种都认。"""
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return default


def db_name():
    """当前会操作的库名。排查"清理没生效"时先看这个。"""
    return _env("AUTOTEST_DB_NAME", "DB_NAME", default="health_diet")


def _params():
    host = _env("AUTOTEST_DB_HOST", "DB_HOST", default="127.0.0.1")
    port = int(_env("AUTOTEST_DB_PORT", "DB_PORT", default="3306"))
    user = _env("AUTOTEST_DB_USER", "DB_USER", default="root")
    password = _env("AUTOTEST_DB_PASSWORD", "DB_PASSWORD", default="123456")
    return host, port, user, password


_conn = None
_conn_failed = False


def _connection():
    """惰性连接并复用。连不上就返回 None，调用方自行降级 —— 不让清理把用例拖红。"""
    global _conn, _conn_failed
    if _conn is not None:
        try:
            _conn.ping(reconnect=True)
            return _conn
        except Exception:  # noqa: BLE001
            _conn = None
    if _conn_failed or pymysql is None:
        return None
    try:
        host, port, user, password = _params()
        _conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=db_name(),
            charset="utf8mb4",
            autocommit=True,
            connect_timeout=5,
        )
        return _conn
    except Exception:  # noqa: BLE001
        _conn_failed = True
        return None


def available():
    """DB 辅助是否可用。CI 上 MySQL 是必然起的，本地若没开则整套降级为「只走接口」。"""
    return _connection() is not None


def query_one(sql, args=()):
    conn = _connection()
    if conn is None:
        return None
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchone()
    except Exception:  # noqa: BLE001
        return None


def execute(sql, args=()):
    conn = _connection()
    if conn is None:
        return 0
    try:
        with conn.cursor() as cur:
            return cur.execute(sql, args)
    except Exception:  # noqa: BLE001
        return 0


# ---------------- 文章相关的具体操作 ----------------


def article_row(article_id):
    """取文章的数据库真实状态，接口层看不到的字段都在这儿。

    返回 dict（key 与列名一致），取不到返回 None。
    典型用法：断言 deleted_at 非空 —— 那才是"逻辑删除真的发生了"的证据，
    接口返回 200 只能证明它答应了。
    """
    row = query_one(
        "SELECT id, title, status, deleted_at, user_id, like_count, comment_count, read_count "
        "FROM health_article WHERE id = %s",
        (article_id,),
    )
    if not row:
        return None
    keys = ["id", "title", "status", "deleted_at", "user_id", "like_count", "comment_count", "read_count"]
    return dict(zip(keys, row))


def child_counts(article_id):
    """四张关联表的真实行数。用来验证"删文章没有连坐别人的行为数据"。"""
    result = {}
    for table in ("article_comment", "user_article_like", "user_article_collect", "user_read_record"):
        row = query_one(f"SELECT COUNT(*) FROM {table} WHERE article_id = %s", (article_id,))
        result[table] = int(row[0]) if row else 0
    return result


def purge_article(article_id):
    """**物理**删除一篇文章及其关联行 —— 只给清理用。

    顺序不能反：先删子表再删主表，否则会撞 ON DELETE RESTRICT（老问题）。
    和"业务上的删除"完全是两件事：业务删除是逻辑删除（置 deleted_at），
    这个函数是把行从库里抹掉，只允许测试 teardown 调用。
    """
    if article_id is None:
        return False
    conn = _connection()
    if conn is None:
        return False
    try:
        with conn.cursor() as cur:
            for table in (
                "article_comment",
                "user_article_like",
                "user_article_collect",
                "user_read_record",
            ):
                cur.execute(f"DELETE FROM {table} WHERE article_id = %s", (article_id,))
            cur.execute("DELETE FROM health_article WHERE id = %s", (article_id,))
            return cur.rowcount >= 0
    except Exception:  # noqa: BLE001
        return False


def purge_articles_where_title_like(pattern):
    """按标题前缀批量物理清理 —— 兜底处理历史上残留的自动化文章。

    `pattern` 走 LIKE，传 'UI自动化测试%' 这类。返回清掉的主表行数。
    只给手工排障用（比如某次跑批被强杀，teardown 没执行）。
    """
    rows = query_one(
        "SELECT COUNT(*) FROM health_article WHERE title LIKE %s", (pattern,)
    )
    total = int(rows[0]) if rows else 0
    if total == 0:
        return 0
    ids = []
    conn = _connection()
    if conn is None:
        return 0
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM health_article WHERE title LIKE %s", (pattern,))
            ids = [r[0] for r in cur.fetchall()]
    except Exception:  # noqa: BLE001
        return 0
    for aid in ids:
        purge_article(aid)
    return len(ids)
