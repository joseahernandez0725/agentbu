// Feature: skeleton-theme, Requirement 2 (the accent on the app's root, and the neutral shell before the setup)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import type { Api } from "./api/client";
import type { AppSetup } from "./api/types";
import { App } from "./App";
import { StaticAppSetup } from "./AppSetup";
import { LocaleProvider } from "./i18n";
import { NoBusiness } from "./screens/NoBusiness";

afterEach(cleanup);

const setup = (industry: string): AppSetup => ({
  business_name: "Test Co",
  industry,
  capture_inputs: ["text"],
  languages: ["en"],
  default_languages: ["en"],
  owner_language: "en",
  networks: [],
});

function renderApp(industry: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const api = { listIdeas: vi.fn(() => new Promise(() => {})), listNetworks: vi.fn(() => new Promise(() => {})) } as unknown as Api;
  const { container } = render(
    <QueryClientProvider client={client}>
      <ApiProvider api={api}>
        <StaticAppSetup value={setup(industry)}>
          <LocaleProvider defaultLanguage="en">
            <MemoryRouter initialEntries={["/ideas"]}>
              <App />
            </MemoryRouter>
          </LocaleProvider>
        </StaticAppSetup>
      </ApiProvider>
    </QueryClientProvider>,
  );
  return container.querySelector(".app");
}

describe("the app's root", () => {
  it.each([
    ["construction", "orange"],
    ["professional-services", "green"],
    ["an-industry-with-no-theme", "green"],
    ["", "green"],
  ])("carries the accent of %j: %s", (industry, accent) => {
    expect(renderApp(industry)).toHaveAttribute("data-accent", accent);
  });

  it("is the only element that carries an accent", () => {
    renderApp("construction");
    expect(document.querySelectorAll("[data-accent]")).toHaveLength(1);
  });
});

describe("the screen with no business", () => {
  it("uses the default accent (no attribute)", () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <LocaleProvider defaultLanguage="en">
          <NoBusiness />
        </LocaleProvider>
      </QueryClientProvider>,
    );
    const root = screen.getByRole("heading", { level: 1, name: "ContentBu" }).closest(".app");
    expect(root).not.toHaveAttribute("data-accent");
  });
});
