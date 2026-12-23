# Vega-Image（腾讯云 TokenHub）

请求体顶层必填 [`safety_identifier`](basics.md#模型用户标识)。请将示例值替换为当前用户的固定脱敏 ID。

[文档首页](../../CLIENT_API.md) · [模型目录](models.md) · [逐模型示例](model-reference.md)

当前开放 Vega-Image Lite、Flash、Pro 三个别名：`vega-image-1.0-lite`、`vega-image-1.0-flash`、`vega-image-1.0-pro`，分别固定映射至 TokenHub 的 `wand-vega-image-lite`、`wand-vega-image-flash`、`wand-vega-image-pro`。Vega-VL Lite、Flash、Pro 已停止新请求，历史任务与用量仍保留。

## 异步生图

使用 `POST /v1/images/tasks` 创建并保存本站返回的任务 ID；必须提供 `Idempotency-Key`。图片任务通过 `GET /v1/images/tasks/{taskId}` 查询。同步兼容接口 `POST /v1/images/generations` 会等待同一个异步任务完成。

```bash
curl "$BASE_URL/v1/images/tasks" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Idempotency-Key: $IDEMPOTENCY_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "vega-image-1.0-lite",
    "safety_identifier": "userid-7f2a94bc51e8",
    "prompt": "白色背景上的蓝色陶瓷杯",
    "size": "1024x1024"
  }'
```

提示词必填，最多 8192 字符；可选参考图片为 HTTP(S) URL，最多 10 张，不接受 Data URL。size 使用宽x高像素值；本站的 1K、2K、4K 和比例预设会转换成 TokenHub 所需的像素尺寸。TokenHub 的该接口只支持单张输出；不支持 stream、watermark 或未列出的请求字段。

终态图片 `url` 直接使用供应商 HTTPS 地址，域名和签名参数可能可见，有效期由供应商决定。本系统不自动保存图片到 TOS。异步成功响应的 `result.usage` 与同步响应的 `usage` 均返回上游实报的 Token 和平台确认的图片数。上游只提供 `total_tokens` 时，输入和输出 Token 均省略。

## 渠道和历史记录

已配置的客户销售价保留。TokenHub 供应商成本不使用云点播价格。

TokenHub API Key 由超级管理员在供应商渠道中加密配置；客户只传本站业务 Key。云点播 SecretId、SecretKey、SubAppId 和站点设置不会被当作 TokenHub 凭证。切换前已完成的图片任务可读本地缓存；未完成任务的查询和幂等重放返回 HTTP 410 `legacy_vod_retired`，不会调用云点播或转投 TokenHub。任务、资源、用量和账单历史保留。
