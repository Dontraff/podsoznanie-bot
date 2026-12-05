import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  CashRegister,
  MagnifyingGlass,
  Minus,
  Plus,
  UserCircle,
} from "@phosphor-icons/react";
import { api, ApiError } from "../api";
import { dateTime, num, points as pointsWord, rub, visits as visitsWord } from "../format";
import { useBackButton } from "../hooks";
import { haptic } from "../tg";
import type {
  AdminBaseStats,
  AdminGuestDetail,
  GuestSummary,
  HistoryItem,
  StatsPeriod,
} from "../types";

const PERIOD_DAYS: Record<StatsPeriod, number> = { week: 7, month: 30 };

export function AdminGuestsScreen({ onOpenCashier }: { onOpenCashier: (cardNumber: string) => void }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState<GuestSummary[]>([]);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(true);
  const [loading, setLoading] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  const [statsPeriod, setStatsPeriod] = useState<StatsPeriod>("week");
  const [stats, setStats] = useState<AdminBaseStats | null>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [statsLoading, setStatsLoading] = useState(false);

  const [detail, setDetail] = useState<AdminGuestDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [adjustOpen, setAdjustOpen] = useState<"add" | "sub" | null>(null);
  const [adjustAmount, setAdjustAmount] = useState("");
  const [adjustComment, setAdjustComment] = useState("");
  const [adjustError, setAdjustError] = useState<string | null>(null);
  const [adjusting, setAdjusting] = useState(false);

  const debounce = useRef<ReturnType<typeof setTimeout> | null>(null);
  const limit = 50;

  const loadStats = useCallback(async (period: StatsPeriod = statsPeriod) => {
    setStatsLoading(true);
    try {
      setStatsError(null);
      setStats(await api.adminStats(PERIOD_DAYS[period]));
    } catch (e) {
      setStatsError(e instanceof ApiError ? e.message : "Не удалось загрузить статистику");
    } finally {
      setStatsLoading(false);
    }
  }, [statsPeriod]);

  const loadList = useCallback(
    async (reset: boolean) => {
      const off = reset ? 0 : offset;
      setLoading(true);
      setListError(null);
      try {
        const res = await api.adminGuests({ q: q.trim() || undefined, limit, offset: off });
        setItems((prev) => (reset ? res.items : [...prev, ...res.items]));
        setOffset(off + res.items.length);
        setHasMore(res.items.length >= limit);
      } catch (e) {
        setListError(e instanceof ApiError ? e.message : "Не удалось загрузить базу");
      } finally {
        setLoading(false);
      }
    },
    [q, offset],
  );

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  useEffect(() => {
    if (debounce.current) clearTimeout(debounce.current);
    debounce.current = setTimeout(() => {
      setOffset(0);
      loadList(true);
    }, 320);
    return () => {
      if (debounce.current) clearTimeout(debounce.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- debounced search
  }, [q]);

  const openGuest = async (g: GuestSummary) => {
    setDetailLoading(true);
    setDetail(null);
    haptic.tap();
    try {
      const data = await api.adminGuest(g.tg_id);
      setDetail(data);
    } catch (e) {
      setListError(e instanceof ApiError ? e.message : "Не удалось открыть карточку");
    } finally {
      setDetailLoading(false);
    }
  };

  const closeDetail = () => {
    setDetail(null);
    setAdjustOpen(null);
    setAdjustAmount("");
    setAdjustComment("");
    setAdjustError(null);
  };

  useBackButton(detail ? closeDetail : null);

  const submitAdjust = async () => {
    if (!detail || !adjustOpen) return;
    const raw = parseInt(adjustAmount.replace(/\D/g, "") || "0", 10);
    if (raw <= 0) {
      setAdjustError("Укажи сумму");
      return;
    }
    const amount = adjustOpen === "add" ? raw : -raw;
    if (amount < 0 && !adjustComment.trim()) {
      setAdjustError("При списании нужен комментарий");
      return;
    }
    setAdjusting(true);
    setAdjustError(null);
    try {
      const res = await api.adminAdjust({
        user_id: detail.guest.tg_id,
        amount,
        comment: adjustComment.trim(),
      });
      haptic.success();
      const refreshed = await api.adminGuest(detail.guest.tg_id);
      setDetail({
        guest: { ...refreshed.guest, balance: res.balance },
        history: refreshed.history,
      });
      setAdjustOpen(null);
      setAdjustAmount("");
      setAdjustComment("");
      await Promise.all([loadList(true), loadStats()]);
    } catch (e) {
      haptic.error();
      setAdjustError(e instanceof ApiError ? e.message : "Не удалось выполнить операцию");
    } finally {
      setAdjusting(false);
    }
  };

  if (detailLoading) {
    return (
      <div className="stack">
        <div className="panel">
          <div className="skeleton skeleton-row" />
          <div className="skeleton skeleton-row" />
        </div>
      </div>
    );
  }

  if (detail) {
    const g = detail.guest;
    return (
      <div className="stack">
        <section className="panel guest reveal">
          <div className="guest-head">
            <UserCircle size={40} weight="duotone" />
            <div className="guest-main">
              <div className="guest-name">{g.name}</div>
              <div className="muted">
                {g.card_number}
                {g.phone ? ` · ${g.phone}` : ""}
              </div>
            </div>
            <span className={`tier-badge tier-${g.tier.name.toLowerCase()}`}>{g.tier.name}</span>
          </div>
          <div className="guest-stats">
            <div>
              <div className="muted">Баланс</div>
              <div className="guest-stat">{num(g.balance)}</div>
            </div>
            <div>
              <div className="muted">Визиты</div>
              <div className="guest-stat">
                {g.visits} {visitsWord(g.visits)}
              </div>
            </div>
            <div>
              <div className="muted">Оплачено</div>
              <div className="guest-stat">{rub(g.total_spent)}</div>
            </div>
          </div>
          {g.created_at && <p className="muted hint">В клубе с {dateTime(g.created_at)}</p>}
        </section>

        <section className="panel reveal" style={{ animationDelay: "50ms" }}>
          <div className="btn-row">
            <button type="button" className="btn btn-ghost" onClick={() => setAdjustOpen("add")}>
              <Plus size={18} weight="bold" /> Начислить
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setAdjustOpen("sub")}>
              <Minus size={18} weight="bold" /> Списать
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onOpenCashier(g.card_number.replace(/\s/g, ""))}
            >
              <CashRegister size={18} weight="duotone" /> В кассу
            </button>
          </div>
        </section>

        {adjustOpen && (
          <section className="panel reveal" style={{ animationDelay: "80ms" }}>
            <h3 className="section-title section-title-tight">
              {adjustOpen === "add" ? "Начисление баллов" : "Списание баллов"}
            </h3>
            <label className="field">
              <span className="field-label">Сумма</span>
              <input
                className="input input-lg"
                inputMode="numeric"
                value={adjustAmount}
                onChange={(e) => setAdjustAmount(e.target.value)}
                autoFocus
              />
            </label>
            <label className="field">
              <span className="field-label">Комментарий{adjustOpen === "sub" ? " *" : ""}</span>
              <input
                className="input"
                value={adjustComment}
                onChange={(e) => setAdjustComment(e.target.value)}
                placeholder={adjustOpen === "sub" ? "Причина списания" : "Необязательно"}
              />
            </label>
            {adjustError && (
              <p className="error" role="alert">
                {adjustError}
              </p>
            )}
            <AdjustActions
              adjusting={adjusting}
              onCancel={() => {
                setAdjustOpen(null);
                setAdjustError(null);
              }}
              onSubmit={submitAdjust}
            />
          </section>
        )}

        <section className="reveal" style={{ animationDelay: "120ms" }}>
          <h2 className="section-title">Последние операции</h2>
          <GuestHistory items={detail.history} />
        </section>

        <button type="button" className="btn btn-ghost btn-block" onClick={closeDetail}>
          <ArrowLeft size={18} weight="bold" /> К списку
        </button>
      </div>
    );
  }

  return (
    <div className="stack">
      <BaseStatsPanel
        stats={stats}
        error={statsError}
        period={statsPeriod}
        loading={statsLoading}
        onPeriod={(p) => {
          setStatsPeriod(p);
          haptic.tap();
          loadStats(p);
        }}
      />

      <section className="panel reveal" style={{ animationDelay: "40ms" }}>
        <h2 className="section-title section-title-tight">База гостей</h2>
        <form
          className="search"
          onSubmit={(e) => {
            e.preventDefault();
            setOffset(0);
            loadList(true);
          }}
        >
          <input
            className="input"
            placeholder="Имя, карта или телефон"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Поиск гостя"
          />
          <button type="submit" className="btn btn-ghost" aria-label="Найти" disabled={loading}>
            <MagnifyingGlass size={20} weight="bold" />
          </button>
        </form>
        {listError && (
          <p className="error" role="alert">
            {listError}
          </p>
        )}
      </section>

      <section className="reveal" style={{ animationDelay: "80ms" }}>
        {loading && items.length === 0 ? (
          <div className="panel">
            <div className="skeleton skeleton-row" />
            <div className="skeleton skeleton-row" />
          </div>
        ) : items.length === 0 ? (
          <div className="panel empty">
            <UserCircle size={32} weight="duotone" />
            <div className="empty-title">Гостей не найдено</div>
          </div>
        ) : (
          <ul className="panel history guest-list">
            {items.map((g) => (
              <li key={g.tg_id}>
                <button type="button" className="guest-list-row" onClick={() => openGuest(g)}>
                  <div className="guest-list-main">
                    <div className="guest-list-name">{g.name}</div>
                    <div className="muted">
                      {g.card_number} · {g.visits} {visitsWord(g.visits)} · {g.tier.name}
                    </div>
                  </div>
                  <ListBalance balance={g.balance} />
                </button>
              </li>
            ))}
          </ul>
        )}
        {hasMore && items.length > 0 && (
          <button type="button" className="btn btn-ghost btn-block" disabled={loading} onClick={() => loadList(false)}>
            {loading ? "Загрузка…" : "Показать ещё"}
          </button>
        )}
      </section>
    </div>
  );
}

