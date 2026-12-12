import type { ReactNode } from "react";
import { Inbox } from "lucide-react";

type ActionSlot = ReactNode;

export function ConsoleBrand() {
  return (
    <span className="consoleWordmark">
      <svg width="36" height="36" viewBox="0 0 36 36" aria-hidden="true" fill="currentColor">
        <path d="M15 4C17 15 19 17 30 19C19 21 17 23 15 34C13 23 11 21 0 19C11 17 13 15 15 4Z" />
        <path d="M29 0C30 5 31 6 36 7C31 8 30 9 29 14C28 9 27 8 22 7C27 6 28 5 29 0Z" />
      </svg>
      Star Proxy
    </span>
  );
}

export function ConsolePageHeading({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ActionSlot;
}) {
  return (
    <header className="consolePageHeading">
      <div>
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      {actions && <div className="consolePageActions">{actions}</div>}
    </header>
  );
}

export function ConsoleSectionHeading({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ActionSlot;
}) {
  return (
    <header className="consoleSectionHeading">
      <div><h3>{title}</h3>{description && <p>{description}</p>}</div>
      {actions && <div className="consoleSectionActions">{actions}</div>}
    </header>
  );
}

export function ConsoleMetrics({
  items,
}: {
  items: Array<{ label: string; icon: ReactNode; value: ReactNode; note?: string; busy?: boolean; valueLabel?: string }>;
}) {
  return (
    <div className="consoleMetrics" aria-label="关键指标">
      {items.map((item) => (
        <article className="consoleMetric" key={item.label} aria-busy={item.busy ?? false}>
          <span>{item.icon}{item.label}</span>
          <strong aria-label={item.valueLabel}>{item.value}</strong>
          {item.note && <small>{item.note}</small>}
        </article>
      ))}
    </div>
  );
}

export function ConsoleEmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ActionSlot;
}) {
  return (
    <div className="consoleEmptyState">
      <Inbox size={32} aria-hidden="true" />
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {action && <div>{action}</div>}
    </div>
  );
}

export function ConsoleLoadingState({ label }: { label: string }) {
  return <div className="consoleLoadingState" role="status" aria-live="polite"><span aria-hidden="true" />{label}</div>;
}
