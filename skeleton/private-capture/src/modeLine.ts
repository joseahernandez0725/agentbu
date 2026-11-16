import type { CoreStrings } from "./strings";
import type { ModeReport } from "./types";
export function modeLine(strings: CoreStrings, report: ModeReport): string {
  const parts = [report.filter === "device-model" ? strings.modeDevice : strings.modeRules];
  if (report.ownerDecided) parts.push(strings.modeOwner);
  if (report.summary === "device") parts.push(strings.summarizedDevice);
  if (report.summary === "cloud") parts.push(strings.summarizedCloud);
  const line = parts.join(". ") + ".";
  return report.fellBack ? `${line} ${strings.modeFellBack}` : line;
}

