// 3c — race safety: a slow response from a previous engagement context must NOT
// paint into the current view, even if it resolves AFTER the context switched.
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { useApi } from "./api";

function jsonResponse(body: unknown): Response {
  return { ok: true, status: 200, json: async () => body } as unknown as Response;
}

afterEach(() => vi.unstubAllGlobals());

test("stale response from the previous context is ignored after a switch", async () => {
  let resolveSlow: (r: Response) => void = () => {};
  const fetchMock = vi.fn((url: string) => {
    if (url.includes("/tenant-a")) {
      return new Promise<Response>((res) => {
        resolveSlow = res; // tenant A: held open (slow)
      });
    }
    return Promise.resolve(jsonResponse({ tenant: "B" })); // tenant B: fast
  });
  vi.stubGlobal("fetch", fetchMock);

  const { result, rerender } = renderHook(({ p }) => useApi<{ tenant: string }>(p), {
    initialProps: { p: "/api/tenant-a" as string },
  });

  // Switch context to tenant B before A resolves.
  rerender({ p: "/api/tenant-b" });
  await waitFor(() => expect(result.current.data).toEqual({ tenant: "B" }));

  // Now the slow tenant-A request finally resolves — it must be discarded.
  await act(async () => {
    resolveSlow(jsonResponse({ tenant: "A" }));
    await Promise.resolve();
  });

  expect(result.current.data).toEqual({ tenant: "B" });
  expect(result.current.loading).toBe(false);
});

test("null path clears loading and does not fetch", async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal("fetch", fetchMock);
  const { result } = renderHook(() => useApi<unknown>(null));
  await waitFor(() => expect(result.current.loading).toBe(false));
  expect(fetchMock).not.toHaveBeenCalled();
});
