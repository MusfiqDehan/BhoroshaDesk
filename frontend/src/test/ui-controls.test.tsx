import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CursorPagination } from "@/components/ui/data-controls";
import { PasswordInput, SelectDropdown } from "@/components/ui/form-controls";

describe("Reusable UI controls", () => {
  it("SelectDropdown opens, navigates with keyboard, and selects option", () => {
    const onChange = vi.fn();
    render(
      <SelectDropdown
        ariaLabel="Order status"
        value="placed"
        onChange={onChange}
        options={[
          { value: "placed", label: "Placed" },
          { value: "shipped", label: "Shipped" },
          { value: "delivered", label: "Delivered" },
        ]}
      />
    );

    const trigger = screen.getByRole("combobox", { name: "Order status" });
    expect(trigger).toHaveTextContent("Placed");

    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    expect(screen.getByRole("listbox")).toBeInTheDocument();

    fireEvent.keyDown(trigger, { key: "ArrowDown" });
    fireEvent.keyDown(trigger, { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith("shipped");
  });

  it("PasswordInput toggles password visibility with custom eye button", () => {
    render(
      <PasswordInput
        ariaLabel="Secret value"
        value="super-secret"
        onChange={() => {}}
      />
    );

    const input = screen.getByLabelText("Secret value") as HTMLInputElement;
    expect(input.type).toBe("password");

    const toggle = screen.getByRole("button", { name: "Show password" });
    fireEvent.click(toggle);
    expect(input.type).toBe("text");
    expect(screen.getByRole("button", { name: "Hide password" })).toHaveAttribute("aria-pressed", "true");
  });

  it("CursorPagination renders counts and disables Previous on page 1", () => {
    const onNext = vi.fn();
    const onPrev = vi.fn();
    const onFirst = vi.fn();

    render(
      <CursorPagination
        page={1}
        onFirst={onFirst}
        onPrev={onPrev}
        onNext={onNext}
        pagination={{
          limit: 10,
          count: 10,
          total: 25,
          has_prev: false,
          has_next: true,
          next_cursor: "abc",
          prev_cursor: null,
        }}
      />
    );

    expect(screen.getByText("Page 1 of 3")).toBeInTheDocument();
    expect(screen.getByText("Showing 1–10 of 25")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(onNext).toHaveBeenCalledWith("abc");
  });
});
