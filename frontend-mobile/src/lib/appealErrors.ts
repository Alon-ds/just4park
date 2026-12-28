import type { ApiError } from "@/api/types";

export type AppealUploadProblem = "tooLarge" | "unsupported" | "duplicate" | "offline" | "generic";

export const MAX_APPEAL_UPLOAD_BYTES = 10 * 1024 * 1024;

/** Maps an upload failure from the appeals service to one of the screen's messages. */
export function appealUploadProblem(error: unknown): AppealUploadProblem {
  const { status, code } = (error as Partial<ApiError> | null) ?? {};
  if (status === undefined) return "offline";
  if (status === 409 || code === "DUPLICATE_APPEAL") return "duplicate";
  if (status === 413) return "tooLarge";
  if (status === 415) return "unsupported";
  return "generic";
}
