import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CursorPagination, TableToolbar } from "@/components/ui/data-controls";
import { PasswordInput, SelectDropdown } from "@/components/ui/form-controls";
import { StatCardsSkeleton, TableSkeleton } from "@/components/ui/primitives";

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

  it("TableToolbar clears search and resets filters, and skeletons mark aria-busy", () => {
    const onSearchChange = vi.fn();
    const onReset = vi.fn();

    const { container } = render(
      <div>
        <TableToolbar
          searchValue="ORD-2001"
          onSearchChange={onSearchChange}
          hasActiveFilters
          onReset={onReset}
        />
        <StatCardsSkeleton count={2} />
        <TableSkeleton rows={3} />
      </div>
    );

    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect(onSearchChange).toHaveBeenCalledWith("");

    fireEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(onReset).toHaveBeenCalledTimes(1);

    expect(container.querySelectorAll('[aria-busy="true"]').length).toBe(2);
  });
});
