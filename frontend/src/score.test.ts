// What a typed score is (#1167): whole points and half points, with a comma or a dot.
import { describe, expect, it } from "vitest";
import { score, shownScore } from "./sheet";

describe("score", () => {
  it("takes whole numbers from 1 to 999", () => {
    expect(score("1")).toBe(1);
    expect(score(" 60 ")).toBe(60);
    expect(score("999")).toBe(999);
  });

  it("takes half points with a comma or a dot", () => {
    expect(score("2,5")).toBe(2.5);
    expect(score("2.5")).toBe(2.5);
    expect(score("0,5")).toBe(0.5);
    expect(score("1,25")).toBe(1.25);
  });

  it("refuses nought, more than two places, more than 999 and words", () => {
    for (const text of ["0", "0,0", "", "1,255", "1000", "2,", ",5", "-1", "zwei", "1e2"]) expect(score(text)).toBeUndefined();
  });

  it("shows a score with a comma", () => {
    expect(shownScore(2.5)).toBe("2,5");
    expect(shownScore(10)).toBe("10");
  });
});
