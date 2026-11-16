/** The summary model port over Firebase AI Logic. It builds models only through `models.ts`. */
import type { PrivateCaptureConfig } from "../config";
import type { SummaryModelPort } from "../ports";
import { getCloudFirebase, getFirebase } from "./lazy";
export function createFirebaseSummarizer(config: PrivateCaptureConfig): SummaryModelPort {
  return {
    async summarize(request, turn, instruction) {
      const models = await import("./models");
      if (request.mode === "device") {
        // Device only: no App Check, no cloud object. Nothing here reaches the network.
        const { ai } = await getFirebase(config);
        const result = await models.deviceOnlyModel(ai, { systemInstruction: instruction }).generateContent(turn);
        if (result.response.inferenceSource !== "on_device") throw new Error("The answer did not come from the device.");
        return { text: result.response.text(), ranOn: "device" };
      }
      // App Check starts here, right before the first cloud call.
      const { ai } = await getCloudFirebase(config);
      const model = models.hybridModel(ai, { cloudModel: request.modelId, systemInstruction: instruction, maxOutputTokens: 300 });
      const result = await model.generateContent(turn);
      const source = result.response.inferenceSource;
      if (source === "on_device") return { text: result.response.text(), ranOn: "device" };
      if (source === "in_cloud") return { text: result.response.text(), ranOn: "cloud" };
      throw new Error("The answer's source is unknown.");
    },
  };
}
