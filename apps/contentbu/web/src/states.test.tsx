// Feature: skeleton-theme, Requirement 4 (empty, loading and error states with the theme)
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiProvider } from "./api/ApiContext";
import { ApiError, type Api } from "./api/client";
import { AppSetupProvider } from "./AppSetup";
import { Empty, ErrorState, Loading } from "./components/States";
import { en, LocaleProvider } from "./i18n";

afterEach(cleanup);

const inLocale = (node: ReactNode) =>
  render(
    <LocaleProvider defaultLanguage="en">
      <MemoryRouter>{node}</MemoryRouter>
    </LocaleProvider>,
  );

describe("the states", () => {
  it("Loading keeps its role and text, with a pulsing, hidden spine", () => {
    inLocale(<Loading label="Loading ideas…" />);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Loading ideas…");
    const spine = status.querySelector("svg.spine");
    expect(spine).toHaveClass("pulse");
    expect(spine).toHaveAttribute("aria-hidden", "true");
  });

  it("Empty keeps its text, with a still, hidden spine", () => {
    inLocale(<Empty>{en.ideas.emptyBefore}</Empty>);
    const text = screen.getByText(en.ideas.emptyBefore.trim());
    const state = text.closest(".state") as HTMLElement;
    const spine = state.querySelector("svg.spine");
    expect(spine).not.toHaveClass("pulse");
    expect(spine).toHaveAttribute("aria-hidden", "true");
  });

  it("ErrorState keeps its alert, its text and its retry, and has no bone", () => {
    inLocale(<ErrorState error={new ApiError(0, "network")} onRetry={() => {}} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(en.errors.network);
    expect(screen.getByRole("button", { name: en.states.tryAgain })).not.toHaveClass("primary");
    expect(alert.querySelector("svg")).toBeNull();
  });
});

describe("the app before its setup arrives", () => {
  function renderSetup(getAppSetup: Api["getAppSetup"]) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ApiProvider api={{ getAppSetup } as Api}>
          <AppSetupProvider>
            <p>ready</p>
          </AppSetupProvider>
        </ApiProvider>
      </QueryClientProvider>,
    );
  }

  it("shows the neutral shell, with no accent, while loading", () => {
    renderSetup(vi.fn(() => new Promise<never>(() => {})));
    const status = screen.getByRole("status");
    expect(status.closest(".app")).toHaveAttribute("data-accent", "none");
    expect(screen.getByRole("heading", { level: 1, name: "ContentBu" })).toBeInTheDocument();
  });

  it("shows the neutral shell when the setup fails", async () => {
    renderSetup(vi.fn().mockRejectedValue(new ApiError(0, "network")));
    const alert = await screen.findByRole("alert");
    expect(alert.closest(".app")).toHaveAttribute("data-accent", "none");
  });
});
