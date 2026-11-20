# web-kit

The skeleton theme for an app's web page, in one place. Two files and nothing else:

- `tokens.css`: the `:root` design tokens (colours, radius, padding, font). Colours live only here.
- `logo.svg`: the skeleton's logo (a byte copy of the master logo).

An app imports them through a Vite alias, `@agentbu/kit` → this folder, and adds the folder to `server.fs.allow`. No copy, no
package, no build step. There are no components here on purpose: each app writes its own.

Tests keep it honest: the first app's stylesheet must hold the same token values and its logo must be a byte copy of this one, and
every app that uses the kit checks the contrast of the pairs it uses (WCAG AA). The base's name scan covers `.css` and `.svg`, so
nothing here names an app or an industry.
