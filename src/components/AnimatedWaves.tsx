import React from "react";

const BUBBLES = [
  { left: "8%", bottom: "18%", size: 10, dur: "7.5s", delay: "0s" },
  { left: "18%", bottom: "28%", size: 7, dur: "6.2s", delay: "1.4s" },
  { left: "31%", bottom: "14%", size: 12, dur: "8.4s", delay: "0.8s" },
  { left: "44%", bottom: "24%", size: 8, dur: "6.8s", delay: "2.3s" },
  { left: "58%", bottom: "16%", size: 11, dur: "7.9s", delay: "1.1s" },
  { left: "72%", bottom: "26%", size: 9, dur: "6.5s", delay: "2.9s" },
  { left: "85%", bottom: "15%", size: 13, dur: "8.8s", delay: "0.4s" },
  { left: "93%", bottom: "22%", size: 7, dur: "6.0s", delay: "1.9s" },
];

export function AnimatedWaves() {
  return (
    <div
      className="pointer-events-none fixed inset-x-0 bottom-0 h-[21vh] min-h-[120px] max-h-[240px] overflow-hidden z-0 select-none"
      aria-hidden="true"
    >
      {/* Translucent floating bubbles */}
      {BUBBLES.map((b, idx) => (
        <span
          key={idx}
          className="wave-bubble absolute rounded-full bg-sky-300/40 border border-white/60"
          style={
            {
              left: b.left,
              bottom: b.bottom,
              width: `${b.size}px`,
              height: `${b.size}px`,
              "--bubble-dur": b.dur,
              "--bubble-delay": b.delay,
            } as React.CSSProperties
          }
        />
      ))}

      {/* Layer 4: Backmost soft pale-blue wave */}
      <svg
        viewBox="0 0 1440 200"
        preserveAspectRatio="none"
        className="wave-layer-4 absolute bottom-0 left-0 h-full w-[200%]"
      >
        <defs>
          <linearGradient id="waveGrad4" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#93C5FD" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#DBEAFE" stopOpacity="0.45" />
          </linearGradient>
        </defs>
        <path
          d="M0,78 C180,28 360,124 540,78 C720,32 900,124 1080,78 C1260,32 1350,58 1440,78 L1440,200 L0,200 Z"
          fill="url(#waveGrad4)"
        />
      </svg>

      {/* Layer 3: Mid-back translucent sky wave */}
      <svg
        viewBox="0 0 1440 200"
        preserveAspectRatio="none"
        className="wave-layer-3 absolute bottom-0 left-0 h-[88%] w-[200%]"
      >
        <defs>
          <linearGradient id="waveGrad3" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#60A5FA" stopOpacity="0.24" />
            <stop offset="100%" stopColor="#BFDBFE" stopOpacity="0.5" />
          </linearGradient>
        </defs>
        <path
          d="M0,92 C200,138 400,38 620,88 C840,138 1040,42 1240,88 C1340,112 1395,102 1440,92 L1440,200 L0,200 Z"
          fill="url(#waveGrad3)"
        />
      </svg>

      {/* Layer 2: Soft white-tinted foam wave */}
      <svg
        viewBox="0 0 1440 200"
        preserveAspectRatio="none"
        className="wave-layer-2 absolute bottom-0 left-0 h-[72%] w-[200%]"
      >
        <defs>
          <linearGradient id="waveGrad2" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.52" />
            <stop offset="100%" stopColor="#93C5FD" stopOpacity="0.34" />
          </linearGradient>
        </defs>
        <path
          d="M0,84 C240,40 480,136 720,84 C960,32 1200,132 1440,84 L1440,200 L0,200 Z"
          fill="url(#waveGrad2)"
        />
      </svg>

      {/* Layer 1: Foreground light-blue gradient wave */}
      <svg
        viewBox="0 0 1440 200"
        preserveAspectRatio="none"
        className="wave-layer-1 absolute bottom-0 left-0 h-[56%] w-[200%]"
      >
        <defs>
          <linearGradient id="waveGrad1" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#60A5FA" stopOpacity="0.38" />
          </linearGradient>
        </defs>
        <path
          d="M0,96 C190,140 380,48 570,96 C760,144 950,48 1140,96 C1290,132 1365,112 1440,96 L1440,200 L0,200 Z"
          fill="url(#waveGrad1)"
        />
      </svg>
    </div>
  );
}
