import { useState } from "react";
import { timeLabel } from "./portal-utils";
import { useCustomerData } from "./use-customer-data";

const events: Record<string, string> = {
  "login.email": "邮箱登录",
  "login.username": "账号密码登录",
  "username.registered": "用户名注册",
  "login.wechat": "微信快捷登录",
  "wechat.bound": "绑定微信",
  "login.phone": "手机验证码登录",
  "phone.bound": "绑定手机号",
  "password.reset": "重置登录密码",
  "recovery.issued": "生成一次性恢复码",
  "logout": "退出工作台",
  "key.created": "创建 API Key",
  "key.claimed": "领取已审批的 API Key",
  "key.rotated": "轮换 API Key",
  "key.disabled": "停用 API Key",
  "key.access": "调整访问设置",
  "key.operator_access": "管理员调整访问限制",
  "key.operator_disabled": "管理员停用 API Key",
  "mcp.create": "创建 MCP 专用 Key",
  "mcp.authorize": "授权 MCP 客户端",
  "mcp.disconnect": "断开 MCP 连接",
  "mcp.generation_on": "开启 MCP 生成与任务权限",
  "mcp.generation_off": "关闭 MCP 生成与任务权限",
  "mcp.deny": "拒绝 MCP 授权",
  "mcp.revoke": "客户端撤销 MCP 授权",
  "mcp.code_reuse": "授权码重复使用，已断开连接",
  "mcp.refresh_reuse": "刷新令牌重复使用，已断开连接",
  "mcp.export": "生成 MCP 账单链接",
  "mcp.download": "使用 MCP 账单链接",
};

type SecurityEvent = {
  id: number; action: string; sourceIp: string | null; keyName: string | null; createdAt: string;
};

export function SecurityEvents() {
  const [pages, setPages] = useState<number[]>([]);
  const before = pages.at(-1);
  const history = useCustomerData<{ events: SecurityEvent[]; hasMore: boolean }>(
    "/api/customer/security/events" + (before ? `?before=${before}` : ""),
  );
  const entries = history.data?.events ?? [];
  const last = entries.at(-1);

  return (
    <section className="securityEvents" aria-labelledby="event-heading" aria-busy={history.loading}>
      <div className="sectionLabel">
        <h2 id="event-heading">安全记录</h2>
        <button className="textButton" disabled={history.loading} onClick={() => {
          if (pages.length) setPages([]); else history.reload();
        }}>刷新记录</button>
      </div>
      {history.loading ? <p role="status">正在加载记录…</p> : history.error ?
        <p role="alert">无法加载安全记录，请重试。</p> : !entries.length ? <p>暂无安全记录。</p> : (
          <ol>
            {entries.map((item) => (
              <li key={item.id}>
                <div><b>{events[item.action] || item.action}</b>{item.keyName && <span> · {item.keyName}</span>}</div>
                <span>{item.sourceIp}</span>
                <time dateTime={item.createdAt}>{timeLabel(item.createdAt)}</time>
              </li>
            ))}
          </ol>
        )}
      {(pages.length > 0 || history.data?.hasMore) && <div className="eventPager">
        <button className="button" disabled={!pages.length || history.loading} onClick={() => setPages(pages.slice(0,-1))}>上一页</button>
        <button className="button" disabled={!history.data?.hasMore || !last} onClick={() => last && setPages([...pages, last.id])}>下一页</button>
      </div>}
    </section>
  );
}
