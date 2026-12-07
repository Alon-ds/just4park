import { act, render, screen } from "@testing-library/react";
import { useEffect, useState } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { setToken, TOKEN_KEY } from "../api/client";
import { usersApi } from "../api/services";
import { AuthProvider, useAuth } from "./AuthProvider";
import { ProtectedRoute } from "./ProtectedRoute";

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

const account = (id: string) => ({ id, email: `${id}@example.org`, roles: ["driver"] });

/** Stands in for any page that loads account data once on mount. */
function Page({ load }: { load: (userId: string) => Promise<string> }) {
  const { user } = useAuth();
  const [data, setData] = useState("");
  useEffect(() => {
    void load(user!.id).then(setData);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return <p data-testid="data">{data}</p>;
}

it("drops one account's page state and late responses when the account changes", async () => {
  setToken("token-a");
  vi.spyOn(usersApi, "me").mockResolvedValueOnce(account("a")).mockResolvedValueOnce(account("b"));
  let resolveA!: (value: string) => void;
  const load = vi.fn((userId: string) =>
    userId === "a" ? new Promise<string>((resolve) => (resolveA = resolve)) : Promise.resolve("data-b"),
  );
  render(
    <MemoryRouter>
      <AuthProvider>
        <ProtectedRoute>
          <Page load={load} />
        </ProtectedRoute>
      </AuthProvider>
    </MemoryRouter>,
  );
  await screen.findByTestId("data");

  act(() => {
    setToken("token-b");
    window.dispatchEvent(new StorageEvent("storage", { key: TOKEN_KEY, storageArea: localStorage }));
  });
  expect(await screen.findByText("data-b")).toBeInTheDocument();
  await act(async () => resolveA("data-a"));

  expect(screen.getByTestId("data")).toHaveTextContent("data-b");
});
