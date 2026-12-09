/**
 * Legend entry text in a text colour (recharts would paint it in the series colour).
 *
 * @param value - Series name.
 * @returns The styled label.
 */
export function legendText(value: unknown) {
  return <span style={{ color: "var(--halewise-text-muted)" }}>{String(value)}</span>;
}
