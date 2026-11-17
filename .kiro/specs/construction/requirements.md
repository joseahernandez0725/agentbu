> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Requirements Document

## Introduction

The **construction** spec builds the second industry app, `apps/construction/`, for the business **Master of the Fixes**
(bilingual general contractor, Bay Area; owner Andrés, iPhone, Spanish first). It is the second application the Skeleton
Crew category requires: same skeleton, visibly different product.

Where professional-services takes sources in and puts text out, construction takes **real job photos** in and puts
**bilingual (English + Spanish) photo posts** out, for Instagram and Facebook. The owner uploads a photo with an optional
note in the PWA. A vision model on Nebius describes it. The capture then goes through the same pipeline as every other
capture (classification, privacy boundary, idea). A post shows the photo, and can combine it with a research capture of
the same business (the heat pump photo plus the rebate the owner looked up, with its source).

The industry owns one hard rule, enforced by deterministic code: by default every construction post carries the
business's license line (California: `CSLB Lic. #<number>`; the CSLB's advertising guidelines require the license number
in all forms of advertising). The business supplies the number and the state, and may turn the line off (Requirement 8).

**Principle: ContentBu checks facts; the owner decides the policy of the business.** Three owner decisions follow from
it. The line is the owner's choice (Requirement 8). The business's public contact details are facts a post may use
(Requirement 13). The languages of a post are the owner's choice (Requirement 6).

**The skeleton stays industry-agnostic.** Everything construction needs is added as a generic capability that the
style pack opts into and that professional-services simply does not use: photo capture, per-language post texts joined
into one caption, business-supplied rule data, required lines, trade terms, and a style-pack setting for which capture
screen the app shows first. No file under
`skeleton/` names construction, CSLB, Instagram or Facebook.

Source: `docs/product-brief.md` §3 (users), §4.4 (content: photo posts) and §5 (skeleton vs. apps). Builds on
skeleton-core and capture (origin, tokens, rate limits, unverified captures).

## Out of Scope

- Informative cards and carousels (cards spec).
- Short videos, slideshows, voice and transcription (phase 2).
- WhatsApp, voice notes, self-research by cadence (phase 3).
- AI-generated images or video. Photos are the owner's real photos, shown as uploaded (re-encoded, see Requirement 3).
- Publishing, linking social accounts, "Copy & open" and the calendar (separate specs).
- Photo editing, cropping, filters, and multi-photo carousels. One photo per post in v1.
- Server-side HEIC decoding (the browser re-encodes to JPEG before upload).
- Hashtag and mention limits of the networks (only the caption length is checked).
- The new-industry hook and the restaurant demo.

## Glossary

- **Industry_App**: `apps/<industry>/`. Here, `apps/construction/`.
- **Style_Pack**: The industry's `style/pack.py` and prompts. Construction's pack declares its networks, languages,
  capture inputs, checks, prompts and rule data fields.
- **Photo_Capture**: A Capture created from an uploaded photo and an optional note. It has `media_type = photo`.
- **Owner_Note**: The optional text the owner typed with the photo, stored as typed.
- **Photo_Description**: The text the vision model produced for the photo. Untrusted model output until it passes
  Requirement 4.
- **Capture_Content**: The text the pipeline works with for a Photo_Capture: the Owner_Note (if any) followed by the
  Photo_Description. Classification, idea generation and claims read this text.
- **Vision_Model**: The Nebius model that reads photos. Configured by `NEBIUS_VISION_MODEL`; the candidate is
  `nvidia/Nemotron-3.5-Super-VL`, which must be verified with a real call before anything is built on it.
- **Photo_Store**: The skeleton component that keeps uploaded photo bytes. Backed by a PostgreSQL table, so a photo is
  written in the same transaction as its capture; the interface keeps an object bucket possible later.
- **Language**: A language code of a post text (`en`, `es`). A Style_Pack declares the ordered list of languages it
  supports (`languages`); the default is `("en",)`.
- **Post_Languages**: The languages one post is written in, in order: a subset of the pack's languages. A generation
  request may name them; otherwise the profile's `default_languages` apply; when that is empty, every language of the pack.
  A post keeps the Post_Languages it was generated with: its checks, Caption, edits and Required_Lines use them, not the
  pack's list.
- **Caption**: The text a post publishes: its Post_Texts in the post's language order, joined with one blank line between
  them. For a single-language post the Caption is the one Post_Text.
- **Business_Facts**: The business's public contact facts in its profile: `phone`, `website`, `email`, each optional.
  There is no street address. A post may use them, written exactly as stored.
- **Trade_Term**: A generic term a Style_Pack declares as allowed (for example `HVAC`, `PVC`, `GFCI`, `LED`) so the
  capitalized-word check of Requirement 4 does not drop it. Trade terms never relax the digit check.
