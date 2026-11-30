import { Hash as HashIcon, Type as TypeIcon } from "lucide-react";
import type { DatasetColumn } from "../bridge/types";
import { useStudio } from "../state/studio";

/** The dataset's real column names, one click from the request text (Rules and AX-01 need exact names). */
export function ColumnChips({ columns, onInsert, disabled = false }: { columns: DatasetColumn[]; onInsert: (name: string) => void; disabled?: boolean }) {
  const { t } = useStudio();
  if (columns.length === 0) return null;
  return (
    <div className="column-chips" role="group" aria-label={t("builder.columnsHint")}>
      <span className="faint small">{t("builder.columnsHint")}</span>
      {columns.slice(0, 24).map((c) => (
        <button key={c.id} type="button" className="chip" disabled={disabled} title={t("builder.insertColumn", { name: c.name })} aria-label={t("builder.insertColumn", { name: c.name })} onClick={() => onInsert(c.name)}>
          {c.kind === "numeric" ? <HashIcon size={11} aria-hidden /> : <TypeIcon size={11} aria-hidden />}
          <span className="mono">{c.name}</span>
        </button>
      ))}
    </div>
  );
}

/** Append a column name to a request, with exactly one space before it. */
export function insertName(request: string, name: string): string {
  if (!request.trim()) return name;
  return /\s$/.test(request) ? `${request}${name}` : `${request} ${name}`;
}
