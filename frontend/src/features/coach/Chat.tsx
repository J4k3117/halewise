// SPDX-License-Identifier: AGPL-3.0-only

import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type SyntheticEvent } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";

import { ApiError, describeError } from "../../lib/api";
import { useChat, type ChatMessage, type NoticeData } from "../../lib/chat";
import { Icon, Spinner } from "../../lib/ui";
import { ActionCardView } from "./ActionCardView";
import { createSession, requestTurn, transcribe, useVoiceStatus } from "./api";
import { useVoiceRecorder, type VoiceError } from "./useVoiceRecorder";
import { VoiceButton } from "./VoiceButton";

/** Props of {@link Chat}. */
export interface ChatProps {
  /** Session to continue (`null`: a new one is created with the first message). */
  readonly sessionId: string | null;
  readonly initialMessages?: readonly ChatMessage[];
  /** Called when the first message created a new session. */
  readonly onSessionCreated?: (sessionId: string) => void;
  /** Message to send once right after mounting (hand-over from the start page or the food scanner). */
  readonly autoSend?: string;
  /** Photo (data URL) to send along with {@link ChatProps.autoSend}. */
  readonly autoSendImage?: string;
  /** Called before following a link of an action card. */
  readonly onNavigate?: () => void;
}

/** The coach chat: messages (max. 800 px wide), action cards, notices and the composer at the bottom. */
export function Chat({
  sessionId,
  initialMessages = [],
  onSessionCreated,
  autoSend,
  autoSendImage,
  onNavigate,
}: ChatProps) {
  const { t, i18n } = useTranslation("coach");
  const queryClient = useQueryClient();
  const session = useRef(sessionId);
  const request = useCallback(
    async (text: string, clientMessageId: string, signal: AbortSignal, image?: string) => {
      let id = session.current;
      if (id === null) {
        id = (await createSession()).id;
        session.current = id;
        onSessionCreated?.(id);
      }
      return requestTurn(id, text, clientMessageId, signal, image);
    },
    [onSessionCreated],
  );
  const onFinish = useCallback(() => {
    void queryClient.invalidateQueries();
  }, [queryClient]);
  const chat = useChat({ initialMessages, request, onFinish });
  const { send } = chat;

  const autoSent = useRef(false);
  useEffect(() => {
    if (autoSend !== undefined && autoSend.trim() !== "" && !autoSent.current) {
      autoSent.current = true;
      void send(autoSend, autoSendImage);
    }
  }, [autoSend, autoSendImage, send]);

  const scroller = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const element = scroller.current;
    if (element !== null) {
      element.scrollTop = element.scrollHeight;
    }
  }, [chat.messages, chat.turn]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-content flex-col gap-4 px-4 py-6">
          {chat.messages.length === 0 ? <EmptyState onPick={(text) => void send(text)} /> : null}
          <ol aria-label={t("title")} className="flex flex-col gap-4">
            {chat.messages.map((message) => (
              <li key={message.id}>
                <MessageView
                  message={message}
                  onNavigate={onNavigate}
                  onUndone={(actionId) => {
                    chat.updateAction(message.id, actionId, { undone: true });
                  }}
                />
              </li>
            ))}
          </ol>
          {chat.turn.notices.map((notice, index) => (
            <Notice key={index} notice={notice} language={i18n.language} />
          ))}
          {chat.turn.error === null ? null : (
            <p role="alert" className="text-sm text-danger">
              {chat.turn.error}
            </p>
          )}
          {chat.failure === null ? null : (
            <p role="alert" className="text-sm text-danger">
              {describeError(chat.failure, t)}
            </p>
          )}
          {chat.busy ? (
            <div className="flex items-center gap-2 text-xs text-fg-muted">
              <Spinner label={t("status.thinking")} size={14} />
              <span>
                {chat.turn.status?.phase === "tool" && chat.turn.status.label !== ""
                  ? chat.turn.status.label
                  : t("status.thinking")}
              </span>
            </div>
          ) : null}
        </div>
      </div>
      <Composer busy={chat.busy} onSend={(text) => void send(text)} />
    </div>
  );
}

