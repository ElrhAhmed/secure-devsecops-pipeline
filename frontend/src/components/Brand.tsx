import { useSite } from "../lib/site";

export function Brand() {
  const { name } = useSite();
  return (
    <a className="brand" href="/">
      <span className="brand-mark" aria-hidden="true" />
      <span className="brand-name">{name}</span>
    </a>
  );
}
