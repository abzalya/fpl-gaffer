import type { Kit, KitName } from "@/lib/kits";

// Paths from identity.js
const SHIRT = "M17 2L4 9l5 12 6-3v26h22V18l6 3 5-12L35 2c-2 5-16 5-18 0z";
const PATTERN: Record<KitName, string> = {
  plain: "",
  stripes: "M19.5 4.4L23.1 5.5V44h-3.6zM28.9 5.5L32.5 4.4V44h-3.6z",
  hoops: "M15 15h22v6H15zM15 27h22v6H15zM15 39h22v5H15z",
  halves: "M26 5.8C30 5.8 34 4.6 35 2l13 7-5 12-6-3v26H26z",
  sleeves: "M17 2L4 9l5 12 6-3zM35 2l13 7-5 12-6-3z",
  sash: "M15 37v-9L34 4l4 1.6z",
};

export function Shirt({ kit, width }: { kit: Kit; width?: number }) {
  return (
    <span className="shirt" data-kit={kit.kit} style={width ? { width } : undefined}>
      <svg viewBox="0 0 52 46" aria-hidden="true">
        <path d={SHIRT} fill={kit.a}/>
        {PATTERN[kit.kit] && <path d={PATTERN[kit.kit]} fill={kit.b}/>}
        <path d={SHIRT} fill="none" stroke="var(--ink)" strokeWidth="1.6" strokeLinejoin="round"/>
      </svg>
    </span>
  );
}
