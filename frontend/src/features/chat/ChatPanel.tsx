// Chat drawer body: lazy session, restored from sessionStorage, history, optimistic send with phased thinking, Stop, retry,
// markdown answers with citation popovers, sources, follow-ups, starters. Mounted by app/chat's ChatDrawerHost.
import { useQueryClient } from "@tanstack/react-query";
import { ArrowUp, ChevronDown, CornerDownRight, FileSearch, RotateCcw, SquarePen, Square, Undo2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { flushSync } from "react-dom";
import ReactMarkdown, { defaultUrlTransform, type Components } from "react-markdown";
import { Link, useLocation } from "react-router";
import remarkGfm from "remark-gfm";
import { ApiError } from "../../api/client";
import { qk, useAssessment, useChatMessages, useCreateChatSession, useDeleteChatSession, useIncident, useSendChatMessage } from "../../api/queries";
import type * as S from "../../api/schemas";
import type { ChatContext } from "../../app/chat";
import { notifyError } from "../../app/toast";
import { Button, IconButton } from "../../components/Button";
import { ExternalLink } from "../../components/ExternalLink";
import { EmptyState, Note, PhasedProgress, Skeleton } from "../../components/Feedback";
import { Mark } from "../../components/Mark";
import { Popover, Tooltip } from "../../components/Overlay";
import { t } from "../../i18n";
import { date } from "../../lib/risk";
import { chatStore, citationIds, citeId, CITE_SCHEME, linkCitations, MAX_CHARS, phaseFor, starters, type Phase, type StoredChat } from "./chatLogic";
import "./chat.css";

type Evidence = S.ChatTurn["evidence"][number];

/** One message in the log. */
interface Msg {
  key: string;
  role: "user" | "assistant";
  content: string;
  citations: number[];
  mode?: string | null;
  /** `ai_limit` when the server skipped AI for this answer. */
  notice?: string | null;
  evidence?: Evidence[];
  followUps?: string[];
  warnings?: string[];
  /** User message that got no answer. */
  failed?: "error" | "stopped";
}

const PHASES: { id: Phase; label: string }[] = [
  { id: "plan", label: t("chat.phase.plan") },
  { id: "search", label: t("chat.phase.search") },
  { id: "write", label: t("chat.phase.write") },
];

let keySeq = 0;

/** Chat panel inside the drawer. */
export default function ChatPanel({ context }: { context: ChatContext | null }) {
  // `mutate` is stable; the mutation object itself changes every render.
  const { mutate: deleteSession } = useDeleteChatSession();
  const createSession = useCreateChatSession();
  const [stored, setStored] = useState<StoredChat | null>(() => {
    const s = chatStore.read();
    // Opened about another check: that old chat does not fit, start fresh.
    return context?.assessmentId && s && s.assessmentId !== context.assessmentId ? null : s;
  });
  /** Session restored from storage whose history still comes from the server (folded into `local` on first send). */
  const [restored, setRestored] = useState<string | null>(() => stored?.sessionId ?? null);
  const [assessmentId, setAssessmentId] = useState<string | null>(() => context?.assessmentId ?? stored?.assessmentId ?? null);
  const [local, setLocal] = useState<Msg[]>([]);
  const [input, setInput] = useState(() => context?.prompt ?? "");
  const [pending, setPending] = useState<{ started: number; ctrl: AbortController } | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const rootRef = useRef<HTMLDivElement>(null);
  const logRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const sessionId = stored?.sessionId ?? null;
  const sendMessage = useSendChatMessage(sessionId);

  const history = useChatMessages(restored);
  const qc = useQueryClient();
  const historyMsgs = useMemo<Msg[]>(
    () =>
      (restored && history.data?.items ? history.data.items : []).map((m) => ({
        key: String(m.message_id),
        role: m.role === "user" ? "user" : "assistant",
        content: m.content,
        citations: citationIds(m.citations),
        mode: m.mode,
      })),
    [history.data, restored],
  );
  const msgs = useMemo(() => [...historyMsgs, ...local], [historyMsgs, local]);
  const historyGone = !!restored && history.error instanceof ApiError && history.error.status === 404;

  /** Chat just cleared by "New chat": kept for Undo; its server copy is deleted once a new chat starts or the panel closes. */
  const [cleared, setCleared] = useState<StoredChat | null>(null);
  const clearedRef = useRef(cleared);
  useEffect(() => {
    clearedRef.current = cleared;
  }, [cleared]);
  useEffect(() => () => void (clearedRef.current && deleteSession(clearedRef.current.sessionId)), [deleteSession]);

  /** Start empty; the old session stays restorable via Undo until the next chat starts. */
  const reset = (nextAssessment: string | null) => {
    pending?.ctrl.abort();
    if (cleared) deleteSession(cleared.sessionId);
    setCleared(stored);
    chatStore.clear();
    setStored(null);
    setRestored(null);
    setLocal([]);
    setAssessmentId(nextAssessment);
  };

  const undoReset = () => {
    if (!cleared) return;
    chatStore.write(cleared);
    setStored(cleared);
    setRestored(cleared.sessionId);
    setAssessmentId(cleared.assessmentId);
    setCleared(null);
    void qc.invalidateQueries({ queryKey: qk.chatMessages(cleared.sessionId) });
  };

  // A new context while the panel is open (another "Ask" button): adjust state during render.
  const [seenContext, setSeenContext] = useState(context);
  if (context !== seenContext) {
    setSeenContext(context);
    if (context?.assessmentId && context.assessmentId !== assessmentId) {
      chatStore.clear();
      setStored(null);
      setRestored(null);
      setLocal([]);
      setAssessmentId(context.assessmentId);
    }
    if (context?.prompt) setInput(context.prompt);
  }

  // Elapsed clock while waiting.
  useEffect(() => {
    if (!pending) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [pending]);

  // Keep the newest message in view.
  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [msgs.length, pending]);

  // Focus trap inside the (non-modal) drawer; first focus goes to the input.
  useEffect(() => {
    inputRef.current?.focus();
    const drawer = rootRef.current?.closest<HTMLElement>(".drawer");
    if (!drawer) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key !== "Tab") return;
      const items = [...drawer.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), summary, [tabindex]:not([tabindex="-1"])')].filter(
        (el) => el.offsetParent !== null,
      );
      if (items.length === 0) return;
      const first = items[0]!;
      const last = items[items.length - 1]!;
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    drawer.addEventListener("keydown", onKey);
    return () => drawer.removeEventListener("keydown", onKey);
  }, []);

  // Abort a running request when the panel closes (aborting a finished request is a no-op).
  useEffect(() => () => pending?.ctrl.abort(), [pending]);

  const send = useCallback(
    async (raw: string, replaceKey?: string) => {
      const text = raw.trim();
      if (!text || text.length > MAX_CHARS || pending) return;
      const ctrl = new AbortController();
      const userKey = `local-${++keySeq}`;
      setLocal((m) => [...(restored ? historyMsgs : []), ...m.filter((x) => x.key !== replaceKey), { key: userKey, role: "user", content: text, citations: [] }]);
      setRestored(null);
      setInput("");
      setNow(Date.now());
      setPending({ started: Date.now(), ctrl });
      const fail = (failed: Msg["failed"]) => setLocal((m) => m.map((x) => (x.key === userKey ? { ...x, failed } : x)));
      try {
        if (!sessionId) {
          const s = await createSession.mutateAsync(assessmentId ? { assessment_id: assessmentId } : {});
          if (ctrl.signal.aborted) throw ctrl.signal.reason;
          if (cleared) deleteSession(cleared.sessionId);
          setCleared(null);
          const next = { sessionId: s.session_id, assessmentId };
          chatStore.write(next);
          // Sync render (its effects flush with it) so the send hook below is bound to the new session id.
          flushSync(() => setStored(next));
        }
        const turn = await sendMessage.mutateAsync({ message: text, signal: ctrl.signal });
        setLocal((m) => [
          ...m,
          {
            key: String(turn.message_id),
            role: "assistant",
            content: turn.answer,
            citations: citationIds(turn.citations),
            mode: turn.mode,
            notice: turn.notice,
            evidence: turn.evidence,
            followUps: turn.follow_ups,
            warnings: turn.warnings,
          },
        ]);
      } catch (err) {
        if (ctrl.signal.aborted) {
          fail("stopped");
        } else {
          fail("error");
          notifyError(err);
        }
      } finally {
        setPending(null);
        inputRef.current?.focus();
      }
    },
    [assessmentId, cleared, createSession, deleteSession, historyMsgs, pending, restored, sendMessage, sessionId],
  );

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send(input);
    }
  };

  const location = useLocation();
  const starterList = useMemo(() => {
    const inc = /^\/library\/incidents\/(\d+)/.exec(location.pathname);
    const co = /^\/companies\/([^/]+)/.exec(location.pathname);
    return starters({
      hasCheck: !!assessmentId,
      incidentId: inc ? Number(inc[1]) : undefined,
      company: co ? decodeURIComponent(co[1]!).replace(/-/g, " ") : undefined,
    }).map((s) => t(s.key, s.vars));
  }, [assessmentId, location.pathname]);

  const lastAnswer = [...msgs].reverse().find((m) => m.role === "assistant");
  const lastMode = lastAnswer?.mode;
  const loadingHistory = !!restored && history.isPending;
  const tooLong = input.length > MAX_CHARS;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const elapsed = pending ? now - pending.started : 0;
  const lastAnswerKey = [...msgs].reverse().find((m) => m.role === "assistant")?.key;

  return (
    <div className="chatp" ref={rootRef}>
      <div className="chatp-bar">
        {assessmentId ? <ContextChip id={assessmentId} onRemove={() => (sessionId ? reset(null) : setAssessmentId(null))} /> : <span className="chatp-grow" />}
        {lastMode && <ModeBadge mode={lastMode} busy={lastAnswer?.notice === "ai_limit"} />}
        <Tooltip content={t("chat.newTip")}>
          <Button size="sm" variant="quiet" icon={SquarePen} onClick={() => reset(null)} disabled={!sessionId && msgs.length === 0}>
            {t("chat.new")}
          </Button>
        </Tooltip>
      </div>

      <div className="chatp-log" ref={logRef} role="log" aria-label={t("chat.log")} aria-busy={!!pending}>
        {loadingHistory ? (
          <div className="chatp-skel" aria-label={t("chat.loadingHistory")} role="status">
            <Skeleton height="2.2rem" width="60%" style={{ justifySelf: "end" }} />
            <Skeleton height="5rem" />
          </div>
        ) : historyGone && msgs.length === 0 ? (
          <EmptyState icon={FileSearch} title={t("chat.historyGone")} action={<Button variant="primary" icon={SquarePen} onClick={() => reset(assessmentId)}>{t("chat.new")}</Button>} />
        ) : msgs.length === 0 && !pending ? (
          <div className="chatp-empty">
            {cleared && (
              <div className="chatp-undo" role="status">
                <span>{t("chat.cleared")}</span>
                <Button size="sm" variant="quiet" icon={Undo2} onClick={undoReset}>
                  {t("chat.undo")}
                </Button>
              </div>
            )}
            <p className="chatp-intro">{t("chat.intro")}</p>
            <p className="ts-label">{t("chat.startersTitle")}</p>
            <div className="chatp-starters">
              {starterList.map((q) => (
                <button key={q} type="button" className="chatp-starter mo-press" onClick={() => void send(q)}>
                  <CornerDownRight className="ic" aria-hidden="true" />
                  <span>{q}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          msgs.map((m) =>
            m.role === "user" ? (
              <UserMsg key={m.key} msg={m} busy={!!pending} onRetry={() => void send(m.content, m.key)} />
            ) : (
              <AssistantMsg key={m.key} msg={m} showFollowUps={m.key === lastAnswerKey && !pending} onAsk={(q) => void send(q)} />
            ),
          )
        )}
        {pending && (
          <div className="msg chatp-thinking" aria-live="polite">
            <span className="msg-who">
              <Mark size={16} tile={false} lit={reducedMotion ? 1 : Math.floor(elapsed / 250) % 7} />
              {t("chat.assistant")}
            </span>
            <PhasedProgress phases={PHASES} current={phaseFor(elapsed)} label={t("chat.thinking")} />
            <div className="chatp-thinking-row">
              <span className="ts-caption tabular">{t("chat.elapsed", { s: Math.floor(elapsed / 1000) })}</span>
              <Button size="sm" variant="secondary" icon={Square} onClick={() => pending.ctrl.abort()}>
                {t("chat.stop")}
              </Button>
            </div>
          </div>
        )}
      </div>

      <form
        className="chatp-input"
        onSubmit={(e) => {
          e.preventDefault();
          void send(input);
        }}
      >
        <textarea
          ref={inputRef}
          className="input chatp-text"
          rows={2}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={t("chat.inputPlaceholder")}
          aria-label={t("chat.placeholder")}
          name="chat-message"
          autoComplete="off"
          aria-describedby="chatp-hint"
          aria-invalid={tooLong || undefined}
          maxLength={MAX_CHARS + 200}
        />
        <IconButton type="submit" variant="primary" icon={ArrowUp} label={t("chat.send")} disabled={!input.trim() || tooLong || !!pending} />
        <div className="chatp-meta" id="chatp-hint">
          <span className={tooLong ? "chatp-over" : undefined}>{tooLong ? t("chat.tooLong", { max: MAX_CHARS }) : t("chat.hint")}</span>
          {input.length > MAX_CHARS * 0.75 && <span className={`tabular${tooLong ? " chatp-over" : ""}`}>{t("chat.chars", { n: input.length, max: MAX_CHARS })}</span>}
        </div>
      </form>
    </div>
  );
}

/** "About: <check headline>" chip with a remove button. */
function ContextChip({ id, onRemove }: { id: string; onRemove: () => void }) {
  const a = useAssessment(id);
  const name = a.data?.summary?.headline ?? a.data?.request.description ?? t("chat.aboutCheck");
  return (
    <span className="chatp-ctx">
      <FileSearch className="ic" aria-hidden="true" />
      <span className="chatp-ctx-text" title={name}>
        {a.isPending ? <Skeleton width="10em" /> : t("chat.about", { name })}
      </span>
      <button type="button" className="chatp-ctx-x" aria-label={t("chat.removeContext")} onClick={onRemove}>
        <X className="ic" aria-hidden="true" />
      </button>
    </span>
  );
}

/** AI vs basic answer badge. */
function ModeBadge({ mode, busy }: { mode: string; busy: boolean }) {
  const llm = mode === "llm";
  return (
    <Tooltip content={t(llm ? "chat.mode.llmTip" : busy ? "chat.mode.busyTip" : "chat.mode.offlineTip")}>
      <span tabIndex={0} className={`chatp-mode${llm ? "" : " is-basic"}`}>
        {t(llm ? "chat.mode.llm" : "chat.mode.offline")}
      </span>
    </Tooltip>
  );
}

function UserMsg({ msg, busy, onRetry }: { msg: Msg; busy: boolean; onRetry: () => void }) {
  return (
    <div className="msg msg-user">
      <div className="msg-body chatp-user-text">{msg.content}</div>
      {msg.failed && (
        <div className="chatp-failed">
          <Note tone={msg.failed === "error" ? "critical" : "caution"}>{t(msg.failed === "error" ? "chat.failed" : "chat.stopped")}</Note>
          <Button size="sm" icon={RotateCcw} onClick={onRetry} disabled={busy}>
            {t("chat.retry")}
          </Button>
        </div>
      )}
    </div>
  );
}

const REMARK = [remarkGfm];
const urlTransform = (url: string) => (url.startsWith(CITE_SCHEME) ? url : defaultUrlTransform(url));
const mdComponents: Components = {
  a: ({ href, children }) => {
    const id = citeId(href);
    return id ? <CiteChip id={id} /> : <ExternalLink href={href}>{children}</ExternalLink>;
  },
  img: () => null,
};

function AssistantMsg({ msg, showFollowUps, onAsk }: { msg: Msg; showFollowUps: boolean; onAsk: (q: string) => void }) {
  // Parse once per answer; the panel re-renders every 250 ms while waiting.
  const body = useMemo(
    () => (
      <ReactMarkdown remarkPlugins={REMARK} skipHtml urlTransform={urlTransform} components={mdComponents}>
        {linkCitations(msg.content, msg.citations)}
      </ReactMarkdown>
    ),
    [msg.content, msg.citations],
  );
  const sources: { id: number | null; title: ReactNode; snippet?: string | null }[] = msg.evidence?.length
    ? msg.evidence.map((e) => ({ id: e.incident_id ?? null, title: e.title ?? e.source ?? "", snippet: e.snippet }))
    : msg.citations.map((id) => ({ id, title: t("chat.incident", { id }) }));
  return (
    <div className="msg chatp-answer">
      <span className="msg-who">
        <Mark size={16} tile={false} lit={-1} />
        {t("chat.assistant")}
      </span>
      <div className="msg-body chatp-md">{body}</div>
      {msg.warnings?.map((w) => (
        <Note key={w} tone="caution">
          {w}
        </Note>
      ))}
      {sources.length > 0 && (
        <details className="chatp-sources">
          <summary>
            <ChevronDown className="ic" aria-hidden="true" />
            {t("chat.sourcesCount", { n: sources.length })}
          </summary>
          <ul className="chat-sources">
            {sources.map((s, i) => (
              <li key={`${s.id ?? "x"}-${i}`} className="chatp-source">
                {s.id ? <CiteChip id={s.id} /> : <span />}
                <span className="chatp-source-text">
                  <span>{s.title}</span>
                  {s.snippet && <span className="ts-caption">{s.snippet}</span>}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
      {showFollowUps && !!msg.followUps?.length && (
        <div className="chatp-follow">
          <span className="ts-label">{t("chat.followUps")}</span>
          <div className="chat-follow">
            {msg.followUps.map((q) => (
              <button key={q} type="button" className="chip mo-press" onClick={() => onAsk(q)}>
                {q}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/** Citation chip; click opens the incident in a popover. */
function CiteChip({ id }: { id: number }) {
  return (
    <Popover
      label={t("chat.incident", { id })}
      trigger={
        <button type="button" className="cite mo-press" aria-label={t("chat.incident", { id })}>
          #{id}
        </button>
      }
    >
      <IncidentCard id={id} />
    </Popover>
  );
}

function IncidentCard({ id }: { id: number }) {
  const q = useIncident(id);
  const s = q.data?.summary;
  return (
    <div className="chatp-inc">
      <span className="ts-caption tabular">{t("chat.incident", { id })}</span>
      {q.isPending ? (
        <>
          <Skeleton height="1.2em" />
          <Skeleton width="50%" />
        </>
      ) : q.isError || !s ? (
        <Note tone="critical">{t("toast.error")}</Note>
      ) : (
        <>
          <strong className="chatp-inc-title">{s.title}</strong>
          <span className="ts-body-sm ts-muted">
            {date(s.incident_date) || s.year} · {s.risk?.domain ?? t("chat.noRisk")}
          </span>
        </>
      )}
      <Link className="btn btn-primary btn-sm mo-press chatp-inc-open" to={`/library/incidents/${id}`}>
        <span className="btn-label">{t("chat.openIncident")}</span>
      </Link>
    </div>
  );
}
