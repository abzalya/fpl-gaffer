"use client";

import { CSSProperties, ReactNode, useMemo, useState } from "react";

export type Column<T> = {
  key: string;
  label: string;
  num?: boolean;                            // to the right, and largest first on the first click
  value: (row: T) => string | number | null; // what the column sorts by. null goes last
  cell?: (row: T) => ReactNode;             // what the cell shows, if not the value
  shade?: (row: T) => number;               // 0 to 1
};

type Sort = { key: string; up: boolean };

// The first column names the row
export function SortableTable<T>({ label, columns, rows, rowKey, initial, isMarked, isLast, minWidth }: {
  label: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string | number;
  initial: Sort;
  isMarked?: (row: T) => boolean;
  isLast?: (row: T) => boolean;             // stays below the other rows in each order
  minWidth?: number;
}) {
  const [sort, setSort] = useState(initial);

  const sorted = useMemo(() => {
    const by = columns.find(c => c.key === sort.key) ?? columns[0];
    return [...rows].sort((x, y) => {
      const last = Number(isLast?.(x) ?? false) - Number(isLast?.(y) ?? false);
      if (last) return last;
      const a = by.value(x), b = by.value(y);
      if (a === null || b === null) return Number(a === null) - Number(b === null);
      const order = typeof a === "string" ? a.localeCompare(String(b), "en-GB") : a - Number(b);
      return sort.up ? order : -order;
    });
  }, [columns, rows, sort, isLast]);

  function sortBy(column: Column<T>) {
    setSort(now => ({ key: column.key, up: now.key === column.key ? !now.up : !column.num }));
  }

  return (
    <div className="table-scroll">
      <table className="wikitable sortable" aria-label={label} style={minWidth ? { minWidth } : undefined}>
        <thead>
          <tr>
            {columns.map(c => {
              const on = c.key === sort.key;
              return (
                <th key={c.key} scope="col" className={c.num ? "num" : undefined}
                  aria-sort={on ? (sort.up ? "ascending" : "descending") : "none"}>
                  <button type="button" className="sort" onClick={() => sortBy(c)}>
                    {c.label}
                    <svg viewBox="0 0 10 12" aria-hidden="true">
                      <path d="M5 0l4 5H1z" className={on && sort.up ? "on" : undefined}/>
                      <path d="M5 12L1 7h8z" className={on && !sort.up ? "on" : undefined}/>
                    </svg>
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map(row => (
            <tr key={rowKey(row)} className={isMarked?.(row) ? "marked" : undefined}>
              {columns.map((c, i) => {
                const content = c.cell ? c.cell(row) : c.value(row);
                if (i === 0) return <th key={c.key} scope="row">{content}</th>;
                const shade = c.shade?.(row);
                return (
                  <td key={c.key}
                    className={[c.num && "num", shade !== undefined && "shade"].filter(Boolean).join(" ") || undefined}
                    style={shade !== undefined ? { "--s": shade } as CSSProperties : undefined}>
                    {content}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
