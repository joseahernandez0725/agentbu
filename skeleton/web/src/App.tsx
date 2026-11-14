import { NavLink, Route, Routes } from "react-router";
import { IdeaBoard } from "./screens/IdeaBoard";
import { Settings } from "./screens/Settings";
import { PostView } from "./screens/PostView";
import { SubmitCapture } from "./screens/SubmitCapture";

/** Mobile-first shell with the three screens: Submit Capture, Idea Board, Post View. */
export function App() {
  return (
    <div className="app">
      <header>
        <h1>ContentBu</h1>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<SubmitCapture />} />
          <Route path="/ideas" element={<IdeaBoard />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/posts/:postId" element={<PostView />} />
          <Route path="*" element={<p className="state">Page not found.</p>} />
        </Routes>
      </main>
      <nav aria-label="Main">
        <NavLink to="/" end>
          Capture
        </NavLink>
        <NavLink to="/ideas">Ideas</NavLink>
        <NavLink to="/settings">Settings</NavLink>
      </nav>
    </div>
  );
}
