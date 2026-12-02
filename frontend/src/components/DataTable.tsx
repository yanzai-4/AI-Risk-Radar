// DataTable: sortable headers (aria-sort), sticky head, empty and loading states, on the lab's .table recipe.
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";
import { t } from "../i18n";
import { EmptyState, Skeleton } from "./Feedback";

/** Column definition. `sortValue` enables sorting on that column. */
export interface Column<R> {
  id: string;
  header: string;
  cell: (row: R) => ReactNode;
  sortValue?: (row: R) => number | string | null | undefined;
  numeric?: boolean;
  width?: string;
}

/** Sort state. */
export interface SortState {
  id: string;
  dir: "asc" | "desc";
}

/** Compare two sort values (nulls last). */
function compare(a: unknown, b: unknown): number {
  if (a == null) return b == null ? 0 : 1;
  if (b == null) return -1;
  return typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b), "en-US");
}

/** Table with client-side sorting; pass `empty` for the no-rows state (with a next-step action). */
export function DataTable<R>({
  columns,
  rows,
  rowKey,
  caption,
  initialSort,
  loading = false,
  empty,
  maxHeight,
  onRowClick,
}: {
  columns: Column<R>[];
  rows: R[] | undefined;
  rowKey: (row: R) => string | number;
  caption: string;
  initialSort?: SortState;
  loading?: boolean;
  empty: ReactNode;
  maxHeight?: string;
  onRowClick?: (row: R) => void;
}) {
  const [sort, setSort] = useState<SortState | undefined>(initialSort);
  const sorted = useMemo(() => {
    if (!rows || !sort) return rows ?? [];
    const by = columns.find((c) => c.id === sort.id)?.sortValue;
    if (!by) return rows;
    const k = sort.dir === "asc" ? 1 : -1;
    return [...rows].sort((a, b) => k * compare(by(a), by(b)));
  }, [rows, sort, columns]);
  const toggle = (id: string) =>
    setSort((s) => (s?.id === id ? { id, dir: s.dir === "asc" ? "desc" : "asc" } : { id, dir: "desc" }));

  if (!loading && rows && rows.length === 0) return <>{empty}</>;
  return (
    <div className="rr-table-wrap" style={maxHeight ? { ["--table-max-h" as string]: maxHeight } : undefined}>
      <table className="table">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            {columns.map((c) => {
              const active = sort?.id === c.id;
              const Icon = !active ? ArrowUpDown : sort.dir === "asc" ? ArrowUp : ArrowDown;
              return (
                <th
                  key={c.id}
                  scope="col"
                  className={c.numeric ? "num" : undefined}
                  style={c.width ? { width: c.width } : undefined}
                  aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : c.sortValue ? "none" : undefined}
                >
                  {c.sortValue ? (
                    <button type="button" className="rr-sort" data-active={active || undefined} onClick={() => toggle(c.id)}>
                      {c.header}
                      <Icon className="ic" aria-hidden="true" />
                      {active && <span className="sr-only">{t(sort.dir === "asc" ? "common.sortAsc" : "common.sortDesc")}</span>}
                    </button>
                  ) : (
                    c.header
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {loading
            ? Array.from({ length: 5 }, (_, k) => (
                <tr key={k}>
                  {columns.map((c) => (
                    <td key={c.id}>
                      <Skeleton width={c.numeric ? "3em" : "80%"} />
                    </td>
                  ))}
                </tr>
              ))
            : sorted.map((r) => (
                <tr key={rowKey(r)} onClick={onRowClick ? () => onRowClick(r) : undefined} style={onRowClick ? { cursor: "pointer" } : undefined}>
                  {columns.map((c) => (
                    <td key={c.id} className={c.numeric ? "num" : undefined}>
                      {c.cell(r)}
                    </td>
                  ))}
                </tr>
              ))}
        </tbody>
      </table>
    </div>
  );
}

/** Default empty state for tables without a custom one. */
export const TableEmpty = ({ action }: { action?: ReactNode }) => <EmptyState title={t("common.noData")} body={t("common.noDataBody")} action={action} />;
