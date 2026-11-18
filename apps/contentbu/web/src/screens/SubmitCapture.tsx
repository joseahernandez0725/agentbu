import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { useApi } from "../api/ApiContext";
import { CaptureSwitch } from "../components/CaptureSwitch";
import { ErrorState } from "../components/States";
import { useT } from "../i18n";
import { usePrivateCaptureConfig } from "../privateCapture/setup";
import { PrivateCapture } from "./PrivateCapture";

/** Private capture when the module is configured; otherwise the plain form below, with a line saying so. */
export function SubmitCapture() {
  const config = usePrivateCaptureConfig();
  return config ? <PrivateCapture config={config} /> : <PlainCapture />;
}

function PlainCapture() {
  const api = useApi();
  const t = useT();
  const navigate = useNavigate();
  const [content, setContent] = useState("");

  const submit = useMutation({
    mutationFn: (ownerOverride: boolean) => api.submitCapture(content, ownerOverride),
    onSuccess: (result) => {
      if (result.idea) {
        setContent("");
        navigate("/ideas");
      }
    },
  });

  const discarded =
    submit.data && submit.data.discarded_count !== undefined ? submit.data : null;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (content.trim()) submit.mutate(false);
  }

  return (
    <section aria-labelledby="capture-title">
      <h2 id="capture-title">{t.textCapture.title}</h2>
      <CaptureSwitch current="text" />
      <p className="muted">{t.privateCapture.off}</p>
      <form onSubmit={onSubmit}>
        <label htmlFor="capture-content">{t.textCapture.label}</label>
        <textarea
          id="capture-content"
          rows={8}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder={t.textCapture.placeholder}
        />
        <button type="submit" className="primary" disabled={submit.isPending || !content.trim()}>
          {submit.isPending ? t.textCapture.submitting : t.textCapture.submit}
        </button>
      </form>

      {discarded && (
        <div role="status" className="state">
          <p>{t.capture.discarded(discarded.discarded_count ?? 0)}</p>
          {discarded.override_available && (
            <button type="button" disabled={submit.isPending} onClick={() => submit.mutate(true)}>
              {t.capture.forMyBusiness}
            </button>
          )}
        </div>
      )}

      {submit.isError && (
        <ErrorState error={submit.error} onRetry={() => submit.mutate(false)} />
      )}
    </section>
  );
}
