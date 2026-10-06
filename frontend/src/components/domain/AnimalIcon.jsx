/**
 * Small side-profile animal silhouettes for the homepage category tiles.
 * Drawn inline (no icon library) and filled with currentColor, so they
 * follow the tile's text colour in light, dark and active states.
 */
const leg = (x, y, h, w = 3.5) => <rect key={x} x={x} y={y} width={w} height={h} rx={1.5} />;

const SHAPES = {
  COW: (
    <>
      <rect x="18" y="13" width="35" height="17" rx="6" />
      <path d="M13 13h9v13l-7-2z" />
      <rect x="4" y="11" width="12" height="15" rx="4" />
      <ellipse cx="3" cy="14" rx="3" ry="1.6" />
      <path d="M7 12l-2-5M14 12l2-5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" fill="none" />
      <ellipse cx="40" cy="31" rx="4" ry="2.5" />
      <path d="M53 15q4 7 2 16" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" fill="none" />
      {[leg(21, 27, 15), leg(27, 27, 15), leg(43, 27, 15), leg(48.5, 27, 15)]}
    </>
  ),
  BUFFALO: (
    <>
      <rect x="17" y="11" width="38" height="20" rx="9" />
      <path d="M12 16h9v14l-7-3z" />
      <rect x="3" y="17" width="13" height="14" rx="4.5" />
      <path d="M6 19q-5-9 7-10M13 18q4-6 9-5" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" fill="none" />
      <path d="M55 15q3 7 1 15" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" fill="none" />
      {[leg(20, 28, 14, 4.5), leg(27, 28, 14, 4.5), leg(43, 28, 14, 4.5), leg(49.5, 28, 14, 4.5)]}
    </>
  ),
  GOAT: (
    <>
      <rect x="20" y="18" width="29" height="13" rx="5.5" />
      <path d="M15 10h6l5 12-7 3z" />
      <rect x="8" y="6" width="11" height="9" rx="3.5" />
      <path d="M10 14h3.5l-1.5 6z" />
      <ellipse cx="20" cy="9" rx="3" ry="1.4" />
      <path d="M15 7q2-6 8-4" stroke="currentColor" strokeWidth="2" strokeLinecap="round" fill="none" />
      <path d="M48 20l4-5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" fill="none" />
      {[leg(22, 28, 15, 3), leg(27, 28, 15, 3), leg(41, 28, 15, 3), leg(45.5, 28, 15, 3)]}
    </>
  ),
  SHEEP: (
    <>
      <rect x="20" y="14" width="32" height="16" rx="8" />
      {[
        [24, 15], [31, 12], [38, 12], [45, 13], [51, 18], [51, 25], [44, 30], [36, 31], [28, 30], [22, 25],
      ].map(([cx, cy]) => (
        <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r="5" />
      ))}
      <ellipse cx="12" cy="19" rx="5" ry="6.5" />
      <ellipse cx="13" cy="13" rx="4" ry="1.6" transform="rotate(20 13 13)" />
      <path d="M15 17l7-1v8l-6 1z" />
      {[leg(25, 30, 13, 3), leg(30, 30, 13, 3), leg(42, 30, 13, 3), leg(47, 30, 13, 3)]}
    </>
  ),
  CAMEL: (
    <>
      <rect x="22" y="19" width="29" height="12" rx="5.5" />
      <path d="M27 21q9-20 18 0z" />
      <path d="M25 25q-9-3-10-15" stroke="currentColor" strokeWidth="5" strokeLinecap="round" fill="none" />
      <rect x="5" y="6" width="13" height="6.5" rx="3" />
      <ellipse cx="15" cy="5.5" rx="1.4" ry="2" />
      <path d="M51 22q3 4 1 10" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" fill="none" />
      {[leg(24.5, 29, 16, 3), leg(29.5, 29, 16, 3), leg(43, 29, 16, 3), leg(47.5, 29, 16, 3)]}
    </>
  ),
};

export default function AnimalIcon({ type, className = "" }) {
  const shape = SHAPES[type];
  if (!shape) return null;
  return (
    <svg viewBox="0 0 60 46" fill="currentColor" aria-hidden="true" className={className}>
      {shape}
    </svg>
  );
}
