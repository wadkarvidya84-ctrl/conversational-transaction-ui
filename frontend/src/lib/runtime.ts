export type RuntimeStatus = {
  llm_enabled: boolean;
  agent_demo_mode: "live_llm" | "deterministic_fallback" | "disabled";
  adk_model: string;
  adk_live_enabled: boolean;
  app_name: string;
  llm_eval_mode: string;
  allow_fallback_model: boolean;
  search_phase_delay_ms: number;
};

export type EvaluationPrompt = {
  id: string;
  label: string;
  goal: string;
  prompt: string;
};

export type EvaluationPromptResponse = {
  mode: string;
  prompts: EvaluationPrompt[];
};

export async function fetchRuntimeStatus(backendUrl: string): Promise<RuntimeStatus> {
  const response = await fetch(`${backendUrl}/runtime/status`);
  if (!response.ok) {
    throw new Error(`Runtime status request failed with status ${response.status}`);
  }
  return (await response.json()) as RuntimeStatus;
}

export async function fetchEvaluationPrompts(
  backendUrl: string,
): Promise<EvaluationPromptResponse> {
  const response = await fetch(`${backendUrl}/runtime/evaluation-prompts`);
  if (!response.ok) {
    throw new Error(`Evaluation prompt request failed with status ${response.status}`);
  }
  return (await response.json()) as EvaluationPromptResponse;
}
