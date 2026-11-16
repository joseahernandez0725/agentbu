import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createApi, type Api } from "./api/client";
import type { BusinessInfo } from "./api/types";
import { BUSINESS_ID } from "./config";
import {
  addBusiness,
  chooseBusiness,
  listForSwitcher,
  loadDevice,
  noteName,
  removeBusiness,
  resolveCurrent,
  saveDevice,
  setDemos,
  tokenFor,
  type DeviceState,
  type SwitcherItem,
} from "./devices";

type Added = Promise<BusinessInfo>;

export interface Businesses {
  /** The business being shown, or null when there is none (no default and nothing chosen). */
  currentId: string | null;
  /** What the switcher lists. */
  items: SwitcherItem[];
  /** The businesses this device holds a token for. */
  held: DeviceState["businesses"];
  /** The current business has no token on this device: reads work, writes are refused by the server. */
  viewOnly: boolean;
  /** Makes a business current: the cache is cleared and every screen restarts for it. */
  choose: (id: string) => void;
  /** Asks the server which business the token belongs to and adds it (replacing that business's token). */
  add: (token: string) => Added;
  /** Deletes the business and its token from this browser. The server is not touched. */
  remove: (id: string) => void;
  /** Remembers a business's name once its setup has loaded. */
  noteName: (id: string, name: string) => void;
}

// Without a provider (tests, previews) there is no list and nothing changes.
const NONE: Businesses = {
  currentId: null,
  items: [],
  held: [],
  viewOnly: false,
  choose: () => {},
  add: () => Promise.reject(new Error("no BusinessProvider")),
  remove: () => {},
  noteName: () => {},
};
const BusinessesContext = createContext<Businesses>(NONE);

type DeviceApi = Pick<Api, "checkToken" | "listDemoBusinesses">;
// The two calls that belong to no business, so any id will do.
const deviceApi: DeviceApi = createApi("");

/**
 * Keeps the businesses of this device (publishing spec, Part B) and tells the app which one to show. The state lives in
 * `localStorage`; the demo businesses come from the server once, and a failure leaves the device's own list working.
 */
export function BusinessProvider({
  children,
  defaultId = BUSINESS_ID,
  api = deviceApi,
}: {
  children: ReactNode;
  defaultId?: string;
  api?: DeviceApi;
}) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<DeviceState>(() => loadDevice(defaultId));
  // The newest state, for callbacks that must not wait for a render.
  const latest = useRef(state);
  latest.current = state;

  const update = useCallback((change: (s: DeviceState) => DeviceState) => {
    const next = change(latest.current);
    if (next === latest.current) return;
    latest.current = next;
    saveDevice(next);
    setState(next);
  }, []);

  useEffect(() => {
    let cancelled = false;
    api
      .listDemoBusinesses()
      .then((demos) => {
        if (!cancelled) update((s) => setDemos(s, demos));
      })
      .catch(() => {
        /* the device's own businesses stay available */
      });
    return () => {
      cancelled = true;
    };
  }, [api, update]);

  const currentId = resolveCurrent(state, defaultId);

  const choose = useCallback(
    (id: string) => {
      if (id === resolveCurrent(latest.current, defaultId)) return;
      const next = chooseBusiness(latest.current, id, defaultId);
      if (next === latest.current) return;
      // Nothing of the previous business may show under the new one: drop the cache and start at the home screen.
      queryClient.clear();
      window.history.replaceState(null, "", "/");
      update(() => next);
    },
    [defaultId, queryClient, update],
  );

  const add = useCallback(
    async (token: string) => {
      const info = await api.checkToken(token);
      update((s) => {
        const withBusiness = addBusiness(s, { id: info.id, name: info.name, industry: info.industry, token });
        // With nothing shown yet, the business just added is the one to show.
        return resolveCurrent(withBusiness, defaultId) === null ? chooseBusiness(withBusiness, info.id, defaultId) : withBusiness;
      });
      return info;
    },
    [api, defaultId, update],
  );

  const remove = useCallback(
    (id: string) => {
      const wasCurrent = resolveCurrent(latest.current, defaultId) === id;
      // The default business stays on screen (view only), so only another business's removal restarts the screens.
      if (wasCurrent && id !== defaultId) {
        queryClient.clear();
        window.history.replaceState(null, "", "/");
      }
      update((s) => {
        const next = removeBusiness(s, id);
        // The default business shows again by itself. With no default, the first business left is shown, else none.
        if (!wasCurrent || defaultId !== "") return next;
        const first = next.businesses[0]?.id ?? next.demos[0]?.id;
        return first ? chooseBusiness(next, first, defaultId) : next;
      });
    },
    [defaultId, queryClient, update],
  );

  const note = useCallback((id: string, name: string) => update((s) => noteName(s, id, name)), [update]);

  const value = useMemo<Businesses>(
    () => ({
      currentId,
      items: listForSwitcher(state, defaultId, currentId),
      held: state.businesses,
      viewOnly: currentId !== null && tokenFor(state, currentId) === "",
      choose,
      add,
      remove,
      noteName: note,
    }),
    [state, defaultId, currentId, choose, add, remove, note],
  );
  return <BusinessesContext.Provider value={value}>{children}</BusinessesContext.Provider>;
}

export function useBusinesses(): Businesses {
  return useContext(BusinessesContext);
}
