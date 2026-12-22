import React from "react";
import cybersleuthShieldImg from "../../assets/images/cybersleuth-shield.jpg";

interface BrandMarkProps {
  compact?: boolean;
  subtitle?: string;
}

export const BrandMark: React.FC<BrandMarkProps> = ({
  compact = false,
  subtitle = "Digital Forensics & Cybercrime",
}) => {
  return (
    <div className="flex items-center gap-3 select-none">
      <div className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-lg overflow-hidden border border-forensic-cyan/40 shadow-cyanGlow bg-navy-900">
        <img
          src={cybersleuthShieldImg}
          alt="CyberSleuth AI Shield"
          className="h-full w-full object-cover"
        />
      </div>
      {!compact && (
        <div className="leading-tight min-w-0">
          <div className="flex items-baseline gap-1">
            <span className="font-sans font-bold tracking-tight text-slate-100 text-base">
              CyberSleuth
            </span>
            <span className="font-sans font-bold tracking-tight text-forensic-cyan text-base">
              AI
            </span>
          </div>
          <p className="text-[10px] font-mono uppercase tracking-[0.14em] text-slate-400 truncate">
            {subtitle}
          </p>
        </div>
      )}
    </div>
  );
};
