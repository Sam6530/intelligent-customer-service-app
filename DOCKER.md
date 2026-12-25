# 智能客服或校园事务问答系统 V4

启动 Docker Desktop，使用 Linux 容器。D 盘交付目录已准备独立的 .env 和知识索引。使用在线模型时，在 .env 填写 DEEPSEEK_API_KEY 或在当前终端设置同名变量。不要提交密钥。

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

implementation/backend/tests/test_v4_services.py 校验路由并启动四个进程。测试会清空业务表，仅可连接独立测试库。
