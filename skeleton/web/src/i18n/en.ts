/**
 * The English table: every owner-facing string of the screens added for the photo path.
 * Strings with values are functions, so placeholders cannot drift. The Spanish table (`es.ts`) must satisfy
 * the same type; it arrives with the Spanish UI task. The older screens still hold their English literals until
 * that task moves them here.
 */
export const en = {
  app: {
    loadingSetup: "Loading your app…",
    pageNotFound: "Page not found.",
  },
  capture: {
    switchLabel: "Capture type",
    switchPhoto: "Photo",
    switchText: "Text",
  },
  photo: {
    title: "Add a photo",
    choose: "Choose a photo",
    chosen: "Photo selected",
    previewAlt: "Preview of the photo you chose",
    noteLabel: "What was the job? (optional)",
    noteHint:
      "A few plain words help: what you did, and the part of the home. Leave it empty if you prefer.",
    notePlaceholder: "For example: new bathroom faucet and shut-off valve",
    submit: "Upload photo",
    submitting: "Uploading…",
    cannotRead:
      "This photo can't be read by your browser (some iPhone photos are saved in a format it can't open). Choose a different photo, or take a new one.",
    discarded: (count: number) => `${count} item(s) discarded as personal`,
    forMyBusiness: "It's for my business",
  },
  ideas: {
    photoAlt: "Photo of the job",
    postLanguages: "Post languages",
    thumbnailFor: (title: string) => `Photo for “${title}”`,
  },
  post: {
    photoAlt: "Photo of the job",
    downloadPhoto: "Download photo",
    textLabel: "Post text",
    languageTextLabel: (language: string) => `Post text (${language})`,
    editLanguage: (language: string) => `Edit ${language} text`,
    saveLanguage: (language: string) => `Save ${language} edit`,
    captionLength: (length: number, max: number, network: string) =>
      `Caption length: ${length} of ${max} characters on ${network}.`,
    captionShare: (language: string, length: number) => `${language}: ${length}`,
    differentNumbers:
      "The texts contain different numbers. Check that every language says the same thing.",
    claimPhotoAlt: "Photo this claim comes from",
  },
  settings: {
    languagesTitle: "Languages of new posts",
    languagesSelect: "Default languages",
    languagesHelp: "Used for every new post unless you choose others when you generate it.",
    saveLanguages: "Save as default",
    savingLanguages: "Saving…",
    languagesSaved: "Saved. New posts will use this choice.",
  },
  checks: {
    requiredLineMissing: (language: string, line: string) =>
      `The ${language} text is missing this line: “${line}”. Add it exactly as written.`,
    ruleDataError: (field: string) =>
      `A required line can't be built because the business data “${field}” is missing or invalid. Fix it in the business profile.`,
  },
  languageNames: {
    en: "English",
    es: "Spanish",
  } as Record<string, string>,
  languageChoice: {
    only: (language: string) => language,
    both: (first: string, second: string) => `${first} and ${second}`,
  },
};

export type Strings = typeof en;
