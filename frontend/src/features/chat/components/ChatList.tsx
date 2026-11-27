import { useChats } from "../hooks/useChats";
import { ChatListItem } from "./ChatListItem";

export function ChatList() {
  const chats = useChats();

  return (
    <div>
      {chats.map((chat) => (
        <ChatListItem
          key={chat.id}
          id={chat.id}
          title={chat.title}
        />
      ))}
    </div>
  );
}