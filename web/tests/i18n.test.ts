import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { date, errorText, texts } from "../src/i18n";

const files = (dir: string): string[] =>
  readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (name === ".venv" || name === "tests") return [];
    return statSync(path).isDirectory() ? files(path) : path.endsWith(".py") ? [path] : [];
  });

const codes = new Set(
  files(join(__dirname, "../../backend")).flatMap((f) =>
    [...readFileSync(f, "utf8").matchAll(/(?:ApiError\(|"code": )"([a-z_]+)"/g)].map((m) => m[1]),
  ),
);

describe("texts", () => {
  it("translates every refusal the services can give, in both languages", () => {
    expect(codes.size).toBeGreaterThan(30);
    for (const lang of ["cs", "en"] as const) {
      expect([...codes].filter((c) => !(`error.${c}` in texts[lang]))).toEqual([]);
    }
  });

  it("has the same keys in Czech and English", () => {
    expect(Object.keys(texts.en).sort()).toEqual(Object.keys(texts.cs).sort());
  });

  it("fills values into error texts and formats dates per language", () => {
    expect(errorText("cs", "room_busy", { date: "2026-09-01" })).toContain("1. 9. 2026");
    expect(date("2026-09-01", "en")).toBe("1 Sep 2026");
  });
});
