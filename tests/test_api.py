"""
接口测试：使用 Flask 自带的 test_client，不需要真的启动服务器。

运行方式（在项目根目录执行）：
    python -m unittest discover -s tests -v

关键技巧：
    在 import app 之前设置环境变量 TASKS_DB 指向临时文件，
    这样测试不会碰到真实数据 data/tasks.db。
"""

import os
import sys
import tempfile
import unittest

# 让 Python 能找到项目根目录下的 app.py / database.py
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# 必须在 import database 之前设置：database 在导入时读取该环境变量
TEST_DIR = tempfile.mkdtemp(prefix="task-board-test-")
os.environ["TASKS_DB"] = os.path.join(TEST_DIR, "tasks_test.db")

import app as app_module  # noqa: E402
import database  # noqa: E402


class TaskApiTestCase(unittest.TestCase):

    def setUp(self):
        """每个测试开始前：清空数据库并重建表，准备一个干净的 client。"""
        if os.path.exists(database.DB_PATH):
            os.remove(database.DB_PATH)
        database.init_db()
        self.client = app_module.app.test_client()

    # ---------- 小工具 ----------

    def create(self, title="写周报", priority="medium"):
        return self.client.post("/api/tasks", json={"title": title, "priority": priority})

    # ---------- 测试用例 ----------

    def test_index_page(self):
        """首页能正常打开。"""
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("任务看板", res.get_data(as_text=True))

    def test_empty_list(self):
        """初始状态：列表为空，统计全为 0。"""
        res = self.client.get("/api/tasks")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["items"], [])
        self.assertEqual(data["stats"]["total"], 0)
        self.assertEqual(data["stats"]["by_priority"], {"high": 0, "medium": 0, "low": 0})

    def test_create_task(self):
        """新建任务返回 201 和完整字段；标题首尾空格会被去掉。"""
        res = self.create(title="  写周报  ", priority="high")
        self.assertEqual(res.status_code, 201)
        task = res.get_json()
        self.assertEqual(task["title"], "写周报")
        self.assertEqual(task["priority"], "high")
        self.assertIs(task["done"], False)
        self.assertIn("created_at", task)

    def test_create_validation(self):
        """参数校验：空标题、超长标题、非法优先级都应返回 400。"""
        self.assertEqual(self.client.post("/api/tasks", json={"title": "   "}).status_code, 400)
        self.assertEqual(self.client.post("/api/tasks", json={}).status_code, 400)
        self.assertEqual(self.client.post("/api/tasks", json={"title": "x" * 101}).status_code, 400)
        self.assertEqual(self.create(priority="urgent").status_code, 400)

        # 错误响应统一带 error 字段，方便前端展示
        self.assertIn("error", self.create(title="").get_json())

    def test_update_task(self):
        """局部更新：只改传入的字段，其他字段保持不变。"""
        task_id = self.create().get_json()["id"]

        res = self.client.patch(f"/api/tasks/{task_id}", json={"done": True})
        self.assertEqual(res.status_code, 200)
        task = res.get_json()
        self.assertIs(task["done"], True)
        self.assertEqual(task["priority"], "medium")  # 没传的字段不变

        res = self.client.patch(f"/api/tasks/{task_id}", json={"priority": "low"})
        self.assertEqual(res.get_json()["priority"], "low")

        # 非法取值 / 空更新 / 不存在的任务
        self.assertEqual(self.client.patch(f"/api/tasks/{task_id}", json={"done": "yes"}).status_code, 400)
        self.assertEqual(self.client.patch(f"/api/tasks/{task_id}", json={}).status_code, 400)
        self.assertEqual(self.client.patch("/api/tasks/99999", json={"done": True}).status_code, 404)

    def test_filter_by_status(self):
        """按状态筛选：all / active / done，非法值返回 400。"""
        self.create(title="任务A")
        task_b = self.create(title="任务B").get_json()
        self.create(title="任务C")
        self.client.patch(f"/api/tasks/{task_b['id']}", json={"done": True})

        all_items = self.client.get("/api/tasks").get_json()["items"]
        active = self.client.get("/api/tasks?status=active").get_json()["items"]
        done = self.client.get("/api/tasks?status=done").get_json()["items"]

        self.assertEqual(len(all_items), 3)
        # 同为未完成、同优先级时按 id 倒序，所以 C 排在 A 前面
        self.assertEqual([t["title"] for t in active], ["任务C", "任务A"])
        self.assertEqual([t["title"] for t in done], ["任务B"])

        self.assertEqual(self.client.get("/api/tasks?status=xxx").status_code, 400)

    def test_sorting(self):
        """排序：未完成在前；同组内高优先级在前。"""
        self.create(title="低", priority="low")
        self.create(title="高", priority="high")
        done = self.create(title="已完成高", priority="high").get_json()
        self.client.patch(f"/api/tasks/{done['id']}", json={"done": True})

        titles = [t["title"] for t in self.client.get("/api/tasks").get_json()["items"]]
        self.assertEqual(titles, ["高", "低", "已完成高"])

    def test_stats(self):
        """统计信息不受筛选参数影响，始终反映全部任务。"""
        self.create(title="A", priority="high")
        self.create(title="B", priority="high")
        b = self.create(title="C", priority="low").get_json()
        self.client.patch(f"/api/tasks/{b['id']}", json={"done": True})

        stats = self.client.get("/api/tasks?status=active").get_json()["stats"]
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["done"], 1)
        self.assertEqual(stats["active"], 2)
        self.assertEqual(stats["by_priority"], {"high": 2, "medium": 0, "low": 1})

    def test_delete_and_missing(self):
        """删除任务；重复删除不存在的任务返回 404。"""
        task_id = self.create().get_json()["id"]

        res = self.client.delete(f"/api/tasks/{task_id}")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"ok": True})
        self.assertEqual(self.client.delete(f"/api/tasks/{task_id}").status_code, 404)
        self.assertEqual(self.client.get("/api/tasks").get_json()["items"], [])

    def test_unknown_api_returns_json(self):
        """不存在的 /api/ 路径返回 JSON 格式的 404，而不是 HTML 错误页。"""
        res = self.client.get("/api/not-exist")
        self.assertEqual(res.status_code, 404)
        self.assertIn("error", res.get_json())


if __name__ == "__main__":
    unittest.main()
