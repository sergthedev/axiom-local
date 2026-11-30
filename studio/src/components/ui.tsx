import { Check, Copy, Info, TriangleAlert, X, CircleCheck, CircleX, CircleDashed, CircleMinus } from "lucide-react";
import {
  cloneElement,
  useEffect,
  useId,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type ReactElement,
  type ReactNode,
} from "react";
import { useStudio } from "../state/studio";
import { shortHash } from "../lib/format";

/* ---------------------------------------------------------------- tooltip */

export function Tooltip({ label, children, side = "top" }: { label: string; children: ReactElement<Record<string, unknown>>; side?: "top" | "bottom" | "right" }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const show = () => {
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setOpen(true), 350);
  };
  const hide = () => {
    window.clearTimeout(timer.current);
    setOpen(false);
  };
  return (
    <span className="tip-wrap" onMouseEnter={show} onMouseLeave={hide} onFocus={() => setOpen(true)} onBlur={hide}>
      {cloneElement(children, { "aria-describedby": open ? id : undefined })}
      {open && (
        <span role="tooltip" id={id} className={`tip tip-${side}`}>
          {label}
        </span>
      )}
    </span>
  );
}

/* ---------------------------------------------------------------- buttons */

type Variant = "primary" | "secondary" | "ghost" | "danger";
interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  icon?: ReactNode;
  busy?: boolean;
  size?: "sm" | "md";
}
export function Button({ variant = "secondary", icon, busy, size = "md", children, className = "", disabled, ...rest }: ButtonProps) {
  return (
    <button
      type="button"
      className={`btn btn-${variant} btn-${size} ${className}`}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...rest}
    >
      {busy ? <span className="spinner" aria-hidden /> : icon}
      {children && <span>{children}</span>}
    </button>
  );
}

export function IconButton({ label, icon, onClick, pressed, disabled, side }: { label: string; icon: ReactNode; onClick?: () => void; pressed?: boolean; disabled?: boolean; side?: "top" | "bottom" | "right" }) {
  return (
    <Tooltip label={label} side={side ?? "bottom"}>
      <button type="button" className="icon-btn" aria-label={label} aria-pressed={pressed} onClick={onClick} disabled={disabled}>
        {icon}
      </button>
    </Tooltip>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="kbd">{children}</kbd>;
}

/* ---------------------------------------------------------------- segmented */

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T | null;
  options: { value: T; label: string; disabled?: boolean; hint?: string }[];
  onChange: (value: T) => void;
  label: string;
}) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {options.map((o) => {
        const button = (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={value === o.value}
            disabled={o.disabled}
            className="seg"
            onClick={() => onChange(o.value)}
          >
            {o.label}
          </button>
        );
        return o.hint ? (
          <Tooltip key={o.value} label={o.hint}>
            {button}
          </Tooltip>
        ) : (
          button
        );
      })}
    </div>
  );
}

/* ---------------------------------------------------------------- fields */

export function Field({ label, hint, error, children }: { label: string; hint?: string; error?: string; children: ReactNode }) {
  const id = useId();
  return (
    <div className="field">
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      {cloneElement(children as ReactElement<Record<string, unknown>>, { id, "aria-invalid": error ? true : undefined })}
      {error ? <p className="field-error">{error}</p> : hint ? <p className="field-hint">{hint}</p> : null}
    </div>
  );
}

/* ---------------------------------------------------------------- badges */

export type Tone = "neutral" | "success" | "warning" | "error" | "info";
const toneIcon: Record<Tone, ReactNode> = {
  neutral: <CircleDashed size={12} aria-hidden />,
  success: <CircleCheck size={12} aria-hidden />,
  warning: <TriangleAlert size={12} aria-hidden />,
  error: <CircleX size={12} aria-hidden />,
  info: <Info size={12} aria-hidden />,
};
export function Badge({ tone = "neutral", children, icon }: { tone?: Tone; children: ReactNode; icon?: ReactNode }) {
  return (
    <span className={`badge badge-${tone}`}>
      {icon ?? toneIcon[tone]}
      {children}
    </span>
  );
}