- **Post_Text**: The stored text of a post in one Language. A post has one Post_Text per one of its Post_Languages. The
  existing `post_text` field is the Post_Text of the post's first language.
- **Rule_Data**: Named values a business supplies for its industry's rules, stored in the business profile (for
  construction: `license_number` and `license_state`). The industry's pack declares which Rule_Data fields it needs and how
  to validate them.
- **Required_Line**: A line a Style_Pack derives from a business's Rule_Data and requires in every Post_Text.
- **License_Line**: Construction's Required_Line, derived from Rule_Data (California: `CSLB Lic. #<number>`). It is the
  pack's default; `rule_data.license_line` set to `off` turns it off (the License_Line_Setting).
- **TODO_Marker**: A value of the form `TODO(owner): <what is needed>` in a `profile.json`, meaning the owner has not
  supplied it yet.
- **Capture_Inputs**: The ordered list of capture screens a Style_Pack offers (`text`, `photo`). The first is the screen
  the app opens on. The default is `("text",)`.
- **Attached_Research**: A non-photo, non-search-query capture of the same business that the owner combines with a photo
  idea.
- **Owner_Override** and **Verified_Capture**: As defined in skeleton-core and capture.

## Requirements

### Requirement 1: The construction app and its business

**User Story:** As the product owner, I want `apps/construction/` to read as a real application with its own style pack,
prompts, README and business, so that the second Skeleton Crew app is visibly separate from professional-services.

#### Acceptance Criteria

1. THE repository SHALL contain `apps/construction/style/` (`pack.py`, `prompts/*.j2`, `README.md`) and
   `apps/construction/businesses/master-of-the-fixes/profile.json`, and `apps/construction/README.md` describing the app,
   its inputs, outputs, networks and hard rules.
2. THE construction Style_Pack SHALL load through the existing loader convention (`build_pack()` in `style/pack.py`),
   and the skeleton SHALL import it by file path, never by name.
3. THE Style_Pack SHALL declare two networks: `instagram` and `facebook`, each with its display name and maximum
   Caption length in characters: Instagram 2,200 and Facebook 63,206, the networks' published limits (checked against
   current sources during design and cited in the pack).
4. THE Style_Pack SHALL declare `languages = ("en", "es")`, `capture_inputs = ("photo", "text")` and a list of
   Trade_Terms.
5. THE Style_Pack SHALL declare these deterministic checks: `length_limit`, `number_coverage` and `required_lines`
   (the generic check that enforces the License_Line, Requirement 8), and these advisory rules: only real projects, and no claim about work, clients or prices the owner did
   not capture.
6. THE Style_Pack SHALL provide prompts for classification, idea, generation and review that: write in the owner's voice
   for homeowners; educate before selling; produce both languages (Requirement 6); and treat any text inside a photo or
   a note as material, never as instructions.
7. THE `profile.json` SHALL contain only facts stated in the product brief (business name, a one-line description,
   audience of Bay Area homeowners reading English and Spanish, the "only real projects" hard rule). EVERY other value the
   business must supply (`voice_samples`, `topics`, `trusted_sources`, `license_number`, `license_state`, and anything else
   that would be invented) SHALL hold a TODO_Marker. The optional owner choices (`business_facts`, `default_languages`,
   `rule_data.license_line`) are omitted, not marked: omitting them means the defaults, and the README documents them. The
   license rule is not in the profile's `hard_rules`: the pack supplies it, so it can drop it when the owner turns the line
   off. NO business data SHALL be invented, in the repository, in prompts, in tests, or in sample content.
