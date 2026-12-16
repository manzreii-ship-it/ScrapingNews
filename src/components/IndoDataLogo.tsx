import React from "react";

interface IndoDataLogoProps {
  compact?: boolean;
}

export function IndoDataLogo({ compact = false }: IndoDataLogoProps) {
  if (compact) {
    return (
      <div className="inline-flex items-center gap-2.5 select-none">
        <svg
          width="34"
          height="34"
          viewBox="0 0 120 120"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="lensGradCompact" x1="25" y1="22" x2="88" y2="85" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stopColor="#0266D6" />
              <stop offset="100%" stopColor="#38BDF8" />
            </linearGradient>
          </defs>
          <path
            d="M16 58C16 32 36 14 62 15C50 18 30 33 24 58H16Z"
            fill="#D71920"
          />
          <circle cx="58" cy="54" r="30" stroke="url(#lensGradCompact)" strokeWidth="8.5" fill="#F0F8FF" />
          <path
            d="M36 47C39 45 43 49 45 53C42 54 38 51 36 47ZM46 57C50 56 54 57 57 59C54 61 49 60 46 57ZM55 47C59 45 64 46 65 51C62 54 57 53 55 47ZM67 48C70 47 72 50 71 54C68 54 66 52 67 48ZM73 53C77 51 82 54 84 58C80 59 75 57 73 53Z"
            fill="#0266D6"
          />
          <path
            d="M79 75L98 94"
            stroke="#0266D6"
            strokeWidth="11"
            strokeLinecap="round"
          />
        </svg>
        <div className="leading-none">
          <div className="text-base font-bold tracking-tight text-[#0B2A5B] font-display whitespace-nowrap">
            INDODATA
          </div>
          <div className="text-[10px] font-semibold tracking-[0.14em] text-[#0266D6] whitespace-nowrap">
            LIVE SEARCH
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center select-none">
      <svg
        width="104"
        height="104"
        viewBox="0 0 120 120"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="w-20 h-20 sm:w-24 sm:h-24"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="lensGradHero" x1="25" y1="22" x2="88" y2="85" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#0266D6" />
            <stop offset="100%" stopColor="#38BDF8" />
          </linearGradient>
          <linearGradient id="handleGradHero" x1="78" y1="74" x2="103" y2="99" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#0266D6" />
            <stop offset="100%" stopColor="#0E86F5" />
          </linearGradient>
        </defs>
        {/* Red & subtle white crescent framing top-left */}
        <path
          d="M17 61C15 33 36 12 65 15C50 18 32 32 25 59L17 61Z"
          fill="#D71920"
        />
        <path
          d="M20 66C20 43 35 23 59 19C43 26 30 43 27 65L20 66Z"
          fill="#F1F5F9"
        />
        {/* Lens ring */}
        <circle
          cx="58"
          cy="54"
          r="29"
          stroke="url(#lensGradHero)"
          strokeWidth="8"
          fill="#F8FBFF"
        />
        {/* Stylized Indonesian archipelago inside lens */}
        <path
          d="M35 46C38 44 43 49 46 53C43 55 38 51 35 46ZM47 57C51 56 56 57 59 59C55 61 50 60 47 57ZM60 59C63 59 66 59 68 60C66 61 62 61 60 59ZM55 46C59 44 65 45 66 50C63 54 57 53 55 46ZM67 48C71 46 74 49 72 54C69 54 67 51 67 48ZM74 52C78 51 83 53 85 58C80 59 76 57 74 52Z"
          fill="#0266D6"
        />
        {/* Handle */}
        <path
          d="M79 75L99 95"
          stroke="url(#handleGradHero)"
          strokeWidth="12"
          strokeLinecap="round"
        />
      </svg>

      <div className="mt-1 text-center leading-none">
        <div className="text-3xl sm:text-[42px] font-bold tracking-tight text-[#0B2A5B] font-display">
          INDODATA
        </div>
        <div className="mt-1 text-lg sm:text-[24px] font-semibold tracking-[0.06em] text-[#0266D6] font-display">
          LIVE SEARCH
        </div>
      </div>
    </div>
  );
}
