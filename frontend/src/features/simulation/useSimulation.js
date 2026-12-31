import { useEffect, useState, useRef } from "react";
import { request } from "../../api";

const terminal = new Set(["COMPLETED", "FAILED", "CANCELLED"]);

export default function useSimulation(rid) {
  const [history, setHistory] = useState([]);
  const [refresh, setRefresh] = useState(0);
  const [id, setId] = useState("");
  const selectionKey = "circuitLabSimulation:" + rid;
  function select(sid) {
    sessionStorage.setItem(selectionKey, sid);
    setId(sid);
  }
  const [result, setResult] = useState(null);
  const [logs, setLogs] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const serial = useRef(0);
  useEffect(() => {
    let active = true;
    const sequence = serial.current;
    setId("");
    setResult(null);
    setHistory([]);
    setError("");
    setLogs("");
    request("/revisions/" + rid + "/simulations")
      .then((rows) => {
        if (active && sequence === serial.current) {
          setHistory(rows);
          const saved = sessionStorage.getItem(selectionKey);
          setId(rows.find((r) => r.id === saved)?.id || rows[0]?.id || "");
        }
      })
      .catch((e) => active && setError(e.message));
    return () => {
      active = false;
    };
  }, [rid]);
  useEffect(() => {
    if (!id) return;
    let active = true,
      timer;
    setResult(null);
    setLogs("");
    setError("");
    async function poll() {
      try {
        const base = "/simulations/" + id;
        const state = await request(base + "/status");
        const done = terminal.has(state.status);
        const data = done ? await request(base + "/results") : state;
        const log = await request(base + "/logs");
        if (!active) return;
        setResult(data);
        setError("");
        setLogs(log.logs);
        setHistory((rows) =>
          rows.map((r) => (r.id === id ? { ...r, status: state.status } : r)),
        );
        if (!done || data.optimization?.status === "RUNNING")
          timer = setTimeout(poll, 500);
      } catch (e) {
        if (active) {
          setError(e.message);
          timer = setTimeout(poll, 2500);
        }
      }
    }
    poll();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, refresh]);
  async function start(settings = {}) {
    ++serial.current;
    setSending(true);
    setError("");
    try {
      const run = await request("/revisions/" + rid + "/simulations", {
        method: "POST",
        body: JSON.stringify(settings),
      });
      setHistory((rows) => [run, ...rows]);
      select(run.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setSending(false);
    }
  }
  async function cancel() {
    try {
      await request("/simulations/" + id + "/cancel", { method: "POST" });
    } catch (e) {
      setError(e.message);
    }
  }
  async function optimize(iterations) {
    try {
      await request("/simulations/" + id + "/optimize", {
        method: "POST",
        body: JSON.stringify({ max_iterations: iterations }),
      });
      setRefresh((n) => n + 1);
    } catch (e) {
      setError(e.message);
    }
  }
  return {
    optimize,
    history,
    id,
    select,
    result,
    logs,
    error,
    start,
    cancel,
    sending,
    active: result && !terminal.has(result.status),
  };
}
