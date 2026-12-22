import React, { useId } from "react";
import { cn } from "../../lib/cn";

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  label: string;
  hideLabel?: boolean;
  leftIcon?: React.ReactNode;
  rightElement?: React.ReactNode;
  helperText?: string;
  errorText?: string;
  surface?: "dark" | "ivory";
}

export const Input: React.FC<InputProps> = ({
  label,
  hideLabel = false,
  leftIcon,
  rightElement,
  helperText,
  errorText,
  surface = "dark",
  id,
  className,
  ...props
}) => {
  const generatedId = useId();
  const inputId = id ?? generatedId;

  return (
    <div className="flex flex-col gap-1.5">
      <label
        htmlFor={inputId}
        className={cn(
          hideLabel
            ? "sr-only"
            : "text-xs font-medium tracking-wide uppercase text-slate-300",
        )}
      >
        {label}
      </label>
      <div className="relative">
        {leftIcon && (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
          >
            {leftIcon}
          </span>
        )}
        <input
          id={inputId}
          aria-invalid={Boolean(errorText) || undefined}
          className={cn(
            "w-full h-11 rounded-sm text-sm transition-colors duration-150 border",
            "bg-navy-900/90 text-slate-100 border-slate-700/80 placeholder:text-slate-500",
            "focus:border-forensic-cyan focus:bg-navy-950/90",
            leftIcon ? "pl-10" : "px-3",
            rightElement ? "pr-10" : "pr-3",
            surface === "ivory" && "bg-navy-900/80",
            errorText && "border-forensic-crimson focus:border-forensic-crimson",
            className,
          )}
          {...props}
        />
        {rightElement && (
          <span className="absolute right-2.5 top-1/2 -translate-y-1/2">
            {rightElement}
          </span>
        )}
      </div>
      {errorText ? (
        <p role="alert" className="text-xs text-red-400 font-medium">
          {errorText}
        </p>
      ) : (
        helperText && <p className="text-xs text-slate-400">{helperText}</p>
      )}
    </div>
  );
};