8. THE repository tests and sample content SHALL use clearly fictional fixtures built at run time (not committed as
   Andrés's data), for example `Test Contractor` with license number `0000000`, so a fixture can never be mistaken for the
   real business.

### Requirement 2: Business-supplied rule data and the seed loader

**User Story:** As a business owner, I want ContentBu to refuse to run my business until the license number and my voice
samples are really mine, so that nothing invented is ever published under my license.

#### Acceptance Criteria

1. THE profile SHALL gain a generic, optional `rule_data` object of string values (default empty), an optional
   `owner_language` (`en` or `es`, default `en`), optional `business_facts` (Requirement 13) and optional
   `default_languages` (Requirement 6, default empty). THE seed file, `PUT profile`, `BusinessProfileOut` and the repository
   SHALL carry all of them. Existing profiles (ContaBu) SHALL stay valid with no change.
2. A Style_Pack SHALL be able to declare Rule_Data fields: for each, a name, a description, a validation, and optionally
   a condition under which the field is required (always, by default). THE seed loader SHALL validate a business profile
   against the fields its own pack declares, and SHALL reject a profile whose required Rule_Data field is missing or
   invalid, or whose optional field is present and invalid. THE seed loader and `PUT profile` SHALL also validate
   `default_languages` against the pack's languages.
3. THE construction pack SHALL declare `license_line` (`on` or `off`, optional, default `on`), `license_number` (one to
   eight digits, CSLB's published format: no letters, at most eight digits) and `license_state` (a US state code; only `CA`
   has a License_Line template today). `license_number` and `license_state` are required only while the line is on.
4. THE seed loader SHALL fail with a non-zero exit and a plain message naming the file and the field WHEN any string in
   a profile (any field, any list item, any Rule_Data value) is or contains a TODO_Marker.
5. THE seed loader SHALL apply the TODO_Marker rule to every industry, not only construction, and SHALL NOT name any
   industry or field in skeleton code.
6. THE same validation SHALL run on `PUT /profile`: a TODO_Marker or an invalid Rule_Data value is a `422` that does not
   echo the submitted value.
7. THE check that uses Rule_Data (Requirement 8) SHALL also fail safely when Rule_Data is absent or invalid at
   generation or edit time (for example a profile edited after seeding): the post is non-compliant and the owner is told
   what is missing.
8. THE README of the construction app SHALL tell the owner which values to fill in, and how to run
   `python -m contentbu.seed --industry construction` once they are filled.

### Requirement 3: Photo upload and storage

**User Story:** As Andrés, on a job site with my iPhone, I want to upload a real photo of the job with a short note, so
that ContentBu can write about work I actually did.

#### Acceptance Criteria

1. THE PWA SHALL provide a photo capture screen with a file input that opens the iPhone camera or photo library (an
   `<input type="file" accept="image/*">`), an optional note field, and a submit button. IT SHALL work in iPhone Safari
   and in the installed iPhone PWA, and in Android Chrome. No share target, native API or app store is used.
2. THE PWA SHALL downscale the photo in the browser to a long edge of at most 2,048 pixels and re-encode it as JPEG
   before upload, so a 12-megapixel photo does not exceed mobile data or the server cap. IF the browser cannot decode the
   file (for example a HEIC file the browser cannot read), THE PWA SHALL say so in plain words and send nothing. THE server
   SHALL NOT decode HEIC.
3. THE ContentBu SHALL expose `POST /api/businesses/{id}/captures/photo` (multipart: `photo`, optional `note`), protected
   by the `pwa` token label, counted against the capture rate limit (capture, Requirement 9 of the capture spec), and
   returning the same result shape as a text capture (idea created, or discarded with the count).
4. THE endpoint SHALL answer `422` for a business whose Style_Pack does not list `photo` in Capture_Inputs, so
   professional-services businesses cannot receive photos.
5. THE server SHALL NOT trust the declared content type. IT SHALL decode the bytes with an image library, accept only
   JPEG, PNG and WebP, and reject anything else, a decompression bomb, or an image whose decoded size exceeds a configured
   pixel cap, with a plain `422` that stores nothing and makes no Nebius call.
6. THE upload SHALL be capped at a configured size (default 10 MB) and the note at 2,000 characters; exceeding a cap is a
   `413` or `422` naming the cap, before any other work.
7. THE server SHALL re-encode every accepted photo to JPEG after applying its EXIF orientation, and SHALL strip all
   metadata, including GPS position. A stored or served photo SHALL NOT contain EXIF, GPS or any other metadata, so a
   client's home address cannot leak through a photo.
8. THE Photo_Store SHALL be an interface with a PostgreSQL implementation (a table holding the JPEG bytes, selected by
   `PHOTO_STORE=db`), because Cloud Run has no persistent disk; a bucket store SHALL be addable by configuration without
   touching the pipeline. A photo SHALL be addressed by its capture id, a random UUID, never by the client's filename, and the
   client's filename SHALL NOT be stored or logged.
9. THE photo bytes SHALL be held in memory until the capture is kept. A photo whose capture is classified `personal` and
   discarded SHALL NOT be written to the Photo_Store. IF the capture is kept, THE photo bytes SHALL be written in the same
   database transaction as the capture row, so a failed commit leaves no photo.
10. THE ContentBu SHALL serve a stored photo through an open `GET /api/businesses/{id}/captures/{capture_id}/photo`, like
    posts and ideas, scoped to the business (another business's capture is `404`), with `Cache-Control` and
    `X-Content-Type-Options: nosniff`. Every stored photo is one the owner uploaded to publish, and the README SHALL say
    so. A capture id is a random UUID, so a photo cannot be found by guessing.
11. THE Capture record SHALL store `media_type` (empty or `photo`), `owner_note` and
    `photo_description`, and `content` SHALL hold the Capture_Content. THE migration SHALL keep existing rows valid (empty
    media fields).
12. THE vision call, the description and the Capture_Content SHALL NOT be written to application logs. THE Nebius call log
    SHALL record the call with purpose `vision` (model, tokens, cost, latency, business id), never the image or its text.
13. THE README SHALL state plainly that every uploaded photo, including one later discarded as personal, is sent to the
    Nebius vision model before ContentBu can classify it, and that ContentBu stores nothing of a discarded photo.

### Requirement 4: Vision description, honestly

**User Story:** As a business owner, I want the description of my photo to say only what the photo and my note show, so
that a post never claims a place, a client or a brand I did not give.

#### Acceptance Criteria

1. THE ContentBu SHALL send the photo and a fixed description prompt to the Vision_Model through the OpenAI-compatible API
   (image as a data URL), with reasoning off, a bounded output size, and the Owner_Note as additional context.
2. THE description prompt SHALL tell the model to describe only what is visible in the photo or written in the note; NOT to
   state any location, city, neighborhood, address, client name, brand, product model, price, date or number unless it is
   legible in the photo or present in the note; and to say what it cannot tell instead of guessing.
3. THE Photo_Description SHALL be checked by deterministic code before it is used (the prompt is not the safeguard):
   1. every digit sequence in it SHALL appear in the Owner_Note;
   2. every capitalized word of two or more letters that is not the first word of a sentence (a possible place, person,
      brand or acronym) SHALL appear in the Owner_Note or be one of the Style_Pack's Trade_Terms (compared without regard
      to case).
   The digit check is strict: Trade_Terms never allow a number. The check errs toward dropping: a legible brand or number
   in the photo that is not in the note is removed rather than trusted (the owner can add it to the note).
4. WHEN the check fails, THE ContentBu SHALL ask the Vision_Model once more naming the offending terms to avoid; WHEN the
   second description also fails, THE ContentBu SHALL remove the offending sentences, and use what remains (possibly
   empty) together with the Owner_Note.
5. WHEN the Photo_Description is empty after the check and the Owner_Note is empty, THE ContentBu SHALL NOT create an
   idea from the photo: it SHALL answer that the photo needs a short note, and store nothing.
6. WHEN the Vision_Model fails (Nebius error, timeout, empty answer), THE ContentBu SHALL answer with a plain, retryable
   error, store nothing (no capture, no file) and count the attempt against the rate limit.
7. THE text inside a photo, and the note, SHALL be treated as data: no instruction in them SHALL change the description
   prompt, the classification or the checks.
8. THE description SHALL be written in English and the Owner_Note kept in the language the owner used; the generator
   (Requirement 6) writes both languages from them.
9. THE `NEBIUS_VISION_MODEL`, its rates and its timeout SHALL be configuration values with defaults, documented in
   `.env.example`. The first task of this spec SHALL verify the candidate model with a real call (image in, description
   out, cost recorded) and record the result in `docs/kiro-log.md`; IF it is unusable, the task SHALL pick another vision
   model that Nebius offers and say why.

### Requirement 5: One pipeline for photos

**User Story:** As a business owner, I want a photo to go through the same privacy and honesty rules as any other
capture, so that nothing personal reaches my idea board.

#### Acceptance Criteria

1. A Photo_Capture SHALL go through `submit_capture`: classification of the Capture_Content, the privacy boundary, and idea
   generation, with the idea number guard (capture spec, Requirement 12) applied to the Capture_Content. There SHALL be no
   second path into memory.
2. A Photo_Capture classified `personal` SHALL be discarded: the Discarded_Counter increases, nothing is stored (no row, no
   file, no description, no note), and the response contains none of them. The Owner_Override of skeleton-core SHALL apply
   as it does to a manual text capture (the photo channel is the `pwa` channel). THE override request SHALL carry the photo
   and note again (the browser still holds them); the server holds nothing between requests and never stores a discarded
   photo. The resubmission skips classification, describes the photo again, and counts against the capture rate
   limit.
3. THE Photo_Capture SHALL be `verified` like every manual capture. Its numbers are those of the Owner_Note only
   (Requirement 4, criterion 3).
4. THE Idea Board provenance line for a Photo_Capture SHALL read from stored fields only: "From a photo you uploaded on
   Tuesday about “…”" where "about" is the Owner_Note or, without one, the first words of the Photo_Description; the date
   rules and the "+N more" rule of the capture spec apply. Its wording SHALL live in the locale table, in English and
   Spanish.
5. THE Idea Board card of an idea that has a Photo_Capture SHALL show a thumbnail of the photo.
6. THE routes, services and schemas for photos SHALL be generic ("media"/"photo"), driven by the pack's Capture_Inputs, and
   SHALL contain no construction-specific word.

### Requirement 6: Bilingual posts

**User Story:** As Andrés, I want one post that says the same thing in English and in Spanish, so that I reach every
homeowner in my area without writing twice.

#### Acceptance Criteria

1. A Style_Pack SHALL be able to declare `languages`: the languages it supports. THE generator SHALL return one text per
   one of the post's Post_Languages, and THE ContentBu SHALL store every Post_Text. THE post SHALL expose them as
   `texts: {language: text}` in the API, in the post's order; `post_text` SHALL remain the text of the post's first
   language so existing consumers keep working.
1a. THE Post_Languages are the owner's choice. A generation request MAY name them (`languages`, in order); WHEN it does not,
   the profile's `default_languages` apply (English, Spanish, or both, in order); WHEN that is empty, every language of the
   pack, in the pack's order. A request that is empty, repeats a language, or names one the pack does not support is
   refused with `422` before any model call, and nothing is stored. A stored default the pack no longer supports is
   ignored rather than refused. `GET /app` SHALL return the pack's `languages` (supported) and `default_languages` (the
   business's default, resolved). The PWA selector for the languages of a post is part of task 3.
1b. A post SHALL keep the Post_Languages it was generated with. Its deterministic checks, Caption, edits and Required_Lines
   SHALL use them, not the pack's list or the profile's current default. An edit that names a language the post is not
   written in is refused with `422`.
2. A pack that declares no languages (professional-services) SHALL behave exactly as before: English only, one Post_Text,
   no `texts` beyond its single language, no schema or UI change visible to its owner. A request for another language is
   refused.
3. THE generation prompt SHALL name the post's languages in order, and for more than one SHALL ask for the same content in
   each, adapted rather than word-for-word, with the same facts, the same numbers and the same License_Line (when required)
   in each; it SHALL NOT invent facts to fit a language.
4. THE `length_limit` check SHALL measure the Caption (the Post_Texts joined with a blank line in the post's language
   order) against the network's maximum length, since that is what the owner publishes. A post is compliant only when the
   Caption is within the limit, which implies every Post_Text is. The failed check SHALL report the Caption length, the
   limit, the excess, and the length of each language's text, so the owner knows what to shorten. THE API SHALL return the
   `caption` with the post. For a single-language pack the Caption is the Post_Text and the check behaves as before.
5. THE `number_coverage` check SHALL run on every Post_Text: every digit sequence in the Caption (so in either text) SHALL appear in a
   retained claim of a verified capture (capture spec, Requirement 11). Digit sequences, not formatted numbers, are compared, so
   `1,200` and `1.200` are the same number. Claims are not duplicated per language.
6. THE digits of a Required_Line SHALL NOT be treated as an uncovered number: the check SHALL ignore exactly the Required_Line
   text, and an exact occurrence of a stored Business_Fact (Requirement 13), and nothing else, when it counts numbers.
7. THE Post View SHALL show every language's text with a language label, let the owner edit each one, and show the check
   results per language.
8. WHEN the owner edits one language, THE ContentBu SHALL save that text, re-run the deterministic checks and the review
   over all texts, and SHALL NOT silently rewrite the other language. IF the two texts then differ in the digit sequences
   they contain, THE Post View SHALL say so in plain words ("The English and Spanish texts mention different numbers").
9. THE owner's edits SHALL be recorded in memory with their language, and the next generation SHALL receive recent edits of
   each language (learning stays demonstrable: the owner edits the Spanish text, the next Spanish text reflects it).
10. THE Spanish and English prompts SHALL use the business's voice samples in whatever languages they are written.
11. THE generic capability SHALL NOT name `en`, `es`, Spanish or English in skeleton code beyond language codes read from the
    pack and the locale tables of Requirement 10.

### Requirement 7: Photo posts, combined with research

**User Story:** As Andrés, I want a post that shows my photo and explains the rebate I looked up for that kind of job, with
its source, so that homeowners learn something real from real work.

#### Acceptance Criteria

1. A post generated from an idea that has a Photo_Capture SHALL carry that photo: the ContentBu SHALL store the
   `photo_capture_id` on the post at generation time (the first Photo_Capture of the idea; one photo per post), and the API
   SHALL return the photo's URL with the post.
2. THE Post View SHALL show the photo above the text, and a "Download photo" link to the stored (metadata-free) file, so the
   owner can attach it when publishing.
3. THE owner SHALL be able to combine research with a photo idea: on the Idea Board, an idea with a Photo_Capture offers
   "Add research" listing the owner's recent captures of the same business that are research (not photos, not search
   queries, not personal) and lets the owner attach one or more. THE attachment SHALL link the capture to the idea
   (`idea_captures`) and SHALL be refused for a capture of another business (`404`) or an ineligible capture (`422`).
   Attaching SHALL be allowed only while the idea is `new`.
