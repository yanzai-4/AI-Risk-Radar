// Chat drawer state: any "Ask" button calls useChat().open(context); the drawer host renders the chat panel.
import { createContext, lazy, Suspense, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { Drawer } from "../components/Overlay";
import { Skeleton } from "../components/Feedback";
import { t } from "../i18n";

/** Context handed to the chat when it opens (e.g. the check on screen). */
export interface ChatContext {
  assessmentId?: string;
  /** Optional first question to prefill. */
  prompt?: string;
}

/** Chat drawer controls. */
export interface ChatApi {
  isOpen: boolean;
  context: ChatContext | null;
  open: (context?: ChatContext) => void;
  close: () => void;
}

const Ctx = createContext<ChatApi | null>(null);

/** Provides the chat drawer state to the app. */
export function ChatProvider({ children }: { children: ReactNode }) {
  const [isOpen, setOpen] = useState(false);
  const [context, setContext] = useState<ChatContext | null>(null);
  const returnFocus = useRef<HTMLElement | null>(null);
  const open = useCallback((c?: ChatContext) => {
    if (document.activeElement instanceof HTMLElement) returnFocus.current = document.activeElement;
    setContext(c ?? null);
    setOpen(true);
  }, []);
  const close = useCallback(() => {
    setOpen(false);
    const el = returnFocus.current;
    returnFocus.current = null;
    // After the drawer unmounts its focus scope, put focus back where the user was.
    if (el) requestAnimationFrame(() => el.isConnected && el.focus());
  }, []);
  const api = useMemo(() => ({ isOpen, context, open, close }), [isOpen, context, open, close]);
  return <Ctx.Provider value={api}>{children}</Ctx.Provider>;
}

/** Access the chat drawer (open/close, current context). */
export function useChat(): ChatApi {
  const api = useContext(Ctx);
  if (!api) throw new Error("useChat needs <ChatProvider>");
  return api;
}

/** The chat panel lives in features/chat (owned by the chat feature); loaded on first open. */
const ChatPanel = lazy(() => import("../features/chat/ChatPanel"));

/** Drawer host for the chat panel (non-modal, right side). */
export function ChatDrawerHost() {
  const { isOpen, close, context } = useChat();
  return (
    <Drawer open={isOpen} onOpenChange={(o) => !o && close()} title={t("chat.title")} modal={false}>
      {isOpen && (
        <Suspense fallback={<Skeleton height="6rem" />}>
          <ChatPanel context={context} />
        </Suspense>
      )}
    </Drawer>
  );
}
