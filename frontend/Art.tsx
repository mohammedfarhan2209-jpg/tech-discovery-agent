import { memo } from "react";

const tau = Math.PI * 2;
const seq = (n: number) => Array.from({ length: n }, (_, i) => i);
function points(n: number, at: (t: number) => number[]) {
  return seq(n + 1)
    .map((i) =>
      at(i / n)
        .map((x) => x.toFixed(2))
        .join(","),
    )
    .join(" ");
}

export const Waves = memo(function Waves() {
  return (
    <svg
      className="waves"
      viewBox="0 0 650 220"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="tide">
          <stop stopColor="#518aff" stopOpacity="0" />
          <stop offset=".38" stopColor="#306aff" />
          <stop offset=".74" stopColor="#6edfff" />
          <stop offset="1" stopColor="#688aff" />
        </linearGradient>
        <pattern
          id="ticks"
          width="21"
          height="21"
          patternUnits="userSpaceOnUse"
        >
          <circle cx="1" cy="1" r=".85" fill="#98cfff" opacity=".27" />
        </pattern>
      </defs>
      <rect width="650" height="220" fill="url(#ticks)" />
      {seq(64).map((i) => {
        const v = i / 63;
        return (
          <polyline
            key={i}
            fill="none"
            stroke="url(#tide)"
            strokeWidth=".92"
            opacity={0.32 + v * 0.48}
            points={points(130, (t) => [
              650 * t,
              152 +
                v * 83 -
                42 * Math.cos(9 * t - 2 * v) -
                113 * Math.exp(-Math.pow((t - 0.82 + 0.18 * v) / 0.17, 2)) +
                19 * Math.sin(13 * t + 5 * v),
            ])}
          />
        );
      })}
    </svg>
  );
});

const palettes = [
  ["#dbebff", "#eef4ff", "#134bcb"],
  ["#e8e0ff", "#f3eeff", "#693fc4"],
  ["#d3f2ed", "#ecfaf8", "#007d79"],
  ["#ffe3d1", "#fff4e9", "#b95025"],
  ["#dce2ff", "#f1f3ff", "#404fc6"],
];
// Closed parametric curves give each paper a stable, decorative wireframe.
export const Cover = memo(function Cover({ id }: { id: number }) {
  const variant = id % 5;
  const [a, b, ink] = palettes[variant];
  return (
    <svg
      className="cover"
      aria-hidden="true"
      viewBox="0 0 400 150"
      preserveAspectRatio="xMidYMid slice"
    >
      <defs>
        <linearGradient id={"wash" + id} x2="1" y2="1">
          <stop stopColor={b} />
          <stop offset="1" stopColor={a} />
        </linearGradient>
        <pattern
          id={"dots" + id}
          width="13"
          height="13"
          patternUnits="userSpaceOnUse"
        >
          <circle r=".75" cx="1" cy="1" fill={ink} opacity=".18" />
        </pattern>
      </defs>
      <rect width="400" height="150" fill={"url(#wash" + id + ")"} />
      <rect width="400" height="150" fill={"url(#dots" + id + ")"} />
      <g
        stroke={ink}
        strokeWidth=".9"
        fill="none"
        strokeLinejoin="round"
        transform={`translate(200 75) scale(.90 .84) rotate(${id % 2 === 0 ? -16 : 16})`}
      >
        {seq(66).map((i) => {
          const p = (tau * i) / 66;
          return (
            <polygon
              key={i}
              opacity=".66"
              points={points(88, (t) => {
                const u = tau * t;
                switch (variant) {
                  case 0:
                    return [
                      94 * Math.cos(p) + 36 * Math.cos(u) * Math.cos(p),
                      33 * Math.sin(p) +
                        32 * Math.sin(u) +
                        14 * Math.cos(u) * Math.sin(p) +
                        18 * Math.sin(3 * p),
                    ];
                  case 1:
                    return [
                      93 * Math.cos(u) + 22 * Math.sin(p + 3 * u),
                      45 * Math.sin(2 * u) + 20 * Math.cos(p + u),
                    ];
                  case 2:
                    return [
                      (76 + 25 * Math.cos(3 * p) + 30 * Math.cos(u)) *
                        Math.cos(p),
                      (40 + 16 * Math.cos(3 * p) + 18 * Math.cos(u)) *
                        Math.sin(p) +
                        26 * Math.sin(u),
                    ];
                  case 3:
                    return [
                      87 * Math.cos(u) + 24 * Math.cos(p + u),
                      37 * Math.sin(u) + 31 * Math.sin(p + 2 * u),
                    ];
                  default:
                    return [
                      70 * Math.cos(u) + 48 * Math.cos(p),
                      43 * Math.sin(u) + 27 * Math.sin(p + 2 * u),
                    ];
                }
              })}
            />
          );
        })}
      </g>
    </svg>
  );
});
