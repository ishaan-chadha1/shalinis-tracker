"use client";

export default function Error({ error, reset }: { error: Error; reset: () => void }) {
  return (
    <div className="card stack" style={{ maxWidth: 520 }}>
      <h2>Something went wrong</h2>
      <p className="sub">{error.message || "Please try again."}</p>
      <div><button className="btn primary" onClick={reset}>Try again</button></div>
    </div>
  );
}
