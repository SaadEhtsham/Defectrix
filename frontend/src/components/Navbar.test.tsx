import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import Navbar from "./Navbar";

describe("Defectrix navigation", () => {
  it("uses the requested name without workspace or user-avatar placeholders", () => {
    const { container } = render(<MemoryRouter><Navbar /></MemoryRouter>);
    expect(screen.getByRole("link", { name: "Defectrix" })).toBeInTheDocument();
    expect(screen.queryByText(/My workspace|Semester project|CodeScope/)).not.toBeInTheDocument();
    expect(container.querySelector(".user-avatar, .workspace-avatar, .workspace-switch")).toBeNull();
  });
  it("highlights scanning on results and closes the mobile menu with Escape", () => {
    render(<MemoryRouter initialEntries={["/prediction-result"]}><Navbar /></MemoryRouter>);
    expect(screen.getByRole("link", { name: "Scan a Repository" })).toHaveClass("active");
    fireEvent.click(screen.getByRole("button", { name: "Open navigation" }));
    expect(screen.getByRole("button", { name: "Open navigation" })).toHaveAttribute("aria-expanded", "true");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.getByRole("button", { name: "Open navigation" })).toHaveAttribute("aria-expanded", "false");
  });
});
