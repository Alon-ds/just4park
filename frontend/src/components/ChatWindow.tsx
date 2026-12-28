import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { errorCode, errorMessage } from "../api/client";
import { assistantApi } from "../api/services";
import { he } from "../i18n/he";
import type { PendingAction } from "../types";

/** One message in the conversation, from the user, the assistant, or an error notice. */
interface ChatMessage {
  role: "user" | "assistant" | "error";
  text: string;
  /** Sources the assistant used. */
  sources?: string[];
  /** Tools the assistant called to answer. */
  tools?: string[];
  /** An action waiting for the user's confirmation. */
  pending?: PendingAction | null;
  /** True when the AI service is down (shows a link to the normal search). */
  unavailable?: boolean;
}

/** Chat with the AI assistant: message list, input box, tool and source chips, and pending-action prompts. */
export function ChatWindow() {
  const navigate = useNavigate();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  // Incremented on every newConversation() so stale in-flight responses are discarded.
  const generationRef = useRef(0);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [messages, busy]);

  /** Sends the typed message and appends the assistant's answer (ignored if the chat was reset meanwhile). */
  async function send(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy) return;
    const gen = generationRef.current;
    setInput("");
    setMessages((m) => [...m, { role: "user", text }]);
    setBusy(true);
    try {
      const r = await assistantApi.query(text, conversationId);
      if (generationRef.current !== gen) return; // conversation was reset while we were waiting
      setConversationId(r.conversation_id);
      setMessages((m) => [
        ...m,
        { role: "assistant", text: r.response, sources: r.sources, tools: r.tool_calls, pending: r.pending_action },
      ]);
    } catch (err) {
      if (generationRef.current !== gen) return;
      const unavailable = errorCode(err) === "AI_UNAVAILABLE";
      setMessages((m) => [
        ...m,
        { role: "error", text: unavailable ? he.chat.unavailable : errorMessage(err), unavailable },
      ]);
    } finally {
      if (generationRef.current === gen) setBusy(false);
    }
  }

  /** Clears the chat and starts a new conversation; late replies to the old one are dropped. */
  function newConversation() {
    generationRef.current += 1;
    setMessages([]);
    setConversationId(null);
    setInput("");
    setBusy(false);
  }

  return (
    <div className="chat">
      <div className="chat-toolbar">
        {messages.length > 0 && (
          <button type="button" className="secondary small" onClick={newConversation}>
            {he.chat.newConversation}
          </button>
        )}
      </div>
      <div className="chat-log" role="log" aria-live="polite">
        {messages.length === 0 && <p className="muted">{he.chat.welcome}</p>}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <p>{m.text}</p>
            {m.unavailable && (
              <p>
                <Link to="/">{he.chat.useSearch}</Link>
              </p>
            )}
            {m.tools && m.tools.length > 0 && (
              <div className="chips" aria-label={he.chat.tools}>
                {m.tools.map((t, j) => (
                  <span key={j} className="chip tool">
                    {he.chat.toolNames[t] ?? t}
                  </span>
                ))}
              </div>
            )}
            {m.sources && m.sources.length > 0 && (
              <div className="chips" aria-label={he.chat.sources}>
                <span className="muted small">{he.chat.sources}:</span>
                {m.sources.map((s, j) => (
                  <span key={j} className="chip source" dir="ltr">
                    {s}
                  </span>
                ))}
              </div>
            )}
            {m.pending?.type === "confirm_booking" && m.pending.quote_id && (
              <div className="pending">
                <p className="small">{he.chat.confirmHint}</p>
                {/* The AI never books by itself: the user confirms in the regular booking flow. */}
                <button type="button" onClick={() => navigate(`/book?quote=${m.pending?.quote_id}`)}>
                  {he.chat.confirmBooking}
                </button>
              </div>
            )}
          </div>
        ))}
        {busy && <p className="muted">{he.chat.thinking}</p>}
        <div ref={endRef} />
      </div>
      <form className="chat-input" onSubmit={send}>
        <label className="sr-only" htmlFor="chat-input">
          {he.chat.placeholder}
        </label>
        <input
          id="chat-input"
          value={input}
          maxLength={2000}
          placeholder={he.chat.placeholder}
          onChange={(e) => setInput(e.target.value)}
        />
        <button type="submit" disabled={busy || !input.trim()}>
          {he.chat.send}
        </button>
      </form>
      {input.length > 0 && (
        <p className="char-count muted small" aria-live="polite">
          {input.length}/2000 {he.chat.charCount}
        </p>
      )}
    </div>
  );
}
