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
  // Orthographic sphere with a tilted coordinate grid and projected signal paths.
  const r = 129;
  const project = (lon: number, lat: number) => {
    const x = r * Math.cos(lat) * Math.sin(lon),
      y = r * Math.sin(lat);
    return [x * 0.94 + y * 0.342, y * 0.94 - x * 0.342];
  };
  const routes = [
    [0.1, 0.38, 1.3, -0.18],
    [-0.96, -0.47, 0.1, 0.38],
    [-0.96, -0.47, 0.77, -0.66],
    [-1.22, 0.28, 0.1, 0.38],
    [0.77, -0.66, 1.3, -0.18],
    [-0.42, 0.82, 0.1, 0.38],
    [0.77, -0.66, 0.1, 0.38],
    [-0.96, -0.47, -1.22, 0.28],
  ];
  return (
    <svg
      className="waves"
      viewBox="0 0 650 258"
      aria-hidden="true"
      preserveAspectRatio="xMidYMid slice"
    >
      <defs>
        <radialGradient id="atmosphere" cx=".33" cy=".38" r=".7">
          <stop stopColor="#164795" stopOpacity=".36" />
          <stop offset=".84" stopColor="#1168bb" stopOpacity=".45" />
          <stop offset="1" stopColor="#54dbff" stopOpacity=".75" />
        </radialGradient>
        <radialGradient id="pulse">
          <stop stopColor="#9ef8ff" />
          <stop offset="1" stopColor="#00dffc" stopOpacity="0" />
        </radialGradient>
        <pattern id="mesh" width="23" height="23" patternUnits="userSpaceOnUse">
          <path d="M23 0H0V23" stroke="#89cdff" fill="none" opacity=".16" />
          <path d="M0 3V0H3" stroke="#ace6ff" opacity=".56" fill="none" />
        </pattern>
      </defs>
      <rect width="650" height="258" fill="url(#mesh)" />
      <g transform="translate(393 143)">
        {[155, 186, 224].map((radius, i) => (
          <circle
            key={i}
            r={radius}
            stroke="#63cfff"
            strokeWidth=".75"
            strokeDasharray={i === 1 ? "1 4" : "none"}
            opacity=".4"
            fill="none"
          />
        ))}
        <circle r={r} fill="url(#atmosphere)" stroke="#6feaff" />
        <g stroke="#94e5ff" fill="none" strokeWidth=".56" opacity=".5">
          {seq(23).map((i) => (
            <polyline
              key={i}
              points={points(38, (t) =>
                project((i - 11) * 0.132, (t - 0.5) * Math.PI),
              )}
            />
          ))}
          {seq(19).map((i) => (
            <polyline
              key={i}
              points={points(40, (t) =>
                project((t - 0.5) * Math.PI, (i - 9) * 0.155),
              )}
            />
          ))}
        </g>
        {seq(58).map((i) => {
          const lat = (i - 29) * 0.05;
          const count = Math.round(74 * Math.cos(lat));
          const dots = seq(count)
            .map((j) => {
              const lon = (j / count - 0.5) * Math.PI;
              const f =
                Math.sin(7 * lon + Math.cos(4 * lat)) +
                Math.cos(8 * lat + 3 * lon) +
                0.56 * Math.sin(17 * lon + 8 * lat) +
                0.34 * Math.cos(31 * lat - 11 * lon);
              if (f < 0.05) return "";
              return (
                "M" +
                project(lon, lat)
                  .map((v) => v.toFixed(1))
                  .join(",") +
                "h.1"
              );
            })
            .join("");
          return (
            <path
              key={i}
              d={dots}
              stroke="#8aebff"
              opacity=".68"
              strokeWidth="2"
              strokeLinecap="round"
            />
          );
        })}
        <g fill="none" stroke="#6fdfff">
          <ellipse rx="242" ry="54" transform="rotate(-21)" opacity=".8" />
          <ellipse
            rx="299"
            ry="80"
            transform="rotate(15)"
            strokeDasharray="4 5"
            opacity=".44"
          />
        </g>
        {routes.map(([x, y, u, v], i) => {
          const [a, b] = project(x, y),
            [c, d] = project(u, v);
          return (
            <g key={i}>
              <path
                d={`M${a} ${b} Q${(a + c) / 2} ${Math.min(b, d) - 45} ${c} ${d}`}
                fill="none"
                stroke="#a1f9ff"
                opacity=".85"
              />
              <circle cx={a} cy={b} r="16" fill="url(#pulse)" />
              <circle cx={a} cy={b} r="3.4" fill="white" />
            </g>
          );
        })}
        <g stroke="#b4f6ff" opacity=".7" fill="none">
          <path d="M-86 -40L-162 -89H-228m319 117 66 38h69M-220 50h24m-12 -12v24M179 -70h22m-11 -11v22" />
          <circle cx="-208" cy="50" r="6" />
          <circle cx="190" cy="-70" r="6" />
        </g>
      </g>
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
