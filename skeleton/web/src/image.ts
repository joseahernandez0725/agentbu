/** Photo preparation in the browser: fit within a long edge, re-encode as JPEG before upload. */

export const MAX_EDGE = 2048;

/** The size of an image after fitting its long edge within `max`: never larger than the original, same aspect ratio. */
export function fitWithin(width: number, height: number, max = MAX_EDGE): { width: number; height: number } {
  const longest = Math.max(width, height);
  if (longest <= max) return { width, height };
  const scale = max / longest;
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  };
}

/** The browser could not decode the file (for example a HEIC photo it cannot open). Nothing is sent. */
export class PhotoReadError extends Error {
  constructor() {
    super("The browser could not read this photo.");
    this.name = "PhotoReadError";
  }
}

function loadImage(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new PhotoReadError());
    img.src = url;
  });
}

/**
 * Decodes with an `<img>` (Safari and Chrome apply the EXIF orientation when drawing it), draws to a canvas of
 * the fitted size and re-encodes as JPEG. Throws `PhotoReadError` when the browser cannot decode the file.
 */
export async function downscaleToJpeg(file: Blob, max = MAX_EDGE, quality = 0.85): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const img = await loadImage(url);
    const { width, height } = fitWithin(img.naturalWidth, img.naturalHeight, max);
    if (width === 0 || height === 0) throw new PhotoReadError();
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) throw new PhotoReadError();
    context.drawImage(img, 0, 0, width, height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
    if (!blob) throw new PhotoReadError();
    return blob;
  } finally {
    URL.revokeObjectURL(url);
  }
}
