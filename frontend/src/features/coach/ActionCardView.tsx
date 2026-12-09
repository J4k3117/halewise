// SPDX-License-Identifier: AGPL-3.0-only

import { useTranslation } from "react-i18next";
import { Link } from "react-router";

import { describeError } from "../../lib/api";
import type { ActionCard } from "../../lib/chat";
import { Button, Icon } from "../../lib/ui";
import { useUndo } from "./api";

/** Props of {@link ActionCardView}. */
export interface ActionCardViewProps {
  readonly card: ActionCard;
  readonly messageId: string;
  readonly actionId: string;
  /** Marks the card as undone in the chat after the undo succeeded. */
  readonly onUndone: () => void;
  /** Called before following the card's link (the overlay closes). */
  readonly onNavigate?: () => void;
}

/** A change the coach made: "Weight 82.4 kg logged" with [Undo] and [Open]. */
export function ActionCardView({ card, messageId, actionId, onUndone, onNavigate }: ActionCardViewProps) {
  const { t } = useTranslation("coach");
  const undo = useUndo();
  const undone = card.undone === true;
  return (
    <div
      role="group"
      aria-label={card.summary}
      className="flex flex-col gap-2 rounded-xl border border-line bg-panel px-3 py-2.5 sm:flex-row sm:items-center"
    >
      <div className="flex min-w-0 flex-1 items-center gap-2">
        <Icon
          name={undone ? "undo" : "circle-check"}
          size={16}
          className={undone ? "text-fg-subtle" : "text-success"}
        />
        <span className={undone ? "text-sm text-fg-subtle line-through" : "text-sm text-fg"}>{card.summary}</span>
      </div>
      <div className="flex items-center gap-2">
        {undone ? <span className="text-xs text-fg-muted">{t("action.undone")}</span> : null}
        {!undone && card.undo !== null && card.undo !== undefined ? (
          <Button
            disabled={undo.isPending}
            onClick={() => {
              const call = card.undo;
              if (call === null || call === undefined) {
                return;
              }
              undo.mutate({ call, messageId, actionId }, { onSuccess: onUndone });
            }}
          >
            <Icon name="undo" size={14} />
            {t("action.undo")}
          </Button>
        ) : null}
        {card.link !== null && card.link !== undefined && card.link !== "" ? (
          <Link
            to={card.link}
            onClick={onNavigate}
            className="inline-flex h-7 items-center gap-1.5 rounded-lg px-3 text-xs text-fg-muted hover:bg-accent-hover hover:text-fg"
          >
            <Icon name="external-link" size={14} />
            {t("action.open")}
          </Link>
        ) : null}
      </div>
      {undo.isError ? <p className="text-xs text-danger">{describeError(undo.error, t)}</p> : null}
    </div>
  );
}
