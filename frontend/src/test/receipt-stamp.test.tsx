import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ReceiptStamp, StatCard } from "@/components/ui/primitives";

describe("Unslop UI primitives", () => {
  it("renders mono receipt stamp verbatim", () => {
    render(<ReceiptStamp text="pol:aurora-v2 · idemp:9f3a1c · 42ms · $0.0004" />);
    expect(screen.getByText(/pol:aurora-v2/)).toBeInTheDocument();
  });

  it("renders stat card with tabular value and comparison meta", () => {
    render(<StatCard label="Avg cost per message" value="$0.0004" meta="Budget $0.0050" />);
    expect(screen.getByText("Avg cost per message")).toBeInTheDocument();
    expect(screen.getByText("$0.0004")).toBeInTheDocument();
    expect(screen.getByText("Budget $0.0050")).toBeInTheDocument();
  });
});
