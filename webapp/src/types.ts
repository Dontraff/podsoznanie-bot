export type Tier = {
  name: "Bronze" | "Silver" | "Gold";
  percent: number;
  next_name: string | null;
  next_percent: number | null;
  to_next: number;
  progress: number;
};

export type BirthdayState =
  | { active: true; days_left: number; start: string; end: string }
  | { active: false; days_until: number; start: string };

export type Card = {
  tg_id: number;
  name: string;
  card_number: string;
  balance: number;
  visits: number;
  total_spent: number;
  percent_now: number;
  tier: Tier;
  birthday: BirthdayState;
  birthday_date: string;
  created_at?: string;
  phone?: string;
};

export type GuestForStaff = Card & { phone_masked: string };

export type GuestSummary = Omit<Card, "phone"> & { phone_masked: string };

export type AdminGuestDetail = {
  guest: Card;
  history: HistoryItem[];
};

export type StatsWeek = {
  label: string;
  start: string;
  end: string;
  revenue: number;
  checks: number;
  points_earned: number;
  points_spent: number;
  registrations: number;
};

export type AdminBaseStats = {
  guests_total: number;
  never_visited: number;
  by_visits: {
    new: number;
    regular: number;
    regular_from: number;
  };
  new_registrations: number;
  finance: {
    revenue_total: number;
    points_liability: number;
    period_days: number;
    revenue_period: number;
    points_earned_period: number;
    points_spent_period: number;
    checks_period: number;
  };
  weeks?: StatsWeek[];
};

export type StatsPeriod = "week" | "month";

export type HistoryItem = {
  id: number;
  type: "earn" | "spend" | "manual" | "cancel";
  amount: number;
  title: string;
  subtitle: string;
  created_at: string;
};

export type Rules = {
  tiers: { name: string; visits_from: number; percent: number }[];
  birthday_percent: number;
  birthday_days: number;
  max_points_share: number;
};

export type Me = {
  user: Card | null;
  staff_role: "cashier" | "admin" | null;
  is_owner?: boolean;
  history: HistoryItem[];
  qr: { token: string; exp: number } | null;
  rules?: Rules;
};

export type Purchase = {
  id: number;
  user_id: number;
  staff_id: number;
  check_amount: number;
  points_spent: number;
  paid_amount: number;
  percent: number;
  earned: number;
  canceled_at: string | null;
  created_at: string;
  name?: string;
  card_number?: string;
};
