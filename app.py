"""
任务看板 —— Flask 示例项目入口

启动方式：
    pip install -r requirements.txt
    python app.py
然后打开 http://127.0.0.1:5000

代码结构：
    app.py         路由 + 参数校验（本文件）
    database.py    SQLite 数据层
    templates/     页面模板
    static/        样式与前端脚本（前端通过 fetch 调用下面的 REST API）

接口一览：
    GET    /api/tasks              列表（?status=all|active|done）+ 统计
    POST   /api/tasks              新建任务        {"title", "priority"}
    PATCH  /api/tasks/<id>         局部更新        {"title"?, "priority"?, "done"?}
    DELETE /api/tasks/<id>         删除任务
"""

import os

from flask import Flask, jsonify, render_template, request

import database as db

app = Flask(__name__)
# 让 jsonify 直接输出中文，而不是 \uXXXX 转义
app.json.ensure_ascii = False


def error(message, status):
    """统一的错误响应格式：{"error": "..."} + 对应的 HTTP 状态码。"""
    return jsonify({"error": message}), status


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    """返回单页应用。页面加载后由 static/js/app.js 调 API 拉取数据。"""
    return render_template("index.html")


# ---------------------------------------------------------------------------
# REST API
# ---------------------------------------------------------------------------

@app.get("/api/tasks")
def api_list_tasks():
    """查询任务列表。查询参数 status 可选 all / active / done。"""
    status = request.args.get("status", "all")
    if status not in ("all", "active", "done"):
        return error("status 只能是 all / active / done", 400)
    return jsonify({
        "items": db.list_tasks(status),
        "stats": db.get_stats(),
    })


@app.post("/api/tasks")
def api_create_task():
    """新建任务。请求体 JSON：{"title": "写周报", "priority": "high"}"""
    data = request.get_json(silent=True) or {}

    title = (data.get("title") or "").strip()
    if not title:
        return error("标题不能为空", 400)
    if len(title) > 100:
        return error("标题最长 100 个字符", 400)

    priority = data.get("priority", "medium")
    if priority not in db.PRIORITIES:
        return error("priority 只能是 high / medium / low", 400)

    task = db.create_task(title, priority)
    return jsonify(task), 201


@app.patch("/api/tasks/<int:task_id>")
def api_update_task(task_id):
    """
    局部更新任务：只传需要修改的字段。
    例如勾选完成：{"done": true}；改优先级：{"priority": "low"}
    """
    data = request.get_json(silent=True) or {}
    fields = {}

    if "title" in data:
        title = (data.get("title") or "").strip()
        if not title:
            return error("标题不能为空", 400)
        if len(title) > 100:
            return error("标题最长 100 个字符", 400)
        fields["title"] = title

    if "priority" in data:
        if data["priority"] not in db.PRIORITIES:
            return error("priority 只能是 high / medium / low", 400)
        fields["priority"] = data["priority"]

    if "done" in data:
        if not isinstance(data["done"], bool):
            return error("done 必须是布尔值 true / false", 400)
        fields["done"] = data["done"]

    if not fields:
        return error("没有可更新的字段", 400)

    task = db.update_task(task_id, **fields)
    if task is None:
        return error("任务不存在", 404)
    return jsonify(task)


@app.delete("/api/tasks/<int:task_id>")
def api_delete_task(task_id):
    """删除任务。"""
    if not db.delete_task(task_id):
        return error("任务不存在", 404)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# 错误处理：/api/ 开头的路径出错时也返回 JSON，方便前端统一处理
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def handle_404(err):
    if request.path.startswith("/api/"):
        return error("接口不存在", 404)
    return err


@app.errorhandler(405)
def handle_405(err):
    if request.path.startswith("/api/"):
        return error("请求方法不被允许", 405)
    return err


# 启动时确保表已建好（用 `flask run` 启动时也会走到这里）
db.init_db()

if __name__ == "__main__":
    # 学习时可以把下面改为 debug=True 开启热重载和详细报错
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
