import { expect, it } from "vitest";
import { presets } from "../components/Filters";
import { money, pct } from "../format";

it("formats money", () => { expect([money(1_244_000), money(-138_300), money(999_600), money(4_310), money(6.5), money(null)]).toEqual(["$1.24M", "−$138K", "$1.00M", "$4.3K", "$6.50", "–"]); });
it("formats rates", () => { expect([pct(0.124, true), pct(-0.05), pct(0), pct(null)]).toEqual(["+12.4%", "−5.0%", "0.0%", "–"]); });
it("counts periods back from the data, using whole months", () => {
  expect(presets("2026-11-30").year).toMatchObject({ start: "2025-12-01", end: "2026-11-30" });
  expect(presets("2026-11-15").month).toMatchObject({ start: "2026-10-01", end: "2026-10-31" });
  expect(presets("2026-02-28").quarter).toMatchObject({ start: "2025-10-01", end: "2025-12-31" });
});
