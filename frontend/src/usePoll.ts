import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorText, type Message } from "./api";

export type MessagePage = { messages: Message[]; has_more: boolean };

/** Loads a path now and then again while the tab is visible. Old data stays up during a reload. */
export function usePoll<T>(path: string, refreshMs: number) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const latest = useRef(0);

  const load = useCallback(async () => {
    const request = ++latest.current;
    try {
      const next = await api<T>(path);
      // A slower, older response must not replace a newer one.
      if (request !== latest.current) return;
      setData(next);
      setError("");
    } catch (e) {
      if (request === latest.current) setError(errorText(e));
    }
  }, [path]);

  useEffect(() => {
    load();
    const timer = setInterval(() => {
      if (!document.hidden) load();
    }, refreshMs);
    return () => {
      latest.current++;
      clearInterval(timer);
    };
  }, [load, refreshMs]);

  return { data, error, reload: load };
}
