// SPDX-License-Identifier: AGPL-3.0-only

import { useId, useState, type SyntheticEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, describeError } from "../../lib/api";
import { Button } from "../../lib/ui";
import { useCreateEndpoint, useUpdateEndpoint, type Endpoint, type EndpointKind } from "./aiModelsApi";

const KINDS: readonly EndpointKind[] = ["openai_compatible", "whisper", "fake"];

/** Example values shown as placeholders per kind. */
const EXAMPLES: Readonly<Record<EndpointKind, { baseUrl: string; model: string }>> = {
  openai_compatible: { baseUrl: "http://ollama:11434/v1", model: "qwen3:14b" },
  whisper: { baseUrl: "http://whisper:8000/v1", model: "Systran/faster-whisper-small" },
  fake: { baseUrl: "", model: "" },
};

const INPUT = "h-10 w-full rounded-lg border border-line bg-panel px-3 text-base text-fg";

/** Props of {@link EndpointForm}. */
export interface EndpointFormProps {
  /** The endpoint to edit; omitted: a new one. */
  readonly endpoint?: Endpoint;
  /** Called after saving or cancelling. */
  readonly onDone: () => void;
}

/**
 * Form for a model endpoint: kind (only when new), name, base URL, model and an optional API key. A stored key is
 * never shown; leaving the field empty keeps it, the checkbox removes it.
 */
export function EndpointForm({ endpoint, onDone }: EndpointFormProps) {
  const { t } = useTranslation("settings");
  const id = useId();
  const create = useCreateEndpoint();
  const update = useUpdateEndpoint();
  const [kind, setKind] = useState<EndpointKind>(endpoint?.kind ?? "openai_compatible");
  const [name, setName] = useState(endpoint?.name ?? "");
  const [baseUrl, setBaseUrl] = useState(endpoint?.baseUrl ?? "");
  const [model, setModel] = useState(endpoint?.model ?? "");
  const [apiKey, setApiKey] = useState("");
  const [removeKey, setRemoveKey] = useState(false);
  const saving = create.isPending || update.isPending;
  const error = create.error ?? update.error;
  const needsUrl = kind !== "fake";
  const needsModel = kind === "openai_compatible";
  const valid = name.trim() !== "" && (!needsUrl || baseUrl.trim() !== "") && (!needsModel || model.trim() !== "");
  const example = EXAMPLES[kind];

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!valid) {
      return;
    }
    const fields = {
      name: name.trim(),
      baseUrl: needsUrl ? baseUrl.trim() : null,
      model: kind === "fake" ? "" : model.trim(),
    };
    if (endpoint === undefined) {
      create.mutate({ kind, ...fields, apiKey: apiKey.trim() || null }, { onSuccess: onDone });
      return;
    }
    const key = removeKey ? { apiKey: "" } : apiKey.trim() ? { apiKey: apiKey.trim() } : {};
    update.mutate({ id: endpoint.id, body: { ...fields, ...key } }, { onSuccess: onDone });
  }

  return (
    <form
      onSubmit={submit}
      aria-label={endpoint === undefined ? t("aiModels.form.titleNew") : t("aiModels.form.titleEdit")}
      className="flex flex-col gap-3 rounded-xl border border-line bg-main p-3"
    >
      {endpoint === undefined ? (
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          {t("aiModels.form.kind")}
          <select
            value={kind}
            onChange={(event) => {
              setKind(event.target.value as EndpointKind);
            }}
            className={INPUT}
          >
            {KINDS.map((option) => (
              <option key={option} value={option}>
                {t(`aiModels.kinds.${option}`)}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      <label className="flex flex-col gap-1 text-xs text-fg-muted">
        {t("aiModels.form.name")}
        <input
          value={name}
          maxLength={100}
          placeholder={t("aiModels.form.namePlaceholder")}
          onChange={(event) => {
            setName(event.target.value);
          }}
          className={INPUT}
        />
      </label>
      {needsUrl ? (
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          {t("aiModels.form.baseUrl")}
          <input
            value={baseUrl}
            inputMode="url"
            autoComplete="off"
            spellCheck={false}
            maxLength={500}
            placeholder={example.baseUrl}
            onChange={(event) => {
              setBaseUrl(event.target.value);
            }}
            className={INPUT}
          />
          <span className="text-[11px]">{t("aiModels.form.baseUrlHint")}</span>
        </label>
      ) : null}
      {kind === "fake" ? (
        <p className="text-[11px] text-fg-muted">{t("aiModels.form.fakeHint")}</p>
      ) : (
        <label className="flex flex-col gap-1 text-xs text-fg-muted">
          {needsModel ? t("aiModels.form.model") : t("aiModels.form.modelOptional")}
          <input
            value={model}
            autoComplete="off"
            spellCheck={false}
            maxLength={200}
            placeholder={example.model}
            onChange={(event) => {
              setModel(event.target.value);
            }}
            className={INPUT}
          />
          {needsModel ? <span className="text-[11px]">{t("aiModels.form.modelHint")}</span> : null}
        </label>
      )}
      {kind === "fake" ? null : (
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-key`} className="text-xs text-fg-muted">
            {t("aiModels.form.apiKey")}
          </label>
          <input
            id={`${id}-key`}
            type="password"
            value={apiKey}
            autoComplete="new-password"
            disabled={removeKey}
            maxLength={4000}
            placeholder={endpoint?.hasApiKey ? t("aiModels.form.apiKeyKeep") : ""}
            onChange={(event) => {
              setApiKey(event.target.value);
            }}
            className={INPUT}
          />
          {endpoint?.hasApiKey ? (
            <label className="flex items-center gap-2 text-xs text-fg-muted">
              <input
                type="checkbox"
                checked={removeKey}
                onChange={(event) => {
                  setRemoveKey(event.target.checked);
                }}
                className="accent-(--halewise-accent)"
              />
              {t("aiModels.form.removeKey")}
            </label>
          ) : (
            <span className="text-[11px] text-fg-muted">{t("aiModels.form.apiKeyHint")}</span>
          )}
        </div>
      )}
      {error === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {isMissingSecretKey(error) ? t("aiModels.form.secretKey") : describeError(error, t)}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" size="md" disabled={!valid || saving}>
          {t("common:save")}
        </Button>
        <Button size="md" onClick={onDone}>
          {t("common:cancel")}
        </Button>
      </div>
    </form>
  );
}

/** The server cannot store API keys without `HALEWISE_SECRET_KEY` (HTTP 503 naming the variable). */
function isMissingSecretKey(error: unknown): boolean {
  return error instanceof ApiError && (error.problem?.detail ?? "").includes("HALEWISE_SECRET_KEY");
}
