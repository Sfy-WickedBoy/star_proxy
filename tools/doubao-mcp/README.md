# 豆包工作本地连接器与模拟服务

在 Windows 项目根目录运行以下命令，需要 uv 和 Python 3.11 或更高版本。首次运行时 uv 可能需要下载脚本依赖。两个脚本仅绑定本机回环地址，无需项目配置文件或本地价目表。

| 使用方式 | 连接地址 | 认证与费用 |
| --- | --- | --- |
| 本地模拟 | `http://127.0.0.1:18765/mcp` | 只接受公开演示标记，返回固定模拟数据，不计费。 |
| Windows 本地连接器 | `http://127.0.0.1:18766/mcp` | 使用本人的业务 Key。付费操作会弹出本机确认框，需要交互式桌面。 |
| [远程 HTTPS 服务](https://api.richbest.cn/workspace/app/?view=mcp) | `https://api.richbest.cn/mcp` | 使用 OAuth 或工作台签发的 MCP 专用凭证。按授权范围开放工具。 |

只在能访问本机回环地址的客户端中使用本地模式。每个 Windows 用户单独运行一个实例。建议本地和远程服务分别使用独立的业务 Key，避免出口 IP 冲突。

## 启动本地连接器

```powershell
uv run --no-env-file tools/doubao-mcp/doubao_catalog.py
```

在豆包工作中选择 HTTP，地址填 `http://127.0.0.1:18766/mcp`。在连接器设置中配置 Authorization 请求头，值为 Bearer、空格和本人的业务 Key。不要把 Key 填进对话、命令行、项目名或模型参数。服务使用固定的星辰 API 地址并忽略环境代理。上线前须核对出口 IP，首次成功认证可能绑定 Key 的出口地址。

## 查询与生成

- `list_models` 支持 available、public 和 combined。统计时传 summary_only=true。公开目录不包含视频。参考价格只采用公开目录有来源月份的记录，缺价不代表免费。
- `recommend_models` 按当前授权和能力筛选。编号仅对应本轮结果，用原始 ID 调用 `get_model_details`。
- `generate_image` 与 `generate_video` 先询价，用户同意后在 5 分钟内附原报价 ID 和原参数确认。本地图片工具支持 `doubao-seedream-4.0` 和 `doubao-seedream-5.0-pro` 单张出图。视频须企业签署责任书并获批。视频任务用 `get_task` 查询，使用 `cancel_task` 前核对任务 ID。媒体链接可能过期。
- `chat_model` 的 messages 是 role 和 content 组成的文本消息列表。默认只查价，用户同意后才传 confirm=true。普通文本按模型能力使用 Chat 或 Responses，专用翻译模型要求一条用户消息及 target_language。模型未下发销售价时费用未知。最终以平台实际结算为准。
- 本机弹框确认后才提交生成请求。超时或结果不明时，先核对工作台记录，不要重新发起。每个本机用户的脱敏标识保存在 `%LOCALAPPDATA%\star-proxy\mcp-user`，请勿多人共用同一 Windows 账户。

## 客户工作台

当前线上版本通过远程 MCP 的独立授权提供财务直读。Windows 版使用业务 Key，未开通独立财务接口时会提供工作台链接。用本人已登录的客户浏览器打开，服务器会重新核对权限。企业链接需提供 `project_name`，个人用户省略。链接含 Key ID 和筛选条件，请勿公开分享。

- `get_account_status` 核对 Key、视频授权、模型数量和计费开关。余额为空表示未提供。
- `get_usage` 接受 `today`、`7d`、`30d` 或 `YYYY-MM`，日期按北京时间计算。若返回 `customer_login_required`，请在工作台查看。只有 `status=ok` 表示已读取。
- `export_bill` 接受 `YYYY-MM`，默认提供当前 Key 的逐笔 CSV 下载链接。若服务端另行授权直接下载，用户在 Windows 弹窗确认后才会保存至本人的 Downloads 文件夹。只向客户端返回文件名。

## 离线回归

```powershell
uv run --no-env-file tools/doubao-mcp/check_doubao_catalog.py
uv run --no-env-file tools/doubao-mcp/doubao_mcp_demo.py --self-test
```

第一个命令用 MockTransport 覆盖 11 个工具，第二个命令在独立临时端口验证握手、图片、视频任务和分段下载后自动退出。两者都不需要真实 Key，也不发送推理请求。依赖已缓存时可在 `uv run` 后加 `--offline`。

## 模拟演示

运行 `uv run --no-env-file tools/doubao-mcp/doubao_mcp_demo.py` 启动模拟服务。使用固定测试标记 `Authorization: Bearer demo-only`，不要传入真实凭证。在另一个终端运行 `uv run --no-env-file tools/doubao-mcp/doubao_mcp_demo.py --check` 可检查已启动的服务。按 Ctrl+C 停止模拟服务，临时媒体文件随之删除。
