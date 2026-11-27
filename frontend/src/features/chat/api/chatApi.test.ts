import { afterEach, expect, it, vi } from "vitest";
import { fetchChats } from "./chatApi";

afterEach(() => {
  vi.unstubAllGlobals();
});

it("rejects unsuccessful chat list responses", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
    ok: false,
    status: 503,
  }));

  await expect(fetchChats()).rejects.toThrow("HTTP 503");
});
