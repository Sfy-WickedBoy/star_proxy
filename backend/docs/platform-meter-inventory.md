# 模型计量盘点（实现清单）

基于内置目录和停用/移除集合静态生成；数据库中的实际启用状态、项目权限、渠道能力及管理员价目需要运行时另行核对。代码已接入平台侧本地计量、用量记录、销售价草稿、目录就绪校验和按账期切换流程。平台计量按本地规则计算，不读取供应商 usage 作为客户计费来源。

已对默认本地 SQLite 中 `model_catalog.enabled=1` 的别名执行只读核对：共 47 项，均在下表中。客户实际可用的集合还受项目权限和渠道能力约束；其他部署中的历史或新增目录项需在启用新计量前重新核对。

文本计量候选：平台统一使用 `tiktoken==0.14.0` 与 `o200k_base` 词表，词表 SHA-256 为 `446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d`，规范化规则 `text-v2`（每段最多 1024 个 Unicode 码点，独立计数求和）；词表须随部署提供且校验，实际字段序列化完成后方可启用。各别名使用同一平台计量定义，不宣称其为模型原生 tokenizer。词表及哈希来源：[tiktoken 官方实现](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py)。

带文本提示的图片、视频和音频操作也使用该 tokenizer 记录文本 Token；对应销售价目是否使用该指标由平台规则明确配置，不能将媒体数或时长伪装成 Token。

| 规则版本 | 已定义的指标与计算 | 销售价维度 |
| --- | --- | --- |
| `text-v2` | 规范化请求和公开输出的 `input_tokens`、`output_tokens`；图片项另记 `image` | Token 的输入/输出；图片的 `input` |
| `embedding-v1` | 输入文本的 `input_tokens`；图片项数、输入视频实际秒数；`output_tokens` 固定为零 | Token 的输入、`image:input`、`video_second:input` |
| `image-v1` | 提示文本 Token、有效输入图片数及成功输出图片数 | `image:input`、`image:output`，输出按模型配置的尺寸和质量分档 |
| `video-v1` | 提示文本 Token、输入图片项数、本地测得的输入音频和输入/输出视频秒数 | `image:input`、`audio_second:input`、`video_second:input`、`video_second:output`；视频按输出分辨率和是否含输入视频分档 |
| `tts-v1` | 规范化输入文本字符数和文本 Token | `characters` |
| `asr-v1` | 本地测得输入音频秒数 | `audio_second:input` |
| `audio-v1` | 文本提示 Token 和本地测得的输出音频秒数 | `audio_second:output` |

以上为新平台规则的计量维度定义；历史销售价格沿用历史口径，新单位价格须由管理员配置。各维度是否收费以生效价目为准，未配置价格不能当作零元。

普通管理员可以在计费页面为计划生效账期保存平台价目草稿；草稿单独保存，填写 `0` 表示明确免费，留空表示未配置。保存时需验证当前管理员密码并记录审计。草稿不会改变现有销售价；正式切换前须通过当前全部启用模型/操作的计量规则与价目完整性检查，并从下一个完整账期生效。视频草稿对目录中明确列出的分辨率保留输出档位和视频输入类型。切点之前按旧计费规则归集，切点后平台计量记录成为客户销售账单唯一来源。

