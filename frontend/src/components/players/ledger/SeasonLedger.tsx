import { Fragment, useState, type ReactNode } from "react";

import { useMediaQuery } from "../../../hooks/useMediaQuery";
import Button from "../../ui/Button";
import FallbackImage from "../../ui/FallbackImage";
import Sheet from "../../ui/Sheet";

/**
 * The season ledger (docs/feature_spec/player-profile-ledger, app-refresh
 * 8.1): one row per season, an optional fold-out of sub-rows, optional rows
 * after a season (transfers), and a career footer. Every tab renders through
 * it. A phone shows the columns marked `phone`; "All columns" opens the rest.
 */

export interface LedgerColumn {
  label: string;
  /** Shown on a phone, where there's room for four. */
  phone?: boolean;
  /** The same figure cut down for a phone ("54", where the full one is "54 (50)"). */
  phoneLabel?: string;
}

export interface LedgerSubRow {
  id: string;
  season?: ReactNode;
  club: ReactNode;
  cells: ReactNode[];
  /** Cells for a phone, where they differ. */
  phoneCells?: ReactNode[];
}

export interface LedgerRowSpec {
  id: string;
  season: string;
  club: ReactNode;
  cells: ReactNode[];
  phoneCells?: ReactNode[];
  sub?: LedgerSubRow[];
  /** Rows shown directly under this one, expanded or not (e.g. transfers). */
  after?: ReactNode;
}

export const MUTED = <span className="text-text-muted">—</span>;

export function ClubCell({ name, logo, loan }: { name: ReactNode; logo?: string | null; loan?: boolean }) {
  return (
    <span className="flex min-w-0 items-center gap-1.5">
      {logo && (
        <FallbackImage src={logo} name={typeof name === "string" ? name : "?"} kind="club" sizeClass="h-4 w-4 text-caption" colorClass="bg-surface-inset text-text-muted" />
      )}
      <span className="min-w-0 break-words">{name}{loan && <span className="font-semibold text-warning-text">, on loan</span>}</span>
    </span>
  );
}

interface TableProps {
  /** What the table is of, for screen readers. */
  caption: string;
  columns: LedgerColumn[];
  rows: LedgerRowSpec[];
  footer?: { label: string; sub?: string; cells: ReactNode[]; phoneCells?: ReactNode[] };
  expanded: Set<string>;
  onToggle: (id: string) => void;
}

const HEAD = "px-1 py-2 text-caption font-medium text-text-muted align-bottom";
const CELL = "px-1 py-2.5 text-right tabular-nums align-top";

function Table({ caption, columns, rows, footer, expanded, onToggle, show, phone }: TableProps & {
  /** Which columns, by index. */
  show: number[];
  /** Use the phone's own figures and labels. */
  phone: boolean;
}) {
  const pick = (cells: ReactNode[], phoneCells?: ReactNode[]) => show.map((i) => (phone ? phoneCells?.[i] : null) ?? cells[i]);
  return (
    <table className="w-full border-collapse text-small text-text sm:text-body">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr>
          <th scope="col" className={`${HEAD} text-left`}>Season</th>
          {show.map((i) => (
            <th key={i} scope="col" className={`${HEAD} text-right`}>{(phone && columns[i].phoneLabel) || columns[i].label}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const canExpand = !!row.sub?.length;
          const open = canExpand && expanded.has(row.id);
          const name = (
            <>
              <span className="block font-semibold tabular-nums">
                {row.season}
                {canExpand && <span aria-hidden className="ml-1.5 text-caption text-text-muted">{open ? "▾" : "▸"}</span>}
              </span>
              <span className="block text-caption font-normal text-text-muted">{row.club}</span>
            </>
          );
          return (
            <Fragment key={row.id}>
              <tr
                onClick={canExpand ? () => onToggle(row.id) : undefined}
                className={`border-t border-rule-faint ${open ? "bg-surface-inset font-semibold" : ""} ${canExpand ? "cursor-pointer hover:bg-surface-inset" : ""}`}
              >
                <th scope="row" className="px-1 py-1.5 text-left align-top font-normal">
                  {canExpand ? (
                    // The row's own click handler does the work, for a mouse and a key press alike.
                    <button type="button" aria-expanded={open} className="block min-h-11 w-full text-left lg:min-h-0">{name}</button>
                  ) : name}
                </th>
                {pick(row.cells, row.phoneCells).map((c, i) => <td key={i} className={CELL}>{c}</td>)}
              </tr>
              {open && row.sub!.map((s) => (
                <tr key={s.id} className="border-t border-rule-faint">
                  <th scope="row" className="px-1 py-2.5 text-left align-top font-normal">
                    {s.season && <span className="block text-caption tabular-nums text-text-muted">{s.season}</span>}
                    {s.club}
                  </th>
                  {pick(s.cells, s.phoneCells).map((c, i) => <td key={i} className={CELL}>{c}</td>)}
                </tr>
              ))}
              {row.after && <tr><td colSpan={show.length + 1} className="p-0">{row.after}</td></tr>}
            </Fragment>
          );
        })}
      </tbody>
      {footer && (
        <tfoot>
          <tr className="border-t border-rule bg-surface-inset font-semibold">
            <th scope="row" className="px-1 py-1.5 text-left align-top font-semibold">
              {footer.label}
              {footer.sub && <span className="block text-caption font-normal text-text-muted">{footer.sub}</span>}
            </th>
            {pick(footer.cells, footer.phoneCells).map((c, i) => <td key={i} className={CELL}>{c}</td>)}
          </tr>
        </tfoot>
      )}
    </table>
  );
}

export function SeasonLedger({ empty, ...table }: TableProps & { empty?: string }) {
  const isPhone = useMediaQuery("(max-width: 639px)");
  const [allOpen, setAllOpen] = useState(false);
  const { columns, rows, caption } = table;
  if (rows.length === 0) {
    return <p className="py-6 text-center text-body text-text-muted">{empty ?? "No seasons on record."}</p>;
  }
  const every = columns.map((_, i) => i);
  if (!isPhone) return <Table {...table} show={every} phone={false} />;

  // The sheet has what the phone's table leaves out or cuts down.
  const rest = every.filter((i) => !columns[i].phone || columns[i].phoneLabel);
  return (
    <div>
      <Table {...table} show={every.filter((i) => columns[i].phone)} phone />
      {rest.length > 0 && (
        <button type="button" onClick={() => setAllOpen(true)} className="mt-1 inline-flex min-h-11 items-center px-1 text-body font-medium text-accent hover:underline">
          All columns
        </button>
      )}
      <Sheet
        open={allOpen} onClose={() => setAllOpen(false)} title={caption} closeLabel="Close"
        footer={<Button variant="secondary" size="lg" className="w-full" onClick={() => setAllOpen(false)}>Done</Button>}
      >
        <Table {...table} show={rest} phone={false} />
      </Sheet>
    </div>
  );
}
