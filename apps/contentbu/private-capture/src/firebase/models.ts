/**
 * The ONLY file that creates a Firebase AI model. A test fails if any other file calls `getGenerativeModel` or uses `InferenceMode`.
 * Two factories, nothing else:
 *   deviceOnlyModel: mode ONLY_ON_DEVICE, no cloud parameters. Used to classify and when the Cloud_Switch is off.
 *   hybridModel:     mode PREFER_ON_DEVICE with a cloud fallback. Used only for the summary, only when the cloud is allowed.
 */
import { getGenerativeModel, InferenceMode, type AI } from "firebase/ai";

const DEVICE_CREATE_OPTIONS = {
  // Text only, English and Spanish. The SDK's own default also asks for an image model.
  expectedInputs: [{ type: "text" as const, languages: ["en", "es"] }],
  expectedOutputs: [{ type: "text" as const, languages: ["en"] }],
};

export function deviceOnlyModel(ai: AI, options: { systemInstruction: string; responseConstraint?: object }) {
  return getGenerativeModel(ai, {
    mode: InferenceMode.ONLY_ON_DEVICE,
    onDeviceParams: {
      createOptions: {
        ...DEVICE_CREATE_OPTIONS,
        initialPrompts: [{ role: "system", content: [{ type: "text", value: options.systemInstruction }] }],
      },
      // Structured output on the device is Chrome's responseConstraint, not the cloud-style responseSchema.
      ...(options.responseConstraint ? { promptOptions: { responseConstraint: options.responseConstraint } } : {}),
    },
  });
}

export function hybridModel(ai: AI, options: { cloudModel: string; systemInstruction: string; maxOutputTokens?: number }) {
  return getGenerativeModel(ai, {
    mode: InferenceMode.PREFER_ON_DEVICE,
    onDeviceParams: {
      createOptions: {
        ...DEVICE_CREATE_OPTIONS,
        initialPrompts: [{ role: "system", content: [{ type: "text", value: options.systemInstruction }] }],
      },
    },
    inCloudParams: {
      model: options.cloudModel,
      systemInstruction: options.systemInstruction,
      generationConfig: { maxOutputTokens: options.maxOutputTokens ?? 300 },
    },
  });
}
