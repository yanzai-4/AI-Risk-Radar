// Buttons: the lab's .btn recipe (primary | secondary | quiet | danger; sm | md | lg) with Lucide icons.
import type { LucideIcon } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Tooltip } from "./Overlay";

export type ButtonVariant = "primary" | "secondary" | "quiet" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

/** Props shared by Button and IconButton. */
interface BaseProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children"> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: LucideIcon;
}

/** Text button with an optional leading icon. */
export const Button = forwardRef<HTMLButtonElement, BaseProps & { children: ReactNode }>(function Button(
  { variant = "secondary", size = "md", icon: Icon, className = "", children, type = "button", ...rest },
  ref,
) {
  return (
    <button ref={ref} type={type} className={`btn btn-${variant} btn-${size} mo-press ${className}`} {...rest}>
      {Icon && <Icon className="ic" aria-hidden="true" />}
      <span className="btn-label">{children}</span>
    </button>
  );
});

/** Square icon-only button; `label` is the accessible name and the tooltip. */
export const IconButton = forwardRef<HTMLButtonElement, BaseProps & { icon: LucideIcon; label: string; tip?: boolean }>(
  function IconButton({ variant = "quiet", size = "md", icon: Icon, label, tip = true, className = "", type = "button", ...rest }, ref) {
    const btn = (
      <button ref={ref} type={type} aria-label={label} className={`btn btn-${variant} btn-${size} btn-icon mo-press ${className}`} {...rest}>
        <Icon className="ic" aria-hidden="true" />
      </button>
    );
    return tip ? <Tooltip content={label}>{btn}</Tooltip> : btn;
  },
);
