"use client";

import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, Copy, Eye, EyeOff } from "lucide-react";
import { cn } from "@/lib/utils";

export interface DropdownOption {
  value: string;
  label: string;
  description?: string;
  disabled?: boolean;
}

/** Accessible custom dropdown replacing all native browser <select> elements. */
export function SelectDropdown({
  value,
  onChange,
  options,
  placeholder = "Select option",
  surface = "app",
  size = "md",
  disabled = false,
  ariaLabel,
  className,
  menuClassName,
}: {
  value: string;
  onChange: (next: string) => void;
  options: DropdownOption[];
  placeholder?: string;
  surface?: "app" | "paper";
  size?: "sm" | "md";
  disabled?: boolean;
  ariaLabel?: string;
  className?: string;
  menuClassName?: string;
}) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const listId = useId();
  const isPaper = surface === "paper";

  const selectedIndex = useMemo(
    () => Math.max(0, options.findIndex((o) => o.value === value)),
    [options, value]
  );
  const selected = useMemo(() => options.find((o) => o.value === value), [options, value]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  function openMenu() {
    if (disabled || options.length === 0) return;
    setActiveIndex(selectedIndex);
    setOpen(true);
  }

  function commit(opt: DropdownOption) {
    if (opt.disabled) return;
    onChange(opt.value);
    setOpen(false);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLButtonElement>) {
    if (disabled) return;
    if (!open) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openMenu();
      }
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % options.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => (prev - 1 + options.length) % options.length);
    } else if (e.key === "Home") {
      e.preventDefault();
      setActiveIndex(0);
    } else if (e.key === "End") {
      e.preventDefault();
      setActiveIndex(options.length - 1);
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      const target = options[activeIndex];
      if (target) commit(target);
    } else if (e.key === "Escape" || e.key === "Tab") {
      setOpen(false);
    }
  }

  const heightCls = size === "sm" ? "h-8 text-[12.5px] px-2.5" : "h-9 text-[13px] px-3";

  return (
    <div ref={rootRef} className={cn("relative", className)}>
      <button
        type="button"
        role="combobox"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-label={ariaLabel}
        disabled={disabled}
        onClick={() => (open ? setOpen(false) : openMenu())}
        onKeyDown={handleKeyDown}
        className={cn(
          "focus-ring flex w-full items-center justify-between gap-2 rounded-[8px] border text-left transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-65",
          heightCls,
          isPaper
            ? "border-[var(--paper-border)] bg-[var(--paper-bg)] text-[var(--paper-ink)] hover:bg-[var(--paper-raised)]"
            : "border-[var(--app-border)] bg-[var(--app-card)] text-[var(--app-ink)] hover:bg-[var(--app-raised)]/60"
        )}
      >
        <span className={cn("truncate", !selected && "text-[var(--app-muted)]")}>
          {selected ? selected.label : placeholder}
        </span>
        <ChevronDown
          className={cn(
            "h-3.5 w-3.5 shrink-0 transition-transform duration-150",
            isPaper ? "text-[var(--paper-secondary)]" : "text-[var(--app-secondary)]",
            open && "rotate-180"
          )}
          strokeWidth={1.75}
        />
      </button>

      {open && (
        <ul
          id={listId}
          role="listbox"
          className={cn(
            "absolute left-0 right-0 top-[calc(100%+4px)] z-50 max-h-60 overflow-y-auto rounded-[10px] border p-1 shadow-[0_10px_28px_rgba(0,0,0,0.18)]",
            isPaper
              ? "border-[var(--paper-border)] bg-[var(--paper-card)] text-[var(--paper-ink)]"
              : "border-[var(--app-border)] bg-[var(--app-card)] text-[var(--app-ink)]",
            menuClassName
          )}
        >
          {options.map((opt, idx) => {
            const isSelected = opt.value === value;
            const isActive = idx === activeIndex;
            return (
              <li
                key={opt.value}
                role="option"
                aria-selected={isSelected}
                aria-disabled={opt.disabled}
                onMouseEnter={() => setActiveIndex(idx)}
                onMouseDown={(e) => {
                  e.preventDefault();
                  commit(opt);
                }}
                className={cn(
                  "flex cursor-pointer items-center justify-between gap-2 rounded-[7px] px-2.5 py-2 text-[13px] transition-colors",
                  opt.disabled && "cursor-not-allowed opacity-50",
                  isActive
                    ? isPaper
                      ? "bg-[var(--paper-raised)]"
                      : "bg-[var(--app-raised)]"
                    : "bg-transparent",
                  isSelected && "font-medium"
                )}
              >
                <span className="min-w-0">
                  <span className="block truncate">{opt.label}</span>
                  {opt.description && (
                    <span
                      className={cn(
                        "block truncate text-[11.5px]",
                        isPaper ? "text-[var(--paper-secondary)]" : "text-[var(--app-secondary)]"
                      )}
                    >
                      {opt.description}
                    </span>
                  )}
                </span>
                {isSelected && <Check className="h-3.5 w-3.5 shrink-0 text-[var(--accent-text)]" strokeWidth={2.25} />}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

/** Custom password & secret input with accessible eye toggle and optional copy button. */
export function PasswordInput({
  value,
  onChange,
  placeholder,
  required,
  readOnly,
  disabled,
  autoComplete,
  allowCopy = false,
  surface = "app",
  className,
  inputClassName,
  id,
  name,
  ariaLabel,
}: {
  value: string;
  onChange?: (next: string) => void;
  placeholder?: string;
  required?: boolean;
  readOnly?: boolean;
  disabled?: boolean;
  autoComplete?: string;
  allowCopy?: boolean;
  surface?: "app" | "paper";
  className?: string;
  inputClassName?: string;
  id?: string;
  name?: string;
  ariaLabel?: string;
}) {
  const [visible, setVisible] = useState(false);
  const [copied, setCopied] = useState(false);
  const isPaper = surface === "paper";

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <div className={cn("relative flex items-center", className)}>
      <input
        id={id}
        name={name}
        aria-label={ariaLabel}
        type={visible ? "text" : "password"}
        value={value}
        required={required}
        readOnly={readOnly}
        disabled={disabled}
        autoComplete={autoComplete}
        placeholder={placeholder}
        onChange={(e) => onChange?.(e.target.value)}
        className={cn(
          "focus-ring h-10 w-full rounded-[8px] border px-3 text-[14px] transition-colors disabled:cursor-not-allowed disabled:opacity-65",
          allowCopy ? "pr-[4.5rem]" : "pr-10",
          isPaper
            ? "border-[var(--paper-border)] bg-[var(--paper-bg)] text-[var(--paper-ink)]"
            : "border-[var(--app-border)] bg-[var(--app-bg)] text-[var(--app-ink)]",
          inputClassName
        )}
      />
      <div className="absolute right-1.5 flex items-center gap-0.5">
        {allowCopy && (
          <button
            type="button"
            onClick={handleCopy}
            aria-label={copied ? "Copied secret" : "Copy secret"}
            title={copied ? "Copied" : "Copy"}
            className={cn(
              "focus-ring inline-flex h-7 w-7 items-center justify-center rounded-[6px] transition-colors",
              isPaper
                ? "text-[var(--paper-secondary)] hover:bg-[var(--paper-raised)] hover:text-[var(--paper-ink)]"
                : "text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
            )}
          >
            {copied ? (
              <Check className="h-3.5 w-3.5 text-[var(--positive)]" strokeWidth={2} />
            ) : (
              <Copy className="h-3.5 w-3.5" strokeWidth={1.75} />
            )}
          </button>
        )}
        <button
          type="button"
          onClick={() => setVisible((v) => !v)}
          aria-label={visible ? "Hide password" : "Show password"}
          aria-pressed={visible}
          title={visible ? "Hide" : "Show"}
          className={cn(
            "focus-ring inline-flex h-7 w-7 items-center justify-center rounded-[6px] transition-colors",
            isPaper
              ? "text-[var(--paper-secondary)] hover:bg-[var(--paper-raised)] hover:text-[var(--paper-ink)]"
              : "text-[var(--app-secondary)] hover:bg-[var(--app-raised)] hover:text-[var(--app-ink)]"
          )}
        >
          {visible ? <EyeOff className="h-4 w-4" strokeWidth={1.75} /> : <Eye className="h-4 w-4" strokeWidth={1.75} />}
        </button>
      </div>
    </div>
  );
}
