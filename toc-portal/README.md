# 星辰模型开放平台 · ToC 客户端

生产首页位于 `/workspace/`，公开模型广场位于 `/workspace/models/`，文档位于 `/workspace/docs/`。登录和工作台使用 `/workspace/app/`。验证与重置链接分别使用 `/workspace/verify-email`、`/workspace/reset-password`。

[公开首页](../docs/screenshots/workspace-home.jpg) · [模型广场](../docs/screenshots/workspace-models.jpg) · [模型对比](../docs/screenshots/model-comparison.jpg) · [快速接入](../docs/screenshots/workspace-quickstart.jpg) · [API Keys](../docs/screenshots/workspace-keys.jpg) · [额度与用量](../docs/screenshots/workspace-usage.jpg)

## 在工作台选择模型

- 公开和登录后的模型广场默认展示前 20 个匹配结果。超过 20 个时，在目录底部点击「展开全部」可查看余下模型，也可以收起。搜索和筛选覆盖完整目录，条件变化后重新展示前 20 个。切换卡片和列表、从详情返回时保留展开状态。
- 模型广场可按类型、厂商、能力和是否已定价筛选。搜索框支持用空格分隔多个关键词。卡片和列表显示主要计价项及其单位，完整阶梯价、缓存价和单次限制见模型详情。
- 游客和登录用户都可以勾选 2 至 3 个模型，对比价格、能力和单次限制。切换筛选条件时已选项会保留。浏览器返回目录时会恢复筛选、视图和滚动位置。刷新页面后需要重新选择对比项。
- 平台目录包含尚未定价的模型。实际可用模型以业务 Key 请求 `GET /v1/models` 的结果为准。详情和“快速接入”页提供 Python 和 cURL 示例，复制示例不会发起推理请求。
- 国内 Seedance 视频示例默认由服务端按账号或业务组自动补齐标识。项目要求必填或需要区分多名抽卡师时，选择“按用户传入”，在自己的服务端用当前用户的固定脱敏 ID 替换 `<MASKED_USER_ID>`。工作台不采集这个值。补填、限流和错误处理见[视频用户标识说明](../backend/docs/client-api/videos.md#视频用户标识)。
- 公开目录未提供价格或请求限制时，模型详情继续只展示查询示例。国内 Seedance 详情提供 `/workspace/docs/#video-safety` 入口，可免登录切换说明并复制字段片段，不会发送视频请求或修改项目设置。
- 从模型详情或 API Key 列表点击“查看用量”，可直接打开相应记录。筛选日期按 UTC 计算，记录时间按本地时区显示。服务端默认返回最近 100 条，搜索请求 ID 或任务 ID 只作用于本次返回的结果。如需更早的记录，可缩小日期范围。
- 用量查询只传递 Key 的内部标识。完整密钥不会写入地址栏、示例、浏览器历史或筛选条件。

## 本地启动

在仓库根目录运行 `npm run local` 可保留本机模拟账号和用量。运行 `npm run demo` 会使用临时库，退出后清除当次数据。详见[本地试用](../README.md#快速开始)。单独开发工作台时，需要 Node.js 20.19+ 或 22.12+。开发服务器监听 `127.0.0.1:3003`，将 `/api/public/*`、`/api/customer/*` 和 `/v1/*` 代理到本地 FastAPI `127.0.0.1:8000`。

1. 按 [后端配置](../backend/DEPLOYMENT.md) 启动服务。配置专用项目、本地同源地址和 Cookie。在超级管理员「登录与注册」打开账号密码，或设置 `TOC_USERNAME_ENABLED=true`，即可在未购买外部服务时验证注册和登录。根目录的本机模拟模式也启用用户名和密码。
2. 安装并启动工作台：

   ```bash
   cd toc-portal
   npm ci
   npm run dev
   ```

3. 打开 <http://127.0.0.1:3003/> 查看开发首页。可进入 [游客模型广场](http://127.0.0.1:3003/workspace/models/)、[个人工作台](http://127.0.0.1:3003/workspace/app/) 和 [开发文档](http://127.0.0.1:3003/workspace/docs/)。登录方式未配置时，保留游客入口。
4. 首次使用新手机号或微信登录会创建零余额账户。普通管理员在「计费账单 → ToC 额度」发放余额，同一账户的多把 Key 共用余额。创建或轮换密钥时请立即安全保存。IP 白名单与到期时间在密钥设置中维护。账号安全页可按时间翻阅本人的登录、绑定和密钥事件。

注册页面按后台配置展示用户名、邮箱和短信注册，微信入口位于表单下方。已有用户名或邮箱的用户可在账号安全页绑定手机号或微信。微信图标采用[微信官网](https://weixin.qq.com/)导航栏的白色双气泡标识，仅用作登录品牌标识。微信登录需要 HTTPS、登记站点和服务端验票，回调为同源 `/workspace/wechat`。本地网络测试使用模拟传输，具体开通步骤见[操作指南](../docs/个人工作台登录开通指南.md)。

## 检查

```bash
npm test
```

该命令运行 ESLint、Vitest、TypeScript 检查和 Vite 生产构建。测试使用模拟响应，不调用真实火山服务、TOS、邮件服务器或线上接口。

## 生产路径

`npm run build` 使用 `/workspace/` 作为 Vite base，预渲染三个公开页面并生成站点地图。构建时设置 `TOC_SITE_ORIGIN` 为 HTTPS 站点根地址，默认 `https://api.richbest.cn`。Compose 从 `PUBLIC_BASE_URL` 注入。`dist/app/index.html` 是带 `noindex` 的私有页面外壳，部署时须配套使用 [静态站点配置](../deploy/volcengine/toc-workspace-nginx.conf)，避免公开首页覆盖工作台。真实价格和模型能力来自服务端，公开目录不会携带登录凭据。
