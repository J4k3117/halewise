// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect, useRef, useState, type ChangeEvent, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { Button, Icon } from "../../lib/ui";
import { parseBarcode } from "./format";

/** Formats on food packages (EAN/UPC) plus QR codes. */
const FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e", "qr_code"];
/** Pause between two detection attempts with the native detector (ms). */
const DETECT_INTERVAL = 200;

/** The parts of the (not yet typed) Barcode Detection API that the scanner uses. */
interface NativeDetector {
  detect: (source: CanvasImageSource | ImageBitmap) => Promise<{ rawValue: string }[]>;
}
type NativeDetectorClass = new (options: { formats: string[] }) => NativeDetector;

/** The browser's `BarcodeDetector`, if there is one (Chrome on Android, Safari 17+ partly). */
function nativeDetector(): NativeDetector | null {
  const Detector = (globalThis as { BarcodeDetector?: NativeDetectorClass }).BarcodeDetector;
  if (Detector === undefined) {
    return null;
  }
  try {
    return new Detector({ formats: FORMATS });
  } catch {
    return null;
  }
}

/** The first value that is a valid barcode (8–14 digits), or `null`. */
function firstBarcode(values: readonly string[]): string | null {
  for (const value of values) {
    const barcode = parseBarcode(value);
    if (barcode !== null) {
      return barcode;
    }
  }
  return null;
}

/**
 * Reads a barcode from a photo: with the native detector, else with zxing (loaded on demand).
 *
 * @param file - The photo.
 * @returns The barcode, or `null` if none was found.
 */
async function barcodeFromPhoto(file: File): Promise<string | null> {
  const detector = nativeDetector();
  if (detector !== null && typeof createImageBitmap === "function") {
    try {
      const found = await detector.detect(await createImageBitmap(file));
      return firstBarcode(found.map((item) => item.rawValue));
    } catch {
      // fall through to zxing
    }
  }
  const url = URL.createObjectURL(file);
  try {
    const { BrowserMultiFormatReader } = await import("@zxing/browser");
    const result = await new BrowserMultiFormatReader().decodeFromImageUrl(url);
    return parseBarcode(result.getText());
  } catch {
    return null;
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Props of {@link BarcodeScanner}. */
export interface BarcodeScannerProps {
  /** Called once with the first valid barcode; the camera stops then. */
  readonly onDetected: (barcode: string) => void;
}

type CameraState = "starting" | "scanning" | "unavailable";

/**
 * Camera scanner for food barcodes: back camera with preview, detection by the browser's `BarcodeDetector` or
 * zxing. Without camera (or permission) the number can be typed or a photo of the barcode taken. The camera is
 * released on unmount.
 */
export function BarcodeScanner({ onDetected }: BarcodeScannerProps) {
  const { t } = useTranslation("nutrition");
  const video = useRef<HTMLVideoElement>(null);
  const detected = useRef(onDetected);
  const [camera, setCamera] = useState<CameraState>("starting");
  const [text, setText] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [reading, setReading] = useState(false);

  useEffect(() => {
    detected.current = onDetected;
  });

  useEffect(() => {
    const run = { stopped: false };
    /** Read through a call: the cleanup may set the flag while `start` awaits. */
    const isStopped = () => run.stopped;
    let stream: MediaStream | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let stopZxing: (() => void) | undefined;

    function found(barcode: string) {
      if (isStopped()) {
        return;
      }
      run.stopped = true;
      (navigator as Partial<Navigator>).vibrate?.(80);
      stopZxing?.();
      detected.current(barcode);
    }

    async function start() {
      const element = video.current;
      const devices = (navigator as Partial<Navigator>).mediaDevices;
      if (element === null || typeof devices?.getUserMedia !== "function") {
        setCamera("unavailable");
        return;
      }
      try {
        stream = await devices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      } catch {
        setCamera("unavailable");
        return;
      }
      if (isStopped()) {
        return;
      }
      const detector = nativeDetector();
      if (detector === null) {
        const { BrowserMultiFormatReader } = await import("@zxing/browser");
        if (isStopped()) {
          return;
        }
        const controls = await new BrowserMultiFormatReader().decodeFromStream(stream, element, (result) => {
          const barcode = result === undefined ? null : parseBarcode(result.getText());
          if (barcode !== null) {
            found(barcode);
          }
        });
        stopZxing = () => {
          controls.stop();
        };
        if (isStopped()) {
          controls.stop();
          return;
        }
        setCamera("scanning");
        return;
      }
      element.srcObject = stream;
      try {
        await element.play();
      } catch {
        // autoplay of a muted inline video is allowed; detection still works on the frames
      }
      setCamera("scanning");
      const tick = async () => {
        if (isStopped()) {
          return;
        }
        try {
          const barcode = firstBarcode((await detector.detect(element)).map((item) => item.rawValue));
          if (barcode !== null) {
            found(barcode);
            return;
          }
        } catch {
          // no frame yet
        }
        timer = setTimeout(() => void tick(), DETECT_INTERVAL);
      };
      void tick();
    }

    void start();
    return () => {
      run.stopped = true;
      clearTimeout(timer);
      stopZxing?.();
      for (const track of stream?.getTracks() ?? []) {
        track.stop();
      }
    };
  }, []);

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const barcode = parseBarcode(text);
    if (barcode === null) {
      setMessage(t("scan.invalid"));
    } else {
      onDetected(barcode);
    }
  }

  async function readPhoto(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file === undefined) {
      return;
    }
    setReading(true);
    setMessage(null);
    const barcode = await barcodeFromPhoto(file);
    setReading(false);
    if (barcode === null) {
      setMessage(t("scan.photoFailed"));
    } else {
      onDetected(barcode);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      {camera === "unavailable" ? (
        <p className="flex items-start gap-2 rounded-lg border border-line bg-main p-3 text-xs text-fg-muted">
          <Icon name="info" size={14} className="mt-0.5 shrink-0" />
          {t("scan.noCamera")}
        </p>
      ) : (
        <div className="relative aspect-[4/3] overflow-hidden rounded-lg border border-line bg-black">
          <video ref={video} muted playsInline aria-label={t("scan.preview")} className="size-full object-cover" />
          <div
            aria-hidden
            className="pointer-events-none absolute inset-x-[12%] top-1/2 h-1/3 -translate-y-1/2 rounded-md border-2 border-accent"
          />
          <p className="absolute inset-x-0 bottom-0 bg-black/60 px-3 py-1.5 text-center text-xs text-fg">
            {camera === "starting" ? t("scan.starting") : t("scan.hint")}
          </p>
        </div>
      )}

      <form onSubmit={submit} className="flex items-center gap-2">
        <label htmlFor="barcode-input" className="sr-only">
          {t("scan.label")}
        </label>
        <input
          id="barcode-input"
          inputMode="numeric"
          autoComplete="off"
          placeholder={t("scan.placeholder")}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setMessage(null);
          }}
          className="h-11 min-w-0 flex-1 rounded-lg border border-line bg-main px-3 text-base text-fg"
        />
        <Button type="submit" size="md" className="h-11">
          {t("scan.submit")}
        </Button>
      </form>

      <label className="flex h-11 cursor-pointer items-center justify-center gap-2 rounded-lg border border-line text-sm text-fg hover:bg-accent-hover">
        <Icon name="camera" size={16} />
        {reading ? t("scan.reading") : t("scan.photo")}
        <input
          type="file"
          accept="image/*"
          capture="environment"
          className="sr-only"
          disabled={reading}
          onChange={(event) => void readPhoto(event)}
        />
      </label>

      {message === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {message}
        </p>
      )}
    </div>
  );
}
