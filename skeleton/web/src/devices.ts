/**
 * The businesses kept on this device (publishing spec, Part B): for each its id, name, industry and `pwa` token, the one
 * being shown, and the public demo businesses last listed by the server.
 *
 * Every function that changes or reads the state is pure; only `loadDevice` and `saveDevice` touch `localStorage`. A token is
 * kept per business and is read only through `tokenFor(state, id)`: there is no "current token".
 */

export interface DeviceBusiness {
  id: string;
  name: string;
  industry: string;
  token: string;
}

export interface BusinessRef {
  id: string;
  name: string;
}

export interface DeviceState {
  /** The businesses this device holds a token for, in the order they were added. */
  businesses: DeviceBusiness[];
  /** The business the owner chose (kept on the device), or null: then the default business applies. */
  current: string | null;
  /** The public demo businesses last listed by the server, so a stored choice can be checked without a request. */
  demos: BusinessRef[];
  /** The last name seen for any business shown here, so the default business can be listed by name. */
  seen: Record<string, string>;
}

export const EMPTY_DEVICE: DeviceState = { businesses: [], current: null, demos: [], seen: {} };

const DEVICE_KEY = "contentbu.devices";
/** The key of the single token the app kept before it held several businesses. */
const LEGACY_TOKEN_KEY = "contentbu.pwa-token";

// -- pure functions -----------------------------------------------------------------------------------------------------

/** Adds a business with its token; a business already on the device keeps its place and gets the new token. */
export function addBusiness(state: DeviceState, entry: DeviceBusiness): DeviceState {
  const token = entry.token.trim();
  const clean = { ...entry, token };
  const exists = state.businesses.some((b) => b.id === entry.id);
  return {
    ...state,
    businesses: exists ? state.businesses.map((b) => (b.id === entry.id ? clean : b)) : [...state.businesses, clean],
    seen: { ...state.seen, [entry.id]: entry.name },
  };
}

/** Removes a business and its token. The choice is cleared when it was that business. */
export function removeBusiness(state: DeviceState, id: string): DeviceState {
  return {
    ...state,
    businesses: state.businesses.filter((b) => b.id !== id),
    current: state.current === id ? null : state.current,
  };
}

/** The token held for this business, or "" when there is none. The only way a token is read. */
export function tokenFor(state: DeviceState, id: string): string {
  return state.businesses.find((b) => b.id === id)?.token ?? "";
}

/** Whether the app may show this business: it is on the device, a listed demo, or the default. */
export function isKnown(state: DeviceState, id: string, defaultId: string): boolean {
  return (
    id !== "" && (id === defaultId || state.businesses.some((b) => b.id === id) || state.demos.some((d) => d.id === id))
  );
}

/** Makes a business current. An id the device does not know is ignored. */
export function chooseBusiness(state: DeviceState, id: string, defaultId: string): DeviceState {
  return isKnown(state, id, defaultId) ? { ...state, current: id } : state;
}

/** The business to show: the stored choice if it is still known, else the default, else none. */
export function resolveCurrent(state: DeviceState, defaultId: string): string | null {
  if (state.current !== null && isKnown(state, state.current, defaultId)) return state.current;
  return defaultId !== "" ? defaultId : null;
}

/** Keeps the demo list the server last returned. */
export function setDemos(state: DeviceState, demos: BusinessRef[]): DeviceState {
  const same = demos.length === state.demos.length && demos.every((d, i) => d.id === state.demos[i].id && d.name === state.demos[i].name);
  return same ? state : { ...state, demos };
}

/** Remembers the name of a business (and refreshes it on the device's entry). Returns the same state when nothing changes. */
export function noteName(state: DeviceState, id: string, name: string): DeviceState {
  if (name === "") return state;
  const entry = state.businesses.find((b) => b.id === id);
  if (state.seen[id] === name && (!entry || entry.name === name)) return state;
  return {
    ...state,
    seen: { ...state.seen, [id]: name },
    businesses: state.businesses.map((b) => (b.id === id ? { ...b, name } : b)),
  };
}

export interface SwitcherItem {
  id: string;
  name: string;
  /** No token is held for it: reads work, writes are refused by the server. */
  viewOnly: boolean;
  /** Listed by the deployment as a public demo and not held with a token. */
  demo: boolean;
  current: boolean;
}

/** What the switcher lists: the device's businesses, then the demos it does not hold, then the default if it is in neither. */
export function listForSwitcher(state: DeviceState, defaultId: string, currentId: string | null): SwitcherItem[] {
  const item = (id: string, name: string, demo: boolean): SwitcherItem => ({
    id,
    name,
    viewOnly: tokenFor(state, id) === "",
    demo,
    current: id === currentId,
  });
  const own = state.businesses.map((b) => item(b.id, b.name || state.seen[b.id] || "", false));
  const demos = state.demos.filter((d) => !state.businesses.some((b) => b.id === d.id)).map((d) => item(d.id, d.name, true));
  const listed = new Set([...own, ...demos].map((i) => i.id));
  const extra = defaultId !== "" && !listed.has(defaultId) ? [item(defaultId, state.seen[defaultId] ?? "", false)] : [];
  return [...own, ...demos, ...extra];
}

// -- storage ------------------------------------------------------------------------------------------------------------

function storage(): Storage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

const isString = (v: unknown): v is string => typeof v === "string";
const isRef = (v: unknown): v is BusinessRef =>
  typeof v === "object" && v !== null && isString((v as BusinessRef).id) && isString((v as BusinessRef).name) && (v as BusinessRef).id !== "";

function parse(raw: string | null): DeviceState {
  if (!raw) return EMPTY_DEVICE;
  try {
    const value = JSON.parse(raw) as Partial<DeviceState> | null;
    if (typeof value !== "object" || value === null) return EMPTY_DEVICE;
    const businesses = (Array.isArray(value.businesses) ? value.businesses : []).filter(
      (b): b is DeviceBusiness =>
        isRef(b) && isString((b as DeviceBusiness).industry) && isString((b as DeviceBusiness).token),
    );
    const demos = (Array.isArray(value.demos) ? value.demos : []).filter(isRef).map((d) => ({ id: d.id, name: d.name }));
    const seen: Record<string, string> = {};
    for (const [id, name] of Object.entries(value.seen && typeof value.seen === "object" ? value.seen : {})) {
      if (isString(name)) seen[id] = name;
    }
    return { businesses, current: isString(value.current) && value.current !== "" ? value.current : null, demos, seen };
  } catch {
    return EMPTY_DEVICE;
  }
}

/**
 * The state kept on this device. The first time it runs with a default business, a token saved under the old single-token key
 * becomes that business's entry (its name is filled in when the app loads), and the old key is removed. No network is used.
 */
export function loadDevice(defaultId = ""): DeviceState {
  const s = storage();
  if (!s) return EMPTY_DEVICE;
  let state = parse(s.getItem(DEVICE_KEY));
  const legacy = s.getItem(LEGACY_TOKEN_KEY)?.trim() ?? "";
  if (legacy !== "" && defaultId !== "") {
    if (tokenFor(state, defaultId) === "") {
      state = addBusiness(state, { id: defaultId, name: state.seen[defaultId] ?? "", industry: "", token: legacy });
    }
    saveDevice(state);
    s.removeItem(LEGACY_TOKEN_KEY);
  }
  return state;
}

export function saveDevice(state: DeviceState): void {
  try {
    storage()?.setItem(DEVICE_KEY, JSON.stringify(state));
  } catch {
    /* private mode: the list lasts until the page closes */
  }
}
