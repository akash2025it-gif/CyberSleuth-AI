import React, { useId } from "react";
import { cn } from "../../lib/cn";

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  label: string;
  helperText?: string;
  errorText?: string;
  surface?: "dark" | "ivory";
}

export const Input: React.FC<InputProps> = ({
  label,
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
          "text-xs font-medium tracking-wide uppercase",
          isIvory ? "text-obsidian/80" : "text-stone",
        )}
      >
        {label}
      </label>
      <input
        id={inputId}
        aria-invalid={Boolean(errorText) || undefined}
        className={cn(
          "h-10 px-3 rounded-sm text-sm transition-colors duration-150 border",
          isIvory
            ? "bg-ivory text-obsidian border-stone/60 placeholder:text-obsidian/45 focus:border-obsidian"
            : "bg-obsidian text-ivory border-stone/35 placeholder:text-stone/60 focus:border-champagne",
          errorText && "border-crimson focus:border-crimson",
          className,
        )}
        {...props}
      />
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