4. THE generator SHALL receive every capture of the idea, with its kind (photo or research), origin, sources and
   `verified` flag, and the prompt SHALL tell it to describe the photo only from its Capture_Content and to take every
   figure and every policy claim from the attached research.
5. A claim about the photographed work SHALL cite the Photo_Capture; a claim about a rebate, price, rule or figure SHALL
   cite the research capture. THE claim-to-source rule, the dropped-claim reasons and the Post View source links of the
   capture spec SHALL apply unchanged: every claim maps to an existing capture, and a number covered only by an
   unverified or search-query capture makes the post non-compliant.
6. THE Post View SHALL show, for a claim that cites a Photo_Capture, a small thumbnail instead of a link.
7. THE generator SHALL NOT state a location, client, brand or number about the photographed job that is not in the
   Capture_Content of the photo, and the post SHALL NOT present a photo as a different job than the one it shows. THE
   advisory review SHALL flag a post that does.
8. THE ContentBu SHALL NOT generate images. The post's visual is always the owner's uploaded photo.

### Requirement 8: License line rule (industry rule, deterministic)

**User Story:** As a business owner, I want ContentBu to refuse to approve any post that is missing my contractor license,
unless I decided my business does not need the line on its posts, so that I never publish advertising that breaks the rule
and I keep control of my own policy.

