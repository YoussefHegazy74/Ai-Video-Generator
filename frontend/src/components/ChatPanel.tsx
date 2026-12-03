import React, {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { ApiError, api } from "../api/client";
import type {
  ChatMessage,
  ConversationSummary,
} from "../api/types";
import { useLanguage } from "../i18n";
import {
  conversationFromUrl,
  setConversationInUrl,
} from "../router";
import { CitationList } from "./CitationList";
import { RichText } from "./RichText";
import {
  AlertIcon,
  ChatIcon,
  PlusIcon,
  SendIcon,
  SparkIcon,
} from "./Icons";

const CONVERSATION_KEY_PREFIX = "lumina.conversation.";

const groundingLabel = (
  status: string | undefined,
  labels: { supported: string; partial: string; unsupported: string },
): string | null => {
  if (status === "supported") return labels.supported;
  if (status === "partial") return labels.partial;
  if (status === "unsupported") return labels.unsupported;
  return null;
};

const timeLabel = (value: string, locale: string): string => {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(locale === "ar" ? "ar-EG" : "en", {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
};

const MessageBubble: React.FC<{ message: ChatMessage; locale: string }> = ({
  message,
  locale,
}) => {
  const { t } = useLanguage();
  const rtl = message.language.toLowerCase().startsWith("ar");
  const grounding = groundingLabel(
    typeof message.retrieval_metadata.grounding_status === "string"
      ? message.retrieval_metadata.grounding_status
      : undefined,
    {
      supported: t("supported"),
      partial: t("partial"),
      unsupported: t("unsupported"),
    },
  );
  return (
    <div className={`message-row ${message.role} ${rtl ? "message-rtl" : ""}`}>
      {message.role === "assistant" ? (
        <span className="message-avatar" aria-hidden="true">
          <SparkIcon size={15} />
        </span>
      ) : null}
      <div className="message-body">
        <div className="message-meta">
          <span>{message.role === "assistant" ? t("chatTitle") : t("you")}</span>
          <span>{timeLabel(message.created_at, locale)}</span>
        </div>
        <div
          className={`message-bubble ${message.role} ${rtl ? "rtl" : "ltr"}`}
          dir={rtl ? "rtl" : "ltr"}
          lang={message.language}
        >
          <div className="message-content">
            {message.role === "assistant" ? <RichText text={message.content} /> : message.content}
          </div>
        </div>
        {grounding ? (
          <span className={`grounding-badge grounding-${message.retrieval_metadata.grounding_status}`}>
            {grounding}
          </span>
        ) : null}
        <CitationList citations={message.citations} />
      </div>
    </div>
  );
};

export const ChatPanel: React.FC<{
  documentId: string;
  documentTitle: string;
  chatReady: boolean;
}> = ({ documentId, documentTitle, chatReady }) => {
  const { t, language } = useLanguage();
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loadingConversations, setLoadingConversations] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [creating, setCreating] = useState(false);
  const [sending, setSending] = useState(false);
  const [input, setInput] = useState("");
  const [answerLanguage, setAnswerLanguage] = useState<"auto" | "en" | "ar-EG">("auto");
  const [error, setError] = useState<string | null>(null);
  const messagesRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const storageKey = `${CONVERSATION_KEY_PREFIX}${documentId}`;

  const selectConversation = useCallback(
    (conversationId: string | null) => {
      setSelectedId(conversationId);
      setConversationInUrl(conversationId);
      if (conversationId) window.localStorage.setItem(storageKey, conversationId);
      else window.localStorage.removeItem(storageKey);
    },
    [storageKey],
  );

  const loadConversations = useCallback(async () => {
    if (!chatReady) {
      setLoadingConversations(false);
      return;
    }
    setLoadingConversations(true);
    setError(null);
    try {
      const list = await api.listConversations(documentId);
      setConversations(list);
      const preferred =
        conversationFromUrl() ?? window.localStorage.getItem(storageKey);
      const chosen =
        list.find((conversation) => conversation.conversation_id === preferred) ??
        list[0];
      if (chosen) {
        selectConversation(chosen.conversation_id);
      } else {
        setSelectedId(null);
        setConversationInUrl(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : t("conversationError"));
    } finally {
      setLoadingConversations(false);
    }
  }, [chatReady, documentId, selectConversation, storageKey, t]);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    if (!selectedId) {
      setMessages([]);
      return;
    }
    let cancelled = false;
    setLoadingMessages(true);
    setError(null);
    api
      .getMessages(selectedId)
      .then((history) => {
        if (!cancelled) setMessages(history.messages);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.detail : t("conversationError"));
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingMessages(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, t]);

  useEffect(() => {
    const node = messagesRef.current;
    if (!node) return;
    requestAnimationFrame(() => {
      node.scrollTop = node.scrollHeight;
    });
  }, [messages, sending, loadingMessages]);

  const activeConversation = useMemo(
    () => conversations.find((item) => item.conversation_id === selectedId),
    [conversations, selectedId],
  );

  const createConversation = async (): Promise<ConversationSummary | null> => {
    if (!chatReady || creating) return null;
    setCreating(true);
    setError(null);
    try {
      const conversation = await api.createConversation(documentId, {
        title: `Chat about ${documentTitle}`,
        language: answerLanguage === "auto" ? undefined : answerLanguage,
      });
      setConversations((previous) => [conversation, ...previous]);
      selectConversation(conversation.conversation_id);
      setMessages([]);
      inputRef.current?.focus();
      return conversation;
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : t("conversationError"));
      return null;
    } finally {
      setCreating(false);
    }
  };

  const send = async () => {
    const content = input.trim();
    if (!content || sending || !chatReady) return;
    setSending(true);
    setError(null);
    let conversationId = selectedId;
    if (!conversationId) {
      const conversation = await createConversation();
      conversationId = conversation?.conversation_id ?? null;
    }
    if (!conversationId) {
      setSending(false);
      return;
    }
    const optimistic: ChatMessage = {
      message_id: `pending-${Date.now()}`,
      conversation_id: conversationId,
      role: "user",
      content,
      language:
        answerLanguage === "auto"
          ? /[\u0600-\u06FF]/.test(content)
            ? "ar-EG"
            : "en"
          : answerLanguage,
      citations: [],
      retrieval_metadata: {},
      created_at: new Date().toISOString(),
    };
    setMessages((previous) => [...previous, optimistic]);
    setInput("");
    try {
      await api.sendMessage(
        conversationId,
        content,
        answerLanguage === "auto" ? undefined : answerLanguage,
      );
      const history = await api.getMessages(conversationId);
      setMessages(history.messages);
      setConversations((previous) =>
        previous.map((conversation) =>
          conversation.conversation_id === conversationId
            ? {
                ...conversation,
                message_count: history.messages.length,
                updated_at: new Date().toISOString(),
              }
            : conversation,
        ),
      );
    } catch (err) {
      setMessages((previous) =>
        previous.filter((message) => message.message_id !== optimistic.message_id),
      );
      setInput(content);
      setError(err instanceof ApiError ? err.detail : t("messageError"));
    } finally {
      setSending(false);
    }
  };

  const suggestions = [
    t("suggestion1"),
    t("suggestion2"),
    t("suggestion3"),
    t("suggestion4"),
  ];

  return (
    <aside className="chat-panel" aria-labelledby="assistant-heading">
      <div className="chat-header">
        <div className="chat-heading">
          <span className="assistant-mark">
            <SparkIcon size={18} />
          </span>
          <div>
            <h2 id="assistant-heading">{t("chatTitle")}</h2>
            <span>{t("chatSubtitle")}</span>
          </div>
        </div>
        <button
          className="icon-button"
          onClick={() => void createConversation()}
          disabled={!chatReady || creating}
          aria-label={t("newChat")}
          title={t("newChat")}
        >
          <PlusIcon size={18} />
        </button>
      </div>

      {chatReady ? (
        <div className="conversation-bar">
          <label>
            <span>{t("conversations")}</span>
            <select
              value={selectedId ?? ""}
              onChange={(event) => {
                if (event.target.value) selectConversation(event.target.value);
              }}
              disabled={loadingConversations || conversations.length === 0}
            >
              {conversations.length === 0 ? (
                <option value="">{t("noConversations")}</option>
              ) : null}
              {conversations.map((conversation) => (
                <option key={conversation.conversation_id} value={conversation.conversation_id}>
                  {conversation.title} · {conversation.message_count}
                </option>
              ))}
            </select>
          </label>
          <button
            className="text-button"
            onClick={() => void createConversation()}
            disabled={creating}
          >
            <PlusIcon size={14} />
            {t("newChat")}
          </button>
        </div>
      ) : (
        <div className="chat-disabled">
          <AlertIcon size={18} />
          <span>{t("noChat")}</span>
        </div>
      )}

      <div className="chat-messages" ref={messagesRef} aria-live="polite">
        {loadingMessages ? (
          <div className="chat-loading">
            <span className="spinner" />
            {t("loading")}
          </div>
        ) : messages.length === 0 ? (
          <div className="chat-empty">
            <span className="empty-icon soft">
              <ChatIcon size={26} />
            </span>
            <h3>{t("emptyChatTitle")}</h3>
            <p>{t("emptyChatText")}</p>
            <div className="suggestions">
              {suggestions.map((suggestion) => (
                <button
                  key={suggestion}
                  className="suggestion-button"
                  disabled={!chatReady}
                  onClick={() => {
                    setInput(suggestion);
                    inputRef.current?.focus();
                  }}
                >
                  <SparkIcon size={13} />
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((message) => (
            <MessageBubble key={message.message_id} message={message} locale={language} />
          ))
        )}
        {sending ? (
          <div className="thinking-row" aria-live="polite">
            <span className="assistant-mark small">
              <SparkIcon size={14} />
            </span>
            <span className="thinking-bubble">
              <span className="thinking-dots" aria-hidden="true">
                <i />
                <i />
                <i />
              </span>
              {t("thinking")}
            </span>
          </div>
        ) : null}
      </div>

      {error ? (
        <div className="chat-error" role="alert">
          <AlertIcon size={16} />
          <span>{error}</span>
          <button className="text-button" onClick={() => setError(null)}>
            {t("close")}
          </button>
        </div>
      ) : null}

      <div className="chat-composer">
        <div className="composer-toolbar">
          <label>
            <span>{t("answerLanguage")}</span>
            <select
              value={answerLanguage}
              onChange={(event) =>
                setAnswerLanguage(event.target.value as "auto" | "en" | "ar-EG")
              }
              disabled={!chatReady}
            >
              <option value="auto">{t("auto")}</option>
              <option value="en">{t("english")}</option>
              <option value="ar-EG">{t("arabic")}</option>
            </select>
          </label>
          {activeConversation ? (
            <span className="conversation-active" title={activeConversation.title}>
              {activeConversation.message_count} {t("messagesLabel")}
            </span>
          ) : null}
        </div>
        <div className="composer-input">
          <textarea
            ref={inputRef}
            value={input}
            rows={2}
            maxLength={4000}
            placeholder={t("askPlaceholder")}
            aria-label={t("askPlaceholder")}
            disabled={!chatReady || sending}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                void send();
              }
            }}
          />
          <button
            className="send-button"
            onClick={() => void send()}
            disabled={!chatReady || sending || !input.trim()}
            aria-label={t("send")}
            title={t("send")}
          >
            {sending ? <span className="spinner small" /> : <SendIcon size={19} />}
          </button>
        </div>
        <p className="composer-note">{t("groundedNotice")}</p>
      </div>
    </aside>
  );
};
