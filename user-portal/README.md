# 瑞池创作空间 · 客户工具

独立的 React / Vite 客户端，面向已取得业务 Key 的开发者和创作者。使用 `vap_live_...` 登录后，可以管理项目素材、生成视频、测试模型和查询任务。项目和 Key 由[管理控制台](../README.md#接入第一个企业客户)或[个人工作台](../toc-portal/README.md)管理。

来源地址按浏览器实际出口 IP 判断。密钥到期、停用或轮换后需更换有效密钥。勾选「在当前标签页保持登录」会将业务 Key 临时保存在该标签页的 `sessionStorage` 中，共用设备请勿勾选，使用后主动退出。

## 素材库与视频生成

| [项目素材库](../docs/screenshots/studio-assets.jpg) | [视频生成](../docs/screenshots/studio-create.jpg) |
|---|---|
| [![素材分组、本地上传和 URL 登记](../docs/screenshots/studio-assets.jpg)](../docs/screenshots/studio-assets.jpg) | [![选择参考素材、输入提示词并设置视频参数](../docs/screenshots/studio-create.jpg)](../docs/screenshots/studio-create.jpg) |

1. 在「素材库」创建或选择分组。本地文件由工具完成存储中转和素材登记。已有公网地址时，可选择「通过 URL」并指定图片、视频或音频类型。
2. 等待素材状态变为「可用」。在「视频生成」中可直接输入提示词，也可选择参考素材，在描述中输入 `@` 引用对应素材。
3. 选择器最多容纳 9 个参考素材，其中视频、音频各最多 3 个。视频和音频参考仅适用于支持它们的 Seedance 2.x 模型。实际限制还取决于接口、模型和账户。个人 Key 最多使用 4 张图片参考，不支持视频和音频参考或 Draft。详见[视频参数](../backend/docs/client-api/videos.md)和[个人请求限制](../backend/docs/client-api/toc-workspace.md#模型调用预占与结算)。
4. 核对模型、比例、分辨率、时长和生成数量后提交。通过「任务记录」查询状态、取消可取消的任务、预览或下载结果。结果 URL 可能过期，请及时保存。重新生成会提交新请求。

## 模型测试

工具使用当前业务 Key 读取 `/v1/models` 和 `/v1/pricing`。选择模型时可以查看项目当月人民币税前单价和分档规则。未配置的价格和读取失败会分别提示。搜索与切换模型不发起推理调用，点击“发送真实测试”会产生实际用量。

- 文本模型按支持情况提供流式 Chat、普通 Chat 和 Responses。支持流式时默认使用流式 Chat，可手动停止。翻译模型通过 Responses 提交目标语种。
- 图片和视频模型按能力显示参考图输入。视频任务使用 `/api/v3/contents/generations/tasks` 异步接口。媒体 URL 按服务端约定临时预览或播放。
- 按模型能力还可测试向量、语音合成、录音识别和音频生成。录音识别需要可公开访问的 HTTPS 音频 URL。
- 筛选隐藏当前模型或刷新后该模型不再可用时，需确认选择后再发送。测试结果会显示模型、请求方式、用量和可复制的请求 ID。用量尚未确认时显示待核算。
- 门户不会在模型测试中展示或额外持久化完整 Key。

## 视频与素材记录

任务索引按 Key 保存在当前浏览器的 `localStorage`，可包含提示词、素材引用、生成参数和结果链接。任务状态和权限由中转站实时校验。清空页面任务记录不会取消上游任务或删除结果文件。

素材组和素材列表在当前标签页缓存 10 分钟，页面会先显示缓存内容，再在后台同步最新数据。创建、修改、删除或上传素材后，对应缓存会自动失效。

## 本机模拟测试

在仓库根目录运行 `npm run local` 后，用本机工作台新建的密钥登录 [本机测试工具](http://127.0.0.1:3818/lab/)。该入口仅提供模拟 Chat 和流式 Chat，使用 `glm-5.2` 可核对[模拟测试结果](../docs/screenshots/model-test.jpg)、账户余额和用量。模拟入口随本地程序启动，正式构建仍使用配置的业务 API 服务并按真实调用计量。

## 本地启动

```powershell
cd user-portal
if (-not (Test-Path -LiteralPath .env.local)) { Copy-Item -LiteralPath .env.example -Destination .env.local }
npm ci
npm run dev -- --host 127.0.0.1
```

打开 [本地客户工具](http://127.0.0.1:3002/)。后端示例配置中的 `CORS_ORIGINS` 需加入 `http://127.0.0.1:3002`。独立启动时请确认 `VITE_API_BASE_URL` 的目标地址，点击「发送真实测试」会调用该服务。

## 生产配置

```dotenv
VITE_API_BASE_URL=https://api.example.com
```

执行 `npm run build` 后，将 `dist/` 部署到任意静态站点服务。API 服务器的 `CORS_ORIGINS` 必须包含用户门户域名。
