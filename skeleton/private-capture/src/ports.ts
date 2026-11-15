/** Ports: everything the core needs from outside, so the same code runs in the page, the PWA and tests. */
import type { DeviceState } from "./types";

/** The on-device model, reached however the host likes (Firebase AI Logic in the product, a fake in tests). */
export interface DeviceModelPort {
  /** Detection only. Makes no network call and sends no text. */
  state(): Promise<DeviceState>;
  /**
   * One structured answer for the filter, with the device model only. Resolves to the raw answer text.
   * Never uses the cloud. The caller passes the whole user turn; the system instruction is fixed by the port.
   */
  classify(userTurn: string): Promise<string>;
  /** Starts the model download. Must be called from a click. `fraction` goes from 0 to 1. */
  download(onProgress: (fraction: number) => void): Promise<void>;
}

/** What the core needs from the screen. */
export interface UiPort {
  /** Empty the paste field (called when a text is dropped as personal). */
  clearText(): void;
}

/** Key-value storage in this browser (settings only; never text). */
export interface StoragePort {
  get(key: string): string | null;
  set(key: string, value: string): void;
  remove(key: string): void;
}
