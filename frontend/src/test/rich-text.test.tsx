import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RichText } from "../components/RichText";

describe("RichText", () => {
  it("renders assistant bold text and bullet lists without raw markers", () => {
    render(
      <RichText
        text={"The guide covers **CNNs** and **RNNs**.\n\n- CNNs process images\n- RNNs process sequences"}
      />,
    );
    const bold = screen.getAllByText(/CNNs|RNNs/);
    expect(bold.length).toBeGreaterThan(0);
    expect(document.querySelectorAll(".rich-text strong").length).toBe(2);
    expect(document.querySelectorAll(".rich-text li").length).toBe(2);
    expect(screen.queryByText(/\*\*CNNs\*\*/)).not.toBeInTheDocument();
  });

  it("keeps Arabic text and Latin technical terms in the same block", () => {
    const { container } = render(
      <RichText text={"الفرق بين **CNN** و **RNN**:\n\n- CNN للصور\n- RNN للتسلسلات"} />,
    );
    expect(container.textContent).toContain("CNN");
    expect(container.textContent).toContain("RNN");
    expect(container.textContent).toContain("الفرق بين");
  });
});