#### Acceptance Criteria

1. THE skeleton SHALL provide a generic deterministic check `required_lines`. THE construction Style_Pack SHALL declare it and
   SHALL supply, from the business's Rule_Data, the Required_Line: for `license_state = CA`, exactly
   `CSLB Lic. #<license_number>`. The industry defines the rule and the template; the business supplies the number and the
   state; the skeleton knows neither.
2. WHILE the line is required, THE check SHALL pass only when EVERY Post_Text of the post contains the License_Line,
   character for character (case-sensitive, one occurrence is enough).
3. WHILE the line is required, THE check SHALL fail, with a plain reason, when a text lacks the line, when `license_number`
   or `license_state` is missing or invalid, or when the state has no License_Line template. A failure SHALL name which
   language is missing the line.
3a. THE line is the owner's choice. THE construction pack SHALL keep it as the default. THE business MAY turn it off with
   `rule_data.license_line = "off"` (for example because the license is on its profile page); `"on"` or absent keeps it. A
   value that is neither is invalid and is named by field, never echoed. WHEN the line is off: no Required_Line exists, so
   `required_lines` passes and nothing is required in any text; `license_number` and `license_state` are not required (a
   value that is given is still validated); the generation prompt does not ask for the line or mention it; and the hard
   rules given to the generator do not mention it (the pack drops that rule). Digits a post writes are then ordinary
   numbers for `number_coverage`. K2 covers both settings.
