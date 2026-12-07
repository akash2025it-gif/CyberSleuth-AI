import React from "react";

interface BrandMarkProps {
  size?: number;
  showWordmark?: boolean;
  subtitle?: string;
}

/**
 * Original CyberSleuth AI geometric forensics emblem.
 * Intentionally avoids any fabricated police seals or government crests.
 */
export const BrandMark: React.FC<BrandMarkProps> = ({
  size = 32,
  showWordmark = true,
  subtitle = "Digital Forensics & Intelligence Workstation",
}) => {
  return (
    <div className="inline-flex items-center gap-3 select-none">
      <svg
        width={size}
        height={size}
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        <rect
          x="1.5"
          y="1.5"
          width="37"
          height="37"
          rx="3"
          fill="#292929"
          stroke="#B99A65"
          strokeWidth="1.5"
        />
        <polygon
          points="20,7 31,13.5 31,26.5 20,33 9,26.5 9,13.5"
          stroke="#F5F1E8"
          strokeWidth="1.5"
          fill="none"
        />
        <circle cx="20" cy="20" r="4.5" stroke="#B99A65" strokeWidth="1.5" />
        <line x1="20" y1="7" x2="20" y2="12" stroke="#B99A65" strokeWidth="1.5" />
        <line x1="20" y1="28" x2="20" y2="33" stroke="#B99A65" strokeWidth="1.5" />
        <line x1="9" y1="20" x2="13" y2="20" stroke="#A7A196" strokeWidth="1.2" />
        <line x1="27" y1="20" x2="31" y2="20" stroke="#A7A196" strokeWidth="1.2" />
      </svg>

      {showWordmark && (
        <div className="leading-tight">
          <div className="flex items-center gap-2">
            <span className="text-sm font-semibold tracking-[0.14em] uppercase text-ivory">
              CyberSleuth
            </span>
            <span className="text-[11px] font-mono font-medium px-1.5 py-0.5 border border-champagne/60 text-champagne rounded-sm">
              AI
            </span>
          </div>
          {subtitle && (
            <p className="text-[11px] text-stone tracking-wide mt-0.5">
              {subtitle}
            </p>
          )}
        </div>
      )}
    </div>
  );
};
