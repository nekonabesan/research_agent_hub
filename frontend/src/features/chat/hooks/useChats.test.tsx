// @vitest-environment jsdom
import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchChats } from "../api/chatApi";
import { useChats } from "./useChats";

vi.mock("../api/chatApi", () => ({
  fetchChats: vi.fn(),
  fetchChat: vi.fn(),
}));

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useChats", () => {
  it("returns the fetched chat list", async () => {
    const chats = [{ id: "1", title: "Chat", updated_at: 1 }];
    vi.mocked(fetchChats).mockResolvedValueOnce({ chats });

    const { result } = renderHook(() => useChats());

    expect(result.current).toEqual([]);
    await waitFor(() => expect(result.current).toEqual(chats));
  });

  it("reports fetch failures", async () => {
    const error = new Error("Request failed");
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(fetchChats).mockRejectedValueOnce(error);

    const { result } = renderHook(() => useChats());

    await waitFor(() => expect(log).toHaveBeenCalledWith("Failed to fetch chats:", error));
    expect(result.current).toEqual([]);
  });
});
