import type { CSSProperties } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router";
import { useAppSetup } from "./AppSetup";
import { useBusinesses } from "./BusinessProvider";
import { Brand } from "./components/Brand";
import { BusinessSwitcher } from "./components/BusinessSwitcher";
import { useT } from "./i18n";
import { IdeaBoard } from "./screens/IdeaBoard";
import { PhotoCapture } from "./screens/PhotoCapture";
import { Settings } from "./screens/Settings";
import { PostView } from "./screens/PostView";
import { SubmitCapture } from "./screens/SubmitCapture";
import { accentFor, THEMES } from "./theme/accent";
import { BRAND_IDS, BRANDS, brandFor, type BusinessBrand } from "./theme/brand";

/** `/` opens the first capture screen the industry offers: text stays here, photo redirects to its screen. */
function CaptureHome() {
  const { capture_inputs: inputs } = useAppSetup();
  const { viewOnly } = useBusinesses();
  // A view-only visitor cannot capture: land on the Idea board, which they can read.
  if (viewOnly) return <Navigate to="/ideas" replace />;
  return inputs[0] === "photo" ? <Navigate to="/capture/photo" replace /> : <SubmitCapture />;
}

/**
 * Mobile-first shell with the screens: capture (photo and/or text), Idea Board, Post View, Settings. The accent comes, in order,
 * from the business's brand (a build-time map by business id), the industry's theme, then the default green.
 */
export function App({
  brands = BRANDS,
  brandIds = BRAND_IDS,
}: {
  brands?: Record<string, BusinessBrand>;
  brandIds?: Record<string, string>;
} = {}) {
  const { capture_inputs: inputs, industry } = useAppSetup();
  const { pathname } = useLocation();
  const t = useT();
  const { viewOnly, currentId } = useBusinesses();
  const brand = brandFor(currentId, brandIds, brands);
  return (
    <div
      className="app"
      data-accent={brand ? "brand" : accentFor(industry, THEMES)}
      style={brand ? ({ "--accent": brand.accent } as CSSProperties) : undefined}
    >
      <header className="app-header">
        <Brand />
        <BusinessSwitcher />
      </header>
      <main>
        {viewOnly && (
          <p className="notice" role="note">
            {t.businesses.viewOnlyNotice}
          </p>
        )}
        <Routes>
          <Route path="/" element={<CaptureHome />} />
          {inputs.includes("photo") && <Route path="/capture/photo" element={<PhotoCapture />} />}
          {inputs.includes("text") && <Route path="/capture/text" element={<SubmitCapture />} />}
          <Route path="/ideas" element={<IdeaBoard />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/posts/:postId" element={<PostView />} />
          <Route path="*" element={<p className="state">{t.app.pageNotFound}</p>} />
        </Routes>
      </main>
      <nav aria-label={t.app.navLabel}>
        <NavLink to="/" end className={({ isActive }) => (isActive || pathname.startsWith("/capture/") ? "active" : "")}>
          {t.app.navCapture}
        </NavLink>
        <NavLink to="/ideas">{t.app.navIdeas}</NavLink>
        <NavLink to="/settings">{t.app.navSettings}</NavLink>
      </nav>
    </div>
  );
}
