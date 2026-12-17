import { forwardRef, type InputHTMLAttributes } from "react";

interface Props extends Omit<InputHTMLAttributes<HTMLInputElement>, "onChange"> {
  value: string;
  onValue(v: string): void;
  label: string;
}

/** The single search field of a card (materials, quantities, the "show all" list). */
export const SearchBox = forwardRef<HTMLInputElement, Props>(function SearchBox({ value, onValue, label, className = "", ...rest }, ref) {
  return (
    <div className={`search ${className}`}>
      <svg className="search-icon" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.3" aria-hidden="true">
        <circle cx="7" cy="7" r="4.75" />
        <path d="M10.5 10.5 L14 14" strokeLinecap="round" />
      </svg>
      <input
        ref={ref}
        type="search"
        className="search-input"
        aria-label={label}
        value={value}
        onChange={(e) => onValue(e.target.value)}
        spellCheck={false}
        autoComplete="off"
        {...rest}
      />
      {value ? (
        <button type="button" className="search-clear" aria-label="Clear" onClick={() => onValue("")}>
          <svg width="10" height="10" viewBox="0 0 10 10" stroke="currentColor" strokeWidth="1.3" aria-hidden="true">
            <path d="M1 1 L9 9 M9 1 L1 9" />
          </svg>
        </button>
      ) : null}
    </div>
  );
});
