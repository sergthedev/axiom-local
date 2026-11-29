import { en } from "../i18n/en";
import { tr } from "../i18n/tr";
import { maybeTranslate, translate } from "../i18n";

const placeholders = (s: string) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();

describe("localisation catalogues", () => {
  it("Turkish has exactly the English keys", () => {
    expect(Object.keys(tr).sort()).toEqual(Object.keys(en).sort());
  });
  it("no message is empty", () => {
    for (const [k, v] of [...Object.entries(en), ...Object.entries(tr)]) expect(v.trim(), k).not.toBe("");
  });
  it("both languages use the same placeholders in every message", () => {
    for (const key of Object.keys(en) as (keyof typeof en)[]) {
      expect(placeholders(tr[key]), key).toEqual(placeholders(en[key]));
    }
  });
  it("interpolates and falls back safely", () => {
    expect(translate("en", "dataset.page", { from: 1, to: 100, total: 150 })).toBe("Rows 1–100 of 150");
    expect(translate("tr", "dataset.page", { from: 1, to: 100, total: 150 })).toBe("150 satırın 1–100 aralığı");
    expect(maybeTranslate("tr", "err.not_a_real_code")).toBeNull();
    expect(maybeTranslate("en", "err.preview_consumed")).toMatch(/already run/);
  });
  it("every AX-01 state and review status has a message in both languages", () => {
    const states = ["unsupported", "not_installed", "installed", "installing", "verifying", "loading", "ready", "busy", "unloading", "error"];
    const statuses = ["cancelled", "router_unavailable", "router_timeout", "router_error", "stale_response", "invalid_json", "invalid_candidate", "semantic_invalid", "binding_rejected"];
    for (const dict of [en, tr] as Record<string, string>[]) {
      for (const s of states) {
        expect(dict[`ax01.s.${s}`], s).toBeTruthy();
        expect(dict[`ax01.d.${s}`], s).toBeTruthy();
      }
      for (const s of statuses) expect(dict[`ax01.review.${s}`], s).toBeTruthy();
    }
  });
  it("does not claim the model is loaded or accurate unless it is", () => {
    expect(en["ax01.d.not_installed"]).toMatch(/No model pack is installed/);
    expect(en["ax01.d.installed"]).toMatch(/Nothing is loaded/);
    expect(en["ax01.exploratory"]).toMatch(/not been measured/);
    expect(tr["ax01.exploratory"]).toMatch(/ölçülmedi/);
  });
});
