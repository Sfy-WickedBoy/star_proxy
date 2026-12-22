# Vega Video Lite（腾讯云 TokenHub）

[文档首页](../../CLIENT_API.md) · [模型目录](models.md) · [逐模型参考](model-reference.md) · [错误与重试](errors.md)

当前仅开放模型别名 `vega-1.0-lite`，固定映射到腾讯云 TokenHub 模型 `wand-vega-video-1.0-lite`。Pro、Pro Fast、Pro Mini、1.5 Pro 与 Vega-VL 三款模型已停止新请求；历史任务和账单仍保留原归属。

客户端只使用本站业务 Key。TokenHub API Key 由超级管理员在供应商渠道中加密配置，客户不能传入 TokenHub 凭证、上游模型 ID、渠道、站点或 Base URL。

## 创建视频任务

使用 `POST /api/v3/contents/generations/tasks` 并提供 `Idempotency-Key`。支持 4～15 秒整数时长，默认 5 秒；分辨率可选 768P、1080P、2K、4K；比例可选 21:9、16:9、4:3、1:1、3:4、9:16、adaptive。

```bash
curl "$BASE_URL/api/v3/contents/generations/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Idempotency-Key: $IDEMPOTENCY_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "vega-1.0-lite",
    "content": [{"type": "text", "text": "晨光下的海面，镜头缓慢推进"}],
    "duration": 5,
    "ratio": "16:9",
    "resolution": "768P"
  }'
```

也可以在 `content` 中提供 text、image_url、video_url、audio_url 参考素材。各素材使用 TokenHub 定义的 role：图片为 first_frame、last_frame、reference_image；视频为 reference_video；音频为 reference_audio。素材 URL 必须为 HTTP(S)。VOD asset:// 素材、Data URL、generate_audio、seed、水印和未列入 TokenHub 契约的参数会被拒绝。

## 查询任务

创建成功返回本站任务 ID。使用 `GET /api/v3/contents/generations/tasks/{taskId}` 轮询，不要使用 TokenHub 上游任务 ID。上游状态会映射为 queued、running、succeeded、failed。选中的渠道失败时不会自动改投其他渠道。

成功结果中的 `content.video_url` 和 `last_frame_url` 直接使用供应商 HTTPS 地址，不自动保存到 TOS。地址中的域名和签名参数可能可见，有效期由供应商决定。`usage` 中的 Token 来自上游实报。平台单独测量视频输出时长，无法读取时保留结果 URL 和已报告的 Token，时长待核算，不以请求时长替代。

## 已退役的云点播接口

TokenHub 供应商成本不沿用云点播价格。

云点播渠道和 TC3 请求适配已从运行代码中移除。切换前已完成的视频任务仍可读取本地缓存结果；未完成任务的查询和幂等重放返回 HTTP 410 `legacy_vod_retired`，不会访问云点播或转投 TokenHub。旧任务、资源、用量、账单和已配置客户销售价保留，不会删除或重算。`POST /v1/vega/{action}` 素材与活体旧路径同样返回 410。
