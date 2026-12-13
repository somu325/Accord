import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { formatMoney, minorToWholeRupees, rupeesToMinor } from "./money";

function collectSourceFiles(dir: string): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      files.push(...collectSourceFiles(full));
    } else if (
      /\.(ts|tsx)$/u.test(entry) &&
      !entry.endsWith(".test.ts") &&
      !entry.endsWith(".test.tsx") &&
      entry !== "schema.d.ts"
    ) {
      files.push(full);
    }
  }
  return files;
}

describe("formatMoney", () => {
  it("formats rupees using Indian digit grouping", () => {
    expect(formatMoney(12345678, "INR")).toBe("₹1,23,456.78");
  });

  it("drops zero paise from whole amounts", () => {
    expect(formatMoney(1150000, "INR")).toBe("₹11,500");
    expect(formatMoney(0, "INR")).toBe("₹0");
  });

  it("uses the currency's minor-unit precision", () => {
    expect(formatMoney(1500, "JPY")).toMatch(/1,500$/u);
  });

  it("CP-6.4: no float money division exists outside src/lib/money.ts", () => {
    const srcRoot = resolve(__dirname, "..");
    const offenders: string[] = [];
    for (const file of collectSourceFiles(srcRoot)) {
      if (file.endsWith("/lib/money.ts")) continue;
      const content = readFileSync(file, "utf8");
      if (
        /amount_minor\s*\/\s*100/u.test(content) ||
        /toFixed\(2\)/u.test(content)
      ) {
        offenders.push(file);
      }
    }
    expect(offenders).toEqual([]);
  });
});

describe("approval limits typed in rupees", () => {
  it("reads whole rupees as paise and refuses anything else", () => {
    expect(rupeesToMinor("25,000")).toBe(2_500_000);
    expect(rupeesToMinor("₹ 3000")).toBe(300_000);
    expect(rupeesToMinor("12.50")).toBeNull();
    expect(rupeesToMinor("0")).toBeNull();
    expect(rupeesToMinor("")).toBeNull();
    expect(rupeesToMinor("abc")).toBeNull();
  });

  it("shows a limit back as whole rupees", () => {
    expect(minorToWholeRupees(2_500_000)).toBe(25_000);
    expect(minorToWholeRupees(150)).toBe(1);
  });
});