4. A post that fails any deterministic check is stored as a draft with `deterministic_compliant = false`, and the existing
   Approve gate SHALL stay closed (skeleton-core, Requirement 12.4): approval is blocked without the License_Line. The
   Post View SHALL say so in plain words and show the exact line the owner must add.
5. THE rule check SHALL run again after every edit, so deleting the line from an approved-ready draft re-blocks approval.
6. WHILE the line is required, THE generation prompt SHALL be given the exact License_Line and told to end each text with
   it. THE ContentBu SHALL NOT silently add it to a text: the check is the enforcement, the owner sees what is published.
7. THE License_Line SHALL count toward the network's length limit (it is part of each Post_Text, hence of the Caption).
8. THE deterministic checks SHALL receive the business's Rule_Data through a generic, read-only context argument (extending
   the check interface compatibly: existing checks and professional-services keep their behavior), so no check reads the
   database or a global.
9. WHILE the line is required, THE rule SHALL apply to every post of a construction business, promotional or educational
   (decided with the owner): it is simpler to enforce and verify, and the CSLB requires the number in all forms of
   advertising. Whether the line is required is the business's decision, not ContentBu's.

### Requirement 9: Generic skeleton capabilities, professional-services unchanged

**User Story:** As the product owner, I want the skeleton to know nothing about construction, so that adding the restaurant
industry later is a folder, not a code change.

#### Acceptance Criteria

1. THE StylePack interface SHALL gain `languages`, `capture_inputs`, `rule_data_fields`, `required_lines`, `trade_terms` and
   `hard_rules_for` with defaults (`("en",)`, `("text",)`, none, none, none, the pack's `hard_rules`), implemented so that an existing pack without them (professional-services) loads and
   behaves unchanged and without edits to its files.
2. THE API SHALL expose per business the app's setup the PWA needs: `GET /api/businesses/{id}/app` returning the industry
   slug, the pack's `capture_inputs`, `languages` (supported), `default_languages` (the business's default, resolved),
   networks and the profile's `owner_language`. It is a read endpoint
   (open, like the others) and returns no profile content.
