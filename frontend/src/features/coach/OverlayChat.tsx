// SPDX-License-Identifier: AGPL-3.0-only

import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { Icon, Sheet, Spinner, useConfirm } from "../../lib/ui";
import {
  isUnread,
  useDeleteSession,
  useMarkReviewRead,
  useMessages,
  useSessions,
  useTodaySession,
  type CoachReview,
  type CoachSession,
} from "./api";
import { Chat } from "./Chat";
import { ReviewPanel } from "./ReviewPanel";

/** Props of {@link OverlayChat}. */
export interface OverlayChatProps {
  /** Message to send right away into today's chat (hand-over from another page). */
  readonly autoSend?: string;
  /** Photo (data URL) sent with {@link OverlayChatProps.autoSend}. */
  readonly autoSendImage?: string;
  /** The newest weekly review: if it is unread, the window opens its session. */
  readonly review?: CoachReview | null;
  readonly onClose: () => void;
}

/** The session of a review as a list entry (opened like an earlier chat). */
function reviewSession(review: CoachReview): CoachSession | null {
  const id = review.sessionId ?? null;
  return id === null ? null : { id, title: "", createdAt: review.createdAt, updatedAt: review.createdAt };
}

/** Calendar week number of `2026-W46`. */
function weekNumber(review: CoachReview): number {
  return Number(review.week.split("-W")[1]);
}

/**
 * The coach chat in a window above the current page: full screen on phones, a tall dialog on wider screens. It
 * opens today's chat (a new one every day) or an unread weekly review; "Verlauf" lists earlier chats to read,
 * continue or delete, and holds the settings of the weekly review.
 */
export default function OverlayChat({ autoSend, autoSendImage, review = null, onClose }: OverlayChatProps) {
  const { t, i18n } = useTranslation("coach");
  const today = useTodaySession();
  const [picked, setPicked] = useState<CoachSession | null>(() =>
    autoSend === undefined && isUnread(review) ? reviewSession(review) : null,
  );
  const [history, setHistory] = useState(false);
  const todayId = today.data?.id ?? null;
  // without today's session (server problem) the chat starts a new one with the first message
  const resolving = today.isPending;
  const sessionId = picked?.id ?? todayId;
  const stored = useMessages(sessionId);
  const markRead = useMarkReviewRead();
  const marked = useRef<string | null>(null);
  useEffect(() => {
    if (isUnread(review) && review.sessionId === sessionId && marked.current !== review.id) {
      marked.current = review.id;
      markRead.mutate(review.id);
    }
  }, [review, sessionId, markRead]);
  const dateOf = (session: CoachSession) =>
    new Intl.DateTimeFormat(i18n.language, { weekday: "short", day: "numeric", month: "short" }).format(
      new Date(session.createdAt),
    );

  let title = t("overlay.title");
  if (review !== null && sessionId !== null && review.sessionId === sessionId) {
    title = t("review.sessionTitle", { week: weekNumber(review) });
  } else if (picked !== null && picked.id !== todayId) {
    title = t("overlay.from", { date: dateOf(picked) });
  }
  const actions = (
    <>
      {picked !== null && picked.id !== todayId ? (
        <button
          type="button"
          onClick={() => {
            setPicked(null);
            setHistory(false);
          }}
          className="rounded-md px-2 py-1 text-xs text-fg-muted hover:bg-accent-hover hover:text-fg"
        >
          {t("sessions.today")}
        </button>
      ) : null}
      <button
        type="button"
        aria-pressed={history}
        aria-label={t("sessions.toggle")}
        title={t("sessions.toggle")}
        onClick={() => {
          setHistory((open) => !open);
        }}
        className="grid size-8 place-items-center rounded-md text-fg-muted hover:bg-accent-hover hover:text-fg aria-pressed:bg-accent-active aria-pressed:text-fg"
      >
        <Icon name="messages-square" size={16} />
      </button>
    </>
  );

  let body;
  if (history) {
    body = (
      <History
        currentId={sessionId}
        todayId={todayId}
        dateOf={dateOf}
        unreadId={isUnread(review) ? (review.sessionId ?? null) : null}
        onOpen={(session) => {
          setPicked(session);
          setHistory(false);
        }}
        onDeleted={(session) => {
          if (session.id === picked?.id) {
            setPicked(null);
          }
          if (session.id === todayId) {
            void today.refetch();
          }
        }}
      />
    );
  } else if (resolving || (sessionId !== null && stored.isPending)) {
    body = (
      <div className="grid flex-1 place-items-center">
        <Spinner label={t("common:loading")} size={20} />
      </div>
    );
  } else {
    body = (
      <Chat
        key={sessionId ?? "new"}
        sessionId={sessionId}
        initialMessages={stored.data ?? []}
        autoSend={picked === null ? autoSend : undefined}
        autoSendImage={picked === null ? autoSendImage : undefined}
        onNavigate={onClose}
      />
    );
  }

  return (
    <Sheet title={title} onClose={onClose} size="full" actions={actions}>
      <div className="-m-4 flex h-[calc(100%+2rem)] min-h-0 flex-col">{body}</div>
    </Sheet>
  );
}

