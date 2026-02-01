"use client";

import { useState, useCallback, useMemo, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Sparkles,
  Link,
  Target,
  Loader2,
  MonitorPlay,
  Maximize2,
  AlertCircle,
  ExternalLink,
  X,
  Brain,
  RefreshCw,
  Zap,
} from "lucide-react";
import { motion, AnimatePresence } from "framer-motion";
import { useDistill, useTraceStream } from "@/hooks/use-api";
import type { TraceEvent } from "@/types";

interface FactoryFloorProps {
  onSessionStart?: (sessionId: string) => void;
}

// Ghost status types for different agent states
type GhostStatus = "idle" | "thinking" | "acting" | "healing" | "success" | "error" | "retrying";

function getGhostStatus(event: TraceEvent | undefined): GhostStatus {
  if (!event) return "idle";
  
  const message = event.message.toLowerCase();
  
  if (event.type === "success") return "success";
  if (event.type === "error") return "error";
  if (event.type === "healing" || event.type === "critique") return "healing";
  if (message.includes("thinking") || message.includes("analyzing")) return "thinking";
  if (message.includes("retry") || message.includes("attempt")) return "retrying";
  if (message.includes("executing") || message.includes("click") || message.includes("type")) return "acting";
  
  return "thinking";
}

function getGhostConfig(status: GhostStatus) {
  switch (status) {
    case "thinking":
      return { icon: Brain, color: "text-amber", bg: "bg-amber/20", label: "Thinking..." };
    case "acting":
      return { icon: Zap, color: "text-cyan", bg: "bg-cyan/20", label: "Acting..." };
    case "healing":
      return { icon: Sparkles, color: "text-purple-400", bg: "bg-purple-400/20", label: "Optimizing..." };
    case "success":
      return { icon: Sparkles, color: "text-emerald", bg: "bg-emerald/20", label: "Success!" };
    case "error":
      return { icon: AlertCircle, color: "text-red-400", bg: "bg-red-400/20", label: "Error" };
    case "retrying":
      return { icon: RefreshCw, color: "text-amber", bg: "bg-amber/20", label: "Retrying..." };
    default:
      return { icon: Brain, color: "text-muted-foreground", bg: "bg-secondary", label: "Ready" };
  }
}

// Model options for the selector
const MODEL_OPTIONS = [
  { id: "gpt-4o-mini", label: "Operator", description: "Fast & cheap (gpt-4o-mini)" },
  { id: "gpt-4o", label: "Optimizer", description: "Smarter & faster (gpt-4o)" },
] as const;

export function FactoryFloor({ onSessionStart }: FactoryFloorProps) {
  const [sourceUrl, setSourceUrl] = useState("");
  const [automationGoal, setAutomationGoal] = useState("");
  const [selectedModel, setSelectedModel] = useState<string>("gpt-4o-mini");
  const [useSpecialist, setUseSpecialist] = useState(true);  // Toggle for specialist routing
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [debugUrl, setDebugUrl] = useState<string | null>(null);
  const [showGhost, setShowGhost] = useState(true);
  
  const { mutate: distill, loading: isDistilling, error, reset } = useDistill();
  
  // Subscribe to trace stream for Ghost Mode
  const { events } = useTraceStream({
    sessionId: sessionId || undefined,
    maxEvents: 10,
    paused: false,
  });
  
  // Get the most recent event for Ghost display
  const latestEvent = useMemo(() => events[0], [events]);
  const ghostStatus = useMemo(() => getGhostStatus(latestEvent), [latestEvent]);
  const ghostConfig = useMemo(() => getGhostConfig(ghostStatus), [ghostStatus]);

  const handleDistill = useCallback(async () => {
    if (!sourceUrl || !automationGoal) return;
    
    // Reset previous session
    setSessionId(null);
    setDebugUrl(null);
    
    // Auto-add https:// if missing
    let normalizedUrl = sourceUrl.trim();
    if (!normalizedUrl.startsWith('http://') && !normalizedUrl.startsWith('https://')) {
      normalizedUrl = 'https://' + normalizedUrl;
    }
    
    const result = await distill({
      url: normalizedUrl,
      goal: automationGoal,
      model: selectedModel,
      use_specialist: useSpecialist,
    });

    if (result?.status === "started" && result.session_id) {
      setSessionId(result.session_id);
      // Use the debug URL from the API response
      if (result.debug_url) {
        setDebugUrl(result.debug_url);
      }
      onSessionStart?.(result.session_id);
    }
  }, [sourceUrl, automationGoal, distill, onSessionStart]);

  const handleDismissError = useCallback(() => {
    reset();
  }, [reset]);

  const handleStopSession = useCallback(async () => {
    // Call backend to stop the session
    if (sessionId) {
      try {
        const { api } = await import('@/lib/api-client');
        await api.stop(sessionId);
        console.log('Session stop requested:', sessionId);
      } catch (error) {
        console.error('Failed to stop session:', error);
      }
    }
    
    // Clear frontend state
    setSessionId(null);
    setDebugUrl(null);
    reset();
  }, [sessionId, reset]);

  // Browserbase embed URL - use the debug URL from API, or construct fallback
  const browserbaseEmbedUrl = debugUrl || (sessionId
    ? `https://www.browserbase.com/sessions/${sessionId}/viewer`
    : null);

  const canDistill = sourceUrl.trim() && automationGoal.trim() && !isDistilling;

  return (
    <div className="flex h-full flex-col overflow-hidden bg-zinc-950">
      {/* Header Controls */}
      <div className="border-b border-zinc-800 bg-zinc-900/50 p-4 backdrop-blur-md">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end">
          {/* Source URL */}
          <div className="flex-1 space-y-1.5">
            <label className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-zinc-500">
              <Link className="h-3 w-3" />
              Source URL
            </label>
            <Input
              placeholder="https://example.com/target-page"
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              disabled={isDistilling}
              className="h-9 border-zinc-700 bg-zinc-800/50 font-mono text-sm text-zinc-200 placeholder:text-zinc-600 focus-visible:ring-emerald/50"
            />
          </div>

          {/* Automation Goal */}
          <div className="flex-1 space-y-1.5">
            <label className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-zinc-500">
              <Target className="h-3 w-3" />
              Automation Goal
            </label>
            <Input
              placeholder="Click the login button and enter credentials..."
              value={automationGoal}
              onChange={(e) => setAutomationGoal(e.target.value)}
              disabled={isDistilling}
              className="h-9 border-zinc-700 bg-zinc-800/50 font-mono text-sm text-zinc-200 placeholder:text-zinc-600 focus-visible:ring-emerald/50"
            />
          </div>

          {/* Model Selector */}
          <div className="space-y-1.5">
            <label className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-zinc-500">
              <Brain className="h-3 w-3" />
              Model
            </label>
            <div className="flex rounded-md border border-zinc-700 bg-zinc-800/50 p-0.5">
              {MODEL_OPTIONS.map((option) => (
                <button
                  key={option.id}
                  onClick={() => setSelectedModel(option.id)}
                  disabled={isDistilling}
                  className={`flex items-center gap-1.5 rounded px-3 py-1.5 font-mono text-xs transition-all ${
                    selectedModel === option.id
                      ? option.id === "gpt-4o"
                        ? "bg-cyan/20 text-cyan border border-cyan/30"
                        : "bg-amber/20 text-amber border border-amber/30"
                      : "text-zinc-500 hover:text-zinc-300"
                  }`}
                  title={option.description}
                >
                  {option.id === "gpt-4o" ? (
                    <Sparkles className="h-3 w-3" />
                  ) : (
                    <Zap className="h-3 w-3" />
                  )}
                  {option.label}
                </button>
              ))}
            </div>
          </div>

          {/* Action Buttons */}
          <div className="flex gap-2">
            {sessionId && (
              <Button
                variant="outline"
                onClick={handleStopSession}
                className="h-9 border-zinc-700 bg-zinc-800/50 font-mono text-xs text-zinc-300 hover:bg-zinc-700"
              >
                <X className="mr-1.5 h-3.5 w-3.5" />
                Stop
              </Button>
            )}
            <Button
              onClick={handleDistill}
              disabled={!canDistill}
              className="relative h-9 min-w-[160px] overflow-hidden border border-emerald/30 bg-emerald/20 font-mono text-xs font-medium text-emerald hover:bg-emerald/30 disabled:opacity-50"
            >
              {isDistilling ? (
                <span className="flex items-center gap-2">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Distilling
                </span>
              ) : (
                <span className="flex items-center gap-2">
                  <Sparkles className="h-3.5 w-3.5" />
                  Start Distillation
                </span>
              )}
              {/* Glow effect */}
              <span className="absolute inset-0 -z-10 bg-emerald blur-xl opacity-50" />
            </Button>
          </div>
        </div>
      </div>

      {/* Error Banner with Retry Messages */}
      {error && (
        <motion.div
          initial={{ opacity: 0, y: -10 }}
          animate={{ opacity: 1, y: 0 }}
          className="mx-4 mt-4 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3"
        >
          <div className="flex items-start gap-3">
            <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0 text-red-400" />
            <div className="flex-1">
              <p className="text-sm font-medium text-red-400">
                {error.includes("timeout") || error.includes("Timeout")
                  ? "Connection Timeout"
                  : error.includes("429") || error.includes("rate")
                  ? "Rate Limit Reached"
                  : error.includes("session") || error.includes("Session")
                  ? "Session Error"
                  : "Distillation Error"}
              </p>
              <p className="mt-1 text-xs text-red-400/80">
                {error.includes("timeout") || error.includes("Timeout")
                  ? "The browser session took too long to respond. Please try again."
                  : error.includes("429") || error.includes("rate")
                  ? "Too many requests. Please wait a moment before trying again."
                  : error.includes("session") || error.includes("Session")
                  ? "Browser session unavailable. This may be due to concurrent session limits on the free tier."
                  : error}
              </p>
              {(error.includes("timeout") || error.includes("429") || error.includes("session")) && (
                <div className="mt-2 flex items-center gap-2 text-xs text-amber">
                  <RefreshCw className="h-3 w-3" />
                  <span>Tip: Wait 30 seconds and try again</span>
                </div>
              )}
            </div>
            <Button
              variant="ghost"
              size="sm"
              className="h-6 px-2 text-red-400 hover:text-red-300"
              onClick={handleDismissError}
            >
              <X className="h-4 w-4" />
            </Button>
          </div>
        </motion.div>
      )}

      {/* The Viewport */}
      <div className="flex-1 overflow-hidden p-4">
        <div className="relative h-full rounded-lg border border-zinc-800 bg-zinc-900/30 backdrop-blur-xl">
          {/* Viewport Header */}
          <div className="absolute left-0 right-0 top-0 z-10 flex items-center justify-between border-b border-zinc-800 bg-zinc-900/80 px-4 py-2 backdrop-blur-md">
            <div className="flex items-center gap-2">
              <MonitorPlay className="h-3.5 w-3.5 text-zinc-500" />
              <span className="font-mono text-xs font-medium text-zinc-400">
                Live Execution
              </span>
              {sessionId && (
                <span className="rounded border border-emerald/30 bg-emerald/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald">
                  {sessionId.slice(0, 8)}
                </span>
              )}
            </div>
            <div className="flex items-center gap-1">
              {browserbaseEmbedUrl && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-6 px-1.5 text-zinc-500 hover:text-zinc-300"
                  onClick={() => window.open(browserbaseEmbedUrl, "_blank")}
                  title="Open in new tab"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                </Button>
              )}
              <Button 
                variant="ghost" 
                size="sm" 
                className="h-6 w-6 p-0 text-zinc-500 hover:text-zinc-300"
                title="Fullscreen"
              >
                <Maximize2 className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>

          {/* Browser Session / iFrame */}
          <div className="absolute inset-0 top-10 overflow-hidden">
            {browserbaseEmbedUrl ? (
              // Live Browserbase session iframe with Ghost overlay - FULL SIZE
              <div className="relative h-full w-full bg-black">
                {/* Iframe with fallback message underneath */}
                <div className="absolute inset-0 flex flex-col items-center justify-center bg-zinc-950 text-center">
                  <Loader2 className="h-8 w-8 animate-spin text-zinc-600 mb-3" />
                  <p className="font-mono text-xs text-zinc-500">Loading browser session...</p>
                  <p className="font-mono text-[10px] text-zinc-600 mt-1">If this takes too long:</p>
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-2 h-7 border-zinc-700 bg-zinc-800/50 font-mono text-[10px] text-zinc-400 hover:bg-zinc-700"
                    onClick={() => window.open(browserbaseEmbedUrl, "_blank")}
                  >
                    <ExternalLink className="mr-1.5 h-3 w-3" />
                    Open in New Tab
                  </Button>
                </div>
                <iframe
                  src={browserbaseEmbedUrl}
                  className="absolute inset-0 h-full w-full border-0 bg-black"
                  allow="clipboard-read; clipboard-write"
                  title="Browserbase Session"
                  style={{ zIndex: 1 }}
                />
                
                {/* Ghost Mode Overlay - Shows agent status on top of iframe */}
                <AnimatePresence>
                  {showGhost && latestEvent && (
                    <motion.div
                      initial={{ opacity: 0, y: -20 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, y: -20 }}
                      className="absolute left-4 top-4 z-20 max-w-sm"
                    >
                      <div className="rounded-lg border border-zinc-700 bg-zinc-900/95 p-3 shadow-xl backdrop-blur-md">
                        <div className="flex items-start gap-3">
                          {/* Status Icon */}
                          <div className="flex h-7 w-7 flex-shrink-0 items-center justify-center rounded border border-zinc-700 bg-zinc-800">
                            <ghostConfig.icon className={`h-3.5 w-3.5 ${ghostConfig.color} ${ghostStatus === "thinking" || ghostStatus === "retrying" ? "animate-pulse" : ""}`} />
                          </div>
                          
                          {/* Status Text */}
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center gap-2">
                              <span className={`font-mono text-[10px] font-semibold uppercase tracking-wider ${ghostConfig.color}`}>
                                {ghostConfig.label}
                              </span>
                              {ghostStatus === "healing" && (
                                <span className="rounded border border-purple-400/30 bg-purple-400/10 px-1 py-0.5 font-mono text-[9px] font-bold text-purple-400">
                                  OPTIMIZER
                                </span>
                              )}
                            </div>
                            <p className="mt-1 font-mono text-xs text-zinc-300 line-clamp-2">
                              {latestEvent.message.replace(/^(CRITIQUE|HEALING):\s*/i, "")}
                            </p>
                            {latestEvent.metadata?.action && (
                              <div className="mt-1.5 flex items-center gap-1.5">
                                <Zap className="h-3 w-3 text-cyan" />
                                <span className="font-mono text-[10px] text-cyan">
                                  {latestEvent.metadata.action}
                                  {latestEvent.metadata.step && ` · Step ${latestEvent.metadata.step}`}
                                </span>
                              </div>
                            )}
                          </div>
                          
                          {/* Close button */}
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-5 w-5 p-0 text-zinc-500 hover:text-zinc-300"
                            onClick={() => setShowGhost(false)}
                          >
                            <X className="h-3 w-3" />
                          </Button>
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
                
                {/* Toggle Ghost Mode button */}
                {!showGhost && (
                  <Button
                    variant="ghost"
                    size="sm"
                    className="absolute left-4 top-4 z-20 h-7 gap-1.5 border border-zinc-700 bg-zinc-800/80 font-mono text-[10px] text-zinc-400 hover:bg-zinc-700"
                    onClick={() => setShowGhost(true)}
                  >
                    <Brain className="h-3.5 w-3.5" />
                    Show Agent Status
                  </Button>
                )}
              </div>
            ) : (
              // Placeholder when no session - centered in full space
              <div className="flex h-full w-full items-center justify-center">
                <div className="rounded-lg border border-dashed border-border bg-background/30 p-8">
                  <div className="flex flex-col items-center justify-center gap-4 text-center">
                    {isDistilling ? (
                      <>
                        <div className="relative">
                          <div className="h-16 w-16 rounded-full border-2 border-emerald/30" />
                          <div className="absolute inset-0 h-16 w-16 animate-spin rounded-full border-2 border-transparent border-t-emerald" />
                          <Sparkles className="absolute left-1/2 top-1/2 h-6 w-6 -translate-x-1/2 -translate-y-1/2 text-emerald" />
                        </div>
                        <div>
                          <p className="font-medium text-foreground">Starting Distillation...</p>
                          <p className="mt-1 text-sm text-muted-foreground">
                            Initializing browser session
                          </p>
                        </div>
                      </>
                    ) : (
                      <>
                        <div className="rounded-full border border-border bg-secondary p-4">
                          <MonitorPlay className="h-8 w-8 text-muted-foreground" />
                        </div>
                        <div>
                          <p className="font-medium text-foreground">No Active Execution</p>
                          <p className="mt-1 text-sm text-muted-foreground">
                            Enter a source URL and goal to begin distillation
                          </p>
                        </div>
                      </>
                    )}
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Grid overlay effect */}
          <div
            className="pointer-events-none absolute inset-0 opacity-[0.015]"
            style={{
              backgroundImage: `linear-gradient(to right, currentColor 1px, transparent 1px),
                               linear-gradient(to bottom, currentColor 1px, transparent 1px)`,
              backgroundSize: "40px 40px",
            }}
          />
        </div>
      </div>
    </div>
  );
}
