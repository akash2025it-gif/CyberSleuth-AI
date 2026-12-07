import React from "react";
import { AlertTriangle, CheckCircle2, Info, ShieldAlert } from "lucide-react";
import { cn } from "../../lib/cn";

export type AlertTone = "info" | "warning" | "critical" | "success";

export interface AlertBannerProps {
  tone: AlertTone;
  title: string;
  message: string;
  className?: string;
}

const ALERT_STYLES: Record<
  AlertTone,
  { container: string; icon: React.ReactNode; role: "status" | "alert" }
> = {
  info: {
    container: "bg-graphite border-stone/35 text-ivory",
    icon: <Info className="h-4 w-4 text-champagne shrink-0 mt-0.5" aria-hidden="true" />,
    role: "status",
  },
  warning: {
    container: "bg-graphite border-champagne/70 text-ivory",
    icon: (
      <AlertTriangle className="h-4 w-4 text-champagne shrink-0 mt-0.5" aria-hidden="true" />
    ),
    role: "status",
  },
  critical: {
    container: "bg-[#2A1515] border-crimson text-ivory",
    icon: (
      <ShieldAlert className="h-4 w-4 text-champagne shrink-0 mt-0.5" aria-hidden="true" />
    ),
    role: "alert",
  },
  success: {
    container: "bg-graphite border-champagne/50 text-ivory",
    icon: (
      <CheckCircle2 className="h-4 w-4 text-champagne shrink-0 mt-0.5" aria-hidden="true" />
    ),
    role: "status",
  },
};

export const AlertBanner: React.FC<AlertBannerProps> = ({
  tone,
  title,
  message,
  className,
}) => {
  const cfg = ALERT_STYLES[tone];
  return (
    <div
      role={cfg.role}
      className={cn(
        "flex items-start gap-3 border rounded-sm px-4 py-3 text-xs",
        cfg.container,
        className,
      )}
    >
      {cfg.icon}
      <div>
        <p className="font-semibold tracking-wide text-ivory">{title}</p>
        <p className="mt-0.5 text-stone leading-relaxed">{message}</p>
      </div>
    </div>
  );
};
