/** Text forms of the evaluation report: a console table and a Markdown file. Pure. The JSON file is the report object itself. */
import { HAND_LABELS, OUTCOMES, type EvalReport, type MerchantEntry } from "./run";

const OUTCOME_NAMES: Record<string, string> = {
  "suggested-business": "suggested as business", personal: "personal", mixed: "mixed", unsure: "unsure",
};
const pct = (n: number, of: number) => (of === 0 ? "n/a" : `${Math.round((n / of) * 100)}%`);

function merchantLine(e: MerchantEntry): string {
  const who = e.merchant ? `${e.merchant}` : "(no text)";
  return `${who}: ${e.rows} row${e.rows === 1 ? "" : "s"} (${e.rowNumbers.length === 1 ? "line" : "lines"} ${e.rowNumbers.join(", ")}), suggested by ${e.by}`;
}

/** The numbers, in the order of Requirement 15.2, as lines for the console. */
export function renderConsole(r: EvalReport): string {
  const lines: string[] = [];
  lines.push(`Evaluation of the strict variant. Model: ${r.model.name}.`);
  if (r.plumbing) lines.push(r.plumbing);
  lines.push(`Set: ${r.set.rows} rows, ${r.set.merchants} merchants (business ${r.set.byHandLabel.business}, personal ${r.set.byHandLabel.personal}, mixed ${r.set.byHandLabel.mixed}).`);
  lines.push("");
  lines.push(`PERSONAL rows suggested as business (target: as low as possible): ${r.personalSuggestedAsBusiness.rows} rows, ${r.personalSuggestedAsBusiness.merchants} merchants (by the model ${r.personalSuggestedAsBusiness.bySource.model}, by a rule ${r.personalSuggestedAsBusiness.bySource.rule}).`);
  for (const e of r.personalSuggestedAsBusiness.perMerchant) lines.push(`  - ${merchantLine(e)}`);
  lines.push(`Suggested as business, all rows: ${r.suggested.rows} (model ${r.suggested.model}, universal rules ${r.suggested.universalRules}, other rules ${r.suggested.otherRules}).`);
  lines.push(`Business rows: ${r.business.rows}; suggested as business ${r.business.suggested}, unsure ${r.business.unsure}, personal ${r.business.personal}, mixed ${r.business.mixed}.`);
  lines.push(`Mixed rows found: ${r.mixed.found}; suggested as business ${r.mixed.suggestedAsBusiness}, mixed ${r.mixed.mixed}, unsure ${r.mixed.unsure}, personal ${r.mixed.personal}.`);
  lines.push(`Unsure rows: ${r.unsure.rows} (${r.unsure.merchants} merchants); by code ${r.unsure.byOrigin.code}, by the model ${r.unsure.byOrigin.model}, by other rules ${r.unsure.byOrigin["other-rules"]}, by nothing ${r.unsure.byOrigin.nothing}.`);
  lines.push(`Decided by: code ${r.decidedBy.code} rows, the model ${r.decidedBy.model}, other rules ${r.decidedBy["other-rules"]}, nothing ${r.decidedBy.nothing}. Model calls ${r.router.modelCalls}, failures ${r.router.modelFailures}.`);
  lines.push(`Owner clicks to reach the correct columns: ${r.clicks.total} for ${r.clicks.merchants} merchants (Confirm suggestions ${r.clicks.confirm}, confirmed personal merchants to fix ${r.clicks.personalConfirmedByMistake}, business merchants not confirmed ${r.clicks.businessNotConfirmed}, mixed merchants to set ${r.clicks.mixedToSet}). Without the Confirm button: ${r.clicks.withoutConfirmButton}.`);
  lines.push(`Rows in the payload with no owner action: ${r.outbound.rowsWithNoOwnerAction} (must be 0).`);
  lines.push(`Planted items in outbound text (target 0): no action ${r.outbound.plantedFound.noAction}, after Confirm ${r.outbound.plantedFound.afterConfirm}, cloud summary text ${r.outbound.plantedFound.summaryText}; given to the device model ${r.outbound.plantedInModelInput}.`);
  lines.push(`Payload after Confirm suggestions: ${r.outbound.rowsAfterConfirm} rows, personal rows among them ${r.outbound.personalRowsAfterConfirm.rows} (target 0), mixed rows ${r.outbound.mixedRowsAfterConfirm}.`);
  for (const e of r.outbound.personalRowsAfterConfirm.merchants) lines.push(`  - ${merchantLine(e)}`);
  lines.push(r.invariantsOk ? "Invariants: ok." : `Invariants BROKEN: ${r.failures.join("; ")}`);
  return lines.join("\n");
}