/** A check or verdict: the status is always written, never only coloured. */
export function StatusBadge({ status }: { status: string }) {
  const { t } = useStudio();
  const tone: Tone = status === "pass" ? "success" : status === "fail" ? "error" : status === "not_run" || status === "unverified" ? "warning" : "neutral";
  const icon = status === "pass" ? <CircleCheck size={12} aria-hidden /> : status === "fail" ? <CircleX size={12} aria-hidden /> : status === "not_applicable" ? <CircleMinus size={12} aria-hidden /> : <CircleDashed size={12} aria-hidden />;
  const key = `check.${status}` as Parameters<typeof t>[0];
  return (
    <Badge tone={tone} icon={icon}>
      {key in { "check.pass": 1, "check.fail": 1, "check.not_run": 1, "check.not_applicable": 1, "check.unverified": 1 } ? t(key) : status}
    </Badge>
  );
}

/* ---------------------------------------------------------------- misc */

export function useCopy() {
  const [copied, setCopied] = useState<string | null>(null);
  return {
    copied,
    copy: async (text: string) => {
      try {
        await navigator.clipboard.writeText(text);
        setCopied(text);
        window.setTimeout(() => setCopied(null), 1400);
      } catch {
        /* clipboard unavailable: nothing to report */
      }
    },
  };
}

export function Hash({ value, label }: { value: string; label?: string }) {
  const { t } = useStudio();
  const { copied, copy } = useCopy();
  return (
    <span className="hash">
      <code className="mono selectable" title={value}>
        {shortHash(value)}
      </code>
      <button type="button" className="icon-btn icon-btn-sm" aria-label={`${t("action.copy")} ${label ?? ""}`.trim()} onClick={() => void copy(value)}>
        {copied === value ? <Check size={12} aria-hidden /> : <Copy size={12} aria-hidden />}
      </button>
    </span>
  );
}

export function KeyValue({ rows }: { rows: [ReactNode, ReactNode][] }) {
  return (
    <dl className="kv">
      {rows.map(([k, v], i) => (
        <div key={i} className="kv-row">
          <dt>{k}</dt>
          <dd>{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Card({ title, aside, children, className = "" }: { title?: ReactNode; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || aside) && (
        <header className="card-head">
          {title && <h2>{title}</h2>}
          {aside && <div className="card-aside">{aside}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function EmptyState({ icon, title, hint, action }: { icon: ReactNode; title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      <div className="empty-icon" aria-hidden>
        {icon}
      </div>
      <h2>{title}</h2>
      {hint && <p className="muted">{hint}</p>}
      {action}
    </div>
  );
}

/* ---------------------------------------------------------------- notices */

export function NoticeStack() {
  const { state, dismissNotice, describeFailure, t } = useStudio();
  // Information notices clear themselves; a refusal stays until the person dismisses it.
  useEffect(() => {
    const timers = state.notices.filter((n) => n.tone === "info").map((n) => window.setTimeout(() => dismissNotice(n.id), 8000));
    return () => timers.forEach((id) => window.clearTimeout(id));
  }, [state.notices, dismissNotice]);
  return (
    <div className="notices" role="region" aria-label={t("err.title")} aria-live="polite">
      {state.notices.map((n) => (
        <div key={n.id} className={`notice notice-${n.tone}`} role={n.tone === "error" ? "alert" : "status"}>
          <div className="notice-icon" aria-hidden>
            {n.tone === "error" ? <CircleX size={16} /> : <Info size={16} />}
          </div>
          <div className="notice-body">
            {n.failure ? (
              <>
                <strong>{t("err.title")}</strong>
                <p>{describeFailure(n.failure)}</p>
                <p className="mono faint">
                  {t("err.code")}: {n.failure.code}
                  {formatDetails(n.failure.details)}
                </p>
              </>
            ) : (
              <p>{n.text}</p>
            )}
          </div>
          <button type="button" className="icon-btn icon-btn-sm" aria-label={t("action.dismiss")} onClick={() => dismissNotice(n.id)}>
            <X size={14} aria-hidden />
          </button>
        </div>
      ))}
    </div>
  );
}

function formatDetails(details: Record<string, unknown>): string {
  const keep = ["column", "record_ordinal", "line", "expected", "found", "cap", "names", "feature", "cause"];
  const parts = keep.filter((k) => k in details).map((k) => `${k}=${JSON.stringify(details[k])}`);
  return parts.length ? ` · ${parts.join(" ")}` : "";
}
