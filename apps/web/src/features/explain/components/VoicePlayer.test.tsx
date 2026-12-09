import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { LangProvider } from "@/i18n";
import strings from "@/i18n/strings/explain";
import VoicePlayer from "./VoicePlayer";

type Props = ComponentProps<typeof VoicePlayer>;

function renderPlayer(props: Partial<Props> = {}, lang: "en" | "hi" = "en") {
  localStorage.setItem("dost.lang", lang);
  const handlers = { onToggle: vi.fn(), onRate: vi.fn(), onStop: vi.fn(), onEnglish: vi.fn() };
  render(
    <LangProvider>
      <input aria-label="field" />
      <VoicePlayer
        status="idle"
        sentenceIndex={null}
        sentenceCount={8}
        progress={0}
        elapsedSec={0}
        totalSec={38}
        rate={0.9}
        voiceLabel="English (India) voice"
        {...handlers}
        {...props}
      />
    </LangProvider>,
  );
  return handlers;
}

describe("VoicePlayer", () => {
  it("is idle on load: Listen, 'Not playing yet', 0:00 / 0:38, the voice and the speed", () => {
    renderPlayer();
    const group = screen.getByRole("group", { name: strings.en.playerAria });
    expect(group).toHaveTextContent(strings.en.idle);
    expect(screen.getByRole("button", { name: strings.en.listen })).toBeEnabled();
    expect(screen.getByText("0:00 / 0:38")).toBeInTheDocument();
    expect(screen.getByText("English (India) voice")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Speed 0.9 times, press to change" })).toHaveTextContent("Speed 0.9×");
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "0");
  });

  it("calls onToggle from the button and onRate from the speed button", async () => {
    const h = renderPlayer();
    await userEvent.click(screen.getByRole("button", { name: strings.en.listen }));
    await userEvent.click(screen.getByRole("button", { name: /Speed/ }));
    expect(h.onToggle).toHaveBeenCalledOnce();
    expect(h.onRate).toHaveBeenCalledOnce();
  });

  it("shows Pause, the sentence number and the track while playing (Hindi)", () => {
    renderPlayer({ status: "playing", sentenceIndex: 3, progress: 0.4, elapsedSec: 17, totalSec: 42 }, "hi");
    expect(screen.getByRole("button", { name: strings.hi.pause })).toBeInTheDocument();
    expect(screen.getByText("बोल रहा है · वाक्य 4 / 8")).toBeInTheDocument();
    expect(screen.getByText("0:17 / 0:42")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "40");
  });

  it("shows Resume and the paused sentence", () => {
    renderPlayer({ status: "paused", sentenceIndex: 1 });
    expect(screen.getByRole("button", { name: strings.en.resume })).toBeInTheDocument();
    expect(screen.getByText("Paused · sentence 2 / 8")).toBeInTheDocument();
  });

  it("disables Listen while voices load", () => {
    renderPlayer({ status: "loading" });
    expect(screen.getByRole("button", { name: strings.en.listen })).toBeDisabled();
    expect(screen.getByText(strings.en.loadingVoice)).toBeInTheDocument();
  });

  it("offers English audio when there is no Hindi voice", async () => {
    const h = renderPlayer({ status: "no-voice", voiceLabel: "" }, "hi");
    expect(screen.getByText(strings.hi.noHindiVoice)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /गति/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: strings.hi.listenEnglish }));
    expect(h.onEnglish).toHaveBeenCalledOnce();
  });

  it("has no buttons when the browser has no voice", () => {
    renderPlayer({ status: "unavailable", voiceLabel: "" });
    expect(screen.getByText(strings.en.unavailable)).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("toggles on L outside fields, and ignores L in a field or with a modifier", async () => {
    const h = renderPlayer();
    await userEvent.keyboard("l");
    expect(h.onToggle).toHaveBeenCalledOnce();
    await userEvent.click(screen.getByRole("textbox", { name: "field" }));
    await userEvent.keyboard("l");
    fireEvent.keyDown(document.body, { key: "L", ctrlKey: true });
    fireEvent.keyDown(window, { key: "L" }); // target is not an element
    expect(h.onToggle).toHaveBeenCalledOnce();
  });

  it("stops on Escape only while playing or paused", () => {
    const idle = renderPlayer();
    fireEvent.keyDown(document.body, { key: "Escape" });
    expect(idle.onStop).not.toHaveBeenCalled();
  });

  it("stops on Escape while playing", () => {
    const h = renderPlayer({ status: "playing", sentenceIndex: 0 });
    fireEvent.keyDown(document.body, { key: "Escape" });
    fireEvent.keyDown(document.body, { key: "x" });
    expect(h.onStop).toHaveBeenCalledOnce();
    expect(h.onToggle).not.toHaveBeenCalled();
  });
});
