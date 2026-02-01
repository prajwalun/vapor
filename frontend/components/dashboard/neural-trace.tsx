"use client";

import { 
  Terminal, 
  Pause, 
  Play, 
  Trash2, 
  Wifi, 
  WifiOff, 
  ExternalLink,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Lightbulb,
  Search,
  Cpu,
  Database,
  Rocket,
  GraduationCap,
  Settings,
  Zap,
  Brain,
  Activity,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { motion, AnimatePresence } from "framer-motion";
import { useState, useMemo, useEffect, useRef } from "react";
import { useTraceStream } from "@/hooks/use-api";
import type { TraceEvent, TraceEventType } from "@/types";

// ============================================================================
// Type Configuration - Professional Icon-Based Styling
// ============================================================================

const typeConfig: Record<TraceEventType, { 
  label: string; 
  className: string;
  icon: React.ComponentType<{ className?: string }>;
  bgClass: string;
}> = {
  student: { 
    label: "Operator", 
    className: "text-amber border-amber/30",
    bgClass: "bg-amber/10 backdrop-blur-sm",
    icon: GraduationCap,
  },
  teacher: { 
    label: "Optimizer", 
    className: "text-cyan border-cyan/30",
    bgClass: "bg-cyan/10 backdrop-blur-sm",
    icon: Brain,
  },
  optimizer: { 
    label: "Optimizer", 
    className: "text-cyan border-cyan/30",
    bgClass: "bg-cyan/10 backdrop-blur-sm",
    icon: Sparkles,
  },
  system: { 
    label: "System", 
    className: "text-zinc-400 border-zinc-500/30",
    bgClass: "bg-zinc-800/50 backdrop-blur-sm",
    icon: Settings,
  },
  error: { 
    label: "Error", 
    className: "text-red-400 border-red-500/30",
    bgClass: "bg-red-500/10 backdrop-blur-sm",
    icon: XCircle,
  },
  success: { 
    label: "Success", 
    className: "text-emerald border-emerald/30",
    bgClass: "bg-emerald/10 backdrop-blur-sm",
    icon: CheckCircle2,
  },
  critique: { 
    label: "Analysis", 
    className: "text-red-300 border-red-500/40",
    bgClass: "bg-red-500/15 backdrop-blur-sm",
    icon: Search,
  },
  healing: { 
    label: "Optimization", 
    className: "text-cyan border-cyan/40",
    bgClass: "bg-cyan/15 backdrop-blur-sm",
    icon: Lightbulb,
  },
  router: { 
    label: "Router", 
    className: "text-purple-400 border-purple-400/40",
    bgClass: "bg-purple-500/15 backdrop-blur-sm",
    icon: Cpu,  // Specialist routing icon
  },
  optimization: { 
    label: "Optimization", 
    className: "text-blue-400 border-blue-400/40",
    bgClass: "bg-blue-500/15 backdrop-blur-sm",
    icon: Zap,  // Efficiency analysis icon
  },
};

// ============================================================================
// Event Classification Helpers
// ============================================================================

const isLessonEvent = (event: TraceEvent) => {
  return event.type === "healing" || 
    (event.metadata?.lesson_learned) ||
    event.message.toLowerCase().includes("lesson");
};

const isLearningPairEvent = (event: TraceEvent) => {
  return event.message.toLowerCase().includes("learning pair") ||
    event.message.toLowerCase().includes("golden pair") ||
    event.metadata?.pair_id;
};

const isFactorySummary = (event: TraceEvent) => {
  return event.message.toLowerCase().includes("factory updated") ||
    event.metadata?.pairs_added !== undefined;
};

const isTrainingEvent = (event: TraceEvent) => {
  return event.message.toLowerCase().includes("training threshold") ||
    event.metadata?.training_started;
};

const isRouterEvent = (event: TraceEvent) => {
  return event.type === "router" ||
    event.message.toLowerCase().includes("[router]") ||
    event.metadata?.is_specialist !== undefined ||
    event.metadata?.distillation_mode !== undefined;
};

const extractLesson = (message: string): string | null => {
  if (message.startsWith("HEALING:")) {
    return message.replace("HEALING:", "").trim();
  }
  return null;
};

const extractCritique = (message: string): string | null => {
  if (message.startsWith("CRITIQUE:")) {
    return message.replace("CRITIQUE:", "").trim();
  }
  return null;
};

// ============================================================================
// Animation Variants
// ============================================================================

const cardVariants = {
  initial: { opacity: 0, y: 20, scale: 0.95 },
  animate: { opacity: 1, y: 0, scale: 1 },
  exit: { opacity: 0, y: -10, scale: 0.95 },
};

const glowPulse = {
  initial: { boxShadow: "0 0 0 rgba(34, 211, 238, 0)" },
  animate: { 
    boxShadow: [
      "0 0 0 rgba(34, 211, 238, 0)",
      "0 0 20px rgba(34, 211, 238, 0.3)",
      "0 0 0 rgba(34, 211, 238, 0)",
    ],
  },
};

// ============================================================================
// Component
// ============================================================================

interface NeuralTraceProps {
  sessionId?: string;
}

export function NeuralTrace({ sessionId }: NeuralTraceProps) {
  const [isPaused, setIsPaused] = useState(false);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const [autoScroll, setAutoScroll] = useState(true);
  
  const { events, connected, error, clearEvents } = useTraceStream({
    sessionId,
    maxEvents: 100,
    paused: isPaused,
  });

  useEffect(() => {
    if (autoScroll && scrollContainerRef.current && events.length > 0) {
      scrollContainerRef.current.scrollTop = 0;
    }
  }, [events, autoScroll]);

  const formatTime = (timestamp: string | Date) => {
    const date = typeof timestamp === "string" ? new Date(timestamp) : timestamp;
    return date.toLocaleTimeString("en-US", {
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  };

  const openWeaveTrace = () => {
    const weaveUrl = `https://wandb.ai/pumeshnagalakshmi1-california-state-university-dominguez/vapor-factory/weave`;
    window.open(weaveUrl, "_blank");
  };

  const eventsList = useMemo(() => events, [events]);
  const learningPairCount = useMemo(() => {
    return eventsList.filter(isLearningPairEvent).length;
  }, [eventsList]);

  // ============================================================================
  // Render Event Cards
  // ============================================================================

  const renderEventCard = (event: TraceEvent) => {
    const config = typeConfig[event.type] || typeConfig.system;
    const IconComponent = config.icon;
    const critique = extractCritique(event.message);
    const healing = extractLesson(event.message);

    // CRITIQUE Card - Red, Professional
    if (event.type === "critique" && critique) {
      return (
        <div className="rounded-lg border border-red-500/30 bg-red-950/40 p-3 backdrop-blur-md">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded border border-red-500/40 bg-red-500/20 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-red-300">
              <Search className="h-3 w-3" />
              Neural Critique
            </span>
            <span className="font-mono text-[10px] text-zinc-500">
              {formatTime(event.timestamp)}
            </span>
          </div>
          <p className="mt-2 font-mono text-xs leading-relaxed text-red-200/90">
            {critique}
          </p>
          {event.metadata?.confidence && (
            <div className="mt-2 flex items-center gap-1.5 font-mono text-[10px] text-red-400/70">
              <Activity className="h-3 w-3" />
              Confidence: {(event.metadata.confidence * 100).toFixed(0)}%
            </div>
          )}
        </div>
      );
    }

    // HEALING Card - Cyan, With Subtle Glow
    if (event.type === "healing" && healing) {
      return (
        <motion.div 
          className="rounded-lg border border-cyan/30 bg-cyan-950/40 p-3 backdrop-blur-md"
          variants={glowPulse}
          initial="initial"
          animate="animate"
          transition={{ duration: 2, repeat: 2 }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded border border-cyan/40 bg-cyan/20 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-cyan">
              <Lightbulb className="h-3 w-3" />
              Lesson Learned
            </span>
            <span className="font-mono text-[10px] text-zinc-500">
              {formatTime(event.timestamp)}
            </span>
          </div>
          <p className="mt-2 font-mono text-xs font-medium leading-relaxed text-cyan/90">
            {healing}
          </p>
          {event.metadata?.action && (
            <div className="mt-2 flex items-center gap-1.5 rounded bg-cyan/10 px-2 py-1 font-mono text-[10px] text-cyan/70">
              <Zap className="h-3 w-3" />
              {event.metadata.action}
            </div>
          )}
        </motion.div>
      );
    }

    // Factory Summary Card - Emerald Gradient
    if (isFactorySummary(event)) {
      const pairsAdded = event.metadata?.pairs_added || 0;
      const totalPairs = event.metadata?.total_pairs || 0;
      const readyForTraining = event.metadata?.ready_for_training || 0;
      
      return (
        <motion.div 
          className="rounded-lg border border-emerald/30 bg-gradient-to-br from-emerald-950/50 to-zinc-900/50 p-3 backdrop-blur-md"
          initial={{ scale: 0.95 }}
          animate={{ scale: 1 }}
          transition={{ type: "spring", stiffness: 300, damping: 20 }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded border border-emerald/40 bg-emerald/20 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald">
              <Database className="h-3 w-3" />
              Factory Updated
            </span>
            <span className="font-mono text-[10px] text-zinc-500">
              {formatTime(event.timestamp)}
            </span>
          </div>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <div className="rounded border border-emerald/20 bg-emerald/10 px-2 py-1.5 text-center">
              <div className="font-mono text-lg font-bold text-emerald">+{pairsAdded}</div>
              <div className="font-mono text-[10px] text-emerald/60">Pairs Added</div>
            </div>
            <div className="rounded border border-zinc-700 bg-zinc-800/50 px-2 py-1.5 text-center">
              <div className="font-mono text-lg font-bold text-zinc-300">{totalPairs}</div>
              <div className="font-mono text-[10px] text-zinc-500">Total</div>
            </div>
          </div>
          <div className="mt-2 text-center">
            <span className="font-mono text-[10px] text-zinc-500">
              Ready: <span className="font-semibold text-zinc-300">{readyForTraining}/25</span>
            </span>
          </div>
        </motion.div>
      );
    }

    // Training Started Card - Amber Accent
    if (isTrainingEvent(event)) {
      return (
        <motion.div 
          className="rounded-lg border border-amber/30 bg-gradient-to-br from-amber-950/50 to-zinc-900/50 p-3 backdrop-blur-md"
          animate={{ 
            borderColor: ["rgba(245, 158, 11, 0.3)", "rgba(245, 158, 11, 0.5)", "rgba(245, 158, 11, 0.3)"]
          }}
          transition={{ duration: 1.5, repeat: Infinity }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded border border-amber/40 bg-amber/20 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber">
              <Rocket className="h-3 w-3" />
              Training Started
            </span>
            <span className="font-mono text-[10px] text-zinc-500">
              {formatTime(event.timestamp)}
            </span>
          </div>
          <p className="mt-2 font-mono text-xs font-medium leading-relaxed text-amber/90">
            {event.message}
          </p>
        </motion.div>
      );
    }

    // Router Decision Card - Purple Accent
    if (isRouterEvent(event)) {
      const isSpecialist = event.metadata?.is_specialist;
      const domain = event.metadata?.domain || "unknown";
      
      return (
        <motion.div 
          className={`rounded-lg border p-3 backdrop-blur-md ${
            isSpecialist 
              ? "border-purple-400/40 bg-gradient-to-br from-purple-950/50 to-zinc-900/50" 
              : "border-amber/30 bg-gradient-to-br from-amber-950/40 to-zinc-900/50"
          }`}
          initial={{ opacity: 0, x: -10 }}
          animate={{ opacity: 1, x: 0 }}
        >
          <div className="flex items-center justify-between gap-2">
            <span className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${
              isSpecialist 
                ? "border-purple-400/40 bg-purple-400/20 text-purple-400" 
                : "border-amber/40 bg-amber/20 text-amber"
            }`}>
              <Cpu className="h-3 w-3" />
              Router
            </span>
            <span className="font-mono text-[10px] text-zinc-500">
              {formatTime(event.timestamp)}
            </span>
          </div>
          <p className={`mt-2 font-mono text-xs font-medium leading-relaxed ${
            isSpecialist ? "text-purple-300/90" : "text-amber/90"
          }`}>
            {event.message}
          </p>
          {domain && (
            <div className="mt-2 flex items-center gap-2">
              <span className="font-mono text-[10px] text-zinc-500">Domain:</span>
              <span className={`rounded px-1.5 py-0.5 font-mono text-[10px] ${
                isSpecialist 
                  ? "bg-purple-400/10 text-purple-400" 
                  : "bg-amber/10 text-amber"
              }`}>
                {domain}
              </span>
              {isSpecialist ? (
                <span className="rounded bg-purple-400/10 px-1.5 py-0.5 font-mono text-[9px] text-purple-400">
                  SPECIALIST
                </span>
              ) : (
                <span className="rounded bg-amber/10 px-1.5 py-0.5 font-mono text-[9px] text-amber">
                  DISTILLATION
                </span>
              )}
            </div>
          )}
        </motion.div>
      );
    }

    // Learning Pair Card
    if (isLearningPairEvent(event)) {
      return (
        <div className="rounded-lg border border-emerald/30 bg-emerald-950/30 p-3 backdrop-blur-md">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded border border-emerald/40 bg-emerald/20 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald">
              <Cpu className="h-3 w-3" />
              Learning Pair
            </span>
            <span className="font-mono text-[10px] text-zinc-500">
              {formatTime(event.timestamp)}
            </span>
          </div>
          <p className="mt-2 font-mono text-xs leading-relaxed text-emerald/80">
            {event.message}
          </p>
        </div>
      );
    }

    // Standard Event Card - Glassmorphism
    return (
      <div className={`rounded-lg border ${config.className} ${config.bgClass} p-2.5`}>
        <div className="flex items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider ${config.className}`}
          >
            <IconComponent className="h-3 w-3" />
            {config.label}
          </span>
          <span className="font-mono text-[10px] text-zinc-500">
            {formatTime(event.timestamp)}
          </span>
        </div>
        <p className="mt-1.5 font-mono text-xs leading-relaxed text-zinc-300">
          {event.message}
        </p>
        {event.type === "student" && event.metadata?.action && (
          <div className="mt-1.5 flex items-center gap-1.5 rounded bg-amber/10 px-2 py-1 font-mono text-[10px] text-amber/70">
            <Zap className="h-3 w-3" />
            {event.metadata.action}
            {event.metadata.step && ` · Step ${event.metadata.step}`}
          </div>
        )}
      </div>
    );
  };

  // ============================================================================
  // Main Render
  // ============================================================================

  return (
    <aside className="flex h-full w-80 flex-col border-l border-zinc-800 bg-zinc-950/80 backdrop-blur-xl">
      {/* Header - Minimal */}
      <div className="flex items-center justify-between border-b border-zinc-800 p-4">
        <div className="flex items-center gap-2">
          <Terminal className="h-4 w-4 text-zinc-400" />
          <h2 className="font-mono text-sm font-medium text-zinc-300">Neural Trace</h2>
          {connected ? (
            <Wifi className="h-3 w-3 text-emerald" />
          ) : (
            <WifiOff className="h-3 w-3 text-zinc-600" />
          )}
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            className="h-7 w-7 p-0 text-zinc-500 hover:text-zinc-300"
            onClick={() => setIsPaused(!isPaused)}
            title={isPaused ? "Resume" : "Pause"}
          >
            {isPaused ? <Play className="h-3.5 w-3.5" /> : <Pause className="h-3.5 w-3.5" />}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="h-7 w-7 p-0 text-zinc-500 hover:text-zinc-300"
            onClick={clearEvents}
            title="Clear"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      {/* Session Bar */}
      {sessionId && (
        <div className="border-b border-zinc-800 bg-zinc-900/50 px-3 py-2">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] text-zinc-500">
              Session: <span className="text-zinc-400">{sessionId.slice(0, 12)}</span>
            </span>
            <Button
              variant="ghost"
              size="sm"
              className="h-5 gap-1 px-1.5 font-mono text-[10px] text-cyan hover:text-cyan"
              onClick={openWeaveTrace}
            >
              <ExternalLink className="h-3 w-3" />
              Weave
            </Button>
          </div>
        </div>
      )}

      {/* Error Banner */}
      {error && (
        <div className="flex items-center gap-2 border-b border-amber/30 bg-amber/10 px-3 py-2 font-mono text-[10px] text-amber">
          <AlertTriangle className="h-3 w-3" />
          {error}
        </div>
      )}

      {/* Event Feed */}
      <div 
        ref={scrollContainerRef}
        className="flex-1 overflow-y-auto p-3"
        onScroll={(e) => {
          const target = e.target as HTMLDivElement;
          setAutoScroll(target.scrollTop < 10);
        }}
      >
        {eventsList.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <Terminal className="h-6 w-6 text-zinc-700" />
            <p className="mt-2 font-mono text-xs text-zinc-600">
              {connected ? "Awaiting events..." : "No active session"}
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            <AnimatePresence mode="popLayout">
              {eventsList.map((event, index) => (
                <motion.div
                  key={`${event.id}-${event.timestamp}-${index}`}
                  variants={cardVariants}
                  initial="initial"
                  animate="animate"
                  exit="exit"
                  transition={{ duration: 0.2, ease: "easeOut" }}
                  className="overflow-hidden"
                >
                  {renderEventCard(event)}
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        )}
      </div>

      {/* Status Bar */}
      <div className="border-t border-zinc-800 p-3">
        <div className="flex items-center justify-between font-mono text-[10px]">
          <div className="flex items-center gap-3">
            <span className="text-zinc-600">
              {eventsList.length} {eventsList.length === 1 ? "entry" : "entries"}
            </span>
            {learningPairCount > 0 && (
              <span className="flex items-center gap-1 text-emerald">
                <Cpu className="h-3 w-3" />
                {learningPairCount}
              </span>
            )}
          </div>
          <span className={`flex items-center gap-1.5 ${isPaused ? "text-amber" : connected ? "text-emerald" : "text-zinc-600"}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${isPaused ? "bg-amber" : connected ? "animate-pulse bg-emerald" : "bg-zinc-600"}`} />
            {isPaused ? "Paused" : connected ? "Live" : "Offline"}
          </span>
        </div>
      </div>
    </aside>
  );
}
