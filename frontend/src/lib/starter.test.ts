import { beforeEach, expect, it } from "vitest";
import { DEFAULT_SPEC, loadDraft, nameProblem, saveDraft, submittable, tidyDescription, tidyName } from "./starter";

beforeEach(() => sessionStorage.clear());

it.each([
  ["Payments API", "payments-api"],
  ["my__service", "my-service"],
  ["1-api", "api"],
  ["../../etc", "etc"],
  ["café", "caf"],
])("turns %j into %j", (typed, name) => {
  expect(tidyName(typed)).toBe(name);
});

it("explains names that the server would reject", () => {
  expect(nameProblem("")).toBe("Enter a name.");
  expect(nameProblem("ab")).toContain("3 characters");
  expect(nameProblem("payments-api")).toBeNull();
});

it("submits a name without the hyphen still being typed", () => {
  const ready = submittable({ ...DEFAULT_SPEC, name: "payments-", description: " a " });
  expect(ready).toMatchObject({ name: "payments", description: "a" });
  expect(submittable({ ...DEFAULT_SPEC, name: "ab-" })).toBeNull();
});

it("removes line breaks from a pasted description", () => {
  expect(tidyDescription("two\nlines\u2028here")).toBe("twolineshere");
});

it("restores the draft and ignores a damaged one", () => {
  const spec = { ...DEFAULT_SPEC, name: "shop-api", redis: true };
  saveDraft(spec);
  expect(loadDraft()).toEqual(spec);
  sessionStorage.setItem("draft", '{"name":"x","stack":"cobol"}');
  expect(loadDraft()).toEqual(DEFAULT_SPEC);
  sessionStorage.setItem("draft", "{");
  expect(loadDraft()).toEqual(DEFAULT_SPEC);
});
