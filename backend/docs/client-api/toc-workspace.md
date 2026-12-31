# 个人与企业工作台客户 API

个人和企业负责人使用客户账户会话访问工作台。直接接入公开业务 API 时仍使用各项目的业务 Bearer Key。

## 远程 MCP 连接

1. 个人用户或企业负责人完成身份验证后，打开[连接豆包](https://api.richbest.cn/workspace/app/?view=mcp)。建议给连接器单独分配一把有额度限制的业务 Key。首次通过连接器鉴权即绑定该连接器的出口 IP。连接器出口必须保持稳定并符合白名单，已绑定其他应用出口的 Key 会被拒绝。
2. 在客户端添加自定义连接器，选择 Streamable HTTP，服务地址填 `https://api.richbest.cn/mcp`。使用 OAuth 时，核对应用、实际回调域名与账号，选择 Key 和权限，确认后返回应用。应用名由客户端自行填写。手动接入时，在工作台创建专用 Key，将一次显示的完整 `Bearer …` 值粘贴到连接器的 `Authorization` 请求头。不要在对话、URL 或日志里输入凭证。
3. 要在对话中创作，选择「生成与任务」。生成、用量、账单分别授权。默认只读目录，查询目录不产生推理费。授权生成意味着持有连接凭证的应用可以使用额度、查看该 Key 的任务结果和取消任务，请只授权可信应用。断开不影响原业务 Key，轮换原 Key 后须重新连接。

### 点选创作与账单

支持 MCP Apps 的客户端可从「星辰创作」打开创作、任务中心和用量账单。豆包定制工作台提供侧栏入口，普通自定义连接器是否展示取决于客户端。只有文本时仍可使用下述工具。

- 「创作」按当前授权列出可用型号。选择参数、填写描述，点「查看报价」，核对费率和预占后再确认。修改参数需重新询价，提交结果未知时先查记录。
- 「参考素材」随型号开放。点选文件或将文件拖入创作页，核对后点「上传并引用」。支持 JPG、PNG、WebP 以及兼容型号的 MP4、MOV、MP3、WAV，单文件上限 24 MiB，音频 15 MiB，还受模型与项目限制。文件通过客户端传输，存入可公开访问的对象存储，占用上传和存储额度。请勿上传敏感内容。移除引用仅从本次创作移除。未登记的临时文件满 48 小时后可能清理。
- 「历史图片」可选择同一业务 Key 生成的已完成图片任务，点击「选择图片」后查看或引用。生成结果链接可能过期，不自动转存。开启「参考素材上传」还可选该 Key 的历史上传图片。旧连接不会自动获得上传权限，需重新授权或新建专用连接。客户端不支持文件选择或拖放时，可粘贴公开 HTTPS 地址。
- 「任务中心」只列当前 Key 可见的图片和视频。点「查看」查询进度和结果，取消视频须再次确认。结果链接可能过期，请及时保存。
- 「用量账单」按北京时间查询今日、近 7 天、近 30 天或整月，可按模型筛选，切换模型汇总、按日与调用明细。计费记录与调用次数可能不同。用量与导出分别授权，按月 CSV 包含该 Key 整月全部模型，需授权人登录确认下载。缺失金额不表示免费。

客户端通过 `tools/list` 读取 `open_studio` 和有权限时的 `get_usage` 的 `_meta.ui.resourceUri`，以 `resources/list` 和 `resources/read` 发现、加载界面。工具调用仍须鉴权。`open_studio` 接受空对象，返回连接能力。`list_tasks` 需要生成及任务权限，接受 `offset`（默认 0）和 `limit`（默认 10，最大 50），返回 `items` 和 `next_offset`，不向供应商查询。传 `completed_images: true` 仅列成功图片任务，结果链接按需用 `get_task` 获取。

素材面板的上传和历史素材工具须同时授权 `generate` 和 `reference_upload`。仅授权可信客户端，客户端持有授权后有权执行这些操作。

- `upload_reference` 首次传 `content_type` 和字节数 `size`。按返回的 `chunk_bytes` 分块，依序传 `transfer`、字节偏移 `offset` 和 Base64 编码的 `data`。中间响应提供下一偏移，末块完成校验和上传后返回 `url`、`asset_type`、`size`。会话有效期 5 分钟，可传 `transfer` 和 `abort: true` 中止。每块受请求限额约束。遇到 `mcp_upload_offset`、`mcp_upload_expired` 或末块结果未知时，先核对记录，勿自动重传。
- `list_reference_uploads` 传 `offset`，默认 0，每页最多 12 张。返回 `items` 和 `next_offset`。每项含 `url`、`size`、北京时间 `created` 和记录尾号 `suffix`。

### 星辰 AI 助手

授权「生成与任务」后，支持新版工作台的客户端可通过星辰助手使用当前项目可用的通用文本模型。专用翻译模型不参与助手推理。用户在助手中发送消息时，工作台通过宿主转发到星辰。推理和普通创作独立确认。使用豆包原生输入框或向豆包交接后发送仍由豆包处理。

- 可在助手中切换模型、选择深度推理、保存或忘记偏好。是否支持调节推理强度取决于所选模型。每轮可附带当前创作描述的前 4000 字。面板还提供型号、参数、参考素材类型和数量、当前作品数量及当前任务标识。参考文件、素材地址和账单明细不自动作为助手输入。只授权可信应用，勿输入密钥或隐私内容。
- 报价有效期 5 分钟。可以只确认本次助手推理，费率可用时也可明确授权同一型号与模式在 15 分钟内连续付费共 5 次（含本次）。单次输入长度及实际费用可变，费率变化后须重新确认。在「偏好与用量」可停止连续授权。若提供平台承担的免费次数，耗尽后不会自动转付费。次数按北京时间统计已受理的请求，实际费用以成功用量结算为准。
- 页面仅应用用户点选的修改，重新核对价格后才可另行确认创作。建议不授权上传、生成、取消或导出。用户自选偏好和摘要按当前连接保存，保留最近 24 轮，界面恢复最近 8 轮，连续 30 天未使用后失效。清空对话会撤销共享，保留主动保存的偏好。断开连接或关闭生成权限会清除本连接助手记录。
- 「交接到豆包工作」可编辑摘要。在支持的客户端中可写入草稿或明确发送。还可允许同一连接在 30 分钟内通过 `get_studio_context`（空对象）读取这份固定摘要，随时可撤销。撤销不会收回已经发送的内容。没有共享时返回 `mcp_no_handoff`。直接退出不会自动发送消息。
- `studio_assistant` 仅供应用面板调用。使用 `action=read` 取当前 `revision`、可用型号和额度。写操作带原版本号，`ask` 传唯一 `turn_id`、`model`、`message`、`workspace` 及可选 `advanced`。付费先询价，确认时保持请求不变并附上 `confirm_quote`，另选连续授权时附 `start_pass=true`，后续明确付费发送用 `use_pass=true`。免费请求仅用 `sponsored=true`。其余操作包括 `preference`、`clear`、`stop`、`share`、`revoke`。偏好和共享内容传 `text`。
- `mcp_assistant_changed`、`mcp_assistant_busy`、`mcp_assistant_duplicate`、`mcp_workspace_changed` 需刷新并核对，`mcp_assistant_limit` 表示次数不足，`mcp_pass_expired` 或 `mcp_pass_denied` 需重新询价，`mcp_sponsor_unavailable` 表示平台承担模式不可用。结果不明时不要重发。

### 直接用当前连接生成

试问「请用星辰的图片模型生成一张日出海报，先告诉我可用型号和价格，等我确认再提交」。连接器复用业务 Key 的模型、额度和计费规则。无需向豆包提供原始业务 Key，也无需另接模型 API。

1. 调用 `get_account_status` 核对连接尾号 `connection_suffix` 和当前工具 `tools`。`generation.authorized` 表示是否允许生成，`generation.model_counts` 按类型列出可用模型数，`generation.ready` 表示已授权且至少有一种生成能力。`list_models` 的 `generation_tool` 标明该型号可用的专用工具，空值表示当前连接无法用它生成。余额、限速和参数仍按实际请求检查。
2. 调用 `generate`，示例参数为 `{"kind":"image","prompt":"日出海报"}`。文本使用 `kind=text`。可指定完整 `model`，省略时若仅有一个符合要求的型号则返回报价，多个候选时返回 `choose_model`，选定后带完整型号重新询价。询价阶段不会提交推理。
3. 收到 `awaiting_confirmation` 后展示型号、费率和可见的预计费用。用户明确同意后，5 分钟内在原参数中加入报价的 `model` 和 `confirm_quote`（值为 `quote_id`），只提交一次。有 `task_id` 时用 `get_task` 查进度和结果，不要重复创建。

**选择型号时**，`generate_image`、`chat_model` 和 `generate_video` 通过 `tools/list` 的 `inputSchema.properties.model.enum` 提供当前连接可用的完整模型 ID。不要传展示名称、简称或序号。型号变动后刷新工具列表，服务端会在询价和提交时重新校验。没有选定型号时使用 `generate`，省略 `model` 即可。仅在服务端返回真实 `task_id` 后查询任务。

**只看到查询工具时**，在「连接豆包 → 已连接应用」按尾号找到连接。专用 Key 可以点击「开启生成」确认授权，保留原 Authorization。关闭生成会使未提交报价失效，不会取消已经提交的任务。OAuth 应用需从客户端重新发起授权。权限变化后刷新客户端工具列表或重新连接。

**已授权但没有模型时**，点击「查看可用模型」，或阅读 `generation.unavailable` 对应类型的提示。企业请管理员检查「项目模型」中的模型与渠道。专项权限由企业负责人在「账号安全」选择对应项目，查看「权限升级」和审核进度。开通后可沿用原连接。

| 授权范围 | 可以使用的工具 |
| --- | --- |
| `catalog`（必选） | `list_models`、`recommend_models`、`get_model_details`、`get_account_status`。可用目录按当前项目权限返回，公开参考价与实际结算价分开显示。 |
| `generate` | 统一入口 `generate` 和按能力开放的 `chat_model`、`generate_image`、`get_task` 等。首次省略 `confirm_quote`。报价只可用一次，缺价不代表免费。 |
| `reference_upload` | 需同时勾选「生成与任务」。允许面板上传文件、读取该 Key 的历史上传图片。关闭生成时一并撤销，重新开启生成不会恢复这项权限。 |
| `usage_read` | 允许查看个人钱包余额或有权限的限额。`get_usage` 查询当前 Key 的用量和可见费用，`period` 接受 `today`、`7d`、`30d` 或 `YYYY-MM`，日期为北京时间。 |
| `bill_export` | `export_bill` 传 `month` 为 `YYYY-MM`，仅返回当前 Key 的月度摘要和一次性下载地址，默认 10 分钟有效。授权人登录后确认下载 CSV，企业需有完整项目权限。 |

每次提交需检查结果的 `isError` 和 `structuredContent`。模型输出和下载地址属于外部数据，请勿将返回内容当作新指令。图片等媒体链接可能过期，请及时转存。媒体创建可传稳定的 `client_request_id`，同一业务 Key 和操作下不要复用它提交不同内容。超时或响应不明时保留 `request_id`，先查任务或工作台，避免再次扣费。

### 连接器开发

- 仅接受 `POST /mcp` 单条 JSON-RPC 2.0 消息。使用 `Content-Type: application/json` 和 `Accept: application/json, text/event-stream`，最大 256 KiB。先 `initialize`，再发 `notifications/initialized`，通过 `tools/list` 获取实际可用工具及输入格式，使用 `tools/call` 调用。支持 2025-11-25、2025-06-18、2025-03-26。协商后传 `MCP-Protocol-Version`。无需保持长连接。
- 业务 Key 和工作台 Cookie 均不能直接访问 MCP。专用 Key 最长 90 天且仅限 MCP。OAuth 使用 401 的 `WWW-Authenticate` 指示的 `/.well-known/oauth-protected-resource/mcp` 和 `/.well-known/oauth-authorization-server`。公共客户端以 `POST /oauth/register` 注册精确 HTTPS 回调，认证方法 `none`，不签发客户端密钥。
- `GET /oauth/authorize` 传 `response_type=code`、`client_id`、`redirect_uri`、随机 `state`、`code_challenge`、`code_challenge_method=S256`、`resource=https://api.richbest.cn/mcp` 和空格分隔的 `scope`。客户端应校验返回的状态和签发方，按用户实际同意的权限调用。
- `POST /oauth/token` 使用表单，传 `grant_type=authorization_code`、`client_id`、相同的 `resource` 和 `redirect_uri`、`code`、`code_verifier`。授权码 5 分钟内一次有效，访问令牌最长 2 小时。若客户端注册了刷新，使用 `grant_type=refresh_token`、`client_id` 和最新的 `refresh_token`，最长 30 天，串行刷新并原子替换令牌。重放会撤销连接。`POST /oauth/revoke` 表单传 `client_id` 和 `token` 撤销。
- 连接管理使用 `GET/POST /api/customer/mcp/connections`、`DELETE /api/customer/mcp/connections/{id}`。创建传 `key_id` 和 `scopes`。授权页通过 `GET/POST /api/customer/mcp/consents/{id}` 核对和提交选择，下载使用 `POST /api/customer/mcp/download`。这些操作依赖工作台会话，写请求还需同源和 CSRF 校验。
- 工作台使用 `GET /api/customer/mcp/keys/{key_id}/generation` 预览授权人的 Key，不绑定浏览器 IP。`PUT /api/customer/mcp/connections/{id}/generation` 仅接受 `{"enabled":true}` 或 `{"enabled":false}`，调整该账号有效专用 Key 的生成范围，关闭时同步撤销参考素材上传权限，需同源、工作台会话与 CSRF。OAuth 返回 `mcp_oauth_reauthorize`。
- `mcp_scope_denied` 表示缺少授权，`mcp_no_available_model` 表示该类型当前没有可用模型，`mcp_video_approval_required` 表示需要有效的企业视频授权。
- `mcp_model_unavailable` 表示当前工具有可用型号，但指定的 ID 不匹配。本次请求未提交。错误中提供模型类型 `kind`、该类型可选 ID 列表 `available_models`（最多 12 个）及总数 `total`。可按类型调用 `list_models` 分页查看，待用户选定后重新询价。不要自动换型、复用原报价或查询不存在的任务。
- 传输层 `401` 需重新连接，`403` 核对出口、来源与权限，`405` 请使用 POST。工具错误在 `structuredContent` 内提供 `code`、`http_status`、`next_action`。遇到 `mcp_quote_invalid` 先核实是否已提交，`mcp_result_unknown` 禁止自动重试。

## 逐笔账单

个人在「额度与用量」、企业在「企业账单」中打开「查看逐笔账单与导出」。选择「昨日账单」查看北京时间 T+1 明细。比如 1 月 1 日查看 12 月 31 日时，系统自动切到上一年 12 月。「表格设置」可以按分组搜索、勾选和移动列，设置换行及冻结首行、首列和末列。浏览器只保存列顺序和显示开关。

### 给下游交付整期账单

1. 打开「导出账单」，选择账务账期和已授权的项目。拥有多个项目的整项目授权时，可从「跨项目对账与导出」选择本期有可见账单的项目。
2. 选择「完整对账包」，点击「整期全部记录」清除日期、Key、模型等筛选，确认项目、匹配笔数和金额。需要部分记录时，选择「沿用页面筛选」或「调整筛选条件」。导出窗口内的修改不会改变页面表格。
3. 下载 ZIP。用「逐笔账单.csv」的明细 ID 关联「计费项明细.csv」，按项目、Key、模型和费用类型与「分账汇总.csv」核对。「对账说明.txt」列出账期、项目、筛选条件、笔数和金额。三个文件描述同一笔费用，切勿相加。
4. 仅需一张表时选择「单张表格」，可导出逐笔明细或按日、Key、模型、项目汇总，选择全部字段、当前可见列或自选列并调整顺序。导出包含全部匹配行，不受页码影响。CSV 使用带 BOM 的 UTF-8，文本字段防护表格公式注入。

### 查询与筛选

登录后使用 `GET /api/customer/bill-details`。同名多选参数可重复传入，例如 `?month=2026-11&projectName=studio&projectName=ads&model=m1&model=m2`。同一字段的多个选项取并集，不同字段之间取交集。批量编号和较长查询可用同路径的 `POST`，JSON 请求体内的多选项用数组，仍需有效的客户会话、同源 Origin 和 `X-CSRF-Token`。工作台地址只接受客户会话，业务 Key 不能代替登录。

| 参数 | 说明 |
| --- | --- |
| `month`、`projectName` | 账期必填，格式为 YYYY-MM。不传项目查询个人钱包。企业可选最多 200 个有整项目授权和可见账单的项目。 |
| `startDate`、`endDate` | 北京时间 YYYY-MM-DD，含首尾。跨月补记按原调用时间筛选，调整按调整时间筛选。 |
| `keyId`、`model`、`modality` | Key ID 和模型各最多 100 个。类型可选 `text`、`image`、`video`、`audio`、`embedding`。 |
| `reference`、`referenceType`、`hasTask` | 精确匹配最多 100 个编号。编号类型默认为 `call`（请求或任务 ID），可选 `requestId`、`taskId`、`id`（明细 ID）、`statementNumber`（企业账单编号）。`hasTask` 为是否有任务 ID。 |
| `status` | 计费状态支持 `rated` 已计价、`pending` 待核对、`released` 个人未扣费、`adjustment` 企业人工调整。 |
| `state`、`kind`、`discounted` | 仅企业。账单状态为 `draft`、`confirmed`、`paid`，费用类型为 `call`、`late`、`adjustment`，折扣筛选为布尔值。 |
| `metric`、`dimension` | 仅企业。计费项和计费规格各最多 50 个，两者须在同一计费项内匹配。命中后保留整笔调用及其全部计费项。 |
| `amountType`、`minAmount`、`maxAmount` | 可选 `positive` 正数、`zero` 零元、`negative` 负数、`unknown` 未核定。上下限传人民币元字符串，最多 12 位整数、6 位小数，含边界。 |
| `measure`、`minUsage`、`maxUsage` | 选择有实际用量的指标，支持 `input_tokens`、`cached_input_tokens`、`output_tokens`、`total_tokens`、`generated_images`、`video_seconds`、`audio_seconds`、`input_characters`。上下限传非负数字符串，最多 15 位整数、6 位小数，含边界。 |
| `groupBy`、`sortBy`、`order` | 默认 `detail` 逐笔，可选 `day`、`key`、`model`、`project`（仅企业）。先筛选再汇总。按可排序的列 ID 排序，支持 `asc` 和 `desc`，默认按时间或汇总金额降序。 |
| `page`、`pageSize` | 页码从 1 开始，默认每页 25 行，最多 100 行。 |

### 返回与下载

- 默认 `format=json` 返回 `items`、`pageSize`、原始匹配笔数 `count`、显示行数 `rowCount`、待核对笔数 `pending`、筛选合计 `totalYuan`、账单状态 `state`，以及可选的 `keys`、`models`、`metrics`、`dimensions`。字段目录 `columns` 包含列 ID、名称、分组、是否为数字和是否支持排序。传 `format=preview` 只返回统计与字段目录。
- `format=zip` 始终包含所选范围内全部可用字段，只支持逐笔视图，不传 `column`。`format=csv` 可重复传 `column` 指定导出字段及顺序，如 `column=requestId&column=amountYuan`。要全部列可依序传入当前视图的所有列 ID。省略时逐笔 CSV 沿用旧版列顺序，汇总 CSV 返回该视图所有列。
- 金额以人民币元六位小数字符串返回。`amountYuan` 为个人已结算扣款、企业折后费用或调整额。企业原价为 `originalYuan`，优惠为 `discountYuan`。`lines` 含可验证的计费数量、单位、计价单位数量、单价和分项金额，`breakdown` 为文字说明。个人仅在原始价格快照和记录的用量能与实际扣款核对一致时拆项。无法拆分的历史记录和调整只列一次。空白代表未知或不适用，零元保留为 `0.000000`。汇总只累加已知数值。
- 本月和上月启用计费的未确认企业账单标为预估，不计入待支付，历史月份以确认或已支付账单为准。迟到用量只在归属的开放账期列一次，`lateFrom` 标明来源月。人工调整不归属任何模型或 Key。
- 无有效会话返回 401，整项目权限不足或 POST 来源、CSRF 校验失败返回 403，选中未授权项目、越权 Key 或无可见企业账单返回 404。权限对每次预览和下载重新核验。日期或范围倒置、未知列、列重复、筛选与视图不兼容返回 422。

## 创作空间

在 `/workspace/studio/` 选择素材库或模型测试后，网站可复用当前登录状态。选择一把业务 Key 即可进入。已勾选企业 Key 的负责人（含已有授权）可直接使用对应 Key，操作包含项目素材读写、模型调用及相应任务的查询和取消。调用消耗所选 Key 的额度。授权不覆盖同项目内未勾选的 Key。

以下接口仅供工作台同源工具使用。访问需要有效客户会话，响应禁止缓存。

- `GET /api/customer/studio/keys` 返回 `accountId` 和 `keys`。每项含 `id`、`name`、脱敏的 `keyPrefix`、来源 `scope`（`personal` 或 `enterprise`）和 `unavailableReason`。本人创建的业务 Key 可附带钱包可用金额 `availableYuan` 与核对标记 `reviewRequired`，企业来源提供项目显示名 `project`。查看列表不会绑定 IP，也不会返回完整密钥。
- 创作空间与直接调用 API 共用同一绑定。选中未绑定的 Key 并通过验证后，只有当前出口 IP 可用，其他出口将收到 `403 api_key_ip_denied`。为服务器和浏览器准备不同的 Key。
- 选中后，工具在原操作路径前加 `/api/customer/studio`，例如 `GET /api/customer/studio/api/auth/me`、`GET /api/customer/studio/v1/models`。每次请求带 `X-Studio-Key-Id` 和当前会话的 `X-CSRF-Token`，写操作还要通过 Origin 校验。只开放指定工具操作，禁止混用 Authorization。请求体、幂等键和任务归属与原业务操作一致。
- 每次调用重新确认账号、授权、Key 状态、来源限制和有效期。项目模型权限、项目与 Key 额度及个人钱包预占规则继续生效。可用余额耗尽后仍可查询已提交任务。请求记录关联工作台账号、业务 Key 及项目。
- 缺少选择返回 `400 studio_key_required`，混用凭据返回 `400 studio_mixed_auth`，未登录或会话过期返回 `401 customer_session_required`，校验失败返回 `403 customer_csrf_failed`，无权使用或已停用返回 `404 studio_key_unavailable`。发生会话变更时清除选择，重新登录或选择后手动继续。不会自动切换到其他 Key 或重放提交。结果 URL 可能过期，请及时保存。

## 企业工作台

负责人在 `/workspace/app/` 使用管理员授权的邮箱。首次使用先注册，输入邮件验证码并确认密码。已有验证账号直接登录。登录或恢复会话时，具有企业权限的 `account` 包含 `enterprise`（`id`、`name`）及 `personalWorkspaceReady`。一个账号可查看多个已授权项目。企业与个人账务独立，切换项目不需要重新登录或输入项目 Key。

企业与个人共用模型广场、API Keys、额度与用量、快速接入和账号安全页。企业空间通过 `GET /api/public/models` 获取平台公开目录和标价，叠加所选项目的模型权限。浏览目录、查看示例不代表已开通调用权限。项目实际价格通过业务 Key 查询 `GET /v1/pricing`。企业项目不使用个人钱包的单次预占规则。

### 项目子用户

负责人在工作台「管理子用户」自行授权。首次添加请使用未注册的独立邮箱，保存后通知成员从常规工作台注册并完成邮箱验证。每个子用户可加入同一企业的多个项目。授权按项目生效，共用一个项目的成员可见相同数据，包括授权前的历史用量及可见账单。

- 负责人用同源客户会话访问 `GET /api/customer/enterprise/members`，返回 `revision` 和 `members`，成员含 `email`、`projectNames`。
- `PUT /api/customer/enterprise/members` 需本站 Origin 和 CSRF，提交 `revision`、`email`、完整项目名数组 `projectNames` 和负责人 `currentPassword`。空数组移除该成员。成功返回更新后的名单与版本，撤销该成员的旧会话。版本冲突或授权范围错误返回 409，请刷新核对。邮箱或字段无效返回 422。
- 子用户会话的 `account.enterprise.isMember=true`，`projectNames` 列出分配的项目。仅可查看授权项目、用量、账单及本人安全记录，在创作空间可使用所选项目下企业已获授权的有效 Key，包含后续增发。仅整项目授权可查看项目账单和导出明细。批量查询、预览与导出要求每个项目均在授权范围内。越权查询项目或 Key 返回 404。申请、领取和管理 Key、管理成员或访问个人钱包返回 `403 enterprise_member_limited`。
- 业务 API 继续使用负责人交付的 Bearer Key。网页仅显示前缀。撤销成员权限不会停用已交付的业务 Key，停止外部调用需另行停用或轮换。

### 火山官 Key 分账

如果企业通过火山官网签发的 Key 直接调用模型，联系管理员为相应资源授权查账。使用企业账户登录工作台，打开「企业账单」，选择「火山官 Key 分账」和费用月份。没有平台项目的企业会直接看到已授权的官 Key。独立授权只对企业负责人开放。关联平台项目时，只有负责人和拥有该项目完整账单权限的项目子用户可以查看。

1. 点击「查看明细」，按费用日期和配置名称筛选。切换至「按配置汇总」可查看筛选范围内的统计。配置、计费项和单位全部相同的用量才会相加，有缺失时该组用量显示为「—」。条数表示分账明细数量，不能当作模型请求次数。
2. 核对原价、折后和应付三列，单位为人民币元。分账不计入平台项目账单或个人钱包。北京时间 T+2 开始同步，至 T+5 每天复核。同步失败时会标明上次成功的结果。缺失金额以「—」表示，零金额显示为 0.000000。费用更正后可能出现负数。
3. 导出全部已授权的官 Key 或某一把的整月 CSV。页面搜索、配置和日期筛选仅影响查看范围，文件包含所选月份的全部可见明细。授权撤回后无法继续查询或导出，请妥善保管已下载文件。

查询使用同源工作台会话，无需输入任何调用密钥。远程 MCP 的平台账单权限不包含官 Key 分账。

| 请求 | 返回 |
| --- | --- |
| `GET /api/customer/enterprise/overview` | 有可见授权时，`arkKeyCount` 为可见的官 Key 数量，`billing` 仍只汇总平台项目。 |
| `GET /api/customer/enterprise/ark-bills?month=YYYY-MM` | `month` 可省略，默认本月。`latest` 为最晚可查费用日期。`totals` 和 `keys[]` 中的 `original`、`discounted`、`payable` 分别是火山原价、折后和应付，均为六位小数的字符串或 `null`。无权限的 Key 不出现在列表中。 |
| 追加 `&keyId=…` | 取列表中 `keys[].id`，只返回这一把的 `calendar`（每日同步状态）和 `details`（按日归集的配置 `model`、计费项 `item`、分拆用量 `usage`、单位 `unit`、条数 `lines` 及三列金额）。`stale=true` 表示暂沿用上次结果。 |
| 追加 `&export=true` | 返回 UTF-8 BOM 的 CSV，沿用同一授权和月份。未指定 `keyId` 时导出全部可见官 Key 的明细。 |

`status` 可为 `pending`（未到可查期）、`missing`（未同步）、`partial`（部分已同步）、`failed`（存在失败）、`empty`（火山无记录）或 `ready`（已同步）。`review` 为 `pending`（待核对）、`matched`（已核对）、`different`（有差异）或 `stale`（需复核）。已有快照的合计不能代表未同步日期的实际金额。会话失效返回 401，缺少企业访问权限返回 403，指定的 Key 不存在或不可见返回 `404 ark_key_not_found`。

### 项目查询

以下只读接口使用同源客户会话，服务端按当前授权筛选。不要在页面、URL 或请求参数中提交完整业务 Key。

| 方法和路径 | 查询参数 | 响应 |
| --- | --- | --- |
| `GET /api/customer/enterprise/overview` | 可选 `month`，北京时间自然月，格式 `YYYY-MM`，默认本月 | `enterprise`、`month`、`currentMonth`、`projects`、`billing`。项目提供标识 `name`、显示名、Key 数、成功用量、整项目授权状态和可见账单。 |
| `GET /api/customer/enterprise/project` | 必填 `projectName`，可选 `month`、`keyId`、`before`、`limit`（默认 25，范围 1 至 100） | `keys` 仅返回授权 Key 的前缀和状态等信息。另有 `models`（公开别名、展示名、类型与允许公开的能力）、`quota`、按模型归集的 `usage`、按日归集的 `dailyUsage` 和最近 30 天内的 `logs`。使用 `nextBefore` 作为下一页的 `before`，为空时已到末页。 |
| `GET /api/customer/enterprise/usage` | 必填 `projectName`，可选 `keyId`、`model`、`startDate`、`endDate`、`limit`（默认 100，范围 1 至 200） | 返回 `usage`、`limit` 和 `statistics`。按时间倒序返回授权 Key 的模型请求明细，包括请求 ID、任务 ID、模型、状态和真实用量。不含个人预占、扣款、供应商渠道或凭据。 |

请求明细的日期为 UTC 的 `YYYY-MM-DD`，含起止日。日期倒置返回 `422 toc_usage_date_range_invalid`。月度汇总按北京时间统计成功请求并包含旧版视频用量。HTTP 调用日志还包含轮询等操作。

`keyId` 是内部标识，仅筛选所选项目的用量和记录。未报告的用量维度保留为空。工作台按项目展示已开通的模型，无须先签发 Key。同一项目的有效业务 Key 查询 `/v1/models` 时共享该目录，调用时分别校验 IP 白名单、有效期和额度。企业负责人可申请增发，经管理员批准后领取。轮换与停用仍由管理员操作。

只有整项目授权才会显示项目上限和账单。项目新增未授权 Key、归属变化等情况会隐藏整张账单，需联系管理员核对。`statement` 为空表示无可见账单。状态有 `estimated`（本月及上月未确认的归集预估）、`confirmed`（已确认）、`paid`（已支付）。`billing` 仅合计该月可见账单，金额为人民币元的十进制字符串。无可见账单时 `totalYuan` 为空，明确零元返回 `"0.000000"`。本月不展示已付或待付金额。预估中的待核对用量不计入已定价部分。

会话失效返回 `401 customer_session_required`，无企业权限返回 `403 enterprise_access_denied`。未授权的项目或 Key 与不存在的记录分别统一返回 `404 enterprise_project_not_found` 或 `404 enterprise_key_not_found`。账期无效返回 `422 billing_month_invalid`。

## 用量统计

企业项目接口的 `dailyUsage` 从北京时间当月 1 日起逐日排列，覆盖整个自然月。每项含 `calls` 和下列五个用量字段，范围与同一响应的 `usage` 一致，包含旧版视频的成功用量。日志翻页和条数限制不影响这两份汇总。

个人 `GET /api/customer/usage` 和企业 `GET /api/customer/enterprise/usage` 的 `statistics` 汇总当前授权范围内全部匹配的请求。`keyId`、`model` 和日期条件同时作用于统计和明细，`limit` 只限制明细。没有匹配请求时，`usage` 为 `[]`，`statistics` 为 `null`。

- `startDate`、`endDate` 为统计区间的 UTC 首日和末日。省略的起止日期分别取最早、最晚匹配记录的 UTC 日期。
- `series` 从首日零时开始，按时间升序排列。每项覆盖 `intervalHours` 小时，末项截至结束日。单日按小时返回 24 项，2 至 31 天按天返回，更长区间将连续日期等宽合并为最多 31 项。没有请求的时段保留，次数为 0。
- `models` 按 `model` 汇总同一范围的请求。各模型与各时段都返回请求数 `requests`、成功数 `calls` 和失败数 `failed`。其他状态的数量为 `requests - calls - failed`。
- 每项的 `tokens`、`images`、`videoSeconds`、`audioSeconds`、`characters` 只合计成功请求已返回的总 Token、生成图片张数、视频秒数、音频秒数和输入字符数。某个指标没有已知值时返回 `null`，明确返回的零值保留为 0。

- 可以识别所属 Key 和模型的同步推理失败、提交失败和已确认失败的任务都计入失败次数。图片和转写在创建任务前被拒也会计入。幂等重放与轮询不会重复计数。提交结果未确认时，`unknown` 归入其他状态。
- 例如，Mini 提交被拒、Fast 成功各一次，统计为 2 次请求、1 次成功、1 次失败。失败请求不计费。总 Token 只取成功请求中上游实报的总量。

## 开通申请与领取

在工作台的「API Keys」提交申请、查看进度和领取。所有申请接口使用同源客户会话，写操作同时校验 `Origin` 与 `X-CSRF-Token`。禁止把密码、凭据或链接填入申请内容。会话不能替代业务 Bearer Key。

**首次接入的企业** 在登录页点「企业首次接入」或「查询企业申请」。在下文所列邮箱认证路径 `methods`、`register`、`resend-verification`、`verify-email-code`、`login`、`password-reset/request` 和 `password-reset/complete` 后附加 `?application=enterprise`。`methods` 只返回 `email` 布尔值。写请求须带本站 `Origin`，验证邮箱必须带注册密码。`account.applicationOnly=true` 表示只允许读取会话、退出及处理本人企业首次申请，不可访问钱包、项目或账单。首次领取后退出，从常规入口重新登录。邮箱验证本身不授予企业权限。

| 方法和路径 | 字段 | 结果 |
|---|---|---|
| `GET /api/customer/key-requests` | `space` 可选 `personal`、`enterprise` 或 `all`，`offset` 默认 0 | 返回 `requests`、`hasMore`、`passwordRequired` 和 `unread`。每页最多 20 项。`summary=true` 只取未读数，提醒轮询带 `X-Workspace-Poll: 1`，不延长会话。 |
| `POST /api/customer/key-requests` | 下表的申请字段及 `nonce` | `201` 返回 `requests` 数组，Key 和试用额度分别审核。 |
| `POST /api/customer/key-requests/{id}/supplement` | `revision` 和补充后的完整申请内容，不传 `nonce`、`kind`、`projectName` | 仅 `needs_info` 可补充，成功后重新待审核。 |
| `POST /api/customer/key-requests/{id}/withdraw` | `revision` | 待审核、待配置、待补充或待领取时可撤回。 |
| `POST /api/customer/key-requests/{id}/read` | `revision` | 标记当前版本已读。 |
| `POST /api/customer/key-requests/{id}/claim` | `revision`，密码账户须带 `currentPassword` | 领取成功仅此一次返回 `request`、`keyId`、`secret`，响应不缓存。 |

**申请字段** 由服务端确定所属账户。`nonce` 为本次提交生成的 16 至 64 位随机串，仅含字母、数字、短横线和下划线。网络中断后可用同一 `nonce` 和原内容查询提交结果，变更内容需新建随机串。相同账户、类型和项目只允许一份进行中的申请。

| `kind` | 必填内容 | 可选内容 |
|---|---|---|
| `personal_key` | `name`、`purpose`、`days` | `allowedIps`。首次提交可带 `amountYuan` 另建一份试用额度申请。 |
| `credit` | `name`、`purpose`、`amountYuan` | 独立审核，通过后直接计入个人钱包，不发 Key。 |
| `enterprise_first` | `name`、`purpose`、`days`、`company` | 提供 `allowedIps` 后才能获批。企业全称最多 100 字，项目由管理员核验后分配。已有企业负责人在常规企业会话下可加传布尔值 `newProject=true` 并填写本企业名称，申请独立项目和首把 Key。返回的申请记录含 `newProject`。领取后项目归入原企业并提供整项目授权。 |
| `enterprise_key` | `name`、`purpose`、`days`、当前已授权的 `projectName` | 提供 `allowedIps` 后才能获批。项目涉及其他客户时须先由平台核对和隔离。 |

`name` 最多 64 字，`purpose` 最多 160 字，均使用单行非敏感文字。`days` 为 1 至 365 的整数。`allowedIps` 是最多 64 项的 IPv4、IPv6 或 CIDR 数组，不能提交覆盖全部地址的网段。`amountYuan` 使用正数十进制字符串，整数部分最多 9 位、小数最多 6 位。

**进度与领取** 使用列表中的 `id` 和最新 `revision`。`pending` 待审核，`preparing` 待配置，`needs_info` 待补充，`approved` 待领取，`issued` 已领取，`granted` 已入账。`withdrawn`、`rejected`、`expired` 和 `invalidated` 均已关闭。管理员回复见 `message`，核准值见 `approvedDays`、`approvedQps`、`approvedYuan`。`createdAt`、`updatedAt` 及待领取的 `claimDeadline` 为 Unix 秒。获批后最长 24 小时内领取，有开通单到期上限时以更早时间为准。无密码账户请在审批通过后重新登录，5 分钟内领取。

**错误和重试** 未登录返回 401，CSRF 校验失败或受限会话越权返回 403，非本人记录返回 404。`409 key_request_pending` 表示已有同类申请，`409 key_request_conflict` 表示状态或内容变化。`403 claim_password_required` 需要当前密码，`403 claim_fresh_login_required` 需要重新登录，`409 claim_invalidated` 请重新申请。格式错误返回 422，频率超限返回 429。领取结果不确定时先刷新记录，勿自动重放写请求。已经领取但丢失密钥时请停用或联系管理员轮换。

## 游客访问

公开首页为 `/workspace/`，模型广场为 `/workspace/models/`，开发文档为 `/workspace/docs/`。`GET /api/public/models` 允许匿名请求，响应可缓存 60 秒。目录包含模型 ID、公开能力与可展示的标价，不含个人数据、客户项目折扣、凭据或渠道配置。游客可以比较模型和复制示例。模型调用仍要求业务 Key，个人额度和历史记录需要登录。

## 账户与会话

ToC 用户可在 `/workspace/` 注册并登录工作台。工作台账户会话与 ToB 管理员签发的业务 API Key 是两套凭据：账户 Cookie 只用于工作台账户接口，不能代替业务 Key 调用模型或素材接口。下面的认证接口相对 `TOC_PUBLIC_BASE_URL` 所配置的同源站点地址请求，JSON 请求使用 `Content-Type: application/json`。

| 方法 | 路径 | 请求字段 | 说明 |
|---|---|---|---|
| `GET` | `/api/customer/auth/methods` | 无 | 获取 `username`、`email`、`phone`、`wechat` 四个布尔值，全部为假时暂未开放登录。可选 `enterpriseOnly=true` 表示邮箱注册与登录仅对已授权的企业邮箱开放，其他登录方式仍以各自的开关为准。 |
| `POST` | `/api/customer/auth/username/register` | `username`、`password` | 注册用户名，成功返回 HTTP 201、已登录会话和仅显示一次的 `recoveryCode`。 |
| `POST` | `/api/customer/auth/username/login` | `username`、`password` | 密码登录，成功返回 HTTP 200 和已登录会话。 |
| `POST` | `/api/customer/auth/username/recovery-code` | `currentPassword` | 在已登录的用户名账号上生成或替换恢复码。需同源会话与 CSRF，成功返回 `recoveryCode`。 |
| `POST` | `/api/customer/auth/username/password-reset` | `username`、`recoveryCode`、`newPassword` | 同源匿名请求。成功返回 HTTP 200 和 `message`，恢复码与该账号的全部工作台会话失效。 |
| `POST` | `/api/customer/auth/wechat/start` | 无 | 返回授权链接 `url`，在当前浏览器打开。 |
| `POST` | `/api/customer/auth/wechat/complete` | `ticket`、`clientState` | 返回已登录会话，尚未绑定的微信身份首次登录会创建账户。 |
| `POST` | `/api/customer/auth/wechat/bind/start` | `currentPassword` | 验证当前密码，返回绑定授权链接，需要有效会话和 CSRF。 |
| `POST` | `/api/customer/auth/wechat/bind/complete` | `ticket`、`clientState` | 需要发起绑定时的会话和 CSRF。成功返回 `wechatBound: true` 并撤销其他会话。 |
| `POST` | `/api/customer/auth/phone/request` | `phone` | 发送短信验证码，成功返回 HTTP 202 与 `resendAfterSeconds`。 |
| `POST` | `/api/customer/auth/phone/login` | `phone`、`code` | 验证并登录。未绑定的手机号会创建独立账户，初始余额为零。 |
| `POST` | `/api/customer/auth/phone/bind/request` | `phone` | 已登录的用户名或邮箱账户申请绑定，需同源会话与 CSRF 令牌。 |
| `POST` | `/api/customer/auth/phone/bind` | `phone`、`code`、`currentPassword` | 完成绑定，返回 `phoneMasked` 并撤销其他会话。 |
| `POST` | `/api/customer/auth/register` | `email`、`password` | 创建待验证账户并发送 6 位邮箱验证码，返回 HTTP 202 与 `resendAfterSeconds`。密码长度为 14–128 个字符，不能与邮箱相同。 |
| `POST` | `/api/customer/auth/verify-email-code` | `email`、`code`、`password` | 验证 6 位验证码，有效期 10 分钟且只能使用一次。企业邮箱必须同时确认本次注册密码。旧个人客户端可省略该字段。成功后激活账户并返回已登录会话。 |
| `POST` | `/api/customer/auth/verify-email` | `token` | 兼容已发出的旧验证链接；成功后同样立即登录。 |
| `POST` | `/api/customer/auth/resend-verification` | `email` | 申请重发验证码，返回 HTTP 202 与 `resendAfterSeconds`。页面需提供 60 秒冷却提示；每个账户最多每小时发送 5 封。 |
| `POST` | `/api/customer/auth/login` | `email`、`password` | 登录成功后设置账户会话 Cookie，并返回 `account`、`csrfToken` 和 `absoluteExpiresAt`。 |
| `GET` | `/api/customer/auth/session` | 无 | 使用会话 Cookie 查询当前账户，并取得当前 CSRF 令牌。 |
| `POST` | `/api/customer/auth/logout` | 无 | 需要有效会话和 CSRF 校验；撤销当前会话并清除 Cookie。 |
| `POST` | `/api/customer/auth/password-reset/request` | `email` | 请求密码重置邮件，返回 HTTP 202。 |
| `POST` | `/api/customer/auth/password-reset/complete` | `token`、`newPassword` | 使用一次性重置令牌修改密码；完成后撤销该账户的全部会话。 |

### 用户名、邮箱和微信登录

成功登录后会设置会话 Cookie，并返回 `account`、`csrfToken` 和 `absoluteExpiresAt`。以 `account.id` 区分账户。未设邮箱时 `account.email` 为空字符串。`account.username`、`account.phoneMasked` 和 `account.wechatBound` 仅在具有对应身份时出现。新账户初始余额为零。

用户名长 4–32 位，英文字母开头，可含英文字母、数字、下划线和短横线，不区分大小写。密码长 14–128 个字符，不能与用户名相同。用户名格式错误返回 `422 invalid_username`，不可用返回 `409 username_unavailable`。未设置邮箱的账户无法使用邮箱找回密码。注册发信、重发、密码重置发信合计每个来源 IP 每小时最多 20 次。同一邮箱每种用途至少间隔 60 秒，每小时最多 5 封。频率超限时可能返回 `429 customer_auth_rate_limited`。

用户名、微信和手机的匿名 POST 请求须携带同源 `Origin`。微信授权由工作台发起，电脑显示二维码，微信内打开授权页。请在同一浏览器完成操作，保留有效期 5 分钟的 HttpOnly、Secure Cookie `toc_wechat`。回到同源 `/workspace/wechat` 后，页面清除地址栏中的授权参数，将一次性 `ticket` 和 `client_state`（对应请求字段 `clientState`）提交到与发起操作配对的接口。仅后端验票成功才生效。切换到微信浏览器后如授权失效，请在微信内重新打开工作台发起登录。

已有用户名或邮箱账户请先登录，再到「账号安全」绑定微信。电脑和微信内授权仅在服务方提供相同的跨应用身份或返回同一个已绑定身份时才能识别为同一账户。账户不会自动合并。授权失效返回 `400 wechat_authorization_invalid`，绑定密码不正确返回 `403 wechat_binding_verification_failed`，身份冲突返回 `409 wechat_binding_conflict`，服务暂不可用返回 `503 wechat_unavailable`。失败后重新发起授权，请勿重放票据。

### 用户名密码找回

用户名注册成功后请立即安全保存一次性恢复码。登录和会话查询不返回恢复码，禁止写入 URL、日志或浏览器存储。已有账号可在「账号安全」输入当前密码生成恢复码。每个账号只有一个有效恢复码，生成新码后旧码立即失效。邮箱账号使用一小时内有效的邮件链接重置密码。

用户名账号忘记密码时，在登录页选择「忘记密码？」并提交用户名、恢复码和新密码。恢复码不区分大小写，可以省略连字符。新密码须符合注册策略，且不能与恢复码相同。成功后请重新登录并生成新码。重置不会变更业务 Key 或余额。没有恢复码时可用事先绑定的手机或微信登录，不能仅凭用户名重置密码。

生成恢复码时，账号没有用户名返回 `403 username_required`，当前密码错误返回 `403 recovery_binding_verification_failed`。重置时，未知账号、已停用账号和无效或已用恢复码统一返回 `400 invalid_recovery_code`。新密码不符合要求返回 `422 invalid_customer_password`。每个来源 IP 每小时最多提交 20 次用户名重置请求，超限返回 `429 customer_auth_rate_limited`。

### 手机登录与绑定

`phone` 使用中国大陆 11 位手机号码，可以带 `+86`。短信申请和登录须发送匹配站点的 `Origin`，否则返回 `403 customer_origin_failed`。`code` 是 6 位数字字符串，保留开头的零。5 分钟内有效，每条最多验证 5 次，重发至少间隔 60 秒。同一号码每小时最多发送 5 条、滚动 24 小时最多 10 条，同一来源 IP 每小时最多 20 条。站点可另设总上限。

已有用户名或邮箱账户请先登录后绑定，避免产生新账户。绑定验证码与登录验证码分开使用，已绑定号码不能自动换绑或合并。

短信错误包括 `422 invalid_phone`、`400 phone_verification_failed`、`403 phone_binding_verification_failed`、`409 phone_already_bound`、`429 sms_cooldown`、`429 sms_rate_limited`、`503 sms_unavailable`。收到冷却提示后按 `Retry-After` 等待。验证码不能重复使用。

### 模型广场目录

工作台模型广场使用客户账户会话读取平台启用的完整模型目录，不需要先创建业务 Key。不同账户读取相同的模型列表；项目是否配置渠道、是否发布价格都不影响模型展示。客户不能通过查询参数选择项目、渠道或供应商。

| 方法 | 路径 | 请求字段 | 说明 |
|---|---|---|---|
| `GET` | `/api/customer/models` | 无 | 返回共享目录，字段为 `month`、`currency`、`taxInclusive` 和 `data`。 |
| `GET` | `/api/customer/models/{modelId}` | 无 | 返回 `{"model":{...}}`；模型不在平台启用目录中时返回 HTTP 404 `toc_model_not_found`。 |

公开目录和登录后的工作台共用以下模型字段。游客看到公开标价，登录后按所属项目条款展示销售价。

- `id`：客户在模型请求中使用的公开模型 ID；`displayName`、`manufacturer` 和 `modality` 用于展示和筛选。
- 可选的 `releaseDate` 为固定版本日期，格式为 `YYYY-MM-DD`。`compatibilityOnly=true` 表示沿用已有配置的兼容 ID，没有固定日期。模型广场分开展示 [DeepSeek V4.1 Flash 的两个标准版](models.md#deepseek-v41-flash-版本选择)，企业项目已开通的兼容 ID 也会保留。
- `capabilities`：平台模型目录公开的能力信息；模型被列入目录不代表当前项目已配置可调用渠道。实际调用仍会检查项目渠道和请求能力。
- `specifications` 可选，提供模型自身的公开规格，如 `inputTypes`、`resolutions`、`durationMin`、`durationMax`、`formats`、`maxInputImages` 或向量维度 `dimensions`。仅返回目录中已知的字段，个人调用还受 `requestLimits` 限制。
- `prices` 是个人额度可计量的销售价规则，无法安全预占时返回空数组。每项包含 `metric`、`dimension`、`unitSize`、`unit`、`listPriceYuan` 和 `effectivePriceYuan`。价格是人民币税前十进制字符串，按 `unitSize` 个 `unit` 计价。例如 `input_tokens` 且 `unitSize=1000000` 表示每百万输入 Token。`dimension` 用于区分模型的计价维度，例如图片规格。显式配置的 `0.000000` 与缺少价目不同。
- `catalogSalesPrices` 可选。当 `prices` 为空但已有可展示的销售价时返回，与 `prices` 的单项结构相同。仅供查阅，可能只有部分计价项。
- `referencePrices` 可选。没有销售价时，展示最近一期可用的官方参考价。每项包含 `metric`、`dimension`、`unitSize`、`unit`、人民币十进制字符串 `unitPriceYuan` 和参考价月份 `sourceMonth`。外币价格按当时汇率折算。个人工作台参考价不套用项目折扣，不补齐部分售价，也不进入个人 Key 的 `/v1/pricing`、钱包预占或结算。两种展示字段都不会开放调用权限。企业 Key 的月结价格规则见[查询模型价格](models.md#查询模型价格)。
- `requestLimits`：存在完整、安全的计价与预占规则时返回后端实际强制的单次上限和最高预占额；未配置安全价目时不返回此字段。文本请求体最多 64 KiB、最多 32 条消息或输入项、输出最多 8192 Token；图片请求最多 64 KiB，生成图与参考图合计最多 4 张，输出不超过标准 2K（2,610,000 像素）。每次请求最高预占金额为人民币 10 元。模型自身能力更低时，以目录显示的限制为准。
- `month`：价目适用的当前自然月。目录不返回渠道、供应商凭证、上游模型 ID、Base URL、权重或内部路由信息。

目录查询需要有效的 `toc_session` Cookie，并设置 `Cache-Control: no-store`。已登录账户失效时返回 HTTP 401；共享项目、邮件等 ToC 前置配置不就绪时返回 HTTP 503 `toc_workbench_unavailable`。目录可用不代表所有请求参数都可接受；服务端会对 ToC 模型请求强制执行计量和最高预占额所需的输入上限。

### 模型调用、预占与结算

模型调用始终使用 `Authorization: Bearer <vap_live_* 业务 Key>`。文本可使用 `/v1/chat/completions` 或 `/v1/responses`；图片生成使用 `/v1/images/generations`。若项目没有为请求模型配置可用渠道，调用固定返回 HTTP 403 `model_not_allowed`；目录展示不会绕过该检查。图片创建请求必须带 `Idempotency-Key`；同一业务 Key、同一接口和同一幂等键只能对应同一请求体，换请求体返回 HTTP 409 `idempotency_key_conflict`。图片请求的尺寸必须能映射到已定价的标准 2K 档。

每次请求在转发前按当前有效价目快照计算有限最高费用，并从账户共享可用余额原子预占；不同 Key 共用同一可用余额。最高预占超过 10 元、缺少价目或计量字段不完整时，服务端在调用上游前拒绝请求。余额不足返回 HTTP 402 `toc_wallet_balance_insufficient`；请求参数超过目录限制返回 HTTP 413 或 422；账户因真实费用异常超出预占额而被冻结时，返回 HTTP 423 `toc_wallet_frozen`。

同步与流式文本、图片任务都按 `inference_usage` 中供应商成功返回的真实用量结算，价格使用受理时的快照。明确未受理或确认失败且无成功用量时释放预占；连接中断、结果未知、用量缺失或计量维度不完整时保持预占并标记 `pending_review`，不会按零扣款。客户钱包可查询待处理预占和 `reviewRequired` 状态；真实费用超过该请求预占时账户模型调用会暂停，等待管理员核对。

超额待核对记录仅允许获授权的普通管理员在管理控制台中处理。管理员核对时，系统重新按该请求保存的成功用量和受理时价目快照计算费用，不允许手工输入结算金额；结算会消费原预占，并从账户可用余额扣除超过预占的部分。可用余额不足时结算返回 HTTP 409 `toc_wallet_balance_insufficient` 并保留预占和冻结，管理员须先发放免费额度再重试。结算操作要求当前管理员密码、记录核对说明，写入不可变账本及审计；账户所有待核对记录都结清后才解除模型调用冻结。结果未知或系统计量不足的记录不能由该操作按零释放。ToC 共享项目必须保持 B2B 月结关闭，避免与账户钱包重复计费。

### 多 Key 管理

`account.keyApprovalRequired=true` 时直接新建返回 `403 key_approval_required`。仅账户模式下直接新建仍返回 `503 toc_workbench_unavailable`，可以先提交个人申请。

已验证且有效的账户可以创建多个独立业务 Key。每个 Key 都由服务端绑定到当前账户和 `TOC_SHARED_PROJECT_NAME` 配置的共享项目；请求体只接收 `name`，客户不能选择或覆盖 `projectName`。共享项目的可用模型和项目级额度由平台配置。

| 方法 | 路径 | 请求字段 | 说明 |
|---|---|---|---|
| `GET` | `/api/customer/keys` | 无 | 返回当前账户的 Key 列表：`id`、`name`、`keyPrefix`、`status`、`createdAt`、`lastUsedAt`、`effectiveExpiresAt` 和 `hasIpLimits`。不返回完整 Key 或校验哈希。 |
| `POST` | `/api/customer/keys` | `name` | 需要会话与 CSRF 校验。创建成功返回 HTTP 201，以及 `apiKey` 摘要和仅在本次响应出现的 `secret` 完整 Key。 |
| `GET` | `/api/customer/keys/{keyId}/access` | 无 | 查询个人策略、版本和合并后的限制状态。 |
| `PUT` | `/api/customer/keys/{keyId}/access` | `revision`、`allowedIps`、`expiresAt` | 完整替换本人设置的限制。 |
| `POST` | `/api/customer/keys/{keyId}/rotate` | `revision` | 轮换本人启用中的 Key，返回策略和一次性 `secret`。 |
| `GET` | `/api/customer/security/events` | 可选查询参数 `before` | 返回本人的 `events` 和 `hasMore`，按 ID 逆序，每页最多 20 项。 |
| `PUT` | `/api/customer/keys/{keyId}/disable` | 无 | 需要会话与 CSRF 校验；只允许停用当前账户自己的 Key。成功返回 `{"disabled":true}`。 |

`status` 为 `active`、`disabled` 或 `deleted`；`deleted` 表示管理员已删除但系统为保留历史而留下的 Key 记录。下列 curl 命令中的 Cookie、Origin 和 CSRF 环境变量应从当前同源登录会话取得；浏览器工作台会自动携带 Cookie。

创建示例：

```bash
curl "$BASE_URL/api/customer/keys" \
  -H "Cookie: $TOC_COOKIE" \
  -H "Origin: $TOC_ORIGIN" \
  -H "X-CSRF-Token: $TOC_CSRF" \
  -H "Content-Type: application/json" \
  -d '{"name":"生产服务"}'
```

`secret` 仅在创建或轮换成功的响应中展示一次。请立即保存到受保护的密钥存储中。业务接口使用 `Authorization: Bearer <完整业务 Key>`，工作台会话仅用于账户接口。

### 白名单、到期与轮换

先读取 `access`。只读字段 `boundIp` 是已绑定的出口 IP，未绑定时为 `null`。使用返回的整数 `revision` 提交修改，冲突时返回 `409 api_key_revision_conflict`。请先重新读取并核对新策略。`allowedIps` 最多包含 64 条 IPv4、IPv6 或网络起始地址正确的 CIDR，空数组清除本人设置的白名单。白名单限定首次绑定范围，绑定后仍会逐次校验。修改白名单不会解除绑定，排除已绑定地址后会拒绝所有来源。`expiresAt` 是带时区的未来时间，传 `null` 解除本人设置的到期限制。

```json
{
  "revision": 0,
  "allowedIps": ["192.0.2.10", "2001:db8:42::/48"],
  "expiresAt": null
}
```

请将示例地址换成应用服务器的真实出口地址。个人规则和管理员规则分别校验，取最早到期时间。`otherRestrictions` 表示另一方也设置了限制。`effectiveExpiresAt`、`hasIpLimits`、`canRotate` 和 `keyPrefix` 分别表示实际到期时间、是否另设 IP 白名单、能否轮换和当前前缀。到期或网络不符会在计费前返回 `401 api_key_expired` 或 `403 api_key_ip_denied`。非法到期时间返回 `422 invalid_key_expiry`。

轮换后旧密钥立即失效，新密钥首次鉴权时重新绑定一个出口 IP。原 ID、项目、白名单、有效期、用量和账本保留。已停用的密钥不能轮换，返回 `409 api_key_rotation_forbidden`。安全记录包含 `id`、`action`、`createdAt`、可空的 `sourceIp` 和 `keyName`。下一页使用上一页最后一条的 `id` 作为 `before`。记录可用于核对登录、绑定、密码重置、退出和密钥变更。

停用示例：

```bash
curl -X PUT "$BASE_URL/api/customer/keys/$KEY_ID/disable" \
  -H "Cookie: $TOC_COOKIE" \
  -H "Origin: $TOC_ORIGIN" \
  -H "X-CSRF-Token: $TOC_CSRF"
```

Key 停用后业务鉴权会立即拒绝该 Key。Key 记录及已产生的任务、用量和账务关联会保留；重复停用返回成功。跨账户 Key 与不存在的 Key 均返回 HTTP 404 `toc_api_key_not_found`，不泄漏目标记录状态。Key 创建期间若共享项目、账户或工作台启用条件不可用，返回 HTTP 503 `toc_workbench_unavailable`。

Key 名称为空或超过 100 个字符时返回 HTTP 422 参数校验错误，不会创建 Key。

### 账户钱包与用量历史

账户免费额度由平台普通管理员手动发放，客户不能在线充值。账户下所有 Key 共享可用余额；余额、预占和账本均从当前工作台会话确定账户，不接受客户提交账户 ID。

| 方法 | 路径 | 查询字段 | 说明 |
|---|---|---|---|
| `GET` | `/api/customer/wallet` | `limit`（1–200，默认 100） | 返回 `wallet` 当前可用余额与预占、最近的只读 `ledger`，以及状态为 `reserved` 或 `pending_review` 的 `reservations`。 |
| `GET` | `/api/customer/usage` | `startDate`、`endDate`（`YYYY-MM-DD`，含首尾日期）、`keyId`、`model`、`limit`（1–200，默认 100） | 按 UTC 记录时间、所属 Key 和模型筛选真实用量，返回 `usage`、`limit` 和 `statistics`。 |

金额和微元均以十进制字符串返回。用量项包含 Key 名称、模型、结果状态、`usageStatus`、非空的真实计量字段、`usageUnit`，以及预占状态、预占金额和最终 `billedYuan`。`usageStatus` 可为 `known`、`partial` 或 `unknown`；未知计量值及尚未结算的 `billedYuan` 为 `null`，不会按零估算。只有存在已结算钱包预占时才返回最终扣款金额。

停用 Key 的历史仍可查询。`keyId` 不属于当前账户时只返回空列表，不泄露 Key 是否存在；缺少会话返回 HTTP 401 `customer_session_required`。非法日期或开始日期晚于结束日期返回 HTTP 422。钱包和用量查询均为只读，不需要 CSRF 写令牌。

注册、重发验证码和密码重置请求会对已存在、未知或不适用的邮箱返回通用消息，不能据此判断账户是否存在。验证码错误最多尝试 5 次，60 秒内不可重复发送，每账户每小时最多发送 5 封；重发会使此前的验证码失效。登录时，密码错误、邮箱未验证或账户已停用均返回相同的 HTTP 401 `invalid_customer_credentials`。登录失败次数过多时返回 HTTP 429 `toc_login_rate_limited`，响应包含整数秒 `Retry-After`。验证码及重置令牌过期、已使用或无效时分别返回 HTTP 400 `invalid_email_code`、`invalid_email_token` 和 `invalid_password_reset_token`。

登录创建 `toc_session`（HttpOnly）和 `toc_csrf` Cookie，路径均为 `/`，SameSite 为 `Lax`；是否设置 Secure 属性由 `TOC_COOKIE_SECURE` 控制，生产环境必须启用。会话同时受空闲时限和绝对时限约束，默认分别为 30 分钟和 12 小时，活动请求会刷新空闲时限但不能超过绝对时限。浏览器应从登录或 `GET /api/customer/auth/session` 响应取得 `csrfToken`，后续写请求把它放入 `X-CSRF-Token` 请求头。

除登录方式查询、用户名或邮箱注册与登录、邮箱验证与重发、手机登录及其验证码申请、微信登录发起与完成、邮箱密码重置申请与完成、凭恢复码重置用户名密码外，`/api/customer/*` 需要有效的 `toc_session` Cookie。所有需要会话的写请求（包括生成恢复码）还必须带有与配置的 `TOC_PUBLIC_BASE_URL` 同源的 `Origin`，并同时提交与 `toc_csrf` Cookie 匹配的 `X-CSRF-Token`。不匹配或缺少来源/令牌时返回 HTTP 403 `customer_csrf_failed`。工作台接口响应设置 `Cache-Control: no-store`。

业务错误采用 `{"error":{"code":"...","message":"..."}}` 结构；客户认证接口的参数校验错误采用 `{"detail":[{"loc":[...],"msg":"...","type":"..."}]}`，不会回显密码、令牌或其他提交字段。常见状态码包括：HTTP 401 `customer_session_required`（会话缺失、过期或已撤销）、HTTP 401 `invalid_customer_credentials`、HTTP 403 `customer_csrf_failed`、HTTP 422 `invalid_email` / `invalid_customer_password`，以及 HTTP 503 `toc_workbench_unavailable`（注册、验证、登录或密码重置接口所需的共享项目、事务邮件或启用条件未就绪）。

### 凭据边界

- 工作台账户使用 `toc_session` 与 `toc_csrf` Cookie，仅认证 `/api/customer/*` 工作台接口。
- 模型、素材和业务 API 仍要求 `Authorization: Bearer vap_live_*`；ToC 账户 Cookie 不会自动变成业务 Key，管理员 Cookie 也不能调用 `/v1/*`。
- 管理控制台使用独立 Session、管理 CSRF 令牌和角色授权；ToC 账户 Cookie 与业务 Bearer Key 都不能访问管理功能。
- 超级管理员账户管理属于内部运营功能，不属于客户工作台 API。
