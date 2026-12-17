import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  /**
   * primary: solid white pill, black text. At most ONE per screen.
   * secondary: quiet glass outline. quiet: text only.
   */
  variant?: "primary" | "secondary" | "quiet";
  size?: "m" | "l";
  /** faint key hint inside the button, e.g. "Enter" */
  kbd?: string;
  busy?: boolean;
  icon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, Props>(function Button(
  { variant = "secondary", size = "m", kbd, busy, icon, className = "", children, disabled, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      className={`btn btn-${variant} btn-${size} ${busy ? "is-busy" : ""} ${className}`}
      disabled={disabled}
      aria-busy={busy || undefined}
      {...rest}
    >
      {icon ? <span className="btn-icon">{icon}</span> : null}
      <span className="btn-label">{children}</span>
      {kbd ? <kbd className="btn-kbd">{kbd}</kbd> : null}
      {busy ? <span className="btn-busy" aria-hidden="true" /> : null}
    </button>
  );
});
