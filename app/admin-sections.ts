export type ConsoleSection = {
  id: string;
  label: string;
  title: string;
  description: string;
};

export type ConsoleNavGroup = {
  id: string;
  label: string;
  items: readonly ConsoleSection[];
};

const onboarding = {
  id: "onboarding", label: "客户开通中心", title: "客户开通中心",
  description: "在同一张开通单中核对项目、授权渠道并签发客户密钥。",
};

export const operatorNavGroups: readonly ConsoleNavGroup[] = [
  {
    id: "workspace",
    label: "工作台",
    items: [
      { id: "overview", label: "概览", title: "概览", description: "查看当前项目、请求与模型用量。" },
      { id: "key-risks", label: "风险告警", title: "风险告警", description: "排查密钥共用、访问被拒和批量生成的异常信号。" },
    ],
  },
  {
    id: "resources",
    label: "资源管理",
    items: [
      onboarding,
      { id: "key-requests", label: "开通申请", title: "开通申请", description: "审核个人及企业的 Key 和试用额度申请，跟踪领取进度。" },
      { id: "enterprises", label: "企业客户", title: "企业客户", description: "授权企业邮箱查看多个项目的 Key、用量和账单。" },
      { id: "ark-keys", label: "官 Key 与分账", title: "官 Key 与分账", description: "管理火山方舟官 Key 和企业查账授权，按资源核对上游金额。" },
      { id: "projects", label: "项目", title: "项目", description: "将业务资源映射到火山引擎项目。" },
      { id: "keys", label: "API Keys", title: "API Keys", description: "管理客户业务 Key、归属项目与状态。" },
      { id: "models", label: "项目模型", title: "项目模型", description: "为项目配置模型能力和可用供应商渠道。" },
    ],
  },
  {
    id: "usage",
    label: "用量与计费",
    items: [
      { id: "logs", label: "调用日志", title: "调用记录", description: "按项目、Key 与状态检索请求。" },
      { id: "rate-limits", label: "模型限流", title: "请求速率", description: "管理每个 Key 的模型 QPS 并查看拦截记录。" },
      { id: "prices", label: "模型价格", title: "模型价目", description: "查看当前可用模型的计费方式和基础价格。" },
      { id: "billing", label: "计费账单", title: "计费账单", description: "复核月度用量、价目、调整项与结算状态。" },
      { id: "quotas", label: "额度与用量", title: "额度控制", description: "查看实际用量并设置项目与 Key 额度。" },
    ],
  },
  {
    id: "guides",
    label: "开发者",
    items: [
      { id: "integration", label: "接入说明", title: "API 接入说明", description: "浏览客户 API 鉴权、请求和错误码文档。" },
    ],
  },
];

export const adminSections = [
  { id: "admins", label: "安全管理", title: "超级管理员控制中心", description: "管理 TOTP、登录告警与会话安全。" },
  { id: "admin-users", label: "管理员账号", title: "管理员账号管理", description: "管理管理员账号与工作台登录账户。" },
  { id: "admin-login-username", label: "账号密码", title: "账号密码", description: "管理个人工作台的用户名注册和密码登录。" },
  { id: "admin-login-wechat", label: "第三方登录", title: "第三方登录", description: "配置个人工作台的微信扫码和微信内授权。" },
  { id: "admin-login-phone", label: "短信设置", title: "短信设置", description: "管理中国大陆手机号注册和验证码登录。" },
  { id: "admin-login-email", label: "邮箱注册", title: "邮箱注册", description: "设置个人和企业工作台的注册验证码与密码找回邮件。" },
  { id: "admin-volc", label: "火山项目凭证", title: "火山项目凭证管理", description: "核验项目所属的火山用户，管理素材访问权限和凭证版本。" },
  { id: "admin-ark-cloud", label: "火山批量开户", title: "火山子账号与项目管理", description: "按主账号批量建立资源项目、IAM 子用户与项目权限，核验方舟模型开通状态。" },
  { id: "admin-channels", label: "供应商渠道", title: "供应商渠道管理", description: "管理客户项目的上游凭证与路由渠道。" },
  { id: "admin-ark-bills", label: "火山分账配置", title: "火山方舟分账配置", description: "管理国内方舟的只读账单账号，将 API Key 资源 ID 关联到供应商渠道。" },
  { id: "admin-rates", label: "全局模型价目", title: "全局模型价格管理", description: "维护全局模型价格及其生效月份。" },
  { id: "admin-monitor", label: "磁盘与邮件", title: "磁盘监控与邮件通知", description: "查看后台采集状态并配置容量告警。" },
  { id: "admin-backups", label: "备份与恢复", title: "数据备份与恢复", description: "校验备份文件并执行受控数据库恢复。" },
  { id: "admin-audits", label: "安全审计", title: "管理员安全审计记录", description: "追溯登录、账号变更和敏感安全操作。" },
] as const satisfies readonly ConsoleSection[];

export const superAdminNavGroups: readonly ConsoleNavGroup[] = [
  { id: "identity", label: "身份与安全", items: adminSections.slice(0, 2) },
  { id: "login", label: "登录与注册", items: adminSections.filter((item) => item.id.startsWith("admin-login-")) },
  { id: "platform", label: "平台运维", items: [onboarding, ...adminSections.filter((item) => ["admin-volc", "admin-ark-cloud", "admin-channels", "admin-ark-bills", "admin-rates", "admin-monitor", "admin-backups"].includes(item.id))] },
  { id: "records", label: "审计记录", items: adminSections.filter((item) => item.id === "admin-audits") },
];

export type AdminSection = typeof adminSections[number]["id"];

export function isAdminSection(value: string): value is AdminSection {
  return adminSections.some((section) => section.id === value);
}
