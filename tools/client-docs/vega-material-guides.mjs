// The Tencent VOD material API is retired. Keep a single migration notice page.
export const vegaMaterialOperations = [];
export const vegaMaterialIntro = '腾讯云点播素材与活体接口已退役，所有 /v1/vega/{action} 请求返回 HTTP 410 legacy_vod_retired。';
export const vegaMaterialReference = `# Vega 素材与活体接口（已退役）

[文档首页](../../CLIENT_API.md) · [Vega 图片](vega-image-vl.md) · [鉴权](basics.md) · [错误与重试](errors.md)

腾讯云点播素材登记、素材组和真人活体接口已从本项目移除。经业务 Key 鉴权后，旧路径 \`POST /v1/vega/{action}\` 返回 HTTP 410，错误码为 \`legacy_vod_retired\`；不会调用腾讯云点播或 TokenHub。

旧未完成任务不再查询。素材资源记录、任务记录、用量和账单保留在原数据库中；已完成任务结果继续从本地记录读取。新素材请使用本项目当前支持的素材接口，并向模型渠道提交 HTTP(S) URL。
`;
export function vegaMaterialSection() { return vegaMaterialIntro; }
