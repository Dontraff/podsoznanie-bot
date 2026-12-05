import { Coins } from "@phosphor-icons/react";
import { num, points } from "../format";
import { useCountUp } from "../hooks";

export function Balance({ balance, percent, bump }: { balance: number; percent: number; bump: number }) {
  const value = useCountUp(balance);
  return (
    <section className="panel balance" aria-label="Баланс">
      <div>
        <div className="eyebrow">
          <Coins size={14} weight="duotone" /> Баланс
        </div>
        <div className="balance-value" key={bump}>
          {num(value)}
          <span className="balance-unit">{points(balance)}</span>
        </div>
        <div className="muted">1 балл = 1 ₽ при оплате</div>
      </div>
      <div className="balance-rate">
        <div className="balance-rate-value">{percent}%</div>
        <div className="muted">твой кэшбэк</div>
      </div>
    </section>
  );
}
