// SPDX-License-Identifier: AGPL-3.0-only

import { useRef } from "react";
import { useTranslation } from "react-i18next";

import { Button, Icon } from "../../lib/ui";
import { useImportWeights } from "./api";

/** Picks a CSV export and imports it; reports how many weights were added and skipped. */
export function WeightImportButton() {
  const { t } = useTranslation("body");
  const input = useRef<HTMLInputElement>(null);
  const importer = useImportWeights();
  const result = importer.data;

  return (
    <div className="flex flex-col items-start gap-1">
      <input
        ref={input}
        type="file"
        accept=".csv,text/csv"
        aria-label={t("import.file")}
        className="sr-only"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file !== undefined) {
            void file.text().then((text) => {
              importer.mutate(text);
            });
          }
        }}
      />
      <Button
        size="md"
        className="h-10"
        disabled={importer.isPending}
        onClick={() => {
          input.current?.click();
        }}
      >
        <Icon name="plus" size={16} />
        {t("import.button")}
      </Button>
      {result === undefined ? null : (
        <p role="status" className="text-xs text-fg-muted">
          {t("import.result", {
            imported: result.imported,
            duplicates: result.duplicates,
            invalid: result.invalid,
            format: t(`import.format.${result.format}`),
          })}
        </p>
      )}
      {importer.isError ? (
        <p role="alert" className="text-xs text-danger">
          {t("import.error")}
        </p>
      ) : null}
    </div>
  );
}