function BaseStatsPanel({
  stats,
  error,
  period,
  loading,
  onPeriod,
}: {
  stats: AdminBaseStats | null;
  error: string | null;
  period: StatsPeriod;
  loading: boolean;
  onPeriod: (p: StatsPeriod) => void;
}) {
  if (error && !stats) {
    return (
      <section className="panel reveal">
        <p className="error" role="alert">
          {error}
        </p>
      </section>
    );
  }
  if (!stats) {
    return (
      <section className="panel reveal">
        <div className="skeleton skeleton-row" />
        <div className="skeleton skeleton-row" />
      </section>
    );
  }

  const f = stats.finance;
  const periodLabel = period === "week" ? "за неделю" : "за месяц";
  const newShare = stats.guests_total ? Math.round((stats.by_visits.new / stats.guests_total) * 100) : 0;
  const regularShare = stats.guests_total ? Math.round((stats.by_visits.regular / stats.guests_total) * 100) : 0;
  const weeks = stats.weeks ?? [];
  const maxWeekRevenue = Math.max(1, ...weeks.map((w) => w.revenue));

  return (
    <section className={`panel base-stats reveal${loading ? " is-stats-loading" : ""}`} aria-label="Статистика базы">
      <div className="base-stats-head">
        <h2 className="section-title section-title-tight">Сводка</h2>
        <div className="period-switch" role="tablist" aria-label="Период сводки">
          <button
            type="button"
            role="tab"
            aria-selected={period === "week"}
            className={`period-switch-btn${period === "week" ? " is-on" : ""}`}
            onClick={() => onPeriod("week")}
          >
            Неделя
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={period === "month"}
            className={`period-switch-btn${period === "month" ? " is-on" : ""}`}
            onClick={() => onPeriod("month")}
          >
            Месяц
          </button>
        </div>
      </div>

      <div className="base-stats-hero" aria-label={`Оплачено ${periodLabel}`}>
        <div className="muted">{period === "week" ? "Оплачено за неделю" : "Оплачено за месяц"}</div>
        <div className="base-stats-hero-value">{rub(f.revenue_period)}</div>
        <div className="base-stats-hero-sub muted">
          {num(f.checks_period)} чеков · всего за всё время {rub(f.revenue_total)}
        </div>
      </div>

      <div className="base-stats-block">
        <div className="base-stats-label">За период</div>
        <div className="base-stats-grid">
          <StatCell label="Баллы на счетах" value={num(f.points_liability)} />
          <StatCell label="Регистрации" value={num(stats.new_registrations)} />
          <StatCell label="Начислено" value={`+${num(f.points_earned_period)}`} />
          <StatCell label="Списано" value={`−${num(f.points_spent_period)}`} />
        </div>
      </div>

      <div className="base-stats-block">
        <div className="base-stats-label">Гости</div>
        <div className="base-stats-grid base-stats-grid-2">
          <StatCell label="Новые (0–1 визит)" value={`${num(stats.by_visits.new)} · ${newShare}%`} />
          <StatCell
            label={`Постоянные (от ${stats.by_visits.regular_from})`}
            value={`${num(stats.by_visits.regular)} · ${regularShare}%`}
          />
        </div>
        <div className="base-stats-meta muted">
          В базе {num(stats.guests_total)}
          {stats.never_visited > 0 ? `, без визитов ${num(stats.never_visited)}` : ""}
        </div>
      </div>

      {period === "month" && weeks.length > 0 && (
        <div className="base-stats-block">
          <div className="base-stats-label">По неделям</div>
          <ul className="week-rhythm">
            {weeks.map((w) => (
              <li key={w.start} className="week-rhythm-row">
                <div className="week-rhythm-top">
                  <span className="week-rhythm-dates">{w.label}</span>
                  <span className="week-rhythm-sum">{rub(w.revenue)}</span>
                </div>
                <div className="week-rhythm-track" aria-hidden>
                  <div
                    className="week-rhythm-fill"
                    style={{ width: `${Math.max(4, Math.round((w.revenue / maxWeekRevenue) * 100))}%` }}
                  />
                </div>
                <div className="week-rhythm-meta muted">
                  {num(w.checks)} чеков
                  {w.registrations > 0 ? ` · +${num(w.registrations)} гостей` : ""}
                  {w.points_earned ? ` · +${num(w.points_earned)} баллов` : ""}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

function StatCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="base-stat-cell">
      <div className="muted">{label}</div>
      <div className="base-stat-value">{value}</div>
    </div>
  );
}

function ListBalance({ balance }: { balance: number }) {
  return (
    <span className="guest-list-balance">
      {num(balance)} {pointsWord(balance)}
    </span>
  );
}

function AdjustActions({
  adjusting,
  onCancel,
  onSubmit,
}: {
  adjusting: boolean;
  onCancel: () => void;
  onSubmit: () => void;
}) {
  return (
    <div className="btn-row">
      <button type="button" className="btn btn-ghost" onClick={onCancel} disabled={adjusting}>
        Отмена
      </button>
      <button type="button" className="btn btn-primary" onClick={onSubmit} disabled={adjusting}>
        {adjusting ? "Сохраняем…" : "Применить"}
      </button>
    </div>
  );
}

function GuestHistory({ items }: { items: HistoryItem[] }) {
  if (!items.length) {
    return (
      <div className="panel empty">
        <div className="muted">Операций пока нет</div>
      </div>
    );
  }
  return (
    <ul className="panel history">
      {items.map((h) => (
        <li key={h.id} className="history-row">
          <div className="history-main">
            <div className="history-title">{h.title}</div>
            <div className="muted">
              {h.amount > 0 ? "+" : ""}
              {num(h.amount)} · {h.subtitle} · {dateTime(h.created_at)}
            </div>
          </div>
        </li>
      ))}
    </ul>
  );
}
