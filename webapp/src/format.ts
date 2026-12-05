export const num = (n: number) => n.toLocaleString("ru-RU").replace(/,/g, " ");

export const rub = (n: number) => `${num(n)} ₽`;

export function plural(n: number, one: string, few: string, many: string) {
  const a = Math.abs(n) % 100;
  const b = a % 10;
  if (a > 10 && a < 20) return many;
  if (b === 1) return one;
  if (b >= 2 && b <= 4) return few;
  return many;
}

export const points = (n: number) => plural(n, "балл", "балла", "баллов");
export const visits = (n: number) => plural(n, "посещение", "посещения", "посещений");
export const days = (n: number) => plural(n, "день", "дня", "дней");

export function dateTime(iso: string) {
  const d = new Date(iso);
  return d.toLocaleString("ru-RU", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function greeting() {
  const h = new Date().getHours();
  if (h < 5) return "Доброй ночи";
  if (h < 12) return "Доброе утро";
  if (h < 18) return "Добрый день";
  return "Добрый вечер";
}
