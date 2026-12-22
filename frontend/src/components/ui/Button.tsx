import React from "react";
import { Loader2 } from "lucide-react";
import { cn } from "../../lib/cn";

export type ButtonVariant = "primary" | "secondary" | "ivory" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  isLoading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-forensic-blue text-white font-semibold hover:bg-forensic-blue-bright border border-forensic-blue-bright/70 shadow-glow",
  secondary:
    "bg-navy-700/90 text-slate-100 border border-slate-600/70 hover:border-forensic-cyan/70 hover:bg-navy-600",
  ivory:
    "bg-navy-700/80 text-slate-100 font-medium border border-slate-600/70 hover:border-forensic-cyan/60 hover:bg-navy-600/90",
  ghost:
    "bg-transparent text-slate-300 border border-transparent hover:text-white hover:bg-navy-700/60",
  danger:
    "bg-forensic-crimson text-white font-medium border border-red-500/80 hover:bg-red-600",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs gap-1.5",
  md: "h-9 px-4 text-sm gap-2",
  lg: "h-11 px-5 text-sm gap-2",
};

export const Button: React.FC<ButtonProps> = ({
  variant = "secondary",
  size = "md",
  isLoading = false,
  leftIcon,
  rightIcon,
  disabled,
  className,
  children,
  type = "button",
  ...props
}) => {
  return (
    <button
      type={type}
      disabled={disabled || isLoading}
      aria-busy={isLoading || undefined}
      className={cn(
        "inline-flex items-center justify-center rounded-sm transition-all duration-150",
        "disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap",
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className,
      )}
      {...props}
    >
      {isLoading ? (
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
      ) : (
        leftIcon
      )}
      <span>{children}</span>
      {!isLoading && rightIcon}
    </button>
  );
};
