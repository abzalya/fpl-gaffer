// The tabs touch the top of the panel, so this goes directly before it
export function Tabs<T extends string>({ tabs, open, onOpen }: {
  tabs: { id: T; label: string }[];
  open: T;
  onOpen: (id: T) => void;
}) {
  return (
    <div className="tabs">
      {tabs.map(({ id, label }) => (
        <button key={id} type="button" aria-pressed={id === open} onClick={() => onOpen(id)}>{label}</button>
      ))}
    </div>
  );
}