/** Earlier chats, newest first: open one or delete it (after asking). */
function History({
  currentId,
  todayId,
  dateOf,
  unreadId,
  onOpen,
  onDeleted,
}: {
  readonly currentId: string | null;
  readonly todayId: string | null;
  readonly dateOf: (session: CoachSession) => string;
  /** Session of an unread weekly review (marked with a dot). */
  readonly unreadId: string | null;
  readonly onOpen: (session: CoachSession) => void;
  readonly onDeleted: (session: CoachSession) => void;
}) {
  const { t } = useTranslation("coach");
  const sessions = useSessions();
  const remove = useDeleteSession();
  const { confirm, dialog } = useConfirm();
  const items = [...(sessions.data ?? [])].sort((a, b) => b.createdAt.localeCompare(a.createdAt));

  async function deleteSession(session: CoachSession) {
    const ok = await confirm({
      message: t("sessions.deleteConfirm", { date: dateOf(session) }),
      confirmLabel: t("common:delete"),
      danger: true,
    });
    if (ok) {
      remove.mutate(session.id, {
        onSuccess: () => {
          onDeleted(session);
        },
      });
    }
  }

  return (
    <section aria-label={t("sessions.title")} className="flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto p-4">
      <ReviewPanel
        onCreated={(created) => {
          const session = reviewSession(created);
          if (session !== null) {
            onOpen(session);
          }
        }}
      />
      <h3 className="mt-2 text-xs text-fg-muted">{t("sessions.title")}</h3>
      {sessions.isPending ? <Spinner label={t("common:loading")} /> : null}
      {sessions.isSuccess && items.length === 0 ? <p className="text-sm text-fg-muted">{t("sessions.empty")}</p> : null}
      <ul className="flex flex-col gap-1">
        {items.map((session) => (
          <li key={session.id} className="flex items-center gap-1">
            <button
              type="button"
              aria-current={session.id === currentId ? "true" : undefined}
              onClick={() => {
                onOpen(session);
              }}
              className="flex min-w-0 flex-1 items-baseline gap-3 rounded-md px-2 py-2 text-left hover:bg-accent-hover aria-[current=true]:bg-accent-active"
            >
              <span className="shrink-0 text-xs text-fg-muted">
                {session.id === todayId ? t("sessions.today") : dateOf(session)}
              </span>
              <span className="truncate text-sm text-fg">{session.title || t("sessions.untitled")}</span>
              {session.id === unreadId ? (
                <span role="img" aria-label={t("review.unread")} className="size-2 shrink-0 rounded-full bg-danger" />
              ) : null}
            </button>
            <button
              type="button"
              aria-label={t("sessions.delete", { date: dateOf(session) })}
              onClick={() => void deleteSession(session)}
              className="grid size-9 shrink-0 place-items-center rounded-md text-fg-muted hover:bg-accent-hover hover:text-danger"
            >
              <Icon name="trash" size={15} />
            </button>
          </li>
        ))}
      </ul>
      {dialog}
    </section>
  );
}
