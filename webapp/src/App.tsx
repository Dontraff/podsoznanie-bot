import { useCallback, useEffect, useRef, useState } from "react";
import { Cardholder, CashRegister, Users, WarningCircle } from "@phosphor-icons/react";
import { api, ApiError } from "./api";
import { num, points } from "./format";
import { haptic } from "./tg";
import type { Me } from "./types";
import { AdminGuestsScreen } from "./screens/AdminGuestsScreen";
import { GuestScreen } from "./screens/GuestScreen";
import { NotRegistered } from "./screens/NotRegistered";
import { StaffScreen } from "./screens/StaffScreen";

type Tab = "card" | "staff" | "guests";

export function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("card");
  const [toast, setToast] = useState<string | null>(null);
  const [bump, setBump] = useState(0);
  const [staffPreset, setStaffPreset] = useState<string | null>(null);
  const lastBalance = useRef<number | null>(null);

  const load = useCallback(async (silent = false) => {
    try {
      const data = await api.me();
      const balance = data.user?.balance ?? null;
      if (silent && balance !== null && lastBalance.current !== null && balance !== lastBalance.current) {
        const diff = balance - lastBalance.current;
        haptic.success();
        setBump((b) => b + 1);
        setToast(`${diff > 0 ? "+" : "−"}${num(Math.abs(diff))} ${points(diff)}`);
      }
      lastBalance.current = balance;
      setMe(data);
      setError(null);
      if (!data.user && data.staff_role) setTab("staff");
    } catch (e) {
      if (!silent) setError(e instanceof ApiError ? e.message : "Не удалось загрузить карту");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (tab !== "card" || !me?.user) return;
    const id = setInterval(() => document.visibilityState === "visible" && load(true), 10_000);
    const onVisible = () => document.visibilityState === "visible" && load(true);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [tab, me?.user, load]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  const switchTab = (t: Tab) => {
    if (t === tab) return;
    haptic.select();
    setTab(t);
    if (t === "card") load(true);
  };

  const openCashier = (cardNumber: string) => {
    setStaffPreset(cardNumber);
    switchTab("staff");
  };

  const isAdmin = me?.staff_role === "admin";

  return (
    <>
      <div className="smoke" aria-hidden="true">
        <span />
        <span />
        <span />
      </div>
      <main className="app">
        {error ? (
          <div className="center-screen reveal">
            <WarningCircle size={48} weight="duotone" className="accent" />
            <h1 className="center-title">Карта не загрузилась</h1>
            <p className="muted center-text">{error}</p>
            <button type="button" className="btn btn-primary" onClick={() => load()}>
              Попробовать снова
            </button>
          </div>
        ) : !me ? (
          <Skeleton />
        ) : (
          <>
            {me.staff_role && (
              <nav className="tabs" aria-label="Разделы">
                <button
                  type="button"
                  className={`tab ${tab === "card" ? "is-active" : ""}`}
                  aria-current={tab === "card" ? "page" : undefined}
                  onClick={() => switchTab("card")}
                >
                  <Cardholder size={18} weight="duotone" /> Моя карта
                </button>
                <button
                  type="button"
                  className={`tab ${tab === "staff" ? "is-active" : ""}`}
                  aria-current={tab === "staff" ? "page" : undefined}
                  onClick={() => switchTab("staff")}
                >
                  <CashRegister size={18} weight="duotone" /> Касса
                </button>
                {isAdmin && (
                  <button
                    type="button"
                    className={`tab ${tab === "guests" ? "is-active" : ""}`}
                    aria-current={tab === "guests" ? "page" : undefined}
                    onClick={() => switchTab("guests")}
                  >
                    <Users size={18} weight="duotone" /> База
                  </button>
                )}
              </nav>
            )}
            {tab === "guests" && isAdmin ? (
              <AdminGuestsScreen onOpenCashier={openCashier} />
            ) : tab === "staff" && me.staff_role ? (
              <StaffScreen
                role={me.staff_role}
                maxShare={me.rules?.max_points_share ?? 0.15}
                initialQuery={staffPreset}
                onQueryConsumed={() => setStaffPreset(null)}
              />
            ) : me.user ? (
              <GuestScreen me={me} card={me.user} bump={bump} />
            ) : (
              <NotRegistered />
            )}
          </>
        )}
      </main>
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </>
  );
}

function Skeleton() {
  return (
    <div className="stack" aria-busy="true" aria-label="Загрузка">
      <div className="skeleton" style={{ width: 160, height: 48 }} />
      <div className="skeleton skeleton-card" />
      <div className="skeleton" style={{ height: 112 }} />
      <div className="skeleton" style={{ height: 80 }} />
      <div className="skeleton" style={{ height: 128 }} />
    </div>
  );
}
