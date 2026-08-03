type Props = {
  title?: string;
  message?: string;
};

export function EmptyTier2({
  title = "Unavailable",
  message = "Extended talent metrics are not loaded for this environment.",
}: Props) {
  return (
    <div className="banner">
      <strong>{title}</strong>
      <div>{message}</div>
    </div>
  );
}
