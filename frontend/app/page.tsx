"use client";

import { useState, useEffect, useCallback } from "react";
import { DashboardHeader } from "@/components/dashboard/header";
import { SpecialistLab } from "@/components/dashboard/specialist-lab";
import { FactoryFloor } from "@/components/dashboard/factory-floor";
import { NeuralTrace } from "@/components/dashboard/neural-trace";
import { ROITicker } from "@/components/dashboard/roi-ticker";
import { DemoControls } from "@/components/dashboard/demo-controls";
import { Confetti, CelebrationBanner } from "@/components/ui/confetti";
import { useTraceStream } from "@/hooks/use-api";

export default function VaporDashboard() {
  const [activeSessionId, setActiveSessionId] = useState<string | undefined>();
  const [showCelebration, setShowCelebration] = useState(false);
  const [celebrationTitle, setCelebrationTitle] = useState("");
  const [celebrationSubtitle, setCelebrationSubtitle] = useState("");
  
  // Subscribe to global trace stream for graduation events
  const { events } = useTraceStream({
    sessionId: activeSessionId,
    maxEvents: 20,
    paused: false,
  });
  
  // Watch for graduation/training events
  useEffect(() => {
    const latestEvent = events[0];
    if (!latestEvent) return;
    
    const message = latestEvent.message.toLowerCase();
    
    // Trigger celebration on fine-tuning completion or graduation
    if (
      message.includes("training threshold") ||
      message.includes("fine-tuning started") ||
      message.includes("specialist graduated") ||
      latestEvent.metadata?.training_started
    ) {
      setCelebrationTitle("Specialist Graduated");
      setCelebrationSubtitle("Your fine-tuned model is now training");
      setShowCelebration(true);
    }
  }, [events]);
  
  const handleDismissCelebration = useCallback(() => {
    setShowCelebration(false);
  }, []);

  return (
    <div className="flex h-screen flex-col bg-zinc-950">
      {/* Confetti Animation */}
      <Confetti active={showCelebration} />
      
      {/* Celebration Banner */}
      <CelebrationBanner
        show={showCelebration}
        title={celebrationTitle}
        subtitle={celebrationSubtitle}
        onDismiss={handleDismissCelebration}
      />
      
      {/* Header */}
      <DashboardHeader />

      {/* Main Content - Three column layout */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left Sidebar - Specialist Lab */}
        <aside className="w-72 flex-shrink-0 overflow-y-auto border-r border-zinc-800 bg-zinc-900/30">
          <SpecialistLab />
        </aside>

        {/* Center - Factory Floor */}
        <main className="flex-1 overflow-hidden">
          <FactoryFloor onSessionStart={setActiveSessionId} />
        </main>

        {/* Right Sidebar - Neural Trace */}
        <aside className="w-80 flex-shrink-0 overflow-y-auto border-l border-zinc-800 bg-zinc-900/30">
          <NeuralTrace sessionId={activeSessionId} />
        </aside>
      </div>

      {/* Bottom Bar - ROI Ticker (synced with SSE) */}
      <ROITicker sessionId={activeSessionId} />
      
      {/* Demo Controls (floating panel) */}
      <DemoControls />
    </div>
  );
}
