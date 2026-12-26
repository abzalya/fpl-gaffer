import type { ReactNode } from "react";

// The ground and the lines, from identity.js. Children are PitchRow elements, goalkeeper first.
export function Pitch({ children }: { children?: ReactNode }) {
  return (
    <div className="pitch">
      <svg viewBox="0 0 660 660" aria-hidden="true" preserveAspectRatio="none">
        {[0, 2, 4, 6].map(i => (
          <rect key={i} y={i * 82.5} width="660" height="83" fill="var(--pitch-dark)"/>
        ))}
        <g fill="none" stroke="var(--panel)" strokeWidth="2.5">
          <rect x="16" y="14" width="628" height="632"/>
          <path d="M16 330h628M190 14v84h280V14M190 646v-84h280v84M262 14v32h136V14M262 646v-32h136v32"/>
          <circle cx="330" cy="330" r="74"/>
        </g>
      </svg>
      <div className="pitch-rows">{children}</div>
    </div>
  );
}

// A row of five breaks into 3 and 2 on a phone
export function PitchRow({ count, children }: { count: number; children: ReactNode }) {
  return <div className={count === 5 ? "pitch-row five" : "pitch-row"}>{children}</div>;
}
