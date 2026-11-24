/**
 * The send client of the transactions screen (business-data, task 8, minimal version): ONE `fetch` to `POST {backend}/api/transactions` with
 * the business's Extension_Token in an `Authorization: Bearer` header, carrying the rows of the one payload function (`buildOutbound`) and
 * nothing else. At most 500 rows in one request (no batches). The token is never put in a URL, a log line, an error or a Firebase call;
 * headers are never logged; a failed response's body is never shown (the status alone decides the sentence). One call makes one request.
 *
 * The wire row has exactly the five fields of the base's row: `date`, `direction`, `share_cents` (a JSON integer), `description`, `row_key`.
 * No category, no percentage, no original amount, no label.
 */
import type { SendFailure } from "../ports";
import { failureForStatus } from "../send/client";
import type { OutboundRow } from "./types";

export const TRANSACTIONS_PATH = "/api/transactions";
export const MAX_ROWS_PER_REQUEST = 500;
/** The five fields of a wire row, in order. A drift test in the app's suite compares this list with the base's row. */
export const WIRE_FIELDS = ["date", "direction", "share_cents", "description", "row_key"] as const;

export type TxSendFailure = SendFailure | "too-many" | "nothing";
export type TxSendResult =
  | { kind: "saved"; stored: number; replaced: number; unchanged: number }
  | { kind: "error"; reason: TxSendFailure };

/** What the screen needs: send these rows, once. The caller builds them with `buildOutbound` and nothing else. */
export interface TransactionSendPort {
  send(rows: readonly OutboundRow[]): Promise<TxSendResult>;
}

export interface WireRow {
  date: string;
  direction: "in" | "out";
  share_cents: number;
  description: string;
  row_key: string;
}

/** The base's names for the five fields. Reads each field by name: no spread of a row. */
export function toWire(rows: readonly OutboundRow[]): WireRow[] {
  return rows.map((r) => ({ date: r.date, direction: r.direction, share_cents: r.shareCents, description: r.description, row_key: r.rowKey }));
}

export interface TransactionSendOptions {
  /** The backend address, read at send time (it can change in settings). Empty means not configured. */
  backendUrl: () => string;
  /** The Extension_Token, read at send time. Empty means not configured. */
  token: () => string;
  fetchFn?: typeof fetch;
}

export function transactionsEndpoint(backendUrl: string): string | null {
  const base = backendUrl.trim().replace(/\/+$/, "");
  if (!/^https?:\/\/[^\s/]+/i.test(base)) return null;
  return `${base}${TRANSACTIONS_PATH}`;
}

const isCount = (value: unknown): value is number => typeof value === "number" && Number.isInteger(value) && value >= 0;

export function createTransactionSendClient(options: TransactionSendOptions): TransactionSendPort {
  return {
    async send(rows: readonly OutboundRow[]): Promise<TxSendResult> {
      if (rows.length === 0) return { kind: "error", reason: "nothing" };
      if (rows.length > MAX_ROWS_PER_REQUEST) return { kind: "error", reason: "too-many" }; // no request is made
      const url = transactionsEndpoint(options.backendUrl());
      const token = options.token().trim();
      if (!url || !token) return { kind: "error", reason: "not-configured" };
      const doFetch = options.fetchFn ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
      let response: Response;
      try {
        response = await doFetch(url, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
          body: JSON.stringify({ rows: toWire(rows) }),
          credentials: "omit",
          referrerPolicy: "no-referrer",
        });
      } catch {
        return { kind: "error", reason: "unreachable" }; // the cause (and with it any URL or header) is dropped
      }
      if (response.status === 200 || response.status === 201) {
        try {
          const body = (await response.json()) as { stored?: unknown; replaced?: unknown; unchanged?: unknown } | null;
          if (body && isCount(body.stored) && isCount(body.replaced) && isCount(body.unchanged)) {
            return { kind: "saved", stored: body.stored, replaced: body.replaced, unchanged: body.unchanged };
          }
        } catch {
          /* falls through */
        }
        return { kind: "error", reason: "unexpected" };
      }
      return { kind: "error", reason: failureForStatus(response.status) };
    },
  };
}
