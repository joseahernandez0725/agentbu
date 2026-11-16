import { createContext, useContext, type ReactNode } from "react";
import { parseConfig, type PrivateCaptureConfig } from "private-capture";
/**
 * The module's Firebase configuration, or null when this copy has none (then the capture screen stays as it was and says
 * "Private capture is off"). The real file is the owner's, git-ignored, and lives in the module's folder; the build reads it.
 * Tests run with no configuration unless they provide one, so no test can reach Firebase.
 */
const files = import.meta.glob("../../../private-capture/firebase-config.local.json", { eager: true, import: "default" }) as Record<
  string,
  unknown
>;
function fromBuild(): PrivateCaptureConfig | null {
  if (import.meta.env.MODE === "test") return null;
  const parsed = parseConfig(Object.values(files)[0]);
  return parsed.ok ? parsed.config : null;
}
const PrivateCaptureContext = createContext<PrivateCaptureConfig | null>(fromBuild());
/** Tests and previews provide a configuration (or null) here. */
export function PrivateCaptureProvider({ config, children }: { config: PrivateCaptureConfig | null; children: ReactNode }) {
  return <PrivateCaptureContext.Provider value={config}>{children}</PrivateCaptureContext.Provider>;
}
export function usePrivateCaptureConfig(): PrivateCaptureConfig | null {
  return useContext(PrivateCaptureContext);
}
