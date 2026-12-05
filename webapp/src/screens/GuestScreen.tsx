import { Balance } from "../components/Balance";
import { BirthdayBanner } from "../components/BirthdayBanner";
import { History } from "../components/History";
import { LoyaltyCard } from "../components/LoyaltyCard";
import { Perks } from "../components/Perks";
import { TierProgress } from "../components/TierProgress";
import { greeting } from "../format";
import type { Card, Me } from "../types";

export function GuestScreen({ me, card, bump }: { me: Me; card: Card; bump: number }) {
  return (
    <div className="stack">
      <header className="hello reveal">
        <div className="muted">{greeting()},</div>
        <h1 className="hello-name">{card.name}</h1>
      </header>

      <div className="reveal" style={{ animationDelay: "60ms" }}>
        <LoyaltyCard card={card} qr={me.qr} />
      </div>
      <div className="reveal" style={{ animationDelay: "120ms" }}>
        <Balance balance={card.balance} percent={card.percent_now} bump={bump} />
      </div>
      <div className="reveal" style={{ animationDelay: "180ms" }}>
        <BirthdayBanner state={card.birthday} percent={me.rules?.birthday_percent ?? 10} />
      </div>
      <div className="reveal" style={{ animationDelay: "240ms" }}>
        <TierProgress tier={card.tier} visits={card.visits} rules={me.rules} />
      </div>
      <div className="reveal" style={{ animationDelay: "300ms" }}>
        <Perks rules={me.rules} />
      </div>
      <div className="reveal" style={{ animationDelay: "360ms" }}>
        <History items={me.history} />
      </div>
    </div>
  );
}
