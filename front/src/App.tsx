import { useEffect, useState } from "react";

type Choice = "dog" | "cat";
type Results = Record<Choice, number>;

const OPTIONS: { choice: Choice; emoji: string; label: string }[] = [
  { choice: "dog", emoji: "🐶", label: "หมา" },
  { choice: "cat", emoji: "🐱", label: "แมว" },
];
const REFRESH_MS = 3000;

async function request(path: string, init?: RequestInit): Promise<Results> {
  const response = await fetch(path, init);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

export function App() {
  const [results, setResults] = useState<Results | null>(null);
  const [picked, setPicked] = useState<Choice | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const refresh = () =>
      request("/api/results").then(
        (latest) => active && (setResults(latest), setError(null)),
        () => active && setError("โหลดผลโหวตไม่ได้ กำลังลองใหม่"),
      );
    refresh();
    const timer = setInterval(refresh, REFRESH_MS);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  async function vote(choice: Choice) {
    setBusy(true);
    try {
      setResults(
        await request("/api/votes", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ choice }),
        }),
      );
      setPicked(choice);
      setError(null);
    } catch {
      setError("โหวตไม่สำเร็จ ลองกดอีกครั้ง");
    } finally {
      setBusy(false);
    }
  }

  const total = results ? results.dog + results.cat : 0;

  return (
    <main>
      <h1>หมาหรือแมว</h1>
      <p className="hint">โหวตได้คนละ 1 เสียง เปลี่ยนใจได้ตลอด</p>
      <div className="options">
        {OPTIONS.map(({ choice, emoji, label }) => {
          const count = results?.[choice] ?? 0;
          const percent = total ? Math.round((count / total) * 100) : 0;
          return (
            <section key={choice} className={choice}>
              <button disabled={busy} aria-pressed={picked === choice} onClick={() => vote(choice)}>
                <span aria-hidden="true">{emoji}</span>
                โหวต{label}
              </button>
              <div
                className="bar"
                role="meter"
                aria-label={`สัดส่วนโหวต${label}`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={percent}
              >
                <div style={{ width: `${percent}%` }} />
              </div>
              <p>{results ? `${count} เสียง (${percent}%)` : "กำลังโหลด"}</p>
            </section>
          );
        })}
      </div>
      <p className="error" role="alert">
        {error}
      </p>
    </main>
  );
}
