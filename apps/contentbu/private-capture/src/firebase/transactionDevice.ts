/** The transactions port over Firebase AI Logic. It only ever builds the device-only model (never a cloud-capable one). */
import type { GenerativeModel } from "firebase/ai";
import type { PrivateCaptureConfig } from "../config";
import { detectDeviceState } from "../device/availability";
import type { TransactionModelPort } from "../ports";
import { instruction, TX_CONSTRAINT, type PromptOptions } from "../transactions/prompt";
import { getFirebase } from "./lazy";

export function createFirebaseTransactionDevice(config: PrivateCaptureConfig, options: PromptOptions = {}): TransactionModelPort {
  let model: Promise<GenerativeModel> | null = null;
  const getModel = () =>
    (model ??= (async () => {
      const [{ ai }, models] = await Promise.all([getFirebase(config), import("./models")]);
      return models.deviceOnlyModel(ai, { systemInstruction: instruction(options), responseConstraint: TX_CONSTRAINT });
    })().catch((error) => {
      model = null;
      throw error;
    }));
  return {
    state: () => detectDeviceState(),
    async classify(userTurn) {
      const result = await (await getModel()).generateContent(userTurn);
      // The SDK reports where the answer came from (lower-case string). Anything but the device is refused.
      if (result.response.inferenceSource !== "on_device") throw new Error("The answer did not come from the device.");
      return result.response.text();
    },
    async download(onProgress) {
      await (await getModel()).initializeDeviceModel(onProgress);
    },
  };
}
