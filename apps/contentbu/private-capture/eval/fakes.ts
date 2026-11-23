/**
 * Fake device models for the evaluation. They prove the plumbing and the invariants; none of them says anything about a real model.
 * `perfect` answers each description from the set's hand labels (a mixed row as `mixed`), so it shows what the CODE does with a model
 * that is always right. `allBusiness` says `business` for everything, the worst case a model can give. `failing` throws on every call.
 */
import type { TransactionModelPort } from "../src/ports";
import type { DeviceState } from "../src/types";
import { prepareSet, readTurn, type EvalSet } from "./run";

export type FakeKind = "perfect" | "all-business" | "failing" | "none";
export const FAKE_KINDS: readonly FakeKind[] = ["perfect", "all-business", "failing", "none"];

export class ScriptedModel implements TransactionModelPort {
  calls = 0;
  constructor(private readonly answer: (turn: string) => string, private readonly deviceState: DeviceState = "available") {}
  async state(): Promise<DeviceState> { return this.deviceState; }
  async classify(turn: string): Promise<string> {
    this.calls += 1;
    return this.answer(turn);
  }
  async download(): Promise<void> {}
}

export function fakeModel(kind: FakeKind, set: EvalSet): { name: string; fake: true; port: TransactionModelPort | null } {
  if (kind === "none") return { name: "no model (basic rules only)", fake: true, port: null };
  if (kind === "all-business") return { name: "fake: answers business for every row", fake: true, port: new ScriptedModel(() => "business") };
  if (kind === "failing") return { name: "fake: fails on every call", fake: true, port: new ScriptedModel(() => { throw new Error("fake model failure"); }) };
  // perfect: the hand label of the merchant, found by its cleaned description and direction
  const answers = new Map<string, string>();
  for (const r of prepareSet(set.csvText)) answers.set(`${r.cleaned}|${r.direction}`, set.labels.rows[String(r.rowNumber)].label);
  return {
    name: "fake: answers the hand label of each row",
    fake: true,
    port: new ScriptedModel((turn) => {
      const { description, direction } = readTurn(turn);
      return answers.get(`${description}|${direction}`) ?? "unsure";
    }),
  };
}
