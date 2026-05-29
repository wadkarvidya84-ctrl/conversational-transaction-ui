import { FormEvent, useEffect, useRef, useState } from "react";
import type { A2uiClientAction, A2uiMessage } from "@a2ui/web_core/v0_9";
import { FlightSurface } from "./FlightSurface";
import { AgUiEvent, runAgent } from "../lib/agui";
import type { FlightCatalogMode } from "../a2ui/catalog";

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
};

type FollowupQuestion = {
  label: string;
  prompt: string;
};

type TimelineItem =
  | {
      id: string;
      type: "message";
      message: ChatMessage;
    }
  | {
      id: string;
      type: "surface";
      surfaceId: string;
      messages: A2uiMessage[];
      followupQuestions: FollowupQuestion[];
    };

type AgentDemoWorkspaceProps = {
  backendUrl: string;
  initialPrompt: string;
};

let didBootstrapWelcome = false;
const BOOTSTRAP_WELCOME_PROMPT = "__flight_bootstrap_welcome__";

function buildThreadId(): string {
  const stored = window.sessionStorage.getItem("flightThreadId");
  if (stored) {
    return stored;
  }

  const id = `flight-thread-${crypto.randomUUID()}`;
  window.sessionStorage.setItem("flightThreadId", id);
  return id;
}

function buildRunId(): string {
  return `run-${Math.random().toString(36).slice(2, 10)}`;
}

function lastRunStorageKey(threadId: string): string {
  return `flightLastRunId:${threadId}`;
}

