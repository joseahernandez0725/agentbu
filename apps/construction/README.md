# construction

ContentBu for a contractor: the owner photographs real jobs, and ContentBu writes educational, bilingual posts about
them for homeowners. Business: **Master of the Fixes** (bilingual general contractor, Bay Area, California).

## What goes in and what comes out

- **In:** real job-site photos with an optional note, and research the owner pasted (a link or text).
- **Out:** a post in English and Spanish for **Instagram** (2,200 characters) or **Facebook** (63,206 characters). The
  limit applies to the whole Caption, both languages together.
- ContentBu never publishes. The owner copies the post and posts it.

## Hard rules

- The **license line** (`CSLB Lic. #<number>` for California) ends every text, in both languages. ContentBu blocks
  approval of a post that lacks it.
- **Only real projects.** Every claim cites something the owner captured. No invented projects, clients, prices or
  numbers, and no AI-generated images.

## Fill the profile before the first run

`businesses/master-of-the-fixes/profile.json` holds only what the product brief states. Every other value is a
`TODO(owner): ...` marker, and the seed refuses to load until each one is replaced with a real value:

- `topics`, `trusted_sources`, `voice_samples`: yours, not invented.
- `rule_data.license_number`: your contractor license number, digits only.
- `rule_data.license_state`: the two-letter state code (`CA`).

Then seed it (from `skeleton/backend`):

```
python -m contentbu.seed --industry construction
```

Until then the command fails and lists the fields that still need a value. `owner_language` is `es`: the app opens in
Spanish for the owner, and Settings lets any reader switch to English.

## Photos and privacy

Photos are described by a vision model and kept in the database only when the capture is business-relevant. Stored photos
are served by an open read (`GET /api/businesses/{id}/captures/{capture_id}/photo`): every stored photo is one the owner
uploaded to publish, and its address contains a random identifier that cannot be guessed. The complete privacy notes
(what reaches the vision model, what is discarded) come with the photo path.
