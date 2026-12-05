import { ApiError } from "./errors";
import { tg } from "./tg";
import type { AdminBaseStats, AdminGuestDetail, GuestForStaff, GuestSummary, Me, Purchase } from "./types";

export { ApiError };

/** На duocode.ru мини-апп лежит в /podsoznanie.bot/ — API там же. */
const API_ROOT = String(import.meta.env.BASE_URL || "/").replace(/\/$/, "");

async function request<T>(path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (tg?.initData) headers.Authorization = `tma ${tg.initData}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let res: Response;
  try {
    res = await fetch(`${API_ROOT}${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Нет связи с сервером. Проверь интернет и попробуй снова.", 0);
  }
  if (!res.ok) {
    let detail = `Ошибка сервера (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") detail = data.detail;
      else if (Array.isArray(data.detail)) detail = "Проверь введённые данные";
    } catch {
      /* ответ не JSON */
    }
    throw new ApiError(detail, res.status);
  }
  return res.json();
}

export const api = {
  me: () => request<Me>("/api/me"),
  qr: () => request<{ token: string; exp: number }>("/api/me/qr"),
  lookup: (p: { qr?: string; query?: string }) => request<GuestForStaff>("/api/staff/lookup", p),
  purchase: (p: { user_id: number; check: number; points: number; key: string }) =>
    request<{ purchase: Purchase; balance: number; created: boolean }>("/api/staff/purchase", p),
  recent: () => request<Purchase[]>("/api/staff/recent"),
  cancel: (purchase_id: number) => request<{ ok: true; balance: number }>("/api/staff/cancel", { purchase_id }),
  adminStats: (days = 7) => request<AdminBaseStats>(`/api/admin/stats?days=${days}`),
  // 7 = неделя, 30 = месяц с разбивкой weeks[]
  adminGuests: (p?: { q?: string; limit?: number; offset?: number }) => {
    const q = new URLSearchParams();
    if (p?.q) q.set("q", p.q);
    if (p?.limit != null) q.set("limit", String(p.limit));
    if (p?.offset != null) q.set("offset", String(p.offset));
    const qs = q.toString();
    return request<{ items: GuestSummary[]; limit: number; offset: number }>(
      `/api/admin/guests${qs ? `?${qs}` : ""}`,
    );
  },
  adminGuest: (tg_id: number) => request<AdminGuestDetail>(`/api/admin/guests/${tg_id}`),
  adminAdjust: (p: { user_id: number; amount: number; comment: string }) =>
    request<{ balance: number }>("/api/admin/adjust", p),
};
