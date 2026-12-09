// SPDX-License-Identifier: AGPL-3.0-only

import { useState, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "../../lib/ui";
import { useAddWeight } from "./api";
import { parseWeight } from "./format";

/** One input and a button: type the scale weight, press Enter. */
export function WeightForm() {
  const { t } = useTranslation("body");
  const [text, setText] = useState("");
  const add = useAddWeight();
  const weight = parseWeight(text);

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (weight === null) {
      return;
    }
    add.mutate(weight, {
      onSuccess: () => {
        setText("");
      },
    });
  }

  return (
    <form onSubmit={submit} className="flex items-center gap-2">
      <label htmlFor="weight-input" className="sr-only">
        {t("form.label")}
      </label>
      <input
        id="weight-input"
        inputMode="decimal"
        autoComplete="off"
        placeholder={t("form.placeholder")}
        value={text}
        onChange={(event) => {
          setText(event.target.value);
        }}
        className="h-10 w-32 rounded-lg border border-line bg-panel px-3 text-base text-fg"
      />
      <span className="text-sm text-fg-muted">kg</span>
      <Button type="submit" variant="primary" size="md" disabled={weight === null || add.isPending}>
        {t("form.submit")}
      </Button>
    </form>
  );
}
