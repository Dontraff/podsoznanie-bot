import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowCounterClockwise,
  CheckCircle,
  MagnifyingGlass,
  QrCode,
  Cake,
  UserCircle,
} from "@phosphor-icons/react";
import { api, ApiError } from "../api";
import { dateTime, num, points as pointsWord, rub } from "../format";
import { useBackButton } from "../hooks";
import { canScanQr, confirm, haptic, scanQr } from "../tg";
import type { GuestForStaff, Purchase } from "../types";

const newKey = () =>
  crypto.randomUUID?.() ?? `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`;

type Done = { purchase: Purchase; balance: number; guest: GuestForStaff };

export function StaffScreen({
  role,
  maxShare,
  initialQuery,
  onQueryConsumed,
}: {
  role: "cashier" | "admin";
  maxShare: number;
  initialQuery?: string | null;
  onQueryConsumed?: () => void;
}) {
  const [guest, setGuest] = useState<GuestForStaff | null>(null);
  const [query, setQuery] = useState("");
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);

  const [checkRaw, setCheckRaw] = useState("");
  const [points, setPoints] = useState(0);
  const [key, setKey] = useState(newKey);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [done, setDone] = useState<Done | null>(null);

  const [recent, setRecent] = useState<Purchase[] | null>(null);

  const loadRecent = useCallback(() => {
    api.recent().then(setRecent).catch(() => setRecent([]));
  }, []);
  useEffect(loadRecent, [loadRecent]);

  useEffect(() => {
    const q = initialQuery?.trim();
    if (!q) return;
    lookup({ query: q }).finally(() => onQueryConsumed?.());
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one-shot preset from admin base
  }, [initialQuery]);

  const reset = useCallback(() => {
    setGuest(null);
    setDone(null);
    setCheckRaw("");
    setPoints(0);
    setSubmitError(null);
    setKey(newKey());
    loadRecent();
  }, [loadRecent]);

  useBackButton(guest || done ? reset : null);

  const lookup = async (p: { qr?: string; query?: string }) => {
    setSearching(true);
    setLookupError(null);
    try {
      const g = await api.lookup(p);
      haptic.success();
      setGuest(g);
      setQuery("");
    } catch (e) {
      haptic.error();
      setLookupError(e instanceof ApiError ? e.message : "Не удалось найти гостя");
    } finally {
      setSearching(false);
    }
  };

  const onScan = async () => {
    haptic.tap();
    const text = await scanQr("Наведи камеру на QR-код с карты гостя");
    if (text) lookup({ qr: text });
  };

  const check = Math.min(1_000_000, parseInt(checkRaw.replace(/\D/g, "") || "0", 10));
  const maxPoints = guest ? Math.max(0, Math.min(guest.balance, Math.floor(check * maxShare))) : 0;
  const spend = Math.min(points, maxPoints);
  const calc = useMemo(() => {
    const paid = check - spend;
    const percent = guest?.percent_now ?? 0;
    return { paid, percent, earned: Math.floor((paid * percent) / 100) };
  }, [check, spend, guest]);

  const submit = async () => {
    if (!guest || check <= 0 || submitting) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const res = await api.purchase({ user_id: guest.tg_id, check, points: spend, key });
      if (!res.created) {
        haptic.error();
        setSubmitError("Эта операция уже была проведена. Обнови ключ и попробуй снова.");
        setKey(newKey());
        return;
      }
      haptic.success();
      setDone({ purchase: res.purchase, balance: res.balance, guest });
    } catch (e) {
      haptic.error();
      setSubmitError(e instanceof ApiError ? e.message : "Не удалось провести операцию");
    } finally {
      setSubmitting(false);
    }
  };

  const cancelPurchase = async (p: Purchase) => {
    const ok = await confirm(`Отменить покупку ${p.name ?? ""} на ${rub(p.check_amount)}? Баллы вернутся к прежнему состоянию.`);
    if (!ok) return;
    try {
      await api.cancel(p.id);
      haptic.success();
      loadRecent();
    } catch (e) {
      haptic.error();
      setLookupError(e instanceof ApiError ? e.message : "Не удалось отменить покупку");
    }
  };

  if (done) {
    const p = done.purchase;
    return (
      <div className="stack">
        <section className="panel success reveal">
          <div className="success-icon">
            <CheckCircle size={48} weight="duotone" />
          </div>
          <h2 className="success-title">Операция проведена</h2>
          <p className="muted">{done.guest.name} получит уведомление в боте</p>
          <div className="summary">
            <Row label="Чек" value={rub(p.check_amount)} />
            {p.points_spent > 0 && <Row label="Оплачено баллами" value={`−${num(p.points_spent)}`} />}
            <Row label="Оплачено деньгами" value={rub(p.paid_amount)} />
            <Row label={`Начислено (${p.percent}%)`} value={`+${num(p.earned)}`} accent />
            <Row label="Баланс гостя" value={`${num(done.balance)} ${pointsWord(done.balance)}`} />
          </div>
          <button type="button" className="btn btn-primary btn-block" onClick={reset}>
            Следующий гость
          </button>
        </section>
      </div>
    );
  }

  if (guest) {
    return (
      <div className="stack">
        <section className="panel guest reveal">
          <div className="guest-head">
            <UserCircle size={40} weight="duotone" />
            <div className="guest-main">
              <div className="guest-name">{guest.name}</div>
              <div className="muted">
                {guest.card_number} · {guest.phone_masked}
              </div>
            </div>
            <span className={`tier-badge tier-${guest.tier.name.toLowerCase()}`}>{guest.tier.name}</span>
          </div>
          <div className="guest-stats guest-stats-cashier">
            <div>
              <div className="muted">Баланс</div>
              <div className="guest-stat">{num(guest.balance)}</div>
            </div>
            <div>
              <div className="muted">Визиты</div>
              <div className="guest-stat">{num(guest.visits)}</div>
            </div>
            <div>
              <div className="muted">Кэшбэк</div>
              <div className="guest-stat">
                {guest.percent_now}%
                {guest.birthday.active && (
                  <span className="pill pill-gold">
                    <Cake size={12} weight="fill" /> ДР
                  </span>
                )}
              </div>
            </div>
          </div>
        </section>

        <section className="panel reveal" style={{ animationDelay: "60ms" }}>
          <label className="field">
            <span className="field-label">Сумма чека</span>
            <div className="input-wrap">
              <input
                className="input input-lg"
                inputMode="numeric"
                placeholder="0"
                value={checkRaw ? num(check) : ""}
                onChange={(e) => {
                  setCheckRaw(e.target.value);
                  setSubmitError(null);
                }}
                autoFocus
                aria-label="Сумма чека в рублях"
              />
              <span className="input-suffix">₽</span>
            </div>
          </label>

          <div className="field">
            <div className="field-row">
              <span className="field-label">Списать баллы</span>
              <span className="field-value">
                {num(spend)} <span className="muted">из {num(maxPoints)}</span>
              </span>
            </div>
            <input
              type="range"
              className="range"
              min={0}
              max={Math.max(maxPoints, 1)}
              step={1}
              value={spend}
              disabled={maxPoints === 0}
              onChange={(e) => {
                setPoints(Number(e.target.value));
                haptic.select();
              }}
              style={{ ["--fill" as string]: `${maxPoints ? (spend / maxPoints) * 100 : 0}%` }}
              aria-label="Сколько баллов списать"
            />
            <div className="chips">
              <button type="button" className={`chip ${spend === 0 ? "is-on" : ""}`} onClick={() => setPoints(0)}>
                Не списывать
              </button>
              <button
                type="button"
                className={`chip ${spend === maxPoints && maxPoints > 0 ? "is-on" : ""}`}
                onClick={() => setPoints(maxPoints)}
                disabled={maxPoints === 0}
              >
                Максимум
              </button>
            </div>
            {guest.balance > 0 && check > 0 && maxPoints < guest.balance && (
              <p className="hint">Баллами можно оплатить не больше {Math.round(maxShare * 100)}% чека</p>
            )}
          </div>

          <div className="summary">
            <Row label="К оплате деньгами" value={rub(calc.paid)} big />
            <Row label={`Начислится (${calc.percent}%)`} value={`+${num(calc.earned)}`} accent />
          </div>

          {submitError && (
            <p className="error" role="alert">
              {submitError}
            </p>
          )}

          <button
            type="button"
            className="btn btn-primary btn-block"
            onClick={submit}
            disabled={check <= 0 || submitting}
          >
            {submitting ? "Проводим…" : check > 0 ? `Провести ${rub(check)}` : "Введите сумму чека"}
          </button>
        </section>
      </div>
    );
  }

  return (
    <div className="stack">
      <section className="panel reveal">
        <h2 className="section-title section-title-tight">Новая операция</h2>
        {canScanQr() ? (
          <button type="button" className="btn btn-primary btn-block btn-tall" onClick={onScan} disabled={searching}>
            <QrCode size={24} weight="duotone" /> Сканировать карту гостя
          </button>
        ) : (
          <p className="muted">Сканер QR работает в мобильном Telegram. Здесь можно найти гостя по номеру.</p>
        )}

        <form
          className="search"
          onSubmit={(e) => {
            e.preventDefault();
            if (query.trim()) lookup({ query });
          }}
        >
          <input
            className="input"
            inputMode="tel"
            placeholder="Номер карты или телефон"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setLookupError(null);
            }}
            aria-label="Номер карты или телефон гостя"
          />
          <button type="submit" className="btn btn-ghost" disabled={!query.trim() || searching} aria-label="Найти">
            <MagnifyingGlass size={20} weight="bold" />
          </button>
        </form>
        {lookupError && (
          <p className="error" role="alert">
            {lookupError}
          </p>
        )}
      </section>

      <section className="reveal" style={{ animationDelay: "60ms" }}>
        <h2 className="section-title">{role === "admin" ? "Последние операции" : "Мои операции"}</h2>
        {recent === null ? (
          <div className="panel">
            <div className="skeleton skeleton-row" />
            <div className="skeleton skeleton-row" />
            <div className="skeleton skeleton-row" />
          </div>
        ) : recent.length === 0 ? (
          <div className="panel empty">
            <QrCode size={32} weight="duotone" />
            <div className="empty-title">Операций пока нет</div>
            <div className="muted">Отсканируй карту гостя, чтобы провести первую покупку</div>
          </div>
        ) : (
          <ul className="panel history">
            {recent.map((p) => (
              <li key={p.id} className={`history-row ${p.canceled_at ? "is-canceled" : ""}`}>
                <div className="history-main">
                  <div className="history-title">
                    {p.name} · {rub(p.check_amount)}
                  </div>
                  <div className="muted">
                    {p.canceled_at ? "Отменена · " : ""}
                    {p.points_spent > 0 ? `−${num(p.points_spent)} · ` : ""}+{num(p.earned)} · {dateTime(p.created_at)}
                  </div>
                </div>
                {role === "admin" && !p.canceled_at && (
                  <button type="button" className="icon-btn" onClick={() => cancelPurchase(p)} aria-label="Отменить покупку">
                    <ArrowCounterClockwise size={18} weight="bold" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Row({ label, value, accent, big }: { label: string; value: string; accent?: boolean; big?: boolean }) {
  return (
    <div className={`summary-row ${big ? "is-big" : ""}`}>
      <span className="muted">{label}</span>
      <span className={accent ? "accent" : ""}>{value}</span>
    </div>
  );
}
