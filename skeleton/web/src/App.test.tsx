import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { createApi } from "./api/client";
import { App } from "./App";

it("renders the shell with the Submit Capture screen at /", () => {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ApiProvider api={createApi("test-business")}>
        <MemoryRouter>
          <App />
        </MemoryRouter>
      </ApiProvider>
    </QueryClientProvider>,
  );
  expect(screen.getByRole("heading", { name: "ContentBu" })).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Submit capture" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Ideas" })).toBeInTheDocument();
});
