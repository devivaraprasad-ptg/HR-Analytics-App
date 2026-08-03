type Props = { note?: string };

/** Compact footnote — only render when API provides a note. */
export function PayPeriodNote({ note }: Props) {
  if (!note?.trim()) return null;
  return <p className="note">{note}</p>;
}
