// SPDX-License-Identifier: AGPL-3.0-only

import { screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/render";
import { MuscleVolumeList } from "./MuscleVolumeList";
import { NumberStepper } from "./NumberStepper";
import { PageHeader } from "./PageHeader";
import { ProgressBar } from "./ProgressBar";
import { Sheet } from "./Sheet";

function Stepper() {
  const [value, setValue] = useState(60);
  return <NumberStepper label="Gewicht" value={value} onChange={setValue} step={2.5} unit="kg" />;
}

describe("NumberStepper", () => {
  it("steps with the buttons and accepts a decimal comma", async () => {
    const { user } = renderWithProviders(<Stepper />);
    const input = screen.getByLabelText("Gewicht");
    await user.click(screen.getByRole("button", { name: "Gewicht +2,5" }));
    expect(input).toHaveValue("62,5");
    await user.clear(input);
    await user.type(input, "57,5{Enter}");
    expect(input).toHaveValue("57,5");
    await user.click(screen.getByRole("button", { name: "Gewicht −2,5" }));
    expect(input).toHaveValue("55");
  });
});

describe("ProgressBar", () => {
  it("reports the value and turns red above the target", () => {
    renderWithProviders(
      <ProgressBar label="Protein" value={180} max={160} colorClass="bg-protein" valueText="180 / 160 g" />,
    );
    const bar = screen.getByRole("progressbar", { name: "Protein" });
    expect(bar).toHaveAttribute("aria-valuenow", "180");
    expect(screen.getByText("180 / 160 g")).toHaveClass("text-danger");
  });
});

describe("Sheet", () => {
  it("is a labelled modal dialog that closes on Escape", async () => {
    const onClose = vi.fn();
    const { user } = renderWithProviders(
      <Sheet title="Übung wählen" onClose={onClose}>
        <button type="button">Latziehen</button>
      </Sheet>,
    );
    expect(screen.getByRole("dialog", { name: "Übung wählen" })).toHaveAttribute("aria-modal", "true");
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });
});

describe("PageHeader", () => {
  it("shows a back arrow only when a target is given", () => {
    const { unmount } = renderWithProviders(<PageHeader title="Training" />);
    expect(screen.queryByRole("link", { name: "Zurück" })).not.toBeInTheDocument();
    unmount();

    renderWithProviders(<PageHeader title="Push A" backTo="/training" />);
    expect(screen.getByRole("link", { name: "Zurück" })).toHaveAttribute("href", "/training");
    expect(screen.getByRole("heading", { name: "Push A" })).toBeInTheDocument();
  });
});

describe("MuscleVolumeList", () => {
  it("groups muscle groups under their body region with the region sum", () => {
    renderWithProviders(
      <MuscleVolumeList
        label="Sätze pro Muskelgruppe"
        scale={25}
        items={[
          { group: "quads", label: "Quadrizeps", sets: 10, rating: "optimal", region: "legs", regionLabel: "Beine" },
          { group: "calves", label: "Waden", sets: 4.5, rating: "low", region: "legs", regionLabel: "Beine" },
          { group: "chest", label: "Brust", sets: 22, rating: "high", region: "chest", regionLabel: "Brust" },
        ]}
      />,
    );
    const list = screen.getByRole("list", { name: "Sätze pro Muskelgruppe" });
    expect(list).toHaveTextContent("Beine14,5 Sätze");
    const legs = within(list).getByRole("list", { name: "Beine" });
    expect(within(legs).getAllByRole("listitem")[1]).toHaveTextContent("Waden4,5 · zu wenig");
  });
});

describe("MuscleVolumeList with a plan", () => {
  it("shows done / planned per group and region", () => {
    renderWithProviders(
      <MuscleVolumeList
        label="Wochenplan"
        scale={25}
        items={[
          {
            group: "chest",
            label: "Brust",
            sets: 6,
            planned: 12,
            rating: "optimal",
            doneRating: "low",
            region: "chest",
            regionLabel: "Brust",
          },
        ]}
      />,
    );
    expect(screen.getByRole("list", { name: "Wochenplan" })).toHaveTextContent("Brust6 / 12 Sätze");
    expect(within(screen.getByRole("list", { name: "Brust" })).getByRole("listitem")).toHaveTextContent(
      "Brust6 / 12 · zu wenig",
    );
    // done and planned each in their own colour
    expect(screen.getByTestId("volume-done")).toHaveClass("text-warning");
    expect(screen.getByTestId("volume-planned")).toHaveClass("text-success");
  });
});
