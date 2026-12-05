import { Cake, Percent, Wallet } from "@phosphor-icons/react";
import type { Rules } from "../types";

export function Perks({ rules }: { rules?: Rules }) {
  const maxTier = rules ? Math.max(...rules.tiers.map((t) => t.percent)) : 5;
  const bday = rules?.birthday_percent ?? 10;
  const share = Math.round((rules?.max_points_share ?? 0.15) * 100);
  const items = [
    { icon: <Percent size={20} weight="duotone" />, value: `до ${maxTier}%`, text: "кэшбэк баллами с каждой покупки" },
    { icon: <Cake size={20} weight="duotone" />, value: `${bday}%`, text: "целую неделю в твой день рождения" },
    { icon: <Wallet size={20} weight="duotone" />, value: `до ${share}%`, text: "чека можно оплатить баллами" },
  ];
  return (
    <section aria-label="Привилегии">
      <h2 className="section-title">Привилегии карты</h2>
      <div className="perks">
        {items.map((p) => (
          <div className="perk" key={p.value + p.text}>
            <div className="perk-icon">{p.icon}</div>
            <div className="perk-value">{p.value}</div>
            <div className="perk-text">{p.text}</div>
          </div>
        ))}
      </div>
    </section>
  );
}
