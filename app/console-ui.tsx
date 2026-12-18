import type { ReactNode } from "react";
import { Inbox } from "lucide-react";

export function ConsoleBrand() {
  return (
    <span className="consoleWordmark">
      <span className="consoleBrandMark" aria-hidden="true" />
      <span>
        <strong>星辰平台</strong>
        <span className="consoleByline"><span>瑞池传媒</span> · <span lang="en">RICH MEDIA</span></span>
      </span>
    </span>
  );
}

type ActionSlot = ReactNode;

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