function stringValue(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function numberValue(value: unknown, fallback: number): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function speakerName(role: ChatMessage["role"]): string {
  return role === "user" ? "Bob" : "Eva";
}

function ChatBubble({ message }: { message: ChatMessage }) {
  return (
    <div className={`chat-bubble ${message.role}`}>
      <div className="chat-speaker">
        <span>{speakerName(message.role)}</span>
      </div>
      <p>{message.content}</p>
    </div>
  );
}

export function AgentDemoWorkspace({
  backendUrl,
  initialPrompt,
}: AgentDemoWorkspaceProps) {
  const [prompt, setPrompt] = useState(initialPrompt);
  const [threadId] = useState(buildThreadId);
  const [timeline, setTimeline] = useState<TimelineItem[]>([]);
  const [catalogMode, setCatalogMode] = useState<FlightCatalogMode>("full");
  const [assistantBuffer, setAssistantBuffer] = useState("");
  const [isRunning, setIsRunning] = useState(false);
  const assistantBufferRef = useRef("");
  const toolResultFallbackRef = useRef("");
  const lastRunIdRef = useRef<string | null>(window.sessionStorage.getItem(lastRunStorageKey(threadId)));
  const timelineIdRef = useRef(0);
  const latestSurfaceItemIdRef = useRef<string | null>(null);

  const nextTimelineId = (prefix: string): string => {
    timelineIdRef.current += 1;
    return `${prefix}-${timelineIdRef.current}`;
  };

  const appendMessage = (message: ChatMessage) => {
    const itemId = nextTimelineId(message.role);
    setTimeline((items) => [
      ...items,
      {
        id: itemId,
        type: "message",
        message,
      },
    ]);
  };

  const handleEvent = (event: AgUiEvent) => {
    if (event.type === "TEXT_MESSAGE_CONTENT" && event.delta) {
      assistantBufferRef.current += event.delta;
      setAssistantBuffer(assistantBufferRef.current);
    }

    if (event.type === "TOOL_CALL_RESULT" && typeof event.content === "string") {
      toolResultFallbackRef.current = event.content;
    }

    if (event.type === "TEXT_MESSAGE_END") {
      const nextAssistantText =
        assistantBufferRef.current.trim() || toolResultFallbackRef.current.trim();
      if (nextAssistantText) {
        appendMessage({ role: "assistant", content: nextAssistantText });
      }
      assistantBufferRef.current = "";
      toolResultFallbackRef.current = "";
      setAssistantBuffer("");
    }

    if (event.type === "CUSTOM" && event.name === "a2ui.messages") {
      const payload = event.value as {
        surfaceId: string;
        messages: A2uiMessage[];
      };
      const itemId = nextTimelineId("surface");
      latestSurfaceItemIdRef.current = itemId;
      setTimeline((items) => [
        ...items,
        {
          id: itemId,
          type: "surface",
          surfaceId: payload.surfaceId,
          messages: payload.messages,
          followupQuestions: [],
        },
      ]);
    }

    if (event.type === "CUSTOM" && event.name === "followup.questions") {
      const payload = event.value as {
        questions?: FollowupQuestion[];
      };
      const surfaceItemId = latestSurfaceItemIdRef.current;
      if (!surfaceItemId) {
        return;
      }
      setTimeline((items) =>
        items.map((item) =>
          item.type === "surface" && item.id === surfaceItemId
            ? { ...item, followupQuestions: (payload.questions ?? []).slice(0, 2) }
            : item,
        ),
      );
    }
  };

  const submitPrompt = async ({
    prompt: nextPrompt,
    visibleMessage,
  }: {
    prompt: string;
    visibleMessage?: string | null;
  }) => {
    const trimmed = nextPrompt.trim();
    if (!trimmed || isRunning) {
      return;
    }

    setIsRunning(true);
    assistantBufferRef.current = "";
    toolResultFallbackRef.current = "";
    setAssistantBuffer("");
    if (visibleMessage) {
      appendMessage({ role: "user", content: visibleMessage });
    }

    const runId = buildRunId();
    const parentRunId = lastRunIdRef.current;

    try {
      await runAgent({
        backendUrl,
        threadId,
        runId,
        parentRunId,
        prompt: trimmed,
        onEvent: handleEvent,
      });
      lastRunIdRef.current = runId;
      window.sessionStorage.setItem(lastRunStorageKey(threadId), runId);
    } catch (error) {
      appendMessage({
        role: "assistant",
        content: error instanceof Error ? error.message : "Agent request failed.",
      });
    } finally {
      setIsRunning(false);
    }
  };

  useEffect(() => {
    if (didBootstrapWelcome) {
      return;
    }
    didBootstrapWelcome = true;
    void submitPrompt({ prompt: BOOTSTRAP_WELCOME_PROMPT, visibleMessage: null });
  }, [backendUrl]);

  const maybeHandleLocalCommand = (input: string): boolean => {
    const normalized = input.trim().toLowerCase();

    if (normalized === "/catalog conflict on") {
      setCatalogMode("missingFlightOfferCard");
      setPrompt("");
      return true;
    }

    if (normalized === "/catalog conflict off") {
      setCatalogMode("full");
      setPrompt("");
      return true;
    }

    return false;
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (maybeHandleLocalCommand(prompt)) {
      return;
    }
    await submitPrompt({ prompt, visibleMessage: prompt.trim() });
    setPrompt("");
  };

  const handleSurfaceAction = async (action: A2uiClientAction) => {
    const context = (action.context ?? {}) as Record<string, unknown>;

    if (action.name === "submit_trip_details") {
      await submitPrompt({
        prompt: `Submit trip details ${JSON.stringify({
          origin: stringValue(context.origin),
          destination: stringValue(context.destination),
          origin_label: stringValue(context.origin_label),
          destination_label: stringValue(context.destination_label),
          passengers: numberValue(context.passengers, 1),
          departure_date: stringValue(context.departure_date),
        })}`,
        visibleMessage: null,
      });
      return;
    }

    if (action.name === "choose_offer") {
      await submitPrompt({
        prompt: `Choose offer ${JSON.stringify({
          offer_id: stringValue(context.offer_id),
          passengers: numberValue(context.passengers, 1),
        })}`,
        visibleMessage: null,
      });
      return;
    }

    if (action.name === "checkout_offer") {
      await submitPrompt({
        prompt: `Checkout offer ${JSON.stringify({
          offer_id: stringValue(context.offer_id),
          passengers: numberValue(context.passengers, 1),
        })}`,
        visibleMessage: null,
      });
      return;
    }

    if (action.name === "continue_booking") {
      await submitPrompt({
        prompt: `Continue booking ${JSON.stringify({
          stage: stringValue(context.stage),
        })}`,
        visibleMessage: null,
      });
      return;
    }

    if (action.name === "ask_followup") {
      const followupPrompt = stringValue(context.prompt);
      await submitPrompt({
        prompt: followupPrompt,
        visibleMessage: followupPrompt,
      });
    }
  };

  const latestSurfaceItemId =
    [...timeline].reverse().find((item) => item.type === "surface")?.id ?? null;

  return (
    <section className="conversation-panel">
      <div className="chat-stream">
        {timeline.map((item) => {
          if (item.type === "message") {
            return <ChatBubble key={item.id} message={item.message} />;
          }

          const isLatestSurface = item.id === latestSurfaceItemId;
          return (
            <div key={item.id} className="chat-bubble assistant surface-bubble">
              <div className="chat-speaker surface-speaker">
                <span>Eva</span>
              </div>
              <FlightSurface
                surfaceId={item.surfaceId}
                messages={item.messages}
                catalogMode={catalogMode}
                onAction={isLatestSurface ? handleSurfaceAction : () => undefined}
              />
              {isLatestSurface && item.followupQuestions.length > 0 ? (
                <div className="followup-questions">
                  {item.followupQuestions.map((question) => (
                    <button
                      key={question.prompt}
                      type="button"
                      title={question.label}
                      disabled={isRunning}
                      onClick={() =>
                        submitPrompt({
                          prompt: question.prompt,
                          visibleMessage: question.prompt,
                        })
                      }
                    >
                      {question.prompt}
                    </button>
                  ))}
                </div>
              ) : null}
            </div>
          );
        })}

        {assistantBuffer ? (
          <ChatBubble message={{ role: "assistant", content: assistantBuffer }} />
        ) : null}
      </div>

      <form className="prompt-form conversation-form" onSubmit={handleSubmit}>
        <textarea
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          rows={3}
          placeholder="I am looking for a flight to Paris from New York."
        />
        <div className="prompt-actions">
          <button type="submit" disabled={isRunning}>
            {isRunning ? "Sending..." : "Send"}
          </button>
        </div>
      </form>
    </section>
  );
}
