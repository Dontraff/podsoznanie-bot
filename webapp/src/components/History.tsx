import { ArrowCounterClockwise, ArrowDownLeft, ArrowUpRight, Gift, Receipt } from "@phosphor-icons/react";
import { dateTime, num } from "../format";
import type { HistoryItem } from "../types";

const ICONS = {
  earn: <ArrowDownLeft size={18} weight="bold" />,
  spend: <ArrowUpRight size={18} weight="bold" />,
  manual: <Gift size={18} weight="duotone" />,
  cancel: <ArrowCounterClockwise size={18} weight="bold" />,
};

export function History({ items }: { items: HistoryItem[] }) {
  return (
    <section aria-label="История операций">
      <h2 className="section-title">История</h2>
      {items.length === 0 ? (
        <div className="panel empty">
          <Receipt size={32} weight="duotone" />
          <div className="empty-title">Здесь появятся твои баллы</div>
          <div className="muted">Покажи QR-код карты при оплате, и кэшбэк начислится автоматически</div>
        </div>
      ) : (
        <ul className="panel history">
          {items.map((h) => (
            <li key={h.id} className="history-row">
              <span className={`history-icon is-${h.amount >= 0 ? "plus" : "minus"}`}>{ICONS[h.type]}</span>
              <div className="history-main">
                <div className="history-title">{h.title}</div>
                <div className="muted">
                  {h.subtitle ? `${h.subtitle} · ` : ""}
                  {dateTime(h.created_at)}
                </div>
              </div>
              <span className={`history-amount is-${h.amount >= 0 ? "plus" : "minus"}`}>
                {h.amount >= 0 ? "+" : "−"}
                {num(Math.abs(h.amount))}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
