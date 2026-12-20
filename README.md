# 任务看板 · Flask + SQLite 示例项目

一个「前端页面 + REST API + SQLite 数据库」的最小完整示例。代码按职责分成三层、带中文注释，适合用来学习 Flask 的基本用法，也可以当作小项目的起步模板。

## 功能

- 添加任务（标题 + 优先级：高 / 中 / 低）
- 勾选完成 / 取消完成、删除任务、一键清除已完成
- 按状态筛选：全部 / 进行中 / 已完成
- 实时统计：完成率环形图、任务数量、优先级分布条形图
- 数据持久化到 SQLite，刷新或重启服务都不丢

## 目录结构

```
task-board/
├── app.py                  # Flask 入口：页面路由 + REST API + 参数校验
├── database.py             # 数据层：SQLite 建表和增删改查
├── requirements.txt        # 依赖（只有 Flask）
├── templates/
│   └── index.html          # 页面结构
├── static/
│   ├── css/style.css       # 样式（颜色集中定义在 :root 变量里）
│   └── js/app.js           # 前端逻辑：调 API、渲染列表和统计
└── tests/
    └── test_api.py         # 接口测试（unittest + Flask test_client）
```

## 快速开始

需要 Python 3.9+。

```bash
cd task-board
pip install -r requirements.txt
python app.py
```

然后打开 <http://127.0.0.1:5000>。

- 数据库文件 `data/tasks.db` 会在首次启动时自动创建。
- 想换端口：`PORT=8000 python app.py`。
- 学习时可以把 `app.py` 末尾的 `debug=False` 改成 `True`，开启热重载和详细报错。

## 接口一览

所有接口的请求和响应都是 JSON；出错时统一返回 `{"error": "原因"}` 加对应状态码。

| 方法 | 路径 | 说明 | 请求体示例 |
| --- | --- | --- | --- |
| GET | `/api/tasks?status=all` | 列表 + 统计。`status` 可选 `all` / `active` / `done` | — |
| POST | `/api/tasks` | 新建任务，成功返回 `201` | `{"title": "写周报", "priority": "high"}` |
| PATCH | `/api/tasks/<id>` | 局部更新，只传要改的字段 | `{"done": true}` |
| DELETE | `/api/tasks/<id>` | 删除任务 | — |

`GET /api/tasks` 的响应结构：

```json
{
  "items": [
    {
      "id": 1,
      "title": "写周报",
      "priority": "high",
      "done": false,
      "created_at": "2026-12-20T04:30:00Z"
    }
  ],
  "stats": {
    "total": 1,
    "done": 0,
    "active": 1,
    "by_priority": { "high": 1, "medium": 0, "low": 0 }
  }
}
```

## 代码导读（建议阅读顺序）

1. **`app.py`** —— 先看每个 `@app.get/post/patch/delete` 路由：它们做的事情很一致——取出参数 → 校验 → 调用数据层 → 返回 JSON。`@app.errorhandler` 则保证 `/api/` 下的错误也返回 JSON。
2. **`database.py`** —— 看 `db()` 这个上下文管理器如何统一处理 `commit / rollback / close`；再看 `update_task` 里「列名走白名单、值走 `?` 占位符」的写法，这是防 SQL 注入的标准做法。
3. **`static/js/app.js`** —— 重点看三个设计：
   - `api()` 统一封装 `fetch` 和错误处理；
   - 每次修改后都重新调用 `refresh()` 拉取最新数据，界面永远和服务端一致；
   - 任务节点用 `createElement` + `textContent` 构建，而不是拼 `innerHTML` 字符串，避免 XSS。
4. **`templates/index.html` 与 `style.css`** —— 结构语义化；样式用 CSS 变量集中管理配色，环形进度图是纯 SVG 实现，不依赖任何图表库和外部资源，离线也能用。

## 运行测试

```bash
python -m unittest discover -s tests -v
```

测试使用 Flask 自带的 `test_client`，不需要启动服务器；数据库指向临时文件，不会影响 `data/tasks.db`。

## 可以继续练习的方向

- 支持编辑任务标题（后端 `PATCH` 接口已经支持传 `title`，只需在前端加交互）
- 给任务加截止日期，并按日期排序
- 用 Flask-Login 加一个简单的用户登录，任务按用户隔离
- 把 SQLite 换成 SQLAlchemy ORM 或 PostgreSQL
- 把测试改用 pytest，并给 `database.py` 补上单元测试
- 给列表加分页或搜索