function MessageView({
  message,
  onUndone,
  onNavigate,
}: {
  readonly message: ChatMessage;
  readonly onUndone: (actionId: string) => void;
  readonly onNavigate?: () => void;
}) {
  const { t } = useTranslation("coach");
  if (message.role === "user") {
    const text = message.parts.map((part) => (part.type === "text" ? part.text : "")).join("");
    const photos = message.parts.flatMap((part) => (part.type === "file" ? [part.url] : []));
    return (
      <div className="flex flex-col items-end gap-1">
        {photos.map((url, index) => (
          <img
            key={index}
            src={url}
            alt={t("photo")}
            className="max-h-48 max-w-[60%] rounded-2xl border border-line object-cover"
          />
        ))}
        <p className="max-w-[85%] rounded-2xl bg-surface px-4 py-2 text-sm whitespace-pre-wrap text-fg">{text}</p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      {message.parts.map((part, index) => {
        if (part.type === "text") {
          return part.text.trim() === "" ? null : (
            <p key={part.id ?? index} className="text-sm leading-relaxed whitespace-pre-wrap text-fg">
              {part.text}
            </p>
          );
        }
        if (part.type === "data-action") {
          return (
            <ActionCardView
              key={part.id}
              card={part.data}
              messageId={message.id}
              actionId={part.id}
              onNavigate={onNavigate}
              onUndone={() => {
                onUndone(part.id);
              }}
            />
          );
        }
        return null;
      })}
    </div>
  );
}

function Notice({ notice, language }: { readonly notice: NoticeData; readonly language: string }) {
  const { t } = useTranslation("coach");
  const text =
    notice.resetAt === undefined
      ? notice.text
      : t("notice.paused", {
          time: new Intl.DateTimeFormat(language, { hour: "2-digit", minute: "2-digit" }).format(
            new Date(notice.resetAt),
          ),
        });
  const warning = notice.kind === "warning" || notice.kind === "error";
  return (
    <p
      role="status"
      className={`flex items-start gap-2 rounded-xl border px-3 py-2 text-sm ${warning ? "border-warning text-warning" : "border-line text-fg-muted"}`}
    >
      <Icon name={warning ? "triangle-alert" : "info"} size={16} className="mt-0.5 shrink-0" />
      <span>{text}</span>
    </p>
  );
}

function EmptyState({ onPick }: { readonly onPick: (text: string) => void }) {
  const { t } = useTranslation("coach");
  const examples = [t("empty.examples.weight"), t("empty.examples.food"), t("empty.examples.trend")];
  return (
    <div className="flex flex-col items-center gap-3 py-10 text-center">
      <Icon name="bot" size={32} className="text-accent" />
      <h2 className="text-lg text-fg">{t("empty.title")}</h2>
      <p className="max-w-md text-sm text-fg-muted">{t("empty.description")}</p>
      <div className="flex flex-wrap justify-center gap-2">
        {examples.map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => {
              onPick(example);
            }}
            className="rounded-full border border-line px-3 py-1 text-xs text-fg-muted hover:bg-accent-hover hover:text-fg"
          >
            {example}
          </button>
        ))}
      </div>
    </div>
  );
}

function voiceMessage(error: VoiceError, t: TFunction): string {
  switch (error.kind) {
    case "denied":
      return t("voice.errors.denied");
    case "unsupported":
      return t("voice.errors.unsupported");
    case "no-microphone":
      return t("voice.errors.noMicrophone");
    case "empty":
      return t("voice.errors.empty");
    case "failed":
      if (error.cause instanceof ApiError && error.cause.status === 503) {
        return t("voice.errors.unavailable"); // speech recognition server down or not set up
      }
      return error.cause === undefined ? t("voice.errors.failed") : describeError(error.cause, t);
  }
}

function Composer({ busy, onSend }: { readonly busy: boolean; readonly onSend: (text: string) => void }) {
  const { t, i18n } = useTranslation("coach");
  const [text, setText] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const voice = useVoiceStatus();
  const language = i18n.language.slice(0, 2);
  const transcribeAudio = useCallback((audio: string) => transcribe(audio, language), [language]);
  const insertText = useCallback((spoken: string) => {
    setText((current) => (current.trim() === "" ? spoken : `${current.trimEnd()} ${spoken}`));
    input.current?.focus();
  }, []);
  const recorder = useVoiceRecorder({ transcribe: transcribeAudio, onText: insertText });

  function submit(event?: SyntheticEvent) {
    event?.preventDefault();
    if (text.trim() === "" || busy) {
      return;
    }
    onSend(text);
    setText("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      submit(event);
    }
  }

  return (
    <div className="border-t border-line bg-main px-4 py-3">
      <form
        onSubmit={submit}
        className="mx-auto flex max-w-content items-end gap-2 rounded-composer border border-line bg-panel px-4 py-2.5"
      >
        <label htmlFor="coach-composer" className="sr-only">
          {t("composer.label")}
        </label>
        <textarea
          ref={input}
          id="coach-composer"
          rows={1}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
          }}
          onKeyDown={onKeyDown}
          placeholder={t("composer.placeholder")}
          className="max-h-40 min-h-8 min-w-0 flex-1 resize-none bg-transparent py-1.5 text-sm text-fg placeholder:text-fg-faint focus:outline-none"
        />
        {voice.data?.available === true ? (
          <VoiceButton state={recorder.state} elapsedMs={recorder.elapsedMs} onToggle={recorder.toggle} />
        ) : null}
        <button
          type="submit"
          aria-label={t("composer.send")}
          disabled={busy || text.trim() === ""}
          className="grid size-8 shrink-0 place-items-center rounded-full bg-accent text-on-accent disabled:opacity-40"
        >
          <Icon name="arrow-up" size={16} />
        </button>
      </form>
      {recorder.error === null ? null : (
        <p role="alert" className="mx-auto mt-2 max-w-content px-1 text-xs text-danger">
          {voiceMessage(recorder.error, t)}
        </p>
      )}
    </div>
  );
}