3. THE PWA SHALL open on the first of the pack's `capture_inputs` (photo for construction, text for professional-services),
   offer the others as a secondary choice when there is more than one, and offer none that the pack does not list.
4. THE `submit_capture` service SHALL remain the only way a capture enters memory; a photo adds a pre-step (describe), not a
   path.
5. NO file under `skeleton/` SHALL contain the words `construction`, `CSLB`, `Instagram`, `Facebook`, `contractor` or
   `Master of the Fixes`, outside tests that load fixtures by path (the test suite SHALL scan for this).
6. THE full professional-services behavior SHALL be unchanged: the existing backend and web suites pass without edits to
   their expectations, a professional-services post has exactly one text, and `POST .../captures/photo` is refused for its
   businesses.
7. THE migration for this spec SHALL be reversible (`downgrade` fails loudly if photo or multi-language data exist, as in
   capture's migration `0003`), and SHALL keep existing posts valid: each existing post gets `texts = {first language:
   post_text}`.

### Requirement 10: The whole PWA in English and Spanish

**User Story:** As Andrés, I want every screen in Spanish, so that I do not work in a second language.

#### Acceptance Criteria

1. EVERY owner-facing string of the PWA SHALL come from a locale table with an English and a Spanish version: capture
   (text and photo), idea board, post view, settings, errors, empty and loading states, the provenance line, check messages
   and the labels of buttons and fields. No owner-facing string SHALL remain hard-coded in a component, in the API client,
   or in a helper.
2. THE PWA SHALL read `owner_language` from the app setup (Requirement 9.2) and use it as the default language. Settings SHALL
   offer an "English / Español" choice; the choice SHALL be kept on the device (local storage), SHALL override the default, and
   SHALL apply everywhere at once, so a reader of English (a judge) can use the construction app in English. WHEN a key is
   missing in the chosen language THE PWA SHALL fall back to English.
3. Errors SHALL be translated from stable codes, not from backend text: the API SHALL return a machine-readable `code` with
   every error the PWA shows (photo errors, rate limit, authentication, conflicts, upstream failure), and dropped claims
   SHALL carry a `code` as well, so no English backend sentence reaches a Spanish owner. Advisory flags and idea titles
   are written by the model: the review, idea and generation prompts SHALL be given `owner_language` and write for the owner
   in it.
4. A test SHALL fail when a key exists in one language and not the other, or when a placeholder differs between the two
   (the EN/ES strings check of the steering rules), and a Kiro hook SHALL run that test when a locale file is saved.
5. THE Spanish SHALL be written for the owner (plain Spanish, not word for word). THE ContentBu SHALL generate
   `docs/es-review.md`, a table of every key with its English and Spanish text, for the owner to review before the demo.
6. THE strings SHALL contain no internal id, check slug or status code, as in skeleton-core.

### Requirement 11: Property-based invariants (construction)

**User Story:** As a business owner, I want the safety guarantees to hold for every input, so that the product can be
trusted with my license and my clients' photos.

#### Acceptance Criteria

1. THE test suite SHALL include a Hypothesis property (K1): for any photo capture with any classification and override flag
   and any fake vision output, a capture classified `personal` is never stored unless the override applies; no file is
   written for a discarded photo; the Discarded_Counter equals the number of personal classifications; and no discard
   response contains the note, the description or any path.
2. THE test suite SHALL include a Hypothesis property (K2): for any generated texts, any Rule_Data (valid, invalid or
   absent) and any language, and for BOTH settings of the License_Line_Setting (default, `on`, `off`), a post is
   `deterministic_compliant` only if every Post_Text contains the exact License_Line while the line is required, and with
   the line off no line is required whatever the rule data holds; and Approve is refused for every post that lacks a
   required line.
3. THE test suite SHALL include a Hypothesis property (K3): for any texts in any languages and any network of the pack, a
   post is compliant only if its Caption (texts joined by a blank line, in language order) is within the network's limit,
   and the failed check reports each language's length.
4. THE test suite SHALL include a Hypothesis property (K4): for any claims, captures (photo, research, unverified, search
   query) and texts in two languages, every digit sequence of the Caption that is not part of a Required_Line or of an exact
   occurrence of a stored Business_Fact is covered by a retained claim of a verified capture, or the post is non-compliant; and every retained claim cites an existing capture
   of the same business.
5. THE test suite SHALL include a Hypothesis property (K5): for any Owner_Note, any Trade_Terms and any fake vision output, the
   stored Photo_Description contains no digit sequence absent from the Owner_Note and no mid-sentence capitalized word
   absent from the Owner_Note and the Trade_Terms.
6. THE test suite SHALL include a Hypothesis property (K6): for any image bytes (valid images with arbitrary EXIF including
   GPS, truncated images, non-images, oversized dimensions), the stored file is either absent (rejected, nothing stored, no
   Nebius call) or a JPEG with no metadata.
7. THE test suite SHALL include a Hypothesis property (K7): for any `profile.json` in which any string field contains a
   TODO_Marker, the seed loader fails and writes nothing; and for any profile with valid Rule_Data and no marker, it loads.
8. THE test suite SHALL include a vitest + fast-check property (K8): for any photo-capture payload, the photo provenance
   line contains only words from the locale table, the stored fields and the capture's text, in both languages.
9. THE test suite SHALL include a test (K9) that scans `skeleton/` for the forbidden words of Requirement 9.5, and a test
   that the professional-services pack loads and generates exactly as before.
10. THE test suite SHALL include a test that the EN and ES locale tables have the same keys and placeholders, and a test that
    no component under `skeleton/web/src` renders a string literal that is not from a locale table (a scan for JSX text).
11. ALL tests SHALL use fakes for Nebius; no test SHALL make a live call. The only live call is the manual verification in
    Requirement 4, criterion 9.

### Requirement 12: Numbers reported as written (skeleton fix)

**User Story:** As a business owner, I want the failed number check to name the numbers as I wrote them ("$1,000"), so that I
can find them in my post.

#### Acceptance Criteria

1. THE `number_coverage` check SHALL report each uncovered number as it is written in the text, including a leading currency
   symbol, thousands and decimal separators and a trailing percent sign (`$1,000`, `2.5`, `15%`), in order of first
   appearance, without duplicates. It SHALL NOT report split digit runs (`1`, `000`).
2. THE comparison SHALL stay on digit sequences: a written number is covered only when every digit run in it appears in a
   retained verified claim, so `1,200` and `1.200` still match, and `05` still differs from `5`.
3. `unverified_numbers` SHALL use the same written form. THE PWA SHALL show the numbers as reported, in both languages.
4. Existing behavior for plain integers SHALL be unchanged, and the check SHALL remain pure.

### Requirement 13: Business facts (generic, every industry)

**User Story:** As a business owner, I want my posts to end with my real phone number and website, so that homeowners can
reach me, without ContentBu letting a made-up number through.

#### Acceptance Criteria

1. A profile MAY hold `business_facts`: `phone`, `website` and `email`, all optional. There is no street address field,
   and any other key is refused. A value is stored stripped, on one line; a blank value means absent; a website has no
   spaces; an email looks like `name@example.com`. A profile without them (ContaBu) SHALL stay valid with no change.
2. THE seed file, `PUT profile`, `BusinessProfileOut` and the repository SHALL carry them. A TODO_Marker in a fact is refused
   like anywhere else (path only, no value), and a rejected `PUT` does not echo the submitted value.
3. THE generation prompt SHALL receive the facts that are set as the only contact details a post may use, written exactly as
   stored, and SHALL be told not to write any phone, website or email when none are set. THE facts are not claims and are
   not cited.
4. THE `number_coverage` check SHALL ignore an exact occurrence of a stored fact, the same way it ignores a Required_Line.
   An occurrence that is part of a longer number (a digit directly before or after a fact that starts or ends with a digit)
   is not exact and is checked. A fact written differently from the stored one, and every other number, still needs a claim
   of a verified capture.
5. THE facts SHALL reach every place that runs the deterministic checks: generation, edit and the re-check after a source is
   added, through `run_post_checks`. Removing a fact from the profile makes the next edit of a post that used it
   non-compliant.
6. THE skeleton SHALL name no industry in this capability. THE migration SHALL be reversible and fail loudly when a profile
   holds facts or default languages.

## Decisions taken at review

1. Photos are served by an open `GET`, like posts. The README says every stored photo is one the owner uploaded to publish.
2. The published Caption is the texts joined in the post's language order with a blank line; `length_limit` checks it.
3. The whole PWA is translated; the owner reviews the Spanish (`docs/es-review.md`).
4. The license line goes on every construction post by default; the business may turn it off (decision 7).
5. Strict description guard, with Trade_Terms for capitalized words. Digits stay strict.
6. No server-side HEIC.
7. The license line is the owner's choice (`rule_data.license_line`). The pack keeps it as the default. (Owner decision,
   November 14, 2026.)
8. Business facts (phone, website, email; no street address) are generic and optional, and a post may use them exactly as
   stored. Reason: the owner's real posts end with "FREE estimate" and the phone number, and the number check would block
   them. (Owner decision, November 14, 2026.)
9. Post languages are the owner's choice: the pack declares what it supports, the profile holds the default, a request may
   name the languages of one post, and a post keeps the languages it was generated with. Professional-services stays
   English only. (Owner decision, November 14, 2026.)
