export interface ChatSummary {
  id: string;
  title: string;
  updated_at: number;
}

export interface ChatsResponse {
  chats: ChatSummary[];
}