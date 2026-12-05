import { useEffect } from "react";
import confetti from "canvas-confetti";
import { Cake } from "@phosphor-icons/react";
import { days } from "../format";
import type { BirthdayState } from "../types";

const SHOWN_KEY = "bday-confetti-shown";

export function BirthdayBanner({ state, percent }: { state: BirthdayState; percent: number }) {
  useEffect(() => {
    if (!state.active || sessionStorage.getItem(SHOWN_KEY)) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    sessionStorage.setItem(SHOWN_KEY, "1");
    const colors = ["#C9A96E", "#EAD7A8", "#8E6B37", "#F3EBDD"];
    const t = setTimeout(() => {
      confetti({ particleCount: 90, spread: 70, origin: { y: 0.35 }, colors, disableForReducedMotion: true });
      setTimeout(() => confetti({ particleCount: 60, spread: 100, origin: { y: 0.3 }, colors }), 350);
    }, 600);
    return () => clearTimeout(t);
  }, [state.active]);

  if (state.active) {
    return (
      <section className="panel bday is-active" aria-label="Неделя дня рождения">
        <div className="bday-icon">
          <Cake size={24} weight="duotone" />
        </div>
        <div>
          <div className="bday-title">С днём рождения</div>
          <div className="bday-text">
            Сейчас твой кэшбэк <b>{percent}%</b>, ещё {state.days_left} {days(state.days_left)}
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="panel bday" aria-label="День рождения">
      <div className="bday-icon">
        <Cake size={24} weight="duotone" />
      </div>
      <div>
        <div className="bday-title">
          {state.days_until === 1 ? "Уже завтра" : `Через ${state.days_until} ${days(state.days_until)}`}
        </div>
        <div className="bday-text">начнётся твоя неделя дня рождения с кэшбэком {percent}%</div>
      </div>
    </section>
  );
}
