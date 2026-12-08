import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { he } from "../i18n/he";

const mockLogout = vi.fn();
vi.mock("../auth/AuthProvider", () => ({
  useAuth: () => ({
    user: { id: "u1", email: "test@example.com", roles: ["driver", "host"] },
    logout: mockLogout,
    hasRole: (r: string) => ["driver", "host"].includes(r),
  }),
}));

import { ProfilePage } from "./ProfilePage";

describe("ProfilePage", () => {
  it("displays user email and roles", () => {
    render(
      <MemoryRouter>
        <ProfilePage />
      </MemoryRouter>,
    );
    expect(screen.getByText("test@example.com")).toBeInTheDocument();
    expect(screen.getByText(he.profile.roleValues.driver)).toBeInTheDocument();
    expect(screen.getByText(he.profile.roleValues.host)).toBeInTheDocument();
  });

  it("calls logout when button is clicked", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <ProfilePage />
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("button", { name: he.profile.logout }));
    expect(mockLogout).toHaveBeenCalledTimes(1);
  });
});
