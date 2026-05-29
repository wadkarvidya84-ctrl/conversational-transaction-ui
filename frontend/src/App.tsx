import { AgentDemoWorkspace } from "./components/AgentDemoWorkspace";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL ?? "http://localhost:8000";
const INITIAL_PROMPT = "";

export default function App() {
  return (
    <main className="app-shell">
      <AgentDemoWorkspace backendUrl={BACKEND_URL} initialPrompt={INITIAL_PROMPT} />
    </main>
  );
}
