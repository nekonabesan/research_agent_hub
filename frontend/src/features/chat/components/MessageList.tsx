import { useParams } from "react-router-dom";
import { useChat } from "../hooks/useChat";
import { MessageBubble } from "./MessageBubble";

export function MessageList() {
  const { chatId } = useParams();

  const messages =
    useChat(chatId);

  return (
    <div className="p-6">
      {messages.map((message) => (
        <MessageBubble
          key={message.id}
          role={message.role}
          content={message.content}
        />
      ))}
    </div>
  );
}