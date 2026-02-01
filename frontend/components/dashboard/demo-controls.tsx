"use client";

import { useState, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  Database,
  Rocket,
  RefreshCw,
  Check,
  AlertCircle,
  Loader2,
  ChevronDown,
  ChevronUp,
  Sparkles,
  Target,
  Zap,
} from "lucide-react";
import { Button } from "@/components/ui/button";

interface DomainStatus {
  pairs_count: number;
  target: number;
  progress_percent: number;
  ready_for_finetune: boolean;
  has_specialist: boolean;
  specialist_model: string | null;
  training_in_progress?: boolean;
  training_job_id?: string | null;
}

interface DemoStatus {
  domains: Record<string, DomainStatus>;
  total_pairs: number;
  specialists_ready: number;
}

export function DemoControls() {
  const [isExpanded, setIsExpanded] = useState(false);
  const [status, setStatus] = useState<DemoStatus | null>(null);
  const [loading, setLoading] = useState<string | null>(null);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const fetchStatus = async () => {
    try {
      const res = await fetch("http://localhost:8000/demo/status");
      const data = await res.json();
      setStatus(data);
    } catch (error) {
      console.error("Failed to fetch demo status:", error);
    }
  };

  const syncTrainingStatus = async () => {
    try {
      const res = await fetch("http://localhost:8000/sync-training-status", { method: "POST" });
      const data = await res.json();
      if (data.updated && data.updated.length > 0) {
        const readyOnes = data.updated.filter((u: any) => u.status === "ready");
        if (readyOnes.length > 0) {
          setMessage({ type: "success", text: `🎉 ${readyOnes.length} specialist(s) ready!` });
        }
        fetchStatus();
      }
      return data;
    } catch (error) {
      console.error("Failed to sync training status:", error);
      return null;
    }
  };

  useEffect(() => {
    fetchStatus();
    syncTrainingStatus(); // Check for completed training on load
    
    const statusInterval = setInterval(fetchStatus, 10000);
    const syncInterval = setInterval(syncTrainingStatus, 30000); // Check OpenAI every 30s
    
    return () => {
      clearInterval(statusInterval);
      clearInterval(syncInterval);
    };
  }, []);

  const handleSeed = async () => {
    setLoading("seed");
    setMessage(null);
    try {
      const res = await fetch("http://localhost:8000/demo/seed", { method: "POST" });
      const data = await res.json();
      if (data.success) {
        setMessage({ type: "success", text: "Demo data seeded successfully!" });
        fetchStatus();
      } else {
        setMessage({ type: "error", text: data.error || "Failed to seed data" });
      }
    } catch (error) {
      setMessage({ type: "error", text: "Failed to connect to server" });
    }
    setLoading(null);
  };

  const handleTriggerFinetune = async (domain: string) => {
    setLoading(`trigger-${domain}`);
    setMessage(null);
    try {
      const res = await fetch(`http://localhost:8000/demo/trigger-finetune/${domain}`, {
        method: "POST",
      });
      const data = await res.json();
      if (data.success) {
        const msg = data.fine_tuning_triggered
          ? `🚀 Fine-tuning triggered for ${domain}!`
          : `Added learning pairs: ${data.pairs_count}/20`;
        setMessage({ type: "success", text: msg });
        fetchStatus();
      } else {
        setMessage({ type: "error", text: data.error || "Failed to trigger" });
      }
    } catch (error) {
      setMessage({ type: "error", text: "Failed to connect to server" });
    }
    setLoading(null);
  };

  const handleReset = async () => {
    setLoading("reset");
    setMessage(null);
    try {
      const res = await fetch("http://localhost:8000/demo/reset", { method: "POST" });
      const data = await res.json();
      if (data.success) {
        setMessage({ type: "success", text: "Demo data reset!" });
        fetchStatus();
      } else {
        setMessage({ type: "error", text: data.error || "Failed to reset" });
      }
    } catch (error) {
      setMessage({ type: "error", text: "Failed to connect to server" });
    }
    setLoading(null);
  };

  const domainLabels: Record<string, { name: string; icon: React.ReactNode; color: string }> = {
    "en.wikipedia.org": {
      name: "Wikipedia Specialist",
      icon: <Target className="h-4 w-4" />,
      color: "text-blue-400",
    },
    "news.ycombinator.com": {
      name: "Hacker News Aggregator",
      icon: <Zap className="h-4 w-4" />,
      color: "text-orange-400",
    },
    "github.com": {
      name: "GitHub Analyzer",
      icon: <Sparkles className="h-4 w-4" />,
      color: "text-purple-400",
    },
  };

  return (
    <div className="fixed bottom-4 right-4 z-50">
      <motion.div
        initial={false}
        animate={{ width: isExpanded ? 380 : 140 }}
        className="overflow-hidden rounded-xl border border-zinc-700/50 bg-zinc-900/95 backdrop-blur-xl shadow-2xl"
      >
        {/* Header */}
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="flex w-full items-center justify-between px-4 py-3 text-left hover:bg-zinc-800/50 transition-colors"
        >
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-emerald-400" />
            <span className="font-mono text-sm font-medium text-zinc-200">Demo</span>
          </div>
          {isExpanded ? (
            <ChevronDown className="h-4 w-4 text-zinc-500" />
          ) : (
            <ChevronUp className="h-4 w-4 text-zinc-500" />
          )}
        </button>

        {/* Expanded Content */}
        <AnimatePresence>
          {isExpanded && (
            <motion.div
              initial={{ height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              className="border-t border-zinc-800"
            >
              <div className="p-4 space-y-4">
                {/* Status Message */}
                {message && (
                  <div
                    className={`flex items-center gap-2 p-2 rounded-lg text-xs ${
                      message.type === "success"
                        ? "bg-emerald-500/10 text-emerald-400"
                        : "bg-red-500/10 text-red-400"
                    }`}
                  >
                    {message.type === "success" ? (
                      <Check className="h-3 w-3" />
                    ) : (
                      <AlertCircle className="h-3 w-3" />
                    )}
                    {message.text}
                  </div>
                )}

                {/* Domain Status */}
                {status && (
                  <div className="space-y-3">
                    {Object.entries(status.domains).map(([domain, domainStatus]) => {
                      const label = domainLabels[domain] || { name: domain, icon: null, color: "text-zinc-400" };
                      return (
                        <div key={domain} className="space-y-1.5">
                          <div className="flex items-center justify-between">
                            <div className={`flex items-center gap-1.5 ${label.color}`}>
                              {label.icon}
                              <span className="font-mono text-xs">{label.name}</span>
                            </div>
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-xs text-zinc-500">
                                {domainStatus.pairs_count}/{domainStatus.target}
                              </span>
                              {domainStatus.has_specialist ? (
                                <span className="text-xs text-emerald-400">✓ Ready</span>
                              ) : domainStatus.training_in_progress ? (
                                <span className="text-xs text-amber-400 flex items-center gap-1">
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                  Training
                                </span>
                              ) : null}
                            </div>
                          </div>
                          
                          {/* Progress Bar */}
                          <div className="h-1.5 w-full rounded-full bg-zinc-800">
                            <motion.div
                              initial={{ width: 0 }}
                              animate={{ width: `${domainStatus.progress_percent}%` }}
                              className={`h-full rounded-full ${
                                domainStatus.has_specialist
                                  ? "bg-emerald-500"
                                  : domainStatus.training_in_progress
                                  ? "bg-amber-500 animate-pulse"
                                  : domainStatus.ready_for_finetune
                                  ? "bg-cyan-500"
                                  : "bg-zinc-600"
                              }`}
                            />
                          </div>

                          {/* Trigger Button */}
                          {!domainStatus.has_specialist && !domainStatus.training_in_progress && domainStatus.pairs_count > 0 && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => handleTriggerFinetune(domain)}
                              disabled={loading !== null}
                              className="w-full h-7 text-xs border-zinc-700 hover:bg-zinc-800"
                            >
                              {loading === `trigger-${domain}` ? (
                                <Loader2 className="h-3 w-3 animate-spin mr-1" />
                              ) : (
                                <Rocket className="h-3 w-3 mr-1" />
                              )}
                              {domainStatus.ready_for_finetune
                                ? "Trigger Fine-tune"
                                : `Add ${20 - domainStatus.pairs_count} pairs & Fine-tune`}
                            </Button>
                          )}
                          
                          {/* Training Status */}
                          {domainStatus.training_in_progress && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={async () => {
                                setLoading(`sync-${domain}`);
                                await syncTrainingStatus();
                                setLoading(null);
                              }}
                              disabled={loading !== null}
                              className="w-full h-7 text-xs border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
                            >
                              {loading === `sync-${domain}` ? (
                                <Loader2 className="h-3 w-3 animate-spin mr-1" />
                              ) : (
                                <RefreshCw className="h-3 w-3 mr-1" />
                              )}
                              Check if ready...
                            </Button>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Action Buttons */}
                <div className="flex gap-2 pt-2 border-t border-zinc-800">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={handleSeed}
                    disabled={loading !== null}
                    className="flex-1 h-8 text-xs border-zinc-700 hover:bg-zinc-800"
                  >
                    {loading === "seed" ? (
                      <Loader2 className="h-3 w-3 animate-spin mr-1" />
                    ) : (
                      <Database className="h-3 w-3 mr-1" />
                    )}
                    Seed Data
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={handleReset}
                    disabled={loading !== null}
                    className="flex-1 h-8 text-xs border-zinc-700 hover:bg-zinc-800"
                  >
                    {loading === "reset" ? (
                      <Loader2 className="h-3 w-3 animate-spin mr-1" />
                    ) : (
                      <RefreshCw className="h-3 w-3 mr-1" />
                    )}
                    Reset
                  </Button>
                </div>

                {/* Summary */}
                {status && (
                  <div className="text-center text-xs text-zinc-500 font-mono">
                    {status.total_pairs} total pairs • {status.specialists_ready} specialists ready
                  </div>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>
    </div>
  );
}
