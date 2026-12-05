import { ChatCircleDots } from "@phosphor-icons/react";
import { Logo } from "../components/Logo";
import { tg } from "../tg";

export function NotRegistered() {
  return (
    <div className="center-screen reveal">
      <Logo size="lg" />
      <h1 className="center-title">Карта ещё не создана</h1>
      <p className="muted center-text">
        Вернись в чат с ботом и нажми «Старт». Регистрация займёт меньше минуты: номер телефона, имя и дата рождения.
      </p>
      {tg && (
        <button type="button" className="btn btn-primary" onClick={() => tg!.close()}>
          <ChatCircleDots size={20} weight="duotone" /> Вернуться в чат
        </button>
      )}
    </div>
  );
}
