import { useEffect, useState } from "react";

function getTimeParts(deadline) {
  const diff = new Date(deadline).getTime() - Date.now();
  if (diff <= 0) return null;
  return {
    days: Math.floor(diff / (1000 * 60 * 60 * 24)),
    hours: Math.floor((diff / (1000 * 60 * 60)) % 24),
    minutes: Math.floor((diff / (1000 * 60)) % 60),
    seconds: Math.floor((diff / 1000) % 60),
  };
}

const pad = (n) => String(n).padStart(2, "0");

/** Live countdown, re-rendering every second. Turns clay/urgent inside the final 5 minutes — the window that matters most (also our anti-sniping window). */
export default function CountdownTimer({ deadline, endedLabel = "Auction ended" }) {
  const [parts, setParts] = useState(() => getTimeParts(deadline));

  useEffect(() => {
    const interval = setInterval(() => setParts(getTimeParts(deadline)), 1000);
    return () => clearInterval(interval);
  }, [deadline]);

  if (!parts) {
    return <span className="font-mono text-clay">{endedLabel}</span>;
  }

  const isUrgent = parts.days === 0 && parts.hours === 0 && parts.minutes < 5;
  const display =
    parts.days > 0
      ? `${parts.days}d ${pad(parts.hours)}h ${pad(parts.minutes)}m`
      : `${pad(parts.hours)}:${pad(parts.minutes)}:${pad(parts.seconds)}`;

  return <span className={`font-mono ${isUrgent ? "text-clay" : "text-ink"}`}>{display}</span>;
}