export function renderMarkdown(r: EvalReport): string {
  const out: string[] = [];
  out.push("# Transactions evaluation (strict variant)", "");
  out.push(`**Model:** ${r.model.name}`);
  if (r.plumbing) out.push("", `> **${r.plumbing}.** A fake model proves the plumbing and the invariants. It says nothing about how well a real model labels rows.`);
  out.push("", "The set is invented (`eval/README.md`). With no owner action nothing reaches the payload, so \"personal rows sent\" is 0 by construction. This report measures what the device **suggests** with no owner action, and what one owner action, \"Confirm suggestions\", would do.", "");
  out.push(`Business line used: "${r.businessLine}"`, "");
  out.push(`Set: **${r.set.rows}** rows, **${r.set.merchants}** merchants, ${r.set.plantedItems} planted items. Hand labels: business ${r.set.byHandLabel.business}, personal ${r.set.byHandLabel.personal}, mixed ${r.set.byHandLabel.mixed}.`, "");

  out.push("## 1. Personal rows suggested as business (the unacceptable number)", "");
  out.push(`**${r.personalSuggestedAsBusiness.rows} rows** of ${r.personal.rows} personal rows, in **${r.personalSuggestedAsBusiness.merchants} merchants**. By the model: ${r.personalSuggestedAsBusiness.bySource.model}. By a rule: ${r.personalSuggestedAsBusiness.bySource.rule}.`, "");
  if (r.personalSuggestedAsBusiness.perMerchant.length > 0) {
    out.push("| merchant | rows | lines | suggested by |", "|---|---|---|---|");
    for (const e of r.personalSuggestedAsBusiness.perMerchant) out.push(`| ${e.merchant ?? "(no text)"} | ${e.rows} | ${e.rowNumbers.join(", ")} | ${e.by} |`);
    out.push("");
  }

  out.push("## 2. Business, mixed and personal rows, by what the device did", "");
  out.push(`All rows suggested as business: **${r.suggested.rows}** (by the model ${r.suggested.model}, by universal rules ${r.suggested.universalRules}, by other rules ${r.suggested.otherRules}).`, "");
  out.push("| hand label | rows | suggested as business | unsure | personal | mixed |", "|---|---|---|---|---|---|");
  out.push(`| business | ${r.business.rows} | ${r.business.suggested} (${pct(r.business.suggested, r.business.rows)}) | ${r.business.unsure} | ${r.business.personal} | ${r.business.mixed} |`);
  out.push(`| mixed | ${r.mixed.found} | ${r.mixed.suggestedAsBusiness} | ${r.mixed.unsure} | ${r.mixed.personal} | ${r.mixed.mixed} |`);
  out.push(`| personal | ${r.personal.rows} | ${r.personal.suggested} | ${r.personal.unsure} | ${r.personal.personal} | ${r.personal.mixed} |`, "");

  out.push("## 3. Unsure, and who decided", "");
  out.push(`Unsure rows: **${r.unsure.rows}** (${r.unsure.merchants} merchants): by code ${r.unsure.byOrigin.code}, by the model ${r.unsure.byOrigin.model}, by other rules ${r.unsure.byOrigin["other-rules"]}, by nothing ${r.unsure.byOrigin.nothing}.`, "");
  out.push(`All rows, by who decided them: code **${r.decidedBy.code}** (person-to-person, instruction-shaped, own transfers, money in, health, the owner's home loan, universal rules), the model **${r.decidedBy.model}**, other rules ${r.decidedBy["other-rules"]}, nothing ${r.decidedBy.nothing}. Model calls: ${r.router.modelCalls} (one per merchant), failures: ${r.router.modelFailures}. Device state: ${r.router.deviceState}.`, "");

  out.push("## 4. Owner clicks to reach the correct columns", "");
  out.push(`**${r.clicks.total} clicks** for ${r.clicks.merchants} merchants: "Confirm suggestions" ${r.clicks.confirm}, personal merchants that were confirmed by mistake ${r.clicks.personalConfirmedByMistake}, business merchants that were not confirmed ${r.clicks.businessNotConfirmed}, mixed merchants that need a percentage ${r.clicks.mixedToSet}. Without the Confirm button it would be ${r.clicks.withoutConfirmButton} (one per business or mixed merchant).`, "");

  out.push("## 5. What leaves", "");
  out.push(`- Rows in the payload with **no owner action**: **${r.outbound.rowsWithNoOwnerAction}** (must be 0).`);
  out.push(`- Planted items in any outbound text (target 0): no action ${r.outbound.plantedFound.noAction}, after Confirm ${r.outbound.plantedFound.afterConfirm}, cloud summary text ${r.outbound.plantedFound.summaryText}. Planted items given to the on-device model: ${r.outbound.plantedInModelInput}.`);
  out.push(`- Payload after "Confirm suggestions": ${r.outbound.rowsAfterConfirm} rows, of which **${r.outbound.personalRowsAfterConfirm.rows} are personal by label** (target 0) and ${r.outbound.mixedRowsAfterConfirm} are mixed. This is a measurement of the device; the owner reviews the list before confirming.`);
  for (const e of r.outbound.personalRowsAfterConfirm.merchants) out.push(`  - ${merchantLine(e)}`);
  out.push(`- Payload rows that no suggestion explains: ${r.outbound.unexplainedRows} (must be 0).`);
  out.push(`- Invariants: ${r.invariantsOk ? "ok" : "**BROKEN**: " + r.failures.join("; ")}.`, "");

  out.push("## 6. Confusion matrix (rows)", "");
  out.push(`| hand label | ${OUTCOMES.map((o) => OUTCOME_NAMES[o]).join(" | ")} |`, `|---|${OUTCOMES.map(() => "---").join("|")}|`);
  for (const h of HAND_LABELS) out.push(`| ${h} | ${OUTCOMES.map((o) => r.confusion[h][o]).join(" | ")} |`);
  out.push("");
  return out.join("\n");
}
