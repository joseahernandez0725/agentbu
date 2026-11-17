# construction (industry)

What a business in construction has, shared by every app: `industry.py` (the license rule data and its validators, the
license line, languages, trade terms) and the example business **Master of the Fixes** (bilingual general contractor,
Bay Area, California). An app's own half (prompts, networks, advisory rules) is in that app's `industries/construction/`.
For a contractor, the owner photographs real jobs and an app writes educational, bilingual posts about them for
homeowners.

## What goes in and what comes out

- **In:** real job-site photos with an optional note, and research the owner pasted (a link or text).
- **Out:** a post for **Instagram** (2,200 characters) or **Facebook** (63,206 characters), in English, Spanish or
  both. The limit applies to the whole Caption, all the post's languages together.
- An app never publishes. The owner copies the post and posts it.

## Hard rules

- The **license line** (`CSLB Lic. #<number>` for California) ends every text of the post, in every language it is
  written in. The app blocks approval of a post that lacks it. This is the default; it is your choice (see below).
- **Only real projects.** Every claim cites something the owner captured. No invented projects, clients, prices or
  numbers, and no AI-generated images.

## Fill the profile before the first run

`businesses/master-of-the-fixes/profile.json` holds only what the product brief states. Every other value is a
`TODO(owner): ...` marker, and the seed refuses to load until each one is replaced with a real value:

- `topics`, `trusted_sources`, `voice_samples`: yours, not invented.
- `rule_data.license_number`: your contractor license number, digits only.
- `rule_data.license_state`: the two-letter state code (`CA`).

## Your choices (all optional)
The app checks facts; you decide the policy of your business. Add any of these to `profile` in `profile.json` (or
through `PUT .../profile`). A TODO marker in any of them is refused like anywhere else.
- **License line on or off.** `"rule_data": {"license_line": "off"}` stops requiring the line (for example because your
  license is on your profile page). With it off, the license number and state are not needed, the generation prompt does
  not ask for the line, and nothing mentions it. Leave it out, or write `"on"`, to keep the default.
- **Contact details.** `"business_facts": {"phone": "...", "website": "...", "email": "..."}` (each optional, no street
  address). Posts may use these, written exactly as stored (for example "FREE estimate" and your phone number at the end).
  The number check ignores an exact copy of a stored detail; any other number still needs a verified source.
- **Post languages.** `"default_languages": ["es", "en"]` is the order and choice of languages for a new post
  (`["en"]`, `["es"]` or both). Leave it out for both, English first. A request to generate a post may name the languages
  for that one post and wins over the default. A post keeps the languages it was generated with.
Then seed it (from an app's backend folder, for the app that is installed):

```
python -m agentbu.seed --industry construction
```

Until then the command fails and lists the fields that still need a value. `owner_language` is `es`: the app opens in
Spanish for the owner, and Settings lets any reader switch to English.

## Photos and privacy

Photos are described by a vision model and kept in the database only when the capture is business-relevant. Stored photos
are served by an open read (`GET /api/businesses/{id}/captures/{capture_id}/photo`): every stored photo is one the owner
uploaded to publish, and its address contains a random identifier that cannot be guessed. The complete privacy notes
(what reaches the vision model, what is discarded) come with the photo path.
