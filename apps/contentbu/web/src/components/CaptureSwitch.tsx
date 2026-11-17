import { Link } from "react-router";
import { useAppSetup } from "../AppSetup";
import { useT } from "../i18n";

/** Links to the other capture screens the industry offers. Renders nothing when there is only one. */
export function CaptureSwitch({ current }: { current: "photo" | "text" }) {
  const { capture_inputs: inputs } = useAppSetup();
  const t = useT();
  const others = inputs.filter((input): input is "photo" | "text" => (input === "photo" || input === "text") && input !== current);
  if (inputs.length < 2 || others.length === 0) return null;
  return (
    <div className="capture-switch" role="group" aria-label={t.capture.switchLabel}>
      {others.map((input) => (
        <Link key={input} to={`/capture/${input}`}>
          {input === "photo" ? t.capture.switchPhoto : t.capture.switchText}
        </Link>
      ))}
    </div>
  );
}
