import type { ChatsResponse } from "../types/chat";

const API_URL =
  import.meta.env.VITE_BACKEND_URL;

export async function fetchChats(): Promise<ChatsResponse> {
  const response = await fetch(
    `${API_URL}/v1/chats`
  );

  if (!response.ok) {
    throw new Error(`Failed to fetch chats: HTTP ${response.status}`);
  }

  return response.json();
}

export async function fetchChat(
  chatId: string,
) {
  const response = await fetch(
    `${API_URL}/v1/chats/${chatId}`
  );

  return response.json();
}