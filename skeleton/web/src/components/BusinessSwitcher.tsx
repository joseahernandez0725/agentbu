import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useAppSetup } from "../AppSetup";
import { useBusinesses } from "../BusinessProvider";
import { useT } from "../i18n";

/**
 * The header's business name. Tapping it lists the businesses of this device and the public demos; choosing one makes it the
 * business shown. It closes on a choice, on Escape and on a tap outside.
 */
export function BusinessSwitcher() {
  const t = useT();
  const { business_name: loaded } = useAppSetup();
  const { currentId, items, viewOnly, choose } = useBusinesses();
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const onPointer = (e: PointerEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
    };
  }, [open]);

  if (currentId === null) return null;
  const name = loaded || items.find((i) => i.current)?.name || t.businesses.unnamed;
  return (
    <div className="switcher" ref={box}>
      <button
        type="button"
        className="secondary switcher-button"
        aria-expanded={open}
        aria-controls="switcher-list"
        aria-label={t.businesses.switcher(name)}
        onClick={() => setOpen((o) => !o)}
      >
        <span className="switcher-name">{name}</span>
        {viewOnly && <span className="badge">{t.businesses.viewOnly}</span>}
      </button>
      {open && (
        <ul id="switcher-list" className="switcher-list" aria-label={t.businesses.switcherList}>
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="secondary"
                aria-current={item.current ? "true" : undefined}
                onClick={() => {
                  setOpen(false);
                  choose(item.id);
                }}
              >
                <span className="switcher-name">{item.name || t.businesses.unnamed}</span>
                {item.demo && <span className="badge">{t.businesses.demoTag}</span>}
                {item.viewOnly && <span className="badge">{t.businesses.viewOnly}</span>}
              </button>
            </li>
          ))}
          <li>
            <Link to="/settings" className="button secondary" onClick={() => setOpen(false)}>
              {t.businesses.addBusiness}
            </Link>
          </li>
        </ul>
      )}
    </div>
  );
}
