export function Toggle<T extends string | number>({ label, options, value, onChange, disabled }: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  return (
    <div className="toggle" role="group" aria-label={label}>
      {options.map(o => (
        <button key={o.value} type="button" aria-pressed={o.value === value} disabled={disabled}
          onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Stepper({ label, value, less, more, onLess, onMore, disabled }: {
  label: string;
  value: string;
  less: string;
  more: string;
  onLess: () => void;
  onMore: () => void;
  disabled?: boolean;
}) {
  return (
    <div className="stepper" role="group" aria-label={label}>
      <span>{label}</span>
      <button type="button" className="button" aria-label={less} onClick={onLess} disabled={disabled}>&minus;</button>
      <output>{value}</output>
      <button type="button" className="button" aria-label={more} onClick={onMore} disabled={disabled}>+</button>
    </div>
  );
}
