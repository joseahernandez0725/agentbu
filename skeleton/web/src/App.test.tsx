import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { App } from "./App";

it("renders the placeholder shell", () => {
  render(<App />);
  expect(screen.getByRole("heading", { name: "ContentBu" })).toBeInTheDocument();
});
