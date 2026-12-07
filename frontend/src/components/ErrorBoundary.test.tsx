import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";
import { ErrorBoundary } from "./ErrorBoundary";

describe("ErrorBoundary", () => {
  it("offers a retry after a child fails to render", async () => {
    let fail = true;
    function Child() {
      if (fail) throw new Error("Render failed");
      return <p>Page recovered</p>;
    }

    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    try {
      render(<ErrorBoundary><Child /></ErrorBoundary>);
      expect(screen.getByRole("alert")).toHaveTextContent(he.common.genericError);

      fail = false;
      await userEvent.click(screen.getByRole("button", { name: he.common.retry }));

      expect(screen.getByText("Page recovered")).toBeInTheDocument();
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    } finally {
      log.mockRestore();
    }
  });
});
