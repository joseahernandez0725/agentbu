import { languagesLabel, useT } from "../i18n";

/**
 * The options for the languages of a post: each language alone, then all of them in the pack's order and, for
 * two languages, in the other order too. Values are comma-joined codes ("en,es").
 */
export function languageOptions(languages: readonly string[]): string[][] {
  const options: string[][] = languages.map((code) => [code]);
  if (languages.length > 1) {
    options.push([...languages]);
    if (languages.length === 2) options.push([languages[1], languages[0]]);
  }
  return options;
}

/** One option key per list, so the select's value can be a plain string. */
export const encodeLanguages = (codes: readonly string[]): string => codes.join(",");
export const decodeLanguages = (value: string): string[] => (value ? value.split(",") : []);

/**
 * The preselected choice: the business's default when it is one of the options, else every language in order.
 */
export function initialLanguages(languages: readonly string[], defaults: readonly string[]): string[] {
  const wanted = encodeLanguages(defaults);
  const match = languageOptions(languages).find((o) => encodeLanguages(o) === wanted);
  return match ?? [...languages];
}

/** A select for the languages of a post. Render it only when the industry supports more than one. */
export function LanguageChoice({
  languages,
  value,
  onChange,
  disabled,
  label,
}: {
  languages: readonly string[];
  value: string[];
  onChange: (codes: string[]) => void;
  disabled?: boolean;
  label: string;
}) {
  const t = useT();
  return (
    <select
      aria-label={label}
      value={encodeLanguages(value)}
      disabled={disabled}
      onChange={(e) => onChange(decodeLanguages(e.target.value))}
    >
      {languageOptions(languages).map((codes) => (
        <option key={encodeLanguages(codes)} value={encodeLanguages(codes)}>
          {languagesLabel(t, codes)}
        </option>
      ))}
    </select>
  );
}
