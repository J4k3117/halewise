// SPDX-License-Identifier: AGPL-3.0-only

import { useState } from "react";
import { useTranslation } from "react-i18next";

import { describeError } from "../../lib/api";
import { Button, Spinner, useConfirm } from "../../lib/ui";
import {
  ROLES,
  kindsFor,
  useDeleteEndpoint,
  useEndpoints,
  useRoleBindings,
  useRoleStatuses,
  useSetRole,
  useTestEndpoint,
  type Endpoint,
  type ModelStatus,
  type Role,
} from "./aiModelsApi";
import { EndpointForm } from "./EndpointForm";

const SELECT = "h-10 w-full rounded-lg border border-line bg-panel px-3 text-base text-fg";

/**
 * "AI models": which model serves each role (coach, quick tasks, voice input) with its live status, and the list
 * of endpoints (OpenAI-compatible such as Ollama, Whisper, demo) to add, edit, test and delete. Explains which
 * features need a vision or speech model.
 */
export function AiModelsSection() {
  const { t } = useTranslation("settings");
  const endpoints = useEndpoints();
  const [adding, setAdding] = useState(false);
  const list = endpoints.data ?? [];

  return (
    <section aria-labelledby="settings-ai-models" className="flex flex-col gap-3">
      <h2 id="settings-ai-models" className="text-xs text-fg-muted">
        {t("aiModels.title")}
      </h2>
      <p className="text-xs text-fg-muted">
        {t("aiModels.intro")} {t("aiModels.help")}
      </p>
      <aside
        aria-label={t("aiModels.capabilities.title")}
        className="flex flex-col gap-1 rounded-xl border border-line bg-main p-3 text-xs text-fg-muted"
      >
        <span className="text-fg">{t("aiModels.capabilities.title")}</span>
        <span>{t("aiModels.capabilities.vision")}</span>
        <span>{t("aiModels.capabilities.speech")}</span>
        <span>{t("aiModels.capabilities.tools")}</span>
      </aside>
      <RoleList endpoints={list} />
      <h3 className="text-xs text-fg-muted">{t("aiModels.endpoints.title")}</h3>
      {endpoints.isPending ? <Spinner label={t("common:loading")} /> : null}
      {endpoints.error === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {describeError(endpoints.error, t)}
        </p>
      )}
      {endpoints.data !== undefined && list.length === 0 ? (
        <p className="text-xs text-fg-muted">{t("aiModels.endpoints.empty")}</p>
      ) : null}
      <ul className="flex flex-col gap-2">
        {list.map((endpoint) => (
          <EndpointCard key={endpoint.id} endpoint={endpoint} />
        ))}
      </ul>
      {adding ? (
        <EndpointForm
          onDone={() => {
            setAdding(false);
          }}
        />
      ) : (
        <div>
          <Button
            size="md"
            onClick={() => {
              setAdding(true);
            }}
          >
            {t("aiModels.endpoints.add")}
          </Button>
        </div>
      )}
    </section>
  );
}

function RoleList({ endpoints }: { readonly endpoints: readonly Endpoint[] }) {
  const { t } = useTranslation("settings");
  const bindings = useRoleBindings();
  const statuses = useRoleStatuses();
  const setRole = useSetRole();
  return (
    <div className="flex flex-col gap-3 rounded-xl border border-line bg-main p-3">
      <h3 className="text-sm text-fg">{t("aiModels.roles.title")}</h3>
      {ROLES.map((role, index) => {
        const bound = bindings.data?.find((binding) => binding.role === role)?.endpointId ?? null;
        const options = endpoints.filter((endpoint) => kindsFor(role).includes(endpoint.kind));
        const selectId = `ai-role-${role}`;
        return (
          <div key={role} className="flex flex-col gap-1">
            <label htmlFor={selectId} className="text-sm text-fg">
              {t(`aiModels.roles.${role}.label`)}
            </label>
            <span className="text-[11px] text-fg-muted">{t(`aiModels.roles.${role}.hint`)}</span>
            <select
              id={selectId}
              value={bound ?? ""}
              disabled={bindings.data === undefined || setRole.isPending}
              onChange={(event) => {
                setRole.mutate({ role, endpointId: event.target.value || null });
              }}
              className={SELECT}
            >
              <option value="">
                {role === "fast" ? t("aiModels.roles.defaultFast") : t("aiModels.roles.default")}
              </option>
              {options.map((endpoint) => (
                <option key={endpoint.id} value={endpoint.id}>
                  {endpoint.name}
                </option>
              ))}
            </select>
            <RoleStatus role={role} status={statuses[index]?.data} pending={statuses[index]?.isPending ?? true} />
          </div>
        );
      })}
      {setRole.error === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {describeError(setRole.error, t)}
        </p>
      )}
    </div>
  );
}

function RoleStatus({
  role,
  status,
  pending,
}: {
  readonly role: Role;
  readonly status: ModelStatus | undefined;
  readonly pending: boolean;
}) {
  const { t } = useTranslation("settings");
  if (status === undefined) {
    return pending ? <span className="text-[11px] text-fg-muted">{t("common:loading")}</span> : null;
  }
  if (status.available) {
    return (
      <span data-testid={`ai-status-${role}`} className="text-[11px] text-success">
        {t("aiModels.status.ready", { model: status.model ?? "" })}
      </span>
    );
  }
  return (
    <span data-testid={`ai-status-${role}`} className="text-[11px] text-danger">
      {t("aiModels.status.unavailable")}
      {status.detail ? ` – ${status.detail}` : ""}
    </span>
  );
}

function EndpointCard({ endpoint }: { readonly endpoint: Endpoint }) {
  const { t, i18n } = useTranslation("settings");
  const [editing, setEditing] = useState(false);
  const test = useTestEndpoint();
  const remove = useDeleteEndpoint();
  const { confirm, dialog } = useConfirm();
  const result = test.data;

  if (editing) {
    return (
      <li>
        <EndpointForm
          endpoint={endpoint}
          onDone={() => {
            setEditing(false);
          }}
        />
      </li>
    );
  }

  async function onDelete() {
    const ok = await confirm({
      message: t("aiModels.endpoint.confirmDelete", { name: endpoint.name }),
      confirmLabel: t("common:delete"),
      danger: true,
    });
    if (ok) {
      remove.mutate(endpoint.id);
    }
  }

  return (
    <li aria-label={endpoint.name} className="flex flex-col gap-2 rounded-xl border border-line bg-main p-3">
      <div className="flex flex-col gap-0.5">
        <span className="text-sm text-fg">{endpoint.name}</span>
        <span className="text-[11px] text-fg-muted">{t(`aiModels.kinds.${endpoint.kind}`)}</span>
        {endpoint.baseUrl ? <span className="break-all text-[11px] text-fg-muted">{endpoint.baseUrl}</span> : null}
        {endpoint.model ? (
          <span className="text-[11px] text-fg-muted">{t("aiModels.endpoint.model", { model: endpoint.model })}</span>
        ) : null}
        {endpoint.kind === "fake" ? null : (
          <span className="text-[11px] text-fg-muted">
            {endpoint.hasApiKey ? t("aiModels.endpoint.keySet") : t("aiModels.endpoint.keyNotSet")}
          </span>
        )}
      </div>
      {result === undefined ? null : result.ok ? (
        <p role="status" className="text-xs text-success">
          {result.reply
            ? t("aiModels.test.okReply", { seconds: seconds(result.latencyMs, i18n.language), reply: result.reply })
            : t("aiModels.test.ok", { seconds: seconds(result.latencyMs, i18n.language) })}
        </p>
      ) : (
        <p role="alert" className="text-xs text-danger">
          {t("aiModels.test.failed", { detail: result.detail ?? "" })}
        </p>
      )}
      {test.error === null && remove.error === null ? null : (
        <p role="alert" className="text-xs text-danger">
          {describeError(test.error ?? remove.error, t)}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button
          variant="primary"
          size="md"
          disabled={test.isPending}
          onClick={() => {
            test.mutate(endpoint.id);
          }}
        >
          {test.isPending ? t("aiModels.endpoint.testing") : t("aiModels.endpoint.test")}
        </Button>
        <Button
          size="md"
          onClick={() => {
            setEditing(true);
          }}
        >
          {t("aiModels.endpoint.edit")}
        </Button>
        <Button
          variant="danger"
          size="md"
          disabled={remove.isPending}
          onClick={() => {
            void onDelete();
          }}
        >
          {t("common:delete")}
        </Button>
      </div>
      {dialog}
    </li>
  );
}

/** Milliseconds as seconds with one decimal ("1.2" / "1,2"). */
function seconds(ms: number | null | undefined, language: string): string {
  return new Intl.NumberFormat(language, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(
    (ms ?? 0) / 1000,
  );
}
