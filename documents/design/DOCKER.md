# 智能客服或校园事务问答系统 V4

请先按[使用说明](../../README.md)配置环境。以下命令均在仓库的 implementation 目录中执行。

双击 start-v4.cmd 或执行以下命令。首次构建需要联网。init 完成数据库升级和知识导入后正常退出。

~~~cmd
docker compose up -d --build --wait
docker compose ps -a
~~~

首次启动执行以下命令创建管理员。访问 http://127.0.0.1:8089 。V4 使用独立数据卷，V3 账号和业务记录不自动带入。双击 stop-v4.cmd 停止服务并保留数据。

~~~cmd
docker compose exec identity python -m app.scripts.create_admin
~~~

## 请求分发

浏览器只访问 Web 容器。Nginx 按路径转发到独立的 Uvicorn 进程，保留 Cookie 和 CSRF 请求头。

| 服务 | /api 下的路径 | 职责 |
| --- | --- | --- |
| identity | auth、admin/users | 身份、会话、角色 |
| knowledge | knowledge、admin/knowledge | 知识读取、上传与审核 |
| qa | conversations、answers | 历史、检索问答与反馈 |
| tickets | tickets、staff/tickets | 摘要、转人工、分派与回复 |

四个服务共用镜像、MySQL 数据模型和授权代码，各自持有连接池。会话在数据库中共享，业务端点分别执行鉴权。索引和记忆压缩由独立 Worker 处理。服务可以单独重启，MySQL 故障仍会影响所有服务。app.main 保留给原有开发与测试使用。

## 验证

通过 /api/health/identity、/api/health/knowledge、/api/health/qa、/api/health/tickets 查看各组件和数据库状态。兼容入口 /api/health 和 /api/docs 对应身份服务。健康检查不验证模型可用性。

~~~cmd
docker compose logs --tail 50 init qa worker
docker compose stop qa
curl http://127.0.0.1:8089/api/health/tickets
docker compose start qa
~~~

## 后端测试环境

在独立 MySQL 测试实例上配置专用测试账户，允许其创建、使用和删除以 `ics_test_` 开头的临时数据库。以下命令从仓库根目录执行，假定已启用 Python 3.11 虚拟环境。按实际测试环境替换示例账号、密码和端口。

~~~cmd
cd implementation\backend
python -m pip install -r requirements.txt -c requirements.lock
set "TEST_MYSQL_URL=mysql+pymysql://test_user:test_password@127.0.0.1:3307"
python -m pytest -q
set "TEST_MYSQL_URL="
~~~

测试连接仅指定服务器，不接受库名或查询参数。每次测试会话自动创建临时库并执行 Alembic 升级，每个集成用例开始前会清空该临时库的业务表。服务测试会在本机启动四个临时进程。身份模块独立测试默认使用 SQLite。

Docker 构建使用 `requirements.lock` 约束 Python 依赖。脱离 Compose 直接运行后端时，须将模型配置注入进程环境，例如在后端目录执行 `python -m uvicorn app.qa_api:app --env-file .env`。配置样例见 `implementation/backend/.env.example`。
