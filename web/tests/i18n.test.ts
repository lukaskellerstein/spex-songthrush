import { describe, expect, it } from "vitest";
import cs from "../src/i18n/cs.json";
import en from "../src/i18n/en.json";

function keys(value: object, prefix = ""): string[] {
  return Object.entries(value).flatMap(([key, child]) =>
    typeof child === "object" ? keys(child, `${prefix}${key}.`) : [`${prefix}${key}`],
  );
}

describe("translations", () => {
  it("have the same keys in Czech and English", () => {
    expect(keys(cs).sort()).toEqual(keys(en).sort());
  });

  it("have no empty text", () => {
    for (const dictionary of [cs, en]) {
      expect(JSON.stringify(dictionary)).not.toContain('""');
    }
  });
});
