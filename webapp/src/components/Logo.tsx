export function Logo({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  return (
    <div className={`logo logo-${size}`} aria-label="Podsoznanie lounge bar">
      <span className="logo-word">Podsoznanie</span>
      <span className="logo-sub">LOUNGE BAR</span>
    </div>
  );
}
