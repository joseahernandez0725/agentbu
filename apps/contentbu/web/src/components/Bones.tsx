/**
 * The skeleton motifs (skeleton-theme spec). All are decorative: the text beside them says everything, so they are hidden from
 * screen readers, and they are drawn in `currentColor` so the stylesheet chooses their colour.
 */
const hidden = { "aria-hidden": true, focusable: false } as const;

/** The logo's spine with its four knobs and no bowls: the motif of empty and loading states. */
export function Spine({ pulse = false }: { pulse?: boolean }) {
  return (
    <svg {...hidden} className={pulse ? "spine pulse" : "spine"} viewBox="0 0 40 64" fill="currentColor">
      <rect x="12" y="8" width="16" height="48" rx="4" />
      <circle cx="13" cy="8" r="7" />
      <circle cx="27" cy="8" r="7" />
      <circle cx="13" cy="56" r="7" />
      <circle cx="27" cy="56" r="7" />
    </svg>
  );
}

/** A whole bone: a claim that stands on a source. */
export function Bone() {
  return (
    <svg {...hidden} className="bone-mark" viewBox="0 0 24 24" fill="currentColor">
      <rect x="6" y="9.5" width="12" height="5" rx="1.5" />
      <circle cx="5.5" cy="9" r="3" />
      <circle cx="5.5" cy="15" r="3" />
      <circle cx="18.5" cy="9" r="3" />
      <circle cx="18.5" cy="15" r="3" />
    </svg>
  );
}

/** The same bone broken in two: a claim with no usable source. */
export function BrokenBone() {
  return (
    <svg {...hidden} className="bone-mark broken" viewBox="0 0 24 24" fill="currentColor">
      <g transform="rotate(-12 7 12)">
        <rect x="5.5" y="9.5" width="5" height="5" rx="1" />
        <circle cx="5" cy="9" r="3" />
        <circle cx="5" cy="15" r="3" />
        <path d="M10 9.5 L11.5 11 L10.5 12.5 L11.5 14.5 L10 14.5 Z" />
      </g>
      <g transform="rotate(12 17 12)">
        <rect x="13.5" y="9.5" width="5" height="5" rx="1" />
        <circle cx="19" cy="9" r="3" />
        <circle cx="19" cy="15" r="3" />
        <path d="M14 9.5 L13 11.5 L14 13 L13 14.5 L14 14.5 Z" />
      </g>
    </svg>
  );
}
