import { useBusinesses } from "../BusinessProvider";
import { AddBusinessForm } from "../components/AddBusinessForm";
import { Brand } from "../components/Brand";
import { useT } from "../i18n";

/** What the app shows when no business is chosen and none is the default: add one by its token, or look at a demo. */
export function NoBusiness() {
  const t = useT();
  const { items, choose } = useBusinesses();
  const demos = items.filter((i) => i.demo);
  return (
    <div className="app">
      <header className="app-header">
        <Brand />
      </header>
      <main>
        <section aria-labelledby="no-business-title">
          <h2 id="no-business-title">{t.businesses.noBusinessTitle}</h2>
          <p>{t.businesses.noBusinessAbout}</p>
          <p className="muted">{t.businesses.noBusinessHelp}</p>
          <AddBusinessForm />
        </section>
        {demos.length > 0 && (
          <section aria-labelledby="demos-title">
            <h3 id="demos-title">{t.businesses.demosTitle}</h3>
            <p className="muted">{t.businesses.demosHelp}</p>
            <ul className="list">
              {demos.map((d) => (
                <li key={d.id}>
                  <button type="button" className="secondary" onClick={() => choose(d.id)}>
                    {d.name}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
}
