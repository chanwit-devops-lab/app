import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

function mockApi(...replies: (object | number)[]) {
  const fetchMock = vi.fn();
  for (const reply of replies) {
    fetchMock.mockResolvedValueOnce(
      typeof reply === "number"
        ? new Response("", { status: reply })
        : new Response(JSON.stringify(reply), { status: 200 }),
    );
  }
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows the current results", async () => {
  mockApi({ dog: 3, cat: 1 });
  render(<App />);
  expect(await screen.findByText("3 เสียง (75%)")).toBeTruthy();
  expect(screen.getByText("1 เสียง (25%)")).toBeTruthy();
});

test("sends the vote and marks the choice", async () => {
  const api = mockApi({ dog: 0, cat: 0 }, { dog: 0, cat: 1 });
  render(<App />);
  await screen.findAllByText("0 เสียง (0%)");
  fireEvent.click(screen.getByRole("button", { name: /โหวตแมว/ }));
  expect(await screen.findByText("1 เสียง (100%)")).toBeTruthy();
  expect(JSON.parse(api.mock.calls[1][1].body)).toEqual({ choice: "cat" });
  expect(screen.getByRole("button", { name: /โหวตแมว/ }).getAttribute("aria-pressed")).toBe("true");
});

test("says so when voting fails", async () => {
  mockApi({ dog: 0, cat: 0 }, 503);
  render(<App />);
  await screen.findAllByText("0 เสียง (0%)");
  fireEvent.click(screen.getByRole("button", { name: /โหวตหมา/ }));
  expect(await screen.findByText(/โหวตไม่สำเร็จ/)).toBeTruthy();
});
