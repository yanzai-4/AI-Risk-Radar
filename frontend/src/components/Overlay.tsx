// Overlays on Radix primitives: Tooltip, Popover, Dialog, Drawer (focus trap, Esc, scroll lock built in).
import * as RDialog from "@radix-ui/react-dialog";
import * as RPopover from "@radix-ui/react-popover";
import * as RTooltip from "@radix-ui/react-tooltip";
import { X } from "lucide-react";
import { cloneElement, useId, useLayoutEffect, useState, type FocusEvent, type PointerEvent, type ReactElement, type ReactNode, type TouchEvent } from "react";
import { t } from "../i18n";

/** Props a tooltip child may carry that the lazy wrapper chains onto. */
type TipChildProps = {
  onPointerEnter?: (e: PointerEvent<HTMLElement>) => void;
  onFocus?: (e: FocusEvent<HTMLElement>) => void;
  onTouchStart?: (e: TouchEvent<HTMLElement>) => void;
  "data-tip"?: string;
};

/**
 * Hover/focus tooltip around one focusable child. Needs <TooltipProvider> (mounted by the app shell). The Radix
 * tooltip mounts only on first pointer enter / focus / touch (pages carry many tooltips; most are never shown), then
 * opens right away; a keyboard user keeps focus on the child.
 */
export function Tooltip({ content, children, side = "top" }: { content: ReactNode; children: ReactElement; side?: "top" | "bottom" | "left" | "right" }) {
  const [active, setActive] = useState<null | "pointer" | "focus">(null);
  const id = useId();
  useLayoutEffect(() => {
    // Mounting Radix re-creates the child: give keyboard focus back to it.
    if (active === "focus") document.querySelector<HTMLElement>(`[data-tip="${CSS.escape(id)}"]`)?.focus();
  }, [active, id]);
  const child = children as ReactElement<TipChildProps>;
  if (active) return <TooltipLive content={content} side={side} child={cloneElement(child, { "data-tip": id })} />;
  const own = child.props;
  return cloneElement(child, {
    "data-tip": id,
    onPointerEnter: (e) => {
      own.onPointerEnter?.(e);
      if (e.pointerType === "mouse") setActive("pointer");
    },
    onFocus: (e) => {
      own.onFocus?.(e);
      setActive("focus");
    },
    onTouchStart: (e) => {
      own.onTouchStart?.(e);
      setActive("pointer");
    },
  });
}

/** The mounted Radix tooltip; starts open, since the first hover or focus is what mounted it. */
function TooltipLive({ content, side, child }: { content: ReactNode; side: "top" | "bottom" | "left" | "right"; child: ReactElement }) {
  return (
    <RTooltip.Root defaultOpen>
      <RTooltip.Trigger asChild>{child}</RTooltip.Trigger>
      <RTooltip.Portal>
        <RTooltip.Content className="rr-tip" side={side} sideOffset={6} collisionPadding={8}>
          {content}
          <RTooltip.Arrow className="rr-tip-arrow" />
        </RTooltip.Content>
      </RTooltip.Portal>
    </RTooltip.Root>
  );
}

/** Tooltip timing provider (one per app). */
export const TooltipProvider = ({ children }: { children: ReactNode }) => (
  <RTooltip.Provider delayDuration={300} skipDelayDuration={200}>
    {children}
  </RTooltip.Provider>
);

/** Click-to-open popover for small details next to a trigger. */
export function Popover({ trigger, children, label, open, onOpenChange, className = "" }: { trigger: ReactElement; children: ReactNode; label: string; open?: boolean; onOpenChange?: (o: boolean) => void; className?: string }) {
  return (
    <RPopover.Root open={open} onOpenChange={onOpenChange}>
      <RPopover.Trigger asChild>{trigger}</RPopover.Trigger>
      <RPopover.Portal>
        <RPopover.Content className={`rr-pop ${className}`} sideOffset={6} collisionPadding={8} aria-label={label}>
          {children}
        </RPopover.Content>
      </RPopover.Portal>
    </RPopover.Root>
  );
}

/** Props shared by Dialog and Drawer. */
interface PanelProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  /** Extra controls in the header, before the close button. */
  actions?: ReactNode;
}

/** Panel header: title, optional actions, close button. */
function PanelHead({ title, actions }: { title: ReactNode; actions?: ReactNode }) {
  return (
    <div className="rr-overlay-head">
      <RDialog.Title className="ts-subheading">{title}</RDialog.Title>
      {actions}
      <RDialog.Close className="btn btn-quiet btn-sm btn-icon mo-press" aria-label={t("common.close")}>
        <X className="ic" aria-hidden="true" />
      </RDialog.Close>
    </div>
  );
}

/** Centered modal dialog. */
export function Dialog({ open, onOpenChange, title, description, children, actions }: PanelProps) {
  return (
    <RDialog.Root open={open} onOpenChange={onOpenChange}>
      <RDialog.Portal>
        <RDialog.Overlay className="scrim" />
        <RDialog.Content className="dialog">
          <PanelHead title={title} actions={actions} />
          {description ? <RDialog.Description className="ts-body-sm ts-muted">{description}</RDialog.Description> : <RDialog.Description className="sr-only">{typeof title === "string" ? title : ""}</RDialog.Description>}
          {children}
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}

/** Right-side drawer (chat, filters, details); `modal={false}` keeps the page usable behind it. */
export function Drawer({ open, onOpenChange, title, description, children, actions, modal = true }: PanelProps & { modal?: boolean }) {
  return (
    <RDialog.Root open={open} onOpenChange={onOpenChange} modal={modal}>
      <RDialog.Portal>
        {modal && <RDialog.Overlay className="scrim" />}
        <RDialog.Content className="drawer" onInteractOutside={modal ? undefined : (e) => e.preventDefault()}>
          <PanelHead title={title} actions={actions} />
          <RDialog.Description className="sr-only">{description ?? (typeof title === "string" ? title : "")}</RDialog.Description>
          <div className="rr-drawer-body">{children}</div>
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  );
}
