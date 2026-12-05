import { Crown } from "@phosphor-icons/react";
import { visits as visitsWord } from "../format";
import type { Rules, Tier } from "../types";

export function TierProgress({ tier, visits, rules }: { tier: Tier; visits: number; rules?: Rules }) {
  const tiers = rules?.tiers ?? [];
  const max = tier.next_name === null;
  return (
    <section className="panel" aria-label="Уровень">
      <div className="panel-head">
        <div className="eyebrow">
          <Crown size={14} weight="duotone" /> Уровень
        </div>
        <div className="muted">
          {visits} {visitsWord(visits)}
        </div>
      </div>

      <div className="tiers">
        {tiers.map((t) => (
          <div
            key={t.name}
            className={`tier-step ${t.name === tier.name ? "is-current" : ""} ${t.visits_from <= visits ? "is-reached" : ""}`}
          >
            <span className={`tier-dot tier-${t.name.toLowerCase()}`} />
            <span className="tier-step-name">{t.name}</span>
            <span className="tier-step-pct">{t.percent}%</span>
          </div>
        ))}
      </div>

      <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(tier.progress * 100)}>
        <div className="progress-fill" style={{ transform: `scaleX(${Math.max(0.02, tier.progress)})` }} />
      </div>

      <p className="tier-note">
        {max ? (
          <>Максимальный уровень. Кэшбэк {tier.percent}% с каждой покупки</>
        ) : (
          <>
            До <b>{tier.next_name}</b> осталось <b>{tier.to_next}</b> {visitsWord(tier.to_next)}, там кэшбэк {tier.next_percent}%
          </>
        )}
      </p>
    </section>
  );
}
