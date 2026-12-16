"use client";

import { CheckCircle2, CircleDollarSign, LoaderCircle, RefreshCw, RotateCcw, Wallet, X } from "lucide-react";
import { FormEvent, useCallback, useEffect, useState } from "react";

import type { AdminApi } from "./admin-api";
import DialogBackdrop from "./dialog-backdrop";

type WalletAccount = {
  accountId: string;
  email: string;
  username?: string;
  wechatBound?: boolean;
  status: "active" | "pending_email" | "disabled";
  emailVerifiedAt?: string | null;
  phoneMasked?: string | null;
  createdAt: string;
  availableMicros: string;
  availableYuan: string;
  reservedMicros: string;
  reservedYuan: string;
  reviewRequired?: boolean;
  reviewReason?: string | null;
  keyCount: number;
  activeKeyCount: number;
};

type LedgerEntry = {
  id: string;
  entryType: "grant" | "adjustment" | "reserve" | "release" | "charge";
  amountYuan: string;
  availableDeltaYuan: string;
  reservedDeltaYuan: string;
  sourceType: string;
  reason: string;
  actorAdminId?: string | null;
  createdAt: string;
};

type PendingReview = {
  reservationId: string;
  usageId?: string | null;
  model: string;
  operation: string;
  reviewReason?: string | null;
  usageStatus?: string | null;
  reservedYuan: string;
  actualYuan?: string | null;
  additionalChargeYuan: string;
  availableYuan: string;
  settlementSupported: boolean;
  usage: {
    inputTokens?: number | null;
    cachedInputTokens?: number | null;
    outputTokens?: number | null;
    generatedImages?: number | null;
    videoSeconds?: number | null;
    videoWidth?: number | null;
    videoHeight?: number | null;
  };
  createdAt: string;
};

type OperationDraft = {
  amount: string;
  reason: string;
  password: string;
  sourceId: string;
};

