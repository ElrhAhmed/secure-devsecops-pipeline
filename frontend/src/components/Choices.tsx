import { useId, type ReactNode } from "react";

interface SegmentsProps<Value extends string> {
  legend: string;
  hideLegend?: boolean;
  options: Record<Value, string>;
  value: Value;
  onChange: (value: Value) => void;
}

export function Segments<Value extends string>({
  legend,
  hideLegend = false,
  options,
  value,
  onChange,
}: SegmentsProps<Value>) {
  const name = useId();
  return (
    <fieldset>
      <legend className={hideLegend ? "visually-hidden" : undefined}>{legend}</legend>
      <div className="segments">
        {(Object.entries(options) as [Value, string][]).map(([option, label]) => (
          <label key={option}>
            <input type="radio" name={name} checked={option === value} onChange={() => onChange(option)} />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

interface OptionProps {
  type: "checkbox" | "radio";
  name: string;
  label: string;
  note: ReactNode;
  checked: boolean;
  disabled?: boolean;
  onChange: (checked: boolean) => void;
}

export function Option({ type, name, label, note, checked, disabled, onChange }: OptionProps) {
  const id = useId();
  return (
    <label className="option">
      <input
        type={type}
        name={name}
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
        aria-labelledby={`${id}-label`}
        aria-describedby={`${id}-note`}
      />
      <span className="option-label" id={`${id}-label`}>
        {label}
      </span>
      <span className="option-note" id={`${id}-note`}>
        {note}
      </span>
    </label>
  );
}
