import { useEffect, useState } from "react";
import { fetchChat } from "../api/chatApi";
import type { ChatMessage } from "../types/message";

export function useChat(chatId?: string) {
  const [messages, setMessages] =
    useState<ChatMessage[]>([]);

  useEffect(() => {
    if (!chatId) return;

    fetchChat(chatId).then((data) => {
      const result = Object.values(
        data.chat.history.messages
      )
        .filter(
          (message: any) =>
            message.role === "user" ||
            message.role === "assistant"
        )
        .map((message: any) => ({
          id: message.id,
          role: message.role,
          content: message.content,
          timestamp: message.timestamp,
        }))
        .sort(
          (a, b) =>
            a.timestamp - b.timestamp
        );

      setMessages(result);
    });
  }, [chatId]);

  return messages;
}