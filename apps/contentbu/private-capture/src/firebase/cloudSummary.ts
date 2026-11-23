/**
 * The cloud summary port over Firebase AI Logic (business-data task 6A). The ONLY caller of `cloudOnlyModel`. App Check starts here,
 * through `getCloudFirebase`, right before the call: no cloud AI service exists before a token. It builds the model only through
 * `models.ts`, makes one call, and refuses an answer that did not come from the cloud.
 */
import type { PrivateCaptureConfig } from "../config";
import type { CloudSummaryPort } from "../ports";
import { getCloudFirebase } from "./lazy";

export function createFirebaseCloudSummary(config: PrivateCaptureConfig): CloudSummaryPort {
  return {
    async summarize(request) {
      const { ai } = await getCloudFirebase(config); // App Check first; throws when there is no token
      const models = await import("./models");
      const model = models.cloudOnlyModel(ai, { cloudModel: request.modelId, systemInstruction: request.instruction });
      const result = await model.generateContent(request.turn);
      if (result.response.inferenceSource !== "in_cloud") throw new Error("The answer did not come from the cloud.");
      return { text: result.response.text() };
    },
  };
}
