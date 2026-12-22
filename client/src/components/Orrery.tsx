const PLANETS = [
  { r: 20, size: 3, seconds: 4, colour: "#FFC633" },
  { r: 34, size: 4, seconds: 9, colour: "#FF7AB0" },
  { r: 50, size: 3.5, seconds: 15, colour: "#5FD4D0" },
];

/** A small turning solar system; it spins faster while the chart is being calculated. */
export function Orrery({ fast }: { fast: boolean }) {
  return (
    <svg viewBox="0 0 120 120" className="mx-auto h-32 w-32" aria-hidden="true">
      <circle cx="60" cy="60" r="7" fill="#E9C97F" />
      {PLANETS.map((p) => (
        <g key={p.r} className="orbit" style={{ animationDuration: `${fast ? p.seconds / 4 : p.seconds}s` }}>
          <circle cx="60" cy="60" r={p.r} fill="none" stroke="#9D8CFF" strokeOpacity="0.35" />
          <circle cx={60 + p.r} cy="60" r={p.size} fill={p.colour} />
        </g>
      ))}
    </svg>
  );
}
