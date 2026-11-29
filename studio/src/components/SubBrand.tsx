import { Cpu, Gauge, Atom, ShieldCheck } from "lucide-react";

/** Typographic sub-brands: a word and a small distinct icon. They share the AXIOM mark; none has its own logo. */
const ICONS = { ax01: Cpu, guard: ShieldCheck, core: Atom, bench: Gauge } as const;
const NAMES = { ax01: "AX-01", guard: "Guard", core: "Core", bench: "Bench" } as const;

export function SubBrand({ name, size = 14 }: { name: keyof typeof ICONS; size?: number }) {
  const Icon = ICONS[name];
  return (
    <span className="subbrand">
      <Icon size={size} aria-hidden strokeWidth={1.75} />
      <span>{NAMES[name]}</span>
    </span>
  );
}
