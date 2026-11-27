import { useEffect, useState } from "react";
import { fetchChats } from "../api/chatApi";
import type { ChatSummary } from "../types/chat";

export function useChats() {
  const [chats, setChats] = useState<ChatSummary[]>([]);

  useEffect(() => {
    let active = true;

    fetchChats()
      .then((data) => {
        if (active) setChats(data.chats);
      })
      .catch((error: unknown) => {
        console.error("Failed to fetch chats:", error);
      });

    return () => {
      active = false;
    };
  }, []);

  return chats;
}

export { fetchChat, fetchChats } from "../api/chatApi";
