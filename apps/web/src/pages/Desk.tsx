import { useEffect, useState } from "react";
import { API_URL, apiGet } from "../api";

export default function Desk() {
  const [health, setHealth] = useState<unknown>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet("/health").then(setHealth).catch((e: Error) => setError(e.message));
  }, []);

  return (
    <div className="space-y-3">
      <h1 className="text-xl font-semibold">Desk</h1>
      <p className="text-sm">
        API: <code>{API_URL}</code>
      </p>
      {error && <p className="text-red-600">Health check failed: {error}</p>}
      {health !== null && <pre className="text-sm">{JSON.stringify(health, null, 2)}</pre>}
      {!health && !error && <p>Checking API…</p>}
    </div>
  );
}
