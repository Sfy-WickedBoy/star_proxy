import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ArrowDownRegular, ArrowToUpRegular, ArrowUpRegular } from "@mingcute/react/core-regular";
import { Search, X } from "./icons";
import { defaults, mandatory, visibleColumns, type BillGroup, type Column, type TableSettings } from "./bill-options";

export function BillDialog({ title, variant, children, close, busy }: {
  title: string; variant: string; children: ReactNode; close: () => void; busy?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const node = ref.current!;
    const trigger = document.activeElement;
    if (node.showModal) node.showModal();
    else node.setAttribute("open", "");
    return () => {
      node.close?.();
      if (trigger instanceof HTMLElement) trigger.focus({ preventScroll: true });
    };
  }, []);
  return createPortal(<dialog ref={ref} aria-labelledby={id} className={"billDialog " + variant}
    onCancel={event => { event.preventDefault(); event.stopPropagation(); if (!busy) close(); }}>
    <header><h2 id={id}>{title}</h2>
      <button type="button" className="billIcon" aria-label={"关闭" + title} disabled={busy} onClick={close}><X size={20} /></button>
    </header>
    {children}
  </dialog>, document.body);
}

export function ColumnPicker({ columns, selected, change, required = [] }: {
  columns: Column[]; selected: string[]; change: (value: string[]) => void; required?: string[];
}) {
  const [active, setActive] = useState(true);
  const [search, setSearch] = useState("");
  const drag = useRef<string[]>([]);
  const query = search.trim().toLowerCase();
  const pool = active ? visibleColumns(columns, selected) : columns.filter(c => !selected.includes(c.id));
  const matched = pool.filter(c => (c.group + c.label + c.id).toLowerCase().includes(query));
  // Preserve the exact user-defined order even when columns cross group boundaries.
  const groups: Column[][] = [];
  for (const column of matched) {
    const previous = groups.at(-1);
    if (previous?.[0].group === column.group) previous.push(column);
    else groups.push([column]);
  }
  function toggle(ids: string[]) {
    change(active ? selected.filter(id => required.includes(id) || !ids.includes(id)) : [...selected, ...ids]);
  }
  function move(ids: string[], target: number) {
    if (!ids.length || target < 0 || target >= selected.length) return;
    const next = selected.filter(id => !ids.includes(id));
    next.splice(target, 0, ...ids);
    change(next);
  }
  function movers(ids: string[], name: string, block = false) {
    if (!active || query) return null;
    const start = selected.indexOf(ids[0]);
    return <span className="columnMoves">
      {block ? <button type="button" aria-label={"置顶" + name} title="整组置顶" disabled={!start}
        onClick={() => move(ids, 0)}><ArrowToUpRegular size={16} /></button> : <>
        <button type="button" aria-label={"上移" + name} disabled={!start} title="上移"
          onClick={() => move(ids, start - 1)}><ArrowUpRegular size={15} /></button>
        <button type="button" aria-label={"下移" + name} disabled={start === selected.length - 1} title="下移"
          onClick={() => move(ids, start + 1)}><ArrowDownRegular size={15} /></button>
      </>}
      <span className="columnGrip" draggable title="拖动调整顺序" aria-hidden="true"
        onDragStart={event => {
          drag.current = ids;
          event.dataTransfer.effectAllowed = "move";
          event.dataTransfer.setData("text/plain", ids.join(","));
        }} onDragEnd={() => { drag.current = []; }} />
    </span>;
  }
  function drop(id: string) {
    if (!drag.current.includes(id)) move(drag.current, selected.indexOf(id));
    drag.current = [];
  }
  return <div className="billPicker">
    <div className="billPickerHead">
      <div className="billSegments" role="group" aria-label="列状态">
        <button type="button" aria-pressed={active} onClick={() => setActive(true)}>已选列 <b>{selected.length}</b></button>
        <button type="button" aria-pressed={!active} onClick={() => setActive(false)}>未选列 <b>{columns.length - selected.length}</b></button>
      </div>
      <button type="button" className="billLink" disabled={!matched.some(c => !required.includes(c.id))}
        onClick={() => toggle(matched.map(c => c.id))}>{active ? "移除" : "添加"}{query ? "匹配列" : "全部"}</button>
    </div>
    <label className="billSearch"><Search size={17} /><input type="search" aria-label="搜索列" placeholder="搜索列名称或分组"
      value={search} onChange={e => setSearch(e.target.value)} /></label>
    <div className="billColumnList" key={String(active)}>
      {groups.map(group => {
        const ids = group.map(c => c.id);
        return <section key={ids[0]} aria-label={group[0].group}>
          <div className="billGroupName" onDragOver={e => e.preventDefault()} onDrop={() => drop(ids[0])}>
            {group[0].group}
            {active ? movers(ids, group[0].group, true) :
              <button type="button" className="billLink" onClick={() => toggle(ids)}>添加整组</button>}
          </div>
          {group.map(c => <div className="billColumnChoice" key={c.id}
            onDragOver={e => e.preventDefault()} onDrop={() => drop(c.id)}>
            <label title={required.includes(c.id) ? "基础列，必须保留" : undefined}>
              <input type="checkbox" checked={active} disabled={required.includes(c.id)}
              onChange={() => toggle([c.id])} />{c.label}</label>
            {movers([c.id], c.label)}
          </div>)}
        </section>;
      })}
      {!matched.length && <p className="billHint">{query ? "没有匹配的列" : active ? "在未选列中添加字段" : "已选择全部列"}</p>}
    </div>
  </div>;
}

export function SettingsDialog({ columns, settings, group, multi, apply, close }: {
  columns: Column[]; settings: TableSettings; group: BillGroup; multi: boolean;
  apply: (next: TableSettings) => void; close: () => void;
}) {
  const [draft, setDraft] = useState(settings);
  const [reset, setReset] = useState(0);
  const toggle = (field: "wrap" | "header" | "first" | "last", label: string) =>
    <label className="billSwitch">
      <input type="checkbox" role="switch" checked={draft[field]} onChange={() => setDraft({ ...draft, [field]: !draft[field] })} />
      {label}
    </label>;
  return <BillDialog title="表格设置" variant="billSettings" close={close}>
    <div className="billSettingsBody">
      <div className="billSwitches">
        <div><h3>基础设置</h3>{toggle("wrap", "自动换行")}</div>
        <div><h3>冻结设置</h3>{toggle("header", "首行")}{toggle("first", "首列")}{toggle("last", "末列")}</div>
      </div>
      <div className="billVisible">
        <h3>选择可见列</h3>
        <ColumnPicker key={reset} columns={columns} selected={draft.visible} required={mandatory(group)}
          change={visible => setDraft({ ...draft, visible })} />
      </div>
    </div>
    <footer><button type="button" className="button billReset" onClick={() => {
        setDraft(defaults(group, multi)); setReset(reset + 1);
      }}>恢复默认</button>
      <button type="button" className="button" onClick={close}>取消</button>
      <button type="button" className="button primary" onClick={() => apply(draft)}>确定</button>
    </footer>
  </BillDialog>;
}
