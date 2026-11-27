import { ChatList } from "./ChatList";

export function ChatSidebar() {
  return (
    <aside
      className="
        w-80
        border-r
        overflow-y-auto
      "
    >
      <ChatList />
    </aside>
  );
}