// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useState, type SyntheticEvent } from "react";

import { Button } from "../../lib/ui";

/** Props of {@link NameForm}. */
export interface NameFormProps {
  /** Accessible label of the input. */
  readonly label: string;
  readonly placeholder?: string;
  /** Text of the submit button. */
  readonly submitLabel: string;
  readonly initialValue?: string;
  readonly pending?: boolean;
  /** Called with the trimmed name; the field is cleared afterwards. */
  readonly onSubmit: (name: string) => void;
  readonly onCancel?: () => void;
  readonly cancelLabel?: string;
  readonly autoFocus?: boolean;
}

/** One text field and a button: type a name, press Enter (plans, routines, custom exercises). */
export function NameForm({
  label,
  placeholder,
  submitLabel,
  initialValue = "",
  pending = false,
  onSubmit,
  onCancel,
  cancelLabel,
  autoFocus = false,
}: NameFormProps) {
  const id = useId();
  const [value, setValue] = useState(initialValue);
  const name = value.trim();

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (name === "") {
      return;
    }
    onSubmit(name);
    setValue("");
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <input
        id={id}
        autoComplete="off"
        autoFocus={autoFocus}
        maxLength={100}
        placeholder={placeholder}
        value={value}
        onChange={(event) => {
          setValue(event.target.value);
        }}
        className="h-11 min-w-0 flex-1 rounded-lg border border-line bg-panel px-3 text-base text-fg"
      />
      <Button type="submit" variant="primary" size="md" className="h-11" disabled={name === "" || pending}>
        {submitLabel}
      </Button>
      {onCancel === undefined ? null : (
        <Button variant="ghost" size="md" className="h-11" onClick={onCancel}>
          {cancelLabel}
        </Button>
      )}
    </form>
  );
}
