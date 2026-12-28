import { describe, expect, it } from "vitest";
import { appealUploadProblem } from "./appealErrors";

describe("appealUploadProblem", () => {
  it("recognises the appeals service errors", () => {
    expect(appealUploadProblem({ status: 409, code: "DUPLICATE_APPEAL", message: "x" })).toBe("duplicate");
    expect(appealUploadProblem({ status: 415, message: "x" })).toBe("unsupported");
    expect(appealUploadProblem({ status: 413, message: "x" })).toBe("tooLarge");
  });

  it("treats a missing status as a connection problem and anything else as generic", () => {
    expect(appealUploadProblem(new TypeError("Network request failed"))).toBe("offline");
    expect(appealUploadProblem(null)).toBe("offline");
    expect(appealUploadProblem({ status: 500, message: "x" })).toBe("generic");
  });
});
