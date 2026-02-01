"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";

interface ConfettiPiece {
  id: number;
  x: number;
  delay: number;
  color: string;
  size: number;
  rotation: number;
}

const COLORS = [
  "#10b981", // emerald
  "#22d3ee", // cyan
  "#f59e0b", // amber
  "#a855f7", // purple
  "#ec4899", // pink
  "#3b82f6", // blue
];

function generateConfetti(count: number): ConfettiPiece[] {
  return Array.from({ length: count }, (_, i) => ({
    id: i,
    x: Math.random() * 100,
    delay: Math.random() * 0.5,
    color: COLORS[Math.floor(Math.random() * COLORS.length)],
    size: Math.random() * 8 + 4,
    rotation: Math.random() * 360,
  }));
}

interface ConfettiProps {
  active: boolean;
  onComplete?: () => void;
}

export function Confetti({ active, onComplete }: ConfettiProps) {
  const [pieces, setPieces] = useState<ConfettiPiece[]>([]);
  
  useEffect(() => {
    if (active) {
      setPieces(generateConfetti(50));
      const timer = setTimeout(() => {
        setPieces([]);
        onComplete?.();
      }, 3000);
      return () => clearTimeout(timer);
    } else {
      setPieces([]);
    }
  }, [active, onComplete]);

  return (
    <AnimatePresence>
      {pieces.length > 0 && (
        <div className="pointer-events-none fixed inset-0 z-50 overflow-hidden">
          {pieces.map((piece) => (
            <motion.div
              key={piece.id}
              initial={{
                x: `${piece.x}vw`,
                y: -20,
                rotate: 0,
                opacity: 1,
              }}
              animate={{
                y: "110vh",
                rotate: piece.rotation + 720,
                opacity: [1, 1, 0],
              }}
              transition={{
                duration: 3,
                delay: piece.delay,
                ease: "easeOut",
              }}
              style={{
                position: "absolute",
                width: piece.size,
                height: piece.size,
                backgroundColor: piece.color,
                borderRadius: Math.random() > 0.5 ? "50%" : "2px",
              }}
            />
          ))}
        </div>
      )}
    </AnimatePresence>
  );
}

// Celebration banner component
interface CelebrationBannerProps {
  show: boolean;
  title: string;
  subtitle?: string;
  onDismiss?: () => void;
}

import { GraduationCap, CheckCircle2 } from "lucide-react";

export function CelebrationBanner({ show, title, subtitle, onDismiss }: CelebrationBannerProps) {
  return (
    <AnimatePresence>
      {show && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-40 flex items-center justify-center bg-zinc-950/90 backdrop-blur-md"
          onClick={onDismiss}
        >
          <motion.div
            initial={{ y: 50, scale: 0.95 }}
            animate={{ y: 0, scale: 1 }}
            exit={{ y: 20, scale: 0.95 }}
            className="relative rounded-xl border border-zinc-700 bg-zinc-900/95 p-8 text-center shadow-2xl backdrop-blur-xl"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Glow effect */}
            <div className="absolute inset-0 -z-10 rounded-xl bg-emerald/10 blur-3xl" />
            
            {/* Badge */}
            <motion.div
              animate={{ scale: [1, 1.05, 1] }}
              transition={{ duration: 1, repeat: 2 }}
              className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-xl border border-emerald/30 bg-emerald/10"
            >
              <GraduationCap className="h-8 w-8 text-emerald" />
            </motion.div>
            
            <h2 className="font-mono text-lg font-semibold text-zinc-200">
              {title.replace(/[^\w\s]/g, '')}
            </h2>
            {subtitle && (
              <p className="mt-2 font-mono text-sm text-zinc-500">{subtitle}</p>
            )}
            
            <div className="mt-4 flex items-center justify-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded border border-emerald/30 bg-emerald/10 px-3 py-1 font-mono text-xs font-semibold text-emerald">
                <CheckCircle2 className="h-3.5 w-3.5" />
                ELITE SPECIALIST
              </span>
            </div>
            
            <button
              onClick={onDismiss}
              className="mt-6 rounded-lg border border-zinc-700 bg-zinc-800 px-6 py-2 font-mono text-sm font-medium text-zinc-300 transition hover:bg-zinc-700"
            >
              Continue
            </button>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
