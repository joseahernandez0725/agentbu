import { useMutation } from "@tanstack/react-query";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { useApi } from "../api/ApiContext";
import { ErrorState } from "../components/States";
import { CaptureSwitch } from "../components/CaptureSwitch";
import { downscaleToJpeg, PhotoReadError } from "../image";
import { useT } from "../i18n";

/** The photo screen: one photo and an optional note about the job, uploaded through the same pipeline as text. */
export function PhotoCapture() {
  const api = useApi();
  const t = useT();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [note, setNote] = useState("");
  // The downscaled JPEG and the note stay in memory so a retry or the owner override can resend them.
  const [prepared, setPrepared] = useState<Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const submit = useMutation({
    mutationFn: async (ownerOverride: boolean) => {
      if (!file) throw new Error("no photo");
      const blob = prepared ?? (await downscaleToJpeg(file));
      setPrepared(blob);
      return api.submitPhoto(blob, note.trim(), ownerOverride);
    },
    onSuccess: (result) => {
      if (result.idea) {
        setFile(null);
        setPrepared(null);
        setNote("");
        navigate("/ideas");
      }
    },
  });

  const discarded = submit.data && submit.data.discarded_count !== undefined ? submit.data : null;
  const unreadable = submit.error instanceof PhotoReadError;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (file) submit.mutate(false);
  }

  return (
    <section aria-labelledby="photo-title">
      <h2 id="photo-title">{t.photo.title}</h2>
      <CaptureSwitch current="photo" />
      <form onSubmit={onSubmit}>
        <label htmlFor="photo-file">{t.photo.choose}</label>
        <input
          id="photo-file"
          type="file"
          accept="image/*"
          onChange={(e) => {
            setFile(e.target.files?.[0] ?? null);
            setPrepared(null);
            submit.reset();
          }}
        />
        {previewUrl && <img className="photo-preview" src={previewUrl} alt={t.photo.previewAlt} />}
        <label htmlFor="photo-note">{t.photo.noteLabel}</label>
        <textarea
          id="photo-note"
          rows={3}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder={t.photo.notePlaceholder}
          aria-describedby="photo-note-hint"
        />
        <p id="photo-note-hint" className="muted">
          {t.photo.noteHint}
        </p>
        <button type="submit" className="primary" disabled={submit.isPending || !file}>
          {submit.isPending ? t.photo.submitting : t.photo.submit}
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
      {submit.isError &&
        (unreadable ? (
          <div role="alert" className="state error">
            <p>{t.photo.cannotRead}</p>
          </div>
        ) : (
          <ErrorState error={submit.error} onRetry={() => submit.mutate(false)} />
        ))}
    </section>
  );
}
