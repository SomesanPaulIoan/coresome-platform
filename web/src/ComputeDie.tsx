/** Exploded axonometric view. Reuse the same engraved tile across the die. */
export function ComputeDie() {
  const range = (n: number) => Array.from({ length: n }, (_, i) => i);
  return (
    <svg className="die" viewBox="0 0 640 490" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="wafer" x2="1" y2="1">
          <stop stopColor="#757584" />
          <stop offset=".26" stopColor="#272733" />
          <stop offset=".58" stopColor="#41414f" />
          <stop offset="1" stopColor="#181820" />
        </linearGradient>
        <linearGradient id="edge">
          <stop stopColor="#393940" />
          <stop offset=".3" stopColor="#666674" />
          <stop offset=".499" stopColor="#272730" />
          <stop offset=".5" stopColor="#818090" />
          <stop offset=".51" stopColor="#46464e" />
          <stop offset="1" stopColor="#16161c" />
        </linearGradient>
        <linearGradient id="silicon" x2=".8" y2="1">
          <stop stopColor="#e4dcff" />
          <stop offset=".32" stopColor="#9485ff" />
          <stop offset=".59" stopColor="#6552dd" />
          <stop offset="1" stopColor="#242041" />
        </linearGradient>
        <pattern
          id="cells"
          width="36"
          height="36"
          patternUnits="userSpaceOnUse"
        >
          <rect
            x="1"
            y="1"
            width="33"
            height="33"
            rx="1"
            fill="#141327"
            stroke="#c9bbff"
            strokeOpacity=".7"
          />
          {range(7).map((i) => (
            <path
              key={i}
              d={`M5 ${5 + 4 * i}h10m3 0h8`}
              stroke="#b1a3ff"
              strokeWidth="2"
            />
          ))}
          <path d="M29 4v26" stroke="#7067c0" strokeWidth="3" />
        </pattern>
        <pattern
          id="contacts"
          width="7"
          height="7"
          patternUnits="userSpaceOnUse"
        >
          <circle cx="3" cy="3" r="1.45" fill="#aeafbd" />
        </pattern>
        <g id="substrate">
          <path
            d="M-238 0v15L0 139 238 15V0"
            fill="url(#edge)"
            stroke="#868493"
          />
          <path
            d="M-238 0 0-124 238 0 0 124Z"
            fill="url(#wafer)"
            stroke="#afafbe"
          />
          <path d="M-238 8 0 132 238 8" stroke="#0f0f15" strokeWidth="3" />
          <path d="M-238 11 0 135 238 11" stroke="#9e9daf" strokeWidth=".7" />
        </g>
        <g id="pins">
          {range(22).map((i) => (
            <path
              key={i}
              d={`M${i * 6} 0v26`}
              stroke="#b3a5ff"
              strokeWidth="1.3"
            />
          ))}
        </g>
      </defs>
      <g transform="translate(331 292)">
        <g stroke="currentColor" opacity=".21" strokeWidth=".7">
          {range(13).map((i) => (
            <path
              key={i}
              d={`M-380 ${(i - 6) * 42 - 198}l760 396 M-380 ${(i - 6) * 42 + 198}l760-396`}
            />
          ))}
        </g>
        {[-1, 1].map((side) => (
          <g key={side} transform={`scale(${side} 1)`}>
            {range(12).map((i) => (
              <path
                key={i}
                d={`M120 ${i * 8 - 38}l120-62h${20 + i * 6}l110-57`}
                stroke="var(--accent-bright)"
                strokeOpacity=".48"
                strokeWidth=".9"
              />
            ))}
            <path
              d="M238 -211V57M180 -220V69"
              stroke="currentColor"
              strokeDasharray="3 5"
              opacity=".5"
            />
            <path
              d="M232-184h12m-6-6v12M268 54h12m-6-6v12"
              stroke="currentColor"
            />
          </g>
        ))}
        <use href="#substrate" y="26" />
        <use href="#substrate" y="4" />
        <use href="#substrate" y="-18" />
        <g transform="matrix(.86 .448 -.86 .448 0 -18)">
          <rect
            x="-131"
            y="-131"
            width="262"
            height="262"
            fill="url(#contacts)"
          />
          {[0, 90, 180, 270].map((a) => (
            <g key={a} transform={`rotate(${a})`}>
              {range(4).map((i) => (
                <rect
                  key={i}
                  x={-94 + i * 48}
                  y="-127"
                  width="43"
                  height="22"
                  rx="2"
                  fill="#1e1e27"
                  stroke="#93939c"
                />
              ))}
            </g>
          ))}
        </g>
        <g transform="translate(0 -61)">
          <use href="#pins" transform="translate(-152 0) skewY(27.5)" />
          <use href="#pins" transform="translate(25 66) skewY(-27.5)" />
          <path d="M-183 0v12L0 107 183 12V0" fill="#50448e" stroke="#a398ff" />
          <path d="M-183 7 0 102 183 7" stroke="#d1bcff" strokeWidth="3" />
          <g transform="matrix(.846 .44 -.846 .44 0 0)">
            <rect
              x="-108"
              y="-108"
              width="216"
              height="216"
              fill="url(#silicon)"
              stroke="#eeeaff"
              strokeWidth="2"
            />
            <rect
              x="-108"
              y="-108"
              width="216"
              height="216"
              fill="url(#cells)"
              opacity=".74"
            />
          </g>
        </g>
        <g transform="translate(0 -129)">
          <path
            d="M-141 0v15L0 88 141 15V0"
            fill="url(#edge)"
            stroke="#b2aec3"
          />
          <path
            d="M-141 0 0-73 141 0 0 73Z"
            fill="url(#wafer)"
            stroke="#dbd8ee"
            strokeWidth="1.5"
          />
          <g transform="matrix(.88 .457 -.88 .457 0 0)" stroke="#eeedff">
            <rect
              x="-74"
              y="-74"
              width="148"
              height="148"
              strokeOpacity=".45"
            />
            {[
              [-29, -29],
              [3, 3],
              [-29, 3],
            ].map(([x, y], i) => (
              <rect
                key={i}
                x={x}
                y={y}
                width="26"
                height="26"
                rx="5"
                strokeWidth="4"
                opacity={i === 2 ? 0.5 : 1}
              />
            ))}
          </g>
        </g>
      </g>
    </svg>
  );
}
