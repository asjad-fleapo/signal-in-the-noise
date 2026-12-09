import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import shock from "@/i18n/strings/shock";
import { MAX_UPLOAD_BYTES } from "@/lib/api";
import { presetByKey } from "./constants";
import { type ShockDraft, draftError, draftFromPreset, emptyDraft } from "./draft";
import { renderUi } from "./__fixtures__/harness";
import ScenarioPicker from "./ScenarioPicker";
import ShockForm from "./ShockForm";

const en = shock.en;

/** The form wired to its own state, as the idle screen does. */
function Harness({ start, onChange }: { start: ShockDraft; onChange?: (d: ShockDraft) => void }) {
  const [draft, setDraft] = useState(start);
  return (
    <ShockForm
      draft={draft}
      error={draftError(draft)}
      messageId="msg"
      onChange={(d) => {
        setDraft(d);
        onChange?.(d);
      }}
    />
  );
}

const pdf = (size: number, name = "note.pdf", type = "application/pdf") => {
  const f = new File(["%PDF"], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
};

describe("ScenarioPicker", () => {
  it("three toggle buttons, the chosen one pressed, each with its key shortcut", async () => {
    const onChange = vi.fn();
    renderUi(<ScenarioPicker value="rate_hike" onChange={onChange} />);
    const rate = screen.getByRole("button", { name: new RegExp(en.presetRateHike) });
    const fake = screen.getByRole("button", { name: new RegExp(en.presetFakeFraud) });
    const pdfBtn = screen.getByRole("button", { name: new RegExp(en.presetTrickPdf) });
    expect(rate).toHaveAttribute("aria-pressed", "true");
    expect(fake).toHaveAttribute("aria-pressed", "false");
    expect(pdfBtn).toHaveAttribute("aria-keyshortcuts", "3");
    expect(fake).toHaveTextContent(en.presetFakeFraudHint);
    await userEvent.click(fake);
    expect(onChange).toHaveBeenCalledWith("fake_fraud");
  });
});

describe("ShockForm", () => {
  it("shows the preset text, its claimed source as unchecked, and the counter", () => {
    renderUi(<Harness start={draftFromPreset(presetByKey("rate_hike"))} />);
    expect(screen.getByLabelText(en.composerLabel)).toHaveValue(presetByKey("rate_hike").text);
    expect(screen.getByText(`rbi.org.in · ${en.linkNotChecked}`)).toBeInTheDocument();
    expect(screen.getByText("55 / 4,000")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: en.modeText })).toHaveAttribute("aria-pressed", "true");
  });

  it("asks for at least 8 characters, and flags text over 4,000", async () => {
    renderUi(<Harness start={emptyDraft()} />);
    expect(screen.getByText(en.errEmpty)).toBeInTheDocument();
    const box = screen.getByLabelText(en.composerLabel);
    await userEvent.type(box, "short");
    expect(screen.getByText(en.errShort)).toBeInTheDocument();
    expect(box).toHaveAttribute("aria-invalid", "true");
    fireEvent.change(box, { target: { value: "x".repeat(4_001) } });
    expect(screen.getByText(en.errLong)).toBeInTheDocument();
    expect(screen.getByText("4,001 / 4,000")).toHaveClass("text-bear-deep");
    fireEvent.change(box, { target: { value: "RBI hikes the repo rate" } });
    expect(screen.queryByText(en.errLong)).toBeNull();
    expect(box).toHaveAttribute("aria-invalid", "false");
  });

  it("link mode checks the link and previews its domain, never as checked", async () => {
    renderUi(<Harness start={emptyDraft()} />);
    await userEvent.click(screen.getByRole("button", { name: en.modeLink }));
    const input = screen.getByLabelText(en.linkLabel);
    await userEvent.type(input, "rbi.org.in");
    expect(screen.getByText(en.errUrl)).toBeInTheDocument();
    await userEvent.clear(input);
    await userEvent.type(input, "https://rbi.org.in/press");
    expect(screen.queryByText(en.errUrl)).toBeNull();
    expect(screen.getByText(`rbi.org.in · ${en.linkNotChecked}`)).toBeInTheDocument();
  });

  it("keeps what was typed in each mode when switching", async () => {
    renderUi(<Harness start={emptyDraft()} />);
    await userEvent.type(screen.getByLabelText(en.composerLabel), "kept as typed");
    await userEvent.click(screen.getByRole("button", { name: en.modeLink }));
    await userEvent.click(screen.getByRole("button", { name: en.modeText }));
    expect(screen.getByLabelText(en.composerLabel)).toHaveValue("kept as typed");
  });

  it("refuses a file over 5 MB or not a PDF before anything is sent", async () => {
    const onChange = vi.fn();
    renderUi(<Harness start={emptyDraft("pdf")} onChange={onChange} />);
    const input = screen.getByLabelText(en.pdfLabel);
    fireEvent.change(input, { target: { files: [pdf(MAX_UPLOAD_BYTES + 1)] } });
    expect(screen.getByText(en.errSize)).toBeInTheDocument();
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ file: null }));
    fireEvent.change(input, { target: { files: [pdf(10, "photo.png", "image/png")] } });
    expect(screen.getByText(en.errType)).toBeInTheDocument();
    fireEvent.change(input, { target: { files: [] } });
    fireEvent.change(input, { target: { files: [pdf(2 * 1_048_576)] } });
    expect(screen.getByText("note.pdf · 2.0 MB")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: en.removeFile }));
    expect(screen.getByLabelText(en.pdfLabel)).toBeInTheDocument();
  });

  it("shows the trick PDF sample as a file chip", () => {
    renderUi(<Harness start={draftFromPreset(presetByKey("trick_pdf"))} />);
    expect(screen.getByText("TCS_analyst_note.pdf · 3 pages")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: en.modePdf })).toHaveAttribute("aria-pressed", "true");
  });

  it("modal size and disabled state", () => {
    renderUi(
      <ShockForm draft={emptyDraft()} error={null} messageId="m" onChange={() => undefined} variant="modal" disabled />,
    );
    const box = screen.getByLabelText(en.composerLabel);
    expect(box).toBeDisabled();
    expect(box).toHaveClass("text-[16px]");
    expect(screen.getByRole("button", { name: en.modeLink })).toBeDisabled();
  });
});
