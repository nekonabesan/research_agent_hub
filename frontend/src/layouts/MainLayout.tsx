import { Outlet } from "react-router-dom";
import { ChatSidebar } from "../features/chat/components/ChatSidebar";

export function MainLayout() {
  return (
    <div
      className="
        h-screen
        flex
        flex-col
      "
    >
      <header
        className="
          h-14
          border-b
          flex
          items-center
          px-4
        "
      >
        Research Agent
      </header>

      <main
        className="
          flex
          flex-1
          overflow-hidden
        "
      >
        <ChatSidebar />

        <div
          className="
            flex-1
            overflow-y-auto
          "
        >
          <Outlet />
        </div>
      </main>

      <footer
        className="
          h-10
          border-t
          px-4
          flex
          items-center
        "
      >
        Footer
      </footer>
    </div>
  );
}