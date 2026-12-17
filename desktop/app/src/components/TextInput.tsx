import { forwardRef, type InputHTMLAttributes } from "react";

interface Props extends Omit<InputHTMLAttributes<HTMLInputElement>, "size"> {
  label?: string;
  hideLabel?: boolean;
  size?: "m" | "l";
  error?: string | null;
}

/** Plain text field on a flat surface inside a card. */
export const TextInput = forwardRef<HTMLInputElement, Props>(function TextInput(
  { label, hideLabel, size = "m", error, id, className = "", ...rest },
  ref,
) {
  const inputId = id ?? (label ? `in-${label.replace(/\s+/g, "-").toLowerCase()}` : undefined);
  return (
    <div className={`field ${error ? "has-error" : ""} ${className}`}>
      {label ? (
        <label htmlFor={inputId} className={hideLabel ? "sr-only" : "field-label"}>
          {label}
        </label>
      ) : null}
      <input
        ref={ref}
        id={inputId}
        className={`text-input text-input-${size}`}
        spellCheck={false}
        autoComplete="off"
        aria-invalid={!!error || undefined}
        aria-describedby={error && inputId ? `${inputId}-err` : undefined}
        {...rest}
      />
      {error ? (
        <p id={inputId ? `${inputId}-err` : undefined} className="refusal" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
});
