import { AskPanel } from "../components/AskPanel";

export function AskAIPage() {
  return (
    <div className="ask-page">
      <header className="ask-page-header">
        <p className="ask-landing-eyebrow">ASK</p>
        <h1 className="ask-page-title">Analytics AI</h1>
        <p className="ask-page-sub muted">
          Access workforce intelligence instantly—explore headcount, compensation,
          organizational health, and workforce trends through conversation.
        </p>
      </header>
      <AskPanel />
    </div>
  );
}
