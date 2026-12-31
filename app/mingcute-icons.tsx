import icons from "./mingcute-data.json";
import { Building2, ClipboardList, CloudCog, Inbox, KeyRound, Mail, MessagesSquare, ReceiptText, Smartphone } from "lucide-react";

const sectionIcons: Record<string, typeof Mail> = {
  onboarding: ClipboardList,
  "key-requests": Inbox,
  enterprises: Building2,
  "ark-keys": ReceiptText, "admin-ark-cloud": CloudCog,
  "admin-login-username": KeyRound, "admin-login-wechat": MessagesSquare,
  "admin-login-phone": Smartphone, "admin-login-email": Mail,
};

// MingCute Icons 3.1.0, Apache-2.0: https://github.com/mingcute-design/mingcute-icons
// Original license: app/MINGCUTE-LICENSE.txt.
const navigationIcons: Record<string, keyof typeof icons> = {
  overview: "dashboard", "key-risks": "shield", projects: "folder", keys: "key-1", logs: "file-check",
  models: "ai", "rate-limits": "chart-bar", prices: "coin", billing: "bill",
  quotas: "settings-1", integration: "book", admins: "shield", "admin-users": "user-1",
  "admin-volc": "key-1", "admin-channels": "server", "admin-ark-bills": "bill", "admin-rates": "coin", "admin-monitor": "drive",
  "admin-backups": "database-backup", "admin-audits": "file-check",
};

export function MingCuteIcon({ name, active = false, size = 18 }: { name: string; active?: boolean; size?: number }) {
  const SectionIcon = sectionIcons[name];
  if (SectionIcon) return <SectionIcon size={size} aria-hidden="true" strokeWidth={active ? 2.4 : 2} />;
  const icon = icons[navigationIcons[name] ?? "shield"];
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" focusable="false">
    {icon[active ? "filled" : "regular"].map((element, index) => <path key={index} {...element.attributes} />)}
  </svg>;
}
