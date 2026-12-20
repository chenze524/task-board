"""
数据层：使用 Python 标准库 sqlite3 做持久化。

为什么单独放一个文件？
- app.py 只关心「HTTP 请求 -> 响应」；
- 这里只关心「SQL 与数据」。
分层之后代码更好读、好测试，也方便以后把 SQLite 换成别的数据库。

数据库默认存放在 data/tasks.db（首次运行时自动创建）。
可以用环境变量 TASKS_DB 指定其他路径（tests/test_api.py 就利用了这一点）。
"""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("TASKS_DB", os.path.join(BASE_DIR, "data", "tasks.db"))

# 允许的优先级取值，app.py 做参数校验时也会用到
PRIORITIES = ("high", "medium", "low")

# 建表语句：IF NOT EXISTS 保证重复执行也安全
SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT    NOT NULL,
    priority   TEXT    NOT NULL DEFAULT 'medium'
               CHECK (priority IN ('high', 'medium', 'low')),
    done       INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
    created_at TEXT    NOT NULL
);
"""


def connect():
    """打开一个数据库连接，并让查询结果可以按列名访问（row["title"]）。"""
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db():
    """
    连接的生命周期管理：
    正常结束自动 commit，出异常自动 rollback，最后一定 close。
    用法：with db() as conn: conn.execute(...)
    """
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """初始化表结构。应用启动时调用一次即可。"""
    with db() as conn:
        conn.executescript(SCHEMA)


def _now():
    """统一用 UTC 的 ISO 字符串存时间，前端按用户本地时区显示。"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _to_dict(row):
    """把 sqlite3.Row 转成普通 dict，并把 done 从 0/1 转成 bool。"""
    return {
        "id": row["id"],
        "title": row["title"],
        "priority": row["priority"],
        "done": bool(row["done"]),
        "created_at": row["created_at"],
    }


# ---------------------------------------------------------------------------
# 增删改查（CRUD）
# ---------------------------------------------------------------------------

def list_tasks(status="all"):
    """
    按状态查询任务。
      status = "all"    -> 全部
      status = "active" -> 未完成
      status = "done"   -> 已完成
    排序规则：未完成的在前；同组内高优先级在前；再按创建时间倒序。
    """
    sql = """
        SELECT * FROM tasks
        {where}
        ORDER BY done ASC,
                 CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                 id DESC
    """
    where, params = "", []
    if status == "active":
        where = "WHERE done = 0"
    elif status == "done":
        where = "WHERE done = 1"

    with db() as conn:
        rows = conn.execute(sql.format(where=where), params).fetchall()
    return [_to_dict(r) for r in rows]


def create_task(title, priority="medium"):
    """插入一条任务，返回创建好的任务（含数据库生成的 id）。"""
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (title, priority, created_at) VALUES (?, ?, ?)",
            (title, priority, _now()),
        )
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _to_dict(row)


def update_task(task_id, **fields):
    """
    局部更新任务，只修改传入的字段（title / priority / done）。
    返回更新后的任务；任务不存在时返回 None。
    """
    allowed = {"title", "priority", "done"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return get_task(task_id)

    # 注意：列名来自白名单，值一律走占位符 ?，避免 SQL 注入
    sets = ", ".join(f"{name} = ?" for name in fields)
    values = [int(v) if name == "done" else v for name, v in fields.items()]

    with db() as conn:
        cur = conn.execute(
            f"UPDATE tasks SET {sets} WHERE id = ?", (*values, task_id)
        )
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _to_dict(row)


def get_task(task_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return _to_dict(row) if row else None


def delete_task(task_id):
    """删除任务；返回是否真的删掉了一行（False 表示任务本来就不存在）。"""
    with db() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    return cur.rowcount > 0


def get_stats():
    """
    统计信息（针对全部任务，不受筛选条件影响）：
      total / done / active 数量，以及各优先级的任务数量。
    """
    with db() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*)                          AS total,
                   COALESCE(SUM(done = 1), 0)        AS done,
                   COALESCE(SUM(done = 0), 0)        AS active
            FROM tasks
            """
        ).fetchone()
        by_priority = {"high": 0, "medium": 0, "low": 0}
        for r in conn.execute(
            "SELECT priority, COUNT(*) AS n FROM tasks GROUP BY priority"
        ).fetchall():
            by_priority[r["priority"]] = r["n"]

    return {
        "total": row["total"],
        "done": row["done"],
        "active": row["active"],
        "by_priority": by_priority,
    }
