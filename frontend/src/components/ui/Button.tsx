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
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-champagne text-obsidian font-semibold hover:bg-champagne/90 border border-champagne",
  secondary:
    "bg-graphite text-ivory border border-stone/35 hover:border-champagne/70 hover:bg-graphite/80",
  ivory:
    "bg-white/90 text-obsidian font-medium border border-stone/45 hover:border-obsidian/50 hover:bg-white",
  ghost:
    "bg-transparent text-stone border border-transparent hover:text-ivory hover:bg-graphite/70",
  danger:
    "bg-crimson text-ivory font-medium border border-crimson hover:bg-crimson/90",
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
        "inline-flex items-center justify-center rounded-sm transition-colors duration-150",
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
    </button>
  );
};