| 模型别名 | 操作及响应 | 平台计量与销售维度 | 规则版本 |
| --- | --- | --- | --- |
| `deepseek-v4-pro` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `coze-2.2-turbo` | Chat JSON / SSE、Responses JSON / SSE | 文本输入/输出 Token，图片输入按图片数配置 | `text-v2` |
| `deepseek-v4.1-flash` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `dola-seedream-5.0-flash` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `dola-seedream-5.0-lite` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `dola-seedream-5.0-pro` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `doubao-embedding-vision` | Embeddings JSON / 多模态 Embeddings JSON | 文本输入 Token；图片数/视频输入秒数按平台价目配置 | `embedding-v1` |
| `doubao-seed-2.0-code` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-2.0-lite` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-2.0-mini` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-2.0-pro` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-2.1-pro` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-2.1-turbo` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-audio-1.0` | 音频生成 JSON | 本地测量输出音频秒数 | `audio-v1` |
| `doubao-seed-character` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-evolving` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-translation` | Responses JSON | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `doubao-seed-tts-2.0` | 语音合成二进制 | 规范化输入字符数 | `tts-v1` |
| `doubao-seedance-1.0-pro` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `doubao-seedance-1.0-pro-fast` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `doubao-seedance-2.0` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `doubao-seedance-2.0-fast` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `doubao-seedance-2.0-mini` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `doubao-seedance-2.5` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `doubao-seedasr-2.0` | 录音识别异步任务 JSON | 本地测量输入音频秒数 | `asr-v1` |
| `doubao-seedream-4.0` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `doubao-seedream-4.5` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `doubao-seedream-5.0` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `doubao-seedream-5.0-lite` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `doubao-seedream-5.0-pro` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `dreamina-seedance-2.0` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `dreamina-seedance-2.0-fast` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `dreamina-seedance-2.0-mini` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `dreamina-seedance-2.5` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `glm-5.2` | Chat JSON / SSE；Responses JSON / SSE | 文本输入/输出 Token；多模态输入另按图片数/媒体时长配置 | `text-v2` |
| `gpt-image-2` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `gpt-image-2.5-flare` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `gpt-image-2.5-sunburst` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `minimax-h3` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `vega-1.0-lite` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `vega-image-1.0-flash` | 同步图片 JSON / 异步图片任务 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `vega-image-1.0-lite` | 同步图片 JSON / 异步图片任务 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `vega-image-1.0-pro` | 同步图片 JSON / 异步图片任务 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `wan3.0-video` | 视频异步创建/查询 JSON | 实际输出秒数；有输入视频时为输入秒数；分辨率及输入类型按模型价目配置 | `video-v1` |
| `claude-fable-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-fable-5-1` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-fable-5-2` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-haiku-4-5-20251001` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-haiku-5-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-opus-4-5-20251101` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-opus-4-6` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-opus-4-7` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-opus-4-8` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-opus-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-opus-5-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-sonnet-4-5-20250929` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-sonnet-4-6` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-sonnet-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `claude-sonnet-5-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `deepseek-chat` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `deepseek-reasoner` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `deepseek-v4-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `doubao-1-5-pro-32k` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `doubao-seed-1-6` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `doubao-seed-1-8` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `doubao-seed-2-0-lite` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `doubao-seed-2-0-mini` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `doubao-seed-2-0-pro` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `doubao-seedance-2-0` | 视频异步创建/查询 JSON | 提示文本 Token、输入图片项数和本地测得的实际视频秒数；维度按模型价目配置 | `video-v1` |
| `doubao-seedream-4-0` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `ernie-5.1` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `ernie-x1-32k` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-2.5-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-2.5-flash-lite` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-2.5-pro` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3.1-flash-lite` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3.1-pro-preview` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3.5-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3.5-flash-lite` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3.6-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3.7-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3.8-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-3-pro-image-preview` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-4-argon` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-4-carbon` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gemini-embedding-001` | Embeddings JSON | 文本输入 Token；图片数/视频输入秒数按平台价目配置 | `embedding-v1` |
| `glm-4.5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-4.5-air` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-4.5v` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-4.6` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-4.6v` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-4.7` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-4.7-flashx` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-5.1` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-5-turbo` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `glm-5v-turbo` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-4.1` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-4.1-mini` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-4o` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-4o-mini` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-4o-mini-tts` | 语音合成二进制 | 规范化输入字符数和文本 Token；销售维度按 characters 配置 | `tts-v1` |
| `gpt-4o-transcribe` | 录音识别异步任务 JSON | 本地测量输入音频秒数；无法测量时进入待核算 | `asr-v1` |
| `gpt-5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.1` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.2` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.2-pro` | Responses JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.3-codex` | Responses JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.4` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.4-mini` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.4-nano` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.4-pro` | Responses JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.5-pro` | Responses JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.6-luna` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.6-sol` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5.6-terra` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5-mini` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5-nano` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-5-pro` | Responses JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-6.1-sol` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-6-astra` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `gpt-image-1.5` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `gpt-image-1-mini` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `grok-4` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-4.20-0309-non-reasoning` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-4.20-0309-reasoning` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-4.3` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-4.5` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-4.6` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-4.7` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-code-fast-1` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `grok-imagine-image` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `o3` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen3.7-max` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen3.7-plus` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen3.8-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen3.8-max` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen3-coder-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen3-vl-plus` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen-flash` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen-image-edit` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `qwen-image-max` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `qwen-image-plus` | 同步图片 JSON | 有效输入图片数、成功输出图片数；尺寸/质量维度按模型价目配置 | `image-v1` |
| `qwen-max` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen-plus` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `qwen-turbo` | Chat JSON / SSE | 文本输入/输出 Token；图片和媒体输入按计量规则保留独立指标 | `text-v2` |
| `text-embedding-3-large` | Embeddings JSON | 文本输入 Token；图片数/视频输入秒数按平台价目配置 | `embedding-v1` |
| `text-embedding-3-small` | Embeddings JSON | 文本输入 Token；图片数/视频输入秒数按平台价目配置 | `embedding-v1` |
| `text-embedding-v3` | Embeddings JSON | 文本输入 Token；图片数/视频输入秒数按平台价目配置 | `embedding-v1` |
| `text-embedding-v4` | Embeddings JSON | 文本输入 Token；图片数/视频输入秒数按平台价目配置 | `embedding-v1` |
| `tts-1` | 语音合成二进制 | 规范化输入字符数和文本 Token；销售维度按 characters 配置 | `tts-v1` |
| `tts-1-hd` | 语音合成二进制 | 规范化输入字符数和文本 Token；销售维度按 characters 配置 | `tts-v1` |
| `whisper-1` | 录音识别异步任务 JSON | 本地测量输入音频秒数；无法测量时进入待核算 | `asr-v1` |

## 实施约束

- 每个操作的具体序列化格式、词表和版本必须在代码及验证中固定；相同字段和内容不能因供应商或流式分片而改变计数。
- 图片和视频由 Token 单位切换到张数或秒数时，管理员需配置新单位价格；未设置不能推算、覆盖或将价格当作零。
- 本清单不含历史停用或移除别名，也不能代替数据库内动态新增模型、实际已启用状态或各项目渠道能力的核对。
- 输入媒体无法安全读取和计量时应在提交前拒绝；成功的输出媒体暂时无法测量时保留结果并将账单待核算。