function newSourceId() {
  return `wallet-${globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`}`;
}

function emptyDraft(): OperationDraft {
  return { amount: "", reason: "", password: "", sourceId: newSourceId() };
}

function money(value: string) {
  return `¥${value}`;
}

function formatTime(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value.endsWith("Z") || value.includes("+") ? value : `${value}Z`);
  return Number.isFinite(date.getTime())
    ? new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short" }).format(date)
    : "—";
}

function usageDescription(review: PendingReview) {
  const usage = review.usage;
  const details = [
    usage.inputTokens != null ? `输入 ${usage.inputTokens} Token` : "",
    usage.outputTokens != null ? `输出 ${usage.outputTokens} Token` : "",
    usage.generatedImages != null ? `生成 ${usage.generatedImages} 张图片` : "",
    usage.videoSeconds != null ? `视频 ${usage.videoSeconds} 秒` : "",
    usage.videoWidth && usage.videoHeight ? `${usage.videoWidth}×${usage.videoHeight}` : "",
  ].filter(Boolean);
  return details.join("  /  ") || "系统记录的计量明细不完整";
}

const entryNames: Record<LedgerEntry["entryType"], string> = {
  grant: "管理员发放",
  adjustment: "额度更正",
  reserve: "用量预占",
  release: "预占释放",
  charge: "用量扣款",
};

export default function TocWalletAdmin({ adminApi }: { adminApi: AdminApi }) {
  const [accounts, setAccounts] = useState<WalletAccount[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState("");
  const [entries, setEntries] = useState<LedgerEntry[]>([]);
  const [reviews, setReviews] = useState<PendingReview[]>([]);
  const [loadingAccounts, setLoadingAccounts] = useState(true);
  const [loadingEntries, setLoadingEntries] = useState(false);
  const [loadingReviews, setLoadingReviews] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [grantDraft, setGrantDraft] = useState<OperationDraft>(emptyDraft);
  const [adjustDraft, setAdjustDraft] = useState<OperationDraft>(emptyDraft);
  const [reverseEntry, setReverseEntry] = useState<LedgerEntry | null>(null);
  const [reverseReason, setReverseReason] = useState("撤销错误额度记录");
  const [reversePassword, setReversePassword] = useState("");
  const [reviewToSettle, setReviewToSettle] = useState<PendingReview | null>(null);
  const [reviewReason, setReviewReason] = useState("已核对系统记录的真实用量，按请求价目快照结算");
  const [reviewPassword, setReviewPassword] = useState("");

  const selectedAccount = accounts.find((account) => account.accountId === selectedAccountId) ?? null;

  const loadAccounts = useCallback(async () => {
    try {
      const data = await adminApi("/api/internal/billing/toc/accounts");
      const nextAccounts = (data.accounts ?? []) as WalletAccount[];
      setAccounts(nextAccounts);
      if (nextAccounts.length > 0) setLoadingEntries(true);
      setSelectedAccountId((current) =>
        nextAccounts.some((account) => account.accountId === current)
          ? current
          : nextAccounts[0]?.accountId ?? "",
      );
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "ToC 账户加载失败");
    } finally {
      setLoadingAccounts(false);
    }
  }, [adminApi]);

  const loadEntries = useCallback(async (accountId: string) => {
    if (!accountId) return;
    try {
      const data = await adminApi(`/api/internal/billing/toc/accounts/${encodeURIComponent(accountId)}/ledger`);
      setEntries((data.entries ?? []) as LedgerEntry[]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "额度账本加载失败");
      setEntries([]);
    } finally {
      setLoadingEntries(false);
    }
  }, [adminApi]);

  const loadReviews = useCallback(async (accountId: string) => {
    if (!accountId) {
      setReviews([]);
      setLoadingReviews(false);
      return;
    }
    setLoadingReviews(true);
    try {
      const data = await adminApi(`/api/internal/billing/toc/accounts/${encodeURIComponent(accountId)}/wallet/reviews`);
      setReviews((data.reviews ?? []) as PendingReview[]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "待核对用量加载失败");
      setReviews([]);
    } finally {
      setLoadingReviews(false);
    }
  }, [adminApi]);

  useEffect(() => {
    void Promise.resolve().then(() => loadAccounts());
  }, [loadAccounts]);

  useEffect(() => {
    void Promise.resolve().then(() => loadEntries(selectedAccountId));
  }, [loadEntries, selectedAccountId]);

  useEffect(() => {
    void Promise.resolve().then(() => loadReviews(selectedAccountId));
  }, [loadReviews, selectedAccountId]);

  const refresh = async () => {
    setLoadingAccounts(true);
    setLoadingEntries(true);
    await loadAccounts();
    if (selectedAccountId) await Promise.all([loadEntries(selectedAccountId), loadReviews(selectedAccountId)]);
  };

  const submitGrant = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedAccount) return;
    setBusy("grant");
    setError("");
    setMessage("");
    try {
      const data = await adminApi(
        `/api/internal/billing/toc/accounts/${encodeURIComponent(selectedAccount.accountId)}/wallet/grants`,
        {
          method: "POST",
          body: JSON.stringify({
            amountYuan: grantDraft.amount,
            sourceId: grantDraft.sourceId,
            reason: grantDraft.reason,
            currentPassword: grantDraft.password,
          }),
        },
      );
      const result = data.wallet as { availableYuan: string };
      setMessage(`额度已发放，可用余额 ${money(result.availableYuan)}`);
      setGrantDraft(emptyDraft());
      await Promise.all([loadAccounts(), loadEntries(selectedAccount.accountId), loadReviews(selectedAccount.accountId)]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "额度发放失败");
    } finally {
      setBusy("");
    }
  };

  const submitAdjustment = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedAccount) return;
    setBusy("adjust");
    setError("");
    setMessage("");
    try {
      const data = await adminApi(
        `/api/internal/billing/toc/accounts/${encodeURIComponent(selectedAccount.accountId)}/wallet/adjustments`,
        {
          method: "POST",
          body: JSON.stringify({
            deltaYuan: adjustDraft.amount,
            sourceId: adjustDraft.sourceId,
            reason: adjustDraft.reason,
            currentPassword: adjustDraft.password,
          }),
        },
      );
      const result = data.wallet as { availableYuan: string };
      setMessage(`额度已更正，可用余额 ${money(result.availableYuan)}`);
      setAdjustDraft(emptyDraft());
      await Promise.all([loadAccounts(), loadEntries(selectedAccount.accountId), loadReviews(selectedAccount.accountId)]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "额度更正失败");
    } finally {
      setBusy("");
    }
  };

  const submitReverse = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedAccount || !reverseEntry) return;
    setBusy("reverse");
    setError("");
    setMessage("");
    try {
      const data = await adminApi(
        `/api/internal/billing/toc/accounts/${encodeURIComponent(selectedAccount.accountId)}/wallet/ledger/${encodeURIComponent(reverseEntry.id)}/reverse`,
        {
          method: "POST",
          body: JSON.stringify({ reason: reverseReason, currentPassword: reversePassword }),
        },
      );
      const result = data.wallet as { availableYuan: string };
      setMessage(`冲销记录已追加，可用余额 ${money(result.availableYuan)}`);
      setReverseEntry(null);
      setReversePassword("");
      await Promise.all([loadAccounts(), loadEntries(selectedAccount.accountId), loadReviews(selectedAccount.accountId)]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "额度冲销失败");
    } finally {
      setBusy("");
    }
  };

  const submitReviewSettlement = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedAccount || !reviewToSettle) return;
    setBusy("review");
    setError("");
    setMessage("");
    try {
      const data = await adminApi(
        `/api/internal/billing/toc/accounts/${encodeURIComponent(selectedAccount.accountId)}/wallet/reviews/${encodeURIComponent(reviewToSettle.reservationId)}/settle`,
        {
          method: "POST",
          body: JSON.stringify({ reason: reviewReason, currentPassword: reviewPassword }),
        },
      );
      const result = data.review as { actualYuan: string; wallet: { availableYuan: string }; reviewRequired: boolean };
      setMessage(`真实用量已结算 ${money(result.actualYuan)}；${result.reviewRequired ? "账户仍有待核对记录" : "账户已解除冻结"}，可用余额 ${money(result.wallet.availableYuan)}`);
      setReviewToSettle(null);
      setReviewPassword("");
      await Promise.all([loadAccounts(), loadEntries(selectedAccount.accountId), loadReviews(selectedAccount.accountId)]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "待核对用量结算失败");
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="tocWalletAdmin">
      <section className="panel tocWalletHero">
        <div className="tocWalletHeroIcon"><Wallet size={22} /></div>
        <div>
          <h3>ToC 免费额度</h3>
          <p>由普通管理员手动发放；客户账户下的全部 API Key 共用同一余额。</p>
        </div>
        <button className="secondary" onClick={() => void refresh()} disabled={loadingAccounts || Boolean(busy)}>
          <RefreshCw size={15} className={loadingAccounts ? "spin" : ""} /> 刷新账户
        </button>
      </section>

      {error && <div className="formError tocWalletNotice" role="alert">{error}<button onClick={() => setError("")} aria-label="关闭"><X size={14} /></button></div>}
      {message && <div className="successBanner tocWalletNotice" role="status"><CheckCircle2 size={16} />{message}</div>}

      <div className="tocWalletLayout">
        <section className="panel tocWalletAccountPanel">
          <header className="panelHead">
            <div><span className="relaySectionLabel"><CircleDollarSign size={14} />账户余额</span><h3>客户账户</h3></div>
            <span>{accounts.length} 个账户</span>
          </header>
          {loadingAccounts ? (
            <div className="tocWalletEmpty"><LoaderCircle className="spin" size={20} />正在加载账户…</div>
          ) : accounts.length === 0 ? (
            <div className="tocWalletEmpty">暂无 ToC 账户</div>
          ) : (
            <div className="tocWalletAccountList">
              {accounts.map((account) => (
                <button
                  key={account.accountId}
                  className={`tocWalletAccount ${selectedAccountId === account.accountId ? "selected" : ""}`}
                  onClick={() => { setLoadingEntries(true); setSelectedAccountId(account.accountId); }}
                  aria-pressed={selectedAccountId === account.accountId}
                >
                  <span className="tocWalletAccountIdentity"><b>{account.username || account.email || account.phoneMasked || (account.wechatBound ? "微信用户" : account.accountId)}</b><small>{account.accountId}</small></span>
                  <span className={`billingStatus ${account.reviewRequired ? "disabled" : account.status === "active" ? "enabled" : "disabled"}`}>{account.reviewRequired ? "待核对" : account.status === "active" ? "有效" : account.status === "pending_email" ? "待验证" : "已停用"}</span>
                  <span className="tocWalletBalance"><small>可用余额</small><strong>{money(account.availableYuan)}</strong></span>
                  <span className="tocWalletAccountMeta">预占 {money(account.reservedYuan)}  /  活跃 Key {account.activeKeyCount}/{account.keyCount}</span>
                </button>
              ))}
            </div>
          )}
        </section>

        {selectedAccount ? (
          <>
            <section className="panel tocWalletOperations">
              <header className="panelHead">
                <div><span className="relaySectionLabel"><CircleDollarSign size={14} />额度操作</span><h3>{selectedAccount.username || selectedAccount.email || selectedAccount.phoneMasked || selectedAccount.accountId}</h3><p>可用 {money(selectedAccount.availableYuan)}  /  预占 {money(selectedAccount.reservedYuan)}</p></div>
                <span className={`billingStatus ${selectedAccount.status === "active" ? "enabled" : "disabled"}`}>{selectedAccount.status === "active" ? "可发放" : "不可发放"}</span>
              </header>
              {selectedAccount.reviewRequired && <div className="formError tocWalletNotice" role="alert">该账户的模型调用已冻结，待核对原因：{selectedAccount.reviewReason || "真实费用超过请求预占上限"}</div>}
              <div className="tocWalletForms">
                <form onSubmit={(event) => void submitGrant(event)}>
                  <h4>发放免费额度</h4>
                  <label>发放金额（元）<input type="number" min="0.000001" step="0.000001" value={grantDraft.amount} onChange={(event) => setGrantDraft({ ...grantDraft, amount: event.target.value })} required /></label>
                  <label>发放原因<input value={grantDraft.reason} onChange={(event) => setGrantDraft({ ...grantDraft, reason: event.target.value })} maxLength={500} required /></label>
                  <label>当前管理员密码<input type="password" autoComplete="current-password" value={grantDraft.password} onChange={(event) => setGrantDraft({ ...grantDraft, password: event.target.value })} required /></label>
                  <button className="primary" disabled={busy === "grant" || selectedAccount.status !== "active"}>{busy === "grant" ? <LoaderCircle size={15} className="spin" /> : <CircleDollarSign size={15} />}发放额度</button>
                </form>
                <form onSubmit={(event) => void submitAdjustment(event)}>
                  <h4>额度更正</h4>
                  <label>调整金额（元，负数为扣减）<input type="number" step="0.000001" value={adjustDraft.amount} onChange={(event) => setAdjustDraft({ ...adjustDraft, amount: event.target.value })} required /></label>
                  <label>更正原因<input value={adjustDraft.reason} onChange={(event) => setAdjustDraft({ ...adjustDraft, reason: event.target.value })} maxLength={500} required /></label>
                  <label>当前管理员密码<input type="password" autoComplete="current-password" value={adjustDraft.password} onChange={(event) => setAdjustDraft({ ...adjustDraft, password: event.target.value })} required /></label>
                  <button className="secondary" disabled={busy === "adjust"}>{busy === "adjust" ? <LoaderCircle size={15} className="spin" /> : <RotateCcw size={15} />}追加更正</button>
                </form>
              </div>
            </section>

            {(selectedAccount.reviewRequired || reviews.length > 0) && (
              <section className="panel tocWalletReviews">
                <header className="panelHead">
                  <div><span className="relaySectionLabel"><CircleDollarSign size={14} />真实用量核对</span><h3>待核对记录</h3><p>结算只能使用系统保存的成功用量和请求受理时的价目快照。</p></div>
                  <span className="billingStatus disabled">模型调用已暂停</span>
                </header>
                {loadingReviews ? <div className="tocWalletEmpty"><LoaderCircle className="spin" size={20} />正在加载待核对记录…</div> : reviews.length === 0 ? <div className="tocWalletEmpty">账户已冻结，但没有可展示的待核对记录。请联系系统维护人员检查预占账本。</div> : (
                  <div className="tocWalletReviewList">
                    {reviews.map((review) => (
                      <article className="tocWalletReviewRow" key={review.reservationId}>
                        <div className="tocWalletReviewIdentity"><b>{review.model}  /  {review.operation}</b><small>{usageDescription(review)}</small><code>{review.reservationId}</code></div>
                        <div className="tocWalletReviewAmounts"><span>原预占 <b>{money(review.reservedYuan)}</b></span><span>真实费用 <b>{review.actualYuan ? money(review.actualYuan) : "待确认"}</b></span><span>需追加余额 <b>{money(review.additionalChargeYuan)}</b></span></div>
                        {review.settlementSupported ? <button className="primary" onClick={() => { setReviewToSettle(review); setReviewPassword(""); }} disabled={Boolean(busy)}>核对并结算</button> : <span className="tocWalletReviewUnavailable">用量或价目快照不完整，暂不能结算</span>}
                      </article>
                    ))}
                  </div>
                )}
              </section>
            )}

            <section className="panel tocWalletLedger">
              <header className="panelHead"><div><span className="relaySectionLabel"><RotateCcw size={14} />不可变账本</span><h3>额度记录</h3><p>更正和冲销会追加记录，原始账本不会被覆盖或删除。</p></div></header>
              {loadingEntries ? <div className="tocWalletEmpty"><LoaderCircle className="spin" size={20} />正在加载账本…</div> : entries.length === 0 ? <div className="tocWalletEmpty">该账户还没有额度记录</div> : (
                <div className="tocWalletLedgerList">
                  {entries.map((entry) => (
                    <article className="tocWalletLedgerRow" key={entry.id}>
                      <div><b>{entryNames[entry.entryType] ?? entry.entryType}</b><small>{entry.reason}</small><code>{entry.id}</code></div>
                      <strong className={entry.availableDeltaYuan.startsWith("-") ? "negative" : "positive"}>{entry.availableDeltaYuan.startsWith("-") ? "" : "+"}{money(entry.availableDeltaYuan)}</strong>
                      <small>{formatTime(entry.createdAt)}</small>
                      {(entry.entryType === "grant" || entry.entryType === "adjustment") && <button className="secondary" onClick={() => { setReverseEntry(entry); setReversePassword(""); }} disabled={Boolean(busy)}><RotateCcw size={14} />冲销</button>}
                    </article>
                  ))}
                </div>
              )}
            </section>
          </>
        ) : !loadingAccounts && accounts.length > 0 ? (
          <section className="panel tocWalletEmptyPanel">选择一个账户查看额度和操作记录。</section>
        ) : null}
      </div>

      {reverseEntry && (
        <DialogBackdrop>
          <section className="tocWalletReverseDialog" role="dialog" aria-modal="true" aria-labelledby="toc-wallet-reverse-title">
            <header><span><RotateCcw size={19} /></span><div><h3 id="toc-wallet-reverse-title">冲销额度记录</h3><p>系统会追加一条反向账本，不会删除原记录。</p></div><button className="iconButton" onClick={() => setReverseEntry(null)} aria-label="关闭冲销对话框"><X size={16} /></button></header>
            <p className="tocWalletReverseValue">{entryNames[reverseEntry.entryType]}  /  {money(reverseEntry.availableDeltaYuan)}</p>
            <form onSubmit={(event) => void submitReverse(event)}>
              <label>冲销原因<input value={reverseReason} onChange={(event) => setReverseReason(event.target.value)} maxLength={500} required /></label>
              <label>当前管理员密码<input type="password" autoComplete="current-password" value={reversePassword} onChange={(event) => setReversePassword(event.target.value)} required /></label>
              <footer><button type="button" className="secondary" onClick={() => setReverseEntry(null)}>取消</button><button className="primary" disabled={busy === "reverse"}>{busy === "reverse" ? <LoaderCircle size={15} className="spin" /> : <RotateCcw size={15} />}确认冲销</button></footer>
            </form>
          </section>
        </DialogBackdrop>
      )}

      {reviewToSettle && (
        <DialogBackdrop>
          <section className="tocWalletReverseDialog" role="dialog" aria-modal="true" aria-labelledby="toc-wallet-review-title">
            <header><span><CircleDollarSign size={19} /></span><div><h3 id="toc-wallet-review-title">核对并结算真实用量</h3><p>{reviewToSettle.model}  /  {formatTime(reviewToSettle.createdAt)}</p></div><button className="iconButton" onClick={() => setReviewToSettle(null)} aria-label="关闭核对对话框"><X size={16} /></button></header>
            <div className="tocWalletReviewSummary"><span>原预占 {money(reviewToSettle.reservedYuan)}</span><span>系统核算真实费用 {money(reviewToSettle.actualYuan ?? "0.000000")}</span><span>需从可用余额追加 {money(reviewToSettle.additionalChargeYuan)}</span><small>{usageDescription(reviewToSettle)}</small></div>
            <p className="tocWalletReviewHint">系统会重新核算上游成功用量与受理时价目。若可用余额不足，请先关闭本窗口发放额度，再重新核对。</p>
            <form onSubmit={(event) => void submitReviewSettlement(event)}>
              <label>核对说明<input value={reviewReason} onChange={(event) => setReviewReason(event.target.value)} maxLength={500} required /></label>
              <label>当前管理员密码<input type="password" autoComplete="current-password" value={reviewPassword} onChange={(event) => setReviewPassword(event.target.value)} required /></label>
              <footer><button type="button" className="secondary" onClick={() => setReviewToSettle(null)}>取消</button><button className="primary" disabled={busy === "review"}>{busy === "review" ? <LoaderCircle size={15} className="spin" /> : <CheckCircle2 size={15} />}确认真实用量并结算</button></footer>
            </form>
          </section>
        </DialogBackdrop>
      )}
    </div>
  );
}
