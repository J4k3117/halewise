// SPDX-License-Identifier: AGPL-3.0-only

import { useState, type ChangeEvent, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { Icon, NumberStepper, Tabs } from "../../lib/ui";
import { MEALS, type Meal } from "./api";
import { formatDay, formatNumber, isoDay } from "./format";
import { resizePhoto } from "./photo";

/** Props of {@link UnknownProduct}. */
export interface UnknownProductProps {
  /** Form id, so the sheet footer can submit it. */
  readonly id: string;
  readonly barcode: string;
  /** Diary day (`YYYY-MM-DD`). */
  readonly day: string;
  readonly meal: Meal;
  /** Called with the message for the coach and the optional photo (data URL). */
  readonly onSubmit: (message: string, image?: string) => void;
}

type Unit = "grams" | "package";

/**
 * A scanned product the database does not know: pick the amount (grams or one package), the meal and optionally
 * a photo of the product, then hand it to the coach, who looks it up on the web, stores the product and logs it.
 */
export function UnknownProduct({ id, barcode, day, meal: initialMeal, onSubmit }: UnknownProductProps) {
  const { t, i18n } = useTranslation("nutrition");
  const [unit, setUnit] = useState<Unit>("grams");
  const [grams, setGrams] = useState(100);
  const [meal, setMeal] = useState<Meal>(initialMeal);
  const [photo, setPhoto] = useState<string | null>(null);
  const [reading, setReading] = useState(false);
  const [photoFailed, setPhotoFailed] = useState(false);

  async function takePhoto(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file === undefined) {
      return;
    }
    setReading(true);
    setPhotoFailed(false);
    try {
      setPhoto(await resizePhoto(file));
    } catch {
      setPhotoFailed(true);
    } finally {
      setReading(false);
    }
  }

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const amount = unit === "grams" ? `${formatNumber(grams, i18n.language, 1)} g` : t("scan.onePackage");
    const when = day === isoDay(new Date()) ? t("scan.today") : t("scan.onDay", { day: formatDay(day, i18n.language) });
    const message = t("scan.coachMessage", { amount, barcode, meal: t(`meal.${meal}`), when });
    if (photo === null) {
      onSubmit(message);
    } else {
      onSubmit(`${message} ${t("scan.coachPhoto")}`, photo);
    }
  }

  return (
    <form id={id} onSubmit={submit} className="flex flex-col gap-4">
      <div className="flex items-start gap-2 rounded-lg border border-line bg-main p-3">
        <Icon name="scan-barcode" size={18} className="mt-0.5 shrink-0 text-accent" />
        <div className="flex flex-col gap-1">
          <p className="text-sm text-fg">{t("scan.unknownTitle")}</p>
          <p className="text-xs text-fg-muted">{t("scan.unknownText", { barcode })}</p>
        </div>
      </div>
      <Tabs
        label={t("add.unit")}
        value={unit}
        onChange={setUnit}
        items={[
          { id: "grams", label: t("add.grams") },
          { id: "package", label: t("scan.onePackage") },
        ]}
      />
      {unit === "grams" ? (
        <NumberStepper
          label={t("add.amount")}
          showLabel
          locale={i18n.language}
          value={grams}
          onChange={setGrams}
          step={10}
          min={1}
          max={5000}
          decimals={1}
          unit="g"
        />
      ) : null}
      <Tabs
        label={t("add.meal")}
        value={meal}
        onChange={setMeal}
        items={MEALS.map((item) => ({ id: item, label: t(`meal.${item}`) }))}
      />
      <div className="flex items-center gap-3">
        {photo === null ? null : (
          <img
            src={photo}
            alt={t("scan.photoPreview")}
            className="size-16 rounded-md border border-line object-cover"
          />
        )}
        <label className="flex h-11 flex-1 cursor-pointer items-center justify-center gap-2 rounded-lg border border-line text-sm text-fg hover:bg-accent-hover">
          <Icon name="camera" size={16} />
          {reading ? t("scan.reading") : photo === null ? t("scan.addPhoto") : t("scan.changePhoto")}
          <input
            type="file"
            accept="image/*"
            capture="environment"
            className="sr-only"
            disabled={reading}
            onChange={(event) => void takePhoto(event)}
          />
        </label>
        {photo === null ? null : (
          <button
            type="button"
            aria-label={t("scan.removePhoto")}
            onClick={() => {
              setPhoto(null);
            }}
            className="grid size-11 place-items-center rounded-lg text-fg-muted hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="x" size={16} />
          </button>
        )}
      </div>
      <p className="text-xs text-fg-muted">{t("scan.photoHint")}</p>
      {photoFailed ? (
        <p role="alert" className="text-xs text-danger">
          {t("scan.photoUnreadable")}
        </p>
      ) : null}
    </form>
  );
}
