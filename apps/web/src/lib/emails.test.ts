import { describe, expect, it } from "vitest";
import { suggestEmail } from "./emails";

describe("suggestEmail", () => {
  it("uses the first name at the admin's company domain", () => {
    expect(suggestEmail("Vikram Shah", "asha@Coolair.in")).toBe(
      "vikram@coolair.in",
    );
  });

  it("drops accents and punctuation", () => {
    expect(suggestEmail("  Zoë-Ann  Roy", "a@b.co")).toBe("zoeann@b.co");
  });

  it("suggests nothing on free mail services or without a name", () => {
    expect(suggestEmail("Vikram", "asha@gmail.com")).toBeNull();
    expect(suggestEmail("", "asha@coolair.in")).toBeNull();
    expect(suggestEmail("Vikram", null)).toBeNull();
  });
});
