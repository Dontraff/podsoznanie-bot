import { useEffect, useState, type CSSProperties } from "react";
import { QRCodeSVG } from "qrcode.react";
import { ArrowsClockwise, HandTap } from "@phosphor-icons/react";
import { api } from "../api";
import { useNow } from "../hooks";
import { haptic } from "../tg";
import type { Card } from "../types";
import marble from "../assets/marble.jpg";
import { Logo } from "./Logo";

type Props = {
  card: Card;
  qr: { token: string; exp: number } | null;
};

const marbleStyle = { "--marble": `url(${marble})` } as CSSProperties;

export function LoyaltyCard({ card, qr: initialQr }: Props) {
  const [flipped, setFlipped] = useState(false);
  const [qr, setQr] = useState(initialQr);
  const now = useNow(1000);
  const secondsLeft = qr ? Math.max(0, qr.exp - Math.floor(now / 1000)) : 0;

  useEffect(() => setQr(initialQr), [initialQr]);

  const refreshSlot = qr && secondsLeft <= 60 ? Math.floor(secondsLeft / 15) : -1;
  useEffect(() => {
    if (refreshSlot < 0) return;
    let cancelled = false;
    api.qr().then((fresh) => !cancelled && setQr(fresh)).catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [refreshSlot]);

  const flip = () => {
    haptic.soft();
    setFlipped((f) => !f);
  };

  const birthday = card.birthday.active;

  return (
    <div className="card-wrap">
      <button
        type="button"
        className={`card ${flipped ? "is-flipped" : ""}`}
        style={marbleStyle}
        onClick={flip}
        aria-label={flipped ? "Показать лицевую сторону карты" : "Показать QR-код карты"}
      >
        <div className="card-inner">
          <div className="card-face card-front">
            <div className="card-sheen" aria-hidden="true" />

            <div className="card-top">
              <Logo />
              <span className={`tier-badge tier-${card.tier.name.toLowerCase()}`}>{card.tier.name}</span>
            </div>

            <div className="card-bottom">
              <div className="card-owner">
                <div className="card-label">Владелец</div>
                <div className="card-holder">{card.name}</div>
                <div className="card-number">{card.card_number}</div>
              </div>
              <div className={`card-percent ${birthday ? "is-bday" : ""}`}>
                <span className="card-percent-value">{card.percent_now}%</span>
                <span className="card-label">{birthday ? "в честь ДР" : "кэшбэк"}</span>
              </div>
            </div>
          </div>

          <div className="card-face card-back">
            <div className="qr-box">
              {qr ? (
                <QRCodeSVG value={qr.token} size={168} level="M" bgColor="#ffffff" fgColor="#0b0906" />
              ) : (
                <div className="qr-placeholder skeleton" />
              )}
            </div>
            <div className="qr-meta">
              <Logo size="sm" />
              <div className="card-number">{card.card_number}</div>
              <div className="qr-hint">
                <ArrowsClockwise size={12} weight="bold" />
                Обновится через {Math.floor(secondsLeft / 60)}:{String(secondsLeft % 60).padStart(2, "0")}
              </div>
            </div>
          </div>
        </div>
      </button>
      <p className="card-caption">
        <HandTap size={14} weight="duotone" />
        {flipped ? "Покажи код персоналу при оплате" : "Нажми на карту, чтобы показать QR-код"}
      </p>
    </div>
  );
}
