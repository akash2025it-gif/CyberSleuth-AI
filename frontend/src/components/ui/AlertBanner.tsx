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
    container: "bg-navy-800/90 border-forensic-blue/40 text-slate-100",
    icon: <Info className="h-4 w-4 text-forensic-cyan shrink-0 mt-0.5" aria-hidden="true" />,
    role: "status",
  },
  warning: {
    container: "bg-amber-950/40 border-amber-500/45 text-slate-100",
    icon: (
      <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
    ),
    role: "status",
  },
  critical: {
    container: "bg-red-950/50 border-red-500/55 text-slate-100",
    icon: (
      <ShieldAlert className="h-4 w-4 text-red-400 shrink-0 mt-0.5" aria-hidden="true" />
    ),
    role: "alert",
  },
  success: {
    container: "bg-emerald-950/40 border-emerald-500/45 text-slate-100",
    icon: (
      <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" aria-hidden="true" />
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
        "flex items-start gap-3 border rounded-md px-4 py-3 text-xs",
        cfg.container,
        className,
      )}
    >
      {cfg.icon}
      <div>
        <p className="font-semibold tracking-wide text-slate-100">{title}</p>
        <p className="mt-0.5 text-slate-300 leading-relaxed">{message}</p>
      </div>
    </div>
  );
};
