import { ChatWindow } from "../components/ChatWindow";
import { he } from "../i18n/he";

/** Page that hosts the AI assistant chat (currently not linked: /chat redirects to the home page). */
export function ChatPage() {
  return (
    <section className="narrow wide">
      <h1>{he.chat.title}</h1>
      <ChatWindow />
    </section>
  );
}
