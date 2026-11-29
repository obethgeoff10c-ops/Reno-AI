import { useId } from "react";

export function RenoMark({ size = 28 }: { size?: number }) {
  const uid = useId();
  const gradId = `reno-g-${uid.replace(/:/g, "")}`;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className="reno-mark"
    >
      <defs>
        <linearGradient id={gradId} x1="2" y1="6" x2="34" y2="30" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#8B5CF6" />
          <stop offset="48%" stopColor="#6366F1" />
          <stop offset="100%" stopColor="#22D3EE" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="34" height="34" rx="9" fill="#090D18" stroke={`url(#${gradId})`} strokeOpacity="0.55" strokeWidth="1.5" />
      <path
        d="M11.5 25.5V10.5H19.2C22.9 10.5 25.3 12.45 25.3 15.65C25.3 18.1 23.85 19.85 21.45 20.5L25.6 25.5H21.75L18.1 20.8H14.9V25.5H11.5ZM14.9 18.05H18.8C20.65 18.05 21.75 17.2 21.75 15.65C21.75 14.1 20.65 13.25 18.8 13.25H14.9V18.05Z"
        fill={`url(#${gradId})`}
      />
      <circle cx="27.2" cy="9.5" r="2" fill="#22D3EE" />
    </svg>
  );
}

export function RenoLogo({ size = 28, compact = false }: { size?: number; compact?: boolean }) {
  return (
    <span className="reno-logo">
      <RenoMark size={size} />
      {!compact && (
        <span className="reno-wordmark">
          RENO <em>AI</em>
        </span>
      )}
    </span>
  );
}
