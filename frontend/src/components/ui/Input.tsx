import React, { useId } from "react";
import { cn } from "../../lib/cn";

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hideLabel?: boolean;
  leftIcon?: React.ReactNode;
  helperText?: string;
  errorText?: string;
  surface?: "dark" | "ivory";
}

export const Input: React.FC<InputProps> = ({
  label,
  hideLabel = false,
  leftIcon,
  helperText,
  errorText,
  surface = "dark",
  id,
  className,
  ...props
}) => {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const isIvory = surface === "ivory";

  return (
    <div className="flex flex-col gap-1.5">
      <label
        htmlFor={inputId}
        className={cn(
          hideLabel
            ? "sr-only"
            : "text-xs font-medium tracking-wide uppercase",
          isIvory ? "text-obsidian/80" : "text-stone",
        )}
      >
        {label}
      </label>
      <div className="relative">
        {leftIcon && (
          <span
            aria-hidden="true"
            className={cn(
              "pointer-events-none absolute left-3 top-1/2 -translate-y-1/2",
              isIvory ? "text-obsidian/50" : "text-stone",
            )}
          >
            {leftIcon}
          </span>
        )}
        <input
          id={inputId}
          aria-invalid={Boolean(errorText) || undefined}
          className={cn(
            "w-full h-11 rounded-sm text-sm transition-colors duration-150 border",
            leftIcon ? "pl-10 pr-3" : "px-3",
            isIvory
              ? "bg-white/85 text-obsidian border-stone/50 placeholder:text-obsidian/45 focus:border-obsidian focus:bg-white"
              : "bg-obsidian text-ivory border-stone/35 placeholder:text-stone/60 focus:border-champagne",
            errorText && "border-crimson focus:border-crimson",
            className,
          )}
          {...props}
        />
      </div>
      {errorText ? (
        <p role="alert" className="text-xs text-crimson font-medium">
          {errorText}
        </p>
      ) : (
        helperText && (
          <p
            className={cn(
              "text-xs",
              isIvory ? "text-obsidian/65" : "text-stone",
            )}
          >
            {helperText}
          </p>
        )
      )}
    </div>
  );
};
