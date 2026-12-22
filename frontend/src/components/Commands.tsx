import { CopyButton } from "./CopyButton";

export function Commands({ label, lines }: { label: string; lines: string[] }) {
  const text = lines.join("\n");
  return (
    <div className="commands">
      <pre tabIndex={0} aria-label={label}>
        {text}
      </pre>
      <CopyButton text={text} label={`Copy: ${label}`} />
    </div>
  );
}
