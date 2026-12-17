interface Props {
  checked: boolean;
  onChange(v: boolean): void;
  label: string;
  hint?: string;
  id: string;
}

export function Switch({ checked, onChange, label, hint, id }: Props) {
  return (
    <div className="switch-row">
      <span className="switch-text">
        <label htmlFor={id} className="switch-label">
          {label}
        </label>
        {hint ? <span className="switch-hint">{hint}</span> : null}
      </span>
      <button id={id} type="button" role="switch" aria-checked={checked} className={`switch ${checked ? "is-on" : ""}`} onClick={() => onChange(!checked)}>
        <span className="switch-knob" />
      </button>
    </div>
  );
}
