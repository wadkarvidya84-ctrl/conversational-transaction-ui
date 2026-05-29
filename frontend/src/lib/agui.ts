export type AgUiEvent = {
  type: string;
  message_id?: string;
  messageId?: string;
  delta?: string;
  content?: string;
  name?: string;
  value?: unknown;
  snapshot?: unknown;
  toolCallName?: string;
  toolCallId?: string;
};

export type RunAgentArgs = {
  backendUrl: string;
  endpointPath?: string;
  threadId: string;
  runId: string;
  parentRunId?: string | null;
  prompt: string;
  timeoutMs?: number;
  onEvent: (event: AgUiEvent) => void;
};

function parseSseChunk(chunk: string): AgUiEvent[] {
  const events: AgUiEvent[] = [];
  const frames = chunk.split("\n\n");

  for (const frame of frames) {
    const dataLines = frame
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trim())
      .join("");

    if (!dataLines) {
      continue;
    }

    try {
      events.push(JSON.parse(dataLines) as AgUiEvent);
    } catch {
      continue;
    }
  }

  return events;
}

export async function runAgent({
  backendUrl,
  endpointPath = "/agents/flight",
  threadId,
  runId,
  parentRunId,
  prompt,
  timeoutMs = 120000,
  onEvent,
}: RunAgentArgs): Promise<void> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${backendUrl}${endpointPath}`, {
      method: "POST",
      headers: {
        "content-type": "application/json",
        accept: "text/event-stream",
      },
      signal: controller.signal,
      body: JSON.stringify({
        thread_id: threadId,
        run_id: runId,
        parent_run_id: parentRunId ?? null,
        tools: [],
        context: [],
        forwarded_props: {},
        messages: [
          {
            id: `${runId}-user`,
            role: "user",
            content: prompt,
          },
        ],
      }),
    });

    if (!response.ok || !response.body) {
      throw new Error(`AG-UI request failed with status ${response.status}`);
    }

    const decoder = new TextDecoder();
    const reader = response.body.getReader();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }

      buffer += decoder.decode(value, { stream: true });
      const completedFrames = buffer.split("\n\n");
      buffer = completedFrames.pop() ?? "";

      for (const frame of completedFrames) {
        for (const event of parseSseChunk(frame)) {
          onEvent(event);
        }
      }
    }

    if (buffer.trim()) {
      for (const event of parseSseChunk(buffer)) {
        onEvent(event);
      }
    }
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error(`AG-UI request timed out after ${Math.round(timeoutMs / 1000)}s`);
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}
