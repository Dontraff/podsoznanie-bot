type Haptic = {
  impactOccurred(style: "light" | "medium" | "heavy" | "rigid" | "soft"): void;
  notificationOccurred(type: "error" | "success" | "warning"): void;
  selectionChanged(): void;
};

type BackButton = {
  show(): void;
  hide(): void;
  onClick(cb: () => void): void;
  offClick(cb: () => void): void;
};

export type TelegramWebApp = {
  initData: string;
  initDataUnsafe: { user?: { id: number; first_name?: string } };
  version: string;
  platform: string;
  ready(): void;
  expand(): void;
  close(): void;
  isVersionAtLeast(v: string): boolean;
  setHeaderColor?(color: string): void;
  setBackgroundColor?(color: string): void;
  setBottomBarColor?(color: string): void;
  disableVerticalSwipes?(): void;
  showScanQrPopup?(params: { text?: string }, cb: (text: string) => boolean | void): void;
  closeScanQrPopup?(): void;
  showConfirm?(message: string, cb: (ok: boolean) => void): void;
  HapticFeedback?: Haptic;
  BackButton?: BackButton;
};

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
  }
}

export const tg: TelegramWebApp | undefined =
  window.Telegram?.WebApp && window.Telegram.WebApp.initData ? window.Telegram.WebApp : undefined;

const BG = "#000000";

export function initTelegram() {
  if (!tg) return;
  tg.ready();
  tg.expand();
  if (tg.isVersionAtLeast("6.1")) {
    tg.setHeaderColor?.(BG);
    tg.setBackgroundColor?.(BG);
  }
  if (tg.isVersionAtLeast("7.10")) tg.setBottomBarColor?.(BG);
  if (tg.isVersionAtLeast("7.7")) tg.disableVerticalSwipes?.();
}

const can = (v: string) => !!tg && tg.isVersionAtLeast(v);

export const haptic = {
  tap: () => can("6.1") && tg!.HapticFeedback?.impactOccurred("light"),
  soft: () => can("6.1") && tg!.HapticFeedback?.impactOccurred("soft"),
  select: () => can("6.1") && tg!.HapticFeedback?.selectionChanged(),
  success: () => can("6.1") && tg!.HapticFeedback?.notificationOccurred("success"),
  error: () => can("6.1") && tg!.HapticFeedback?.notificationOccurred("error"),
};

export const canScanQr = () => can("6.4") && typeof tg!.showScanQrPopup === "function";

export function scanQr(text: string): Promise<string | null> {
  return new Promise((resolve) => {
    if (!canScanQr()) return resolve(null);
    let done = false;
    tg!.showScanQrPopup!({ text }, (value) => {
      if (done) return true;
      done = true;
      resolve(value);
      return true;
    });
  });
}

export function confirm(message: string): Promise<boolean> {
  if (can("6.2") && tg!.showConfirm) {
    return new Promise((resolve) => tg!.showConfirm!(message, resolve));
  }
  return Promise.resolve(window.confirm(message));
}