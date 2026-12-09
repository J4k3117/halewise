// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";

import { describeError } from "../../lib/api";
import { Button, Spinner } from "../../lib/ui";
import { useConnectWithings, useDisconnectWithings, useSyncWithings, useWithingsStatus } from "./api";

/**
 * Connection to the Withings scale: connect once (OAuth in the browser), then Halewise fetches the weights every
 * few hours; "Jetzt abrufen" fetches at once. After the login Withings sends the browser back with
 * `?withings=ok|error`.
 */
export function WithingsSection() {
  const { t, i18n } = useTranslation("settings");
  const [params] = useSearchParams();
  const status = useWithingsStatus();
  const connect = useConnectWithings();
  const sync = useSyncWithings();
  const disconnect = useDisconnectWithings();
  const back = params.get("withings");
  const data = status.data;
  const error = connect.error ?? sync.error ?? disconnect.error ?? status.error;

  let state;
  if (data === undefined) {
    state = status.isPending ? <Spinner label={t("common:loading")} /> : null;
  } else if (!data.configured) {
    state = (
      <p className="text-xs text-fg-muted">
        {t("withings.notConfigured")} {t("withings.help")}
      </p>
    );
  } else if (!data.connected) {
    state = (
      <div className="flex flex-col items-start gap-2">
        <p className="text-xs text-fg-muted">{t("withings.disconnected")}</p>
        <Button
          variant="primary"
          size="md"
          disabled={connect.isPending}
          onClick={() => {
            connect.mutate();
          }}
        >
          {t("withings.connect")}
        </Button>
      </div>
    );
  } else {
    const last =
      data.lastSyncAt === null || data.lastSyncAt === undefined
        ? t("withings.never")
        : new Intl.DateTimeFormat(i18n.language, { dateStyle: "short", timeStyle: "short" }).format(
            new Date(data.lastSyncAt),
          );
    state = (
      <div className="flex flex-col gap-2">
        <p className="text-xs text-fg-muted" data-testid="withings-status">
          {t("withings.connected", { last, count: data.imported })}
        </p>
        {data.lastError ? (
          <p role="alert" className="text-xs text-danger">
            {data.lastError}
          </p>
        ) : null}
        {sync.data === undefined || sync.data.error ? null : (
          <p role="status" className="text-xs text-success">
            {t("withings.synced", { count: sync.data.imported })}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button
            variant="primary"
            size="md"
            disabled={sync.isPending}
            onClick={() => {
              sync.mutate();
            }}
          >
            {sync.isPending ? t("withings.syncing") : t("withings.sync")}
          </Button>
          <Button
            size="md"
            disabled={disconnect.isPending}
            onClick={() => {
              disconnect.mutate();
            }}
          >
            {t("withings.disconnect")}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <section aria-labelledby="settings-connections" className="flex flex-col gap-3">
      <h2 id="settings-connections" className="text-xs text-fg-muted">
        {t("connections")}
      </h2>
      <div className="flex flex-col gap-2 rounded-xl border border-line bg-main p-3">
        <h3 className="text-sm text-fg">{t("withings.title")}</h3>
        {back === "ok" ? (
          <p role="status" className="text-xs text-success">
            {t("withings.back.ok")}
          </p>
        ) : null}
        {back === "error" ? (
          <p role="alert" className="text-xs text-danger">
            {t("withings.back.error")}
          </p>
        ) : null}
        {state}
        {error === null ? null : (
          <p role="alert" className="text-xs text-danger">
            {describeError(error, t)}
          </p>
        )}
      </div>
    </section>
  );
}
