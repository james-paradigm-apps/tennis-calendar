# tenniscalendar.live

Free subscribable calendars for professional tennis:

| Calendar | Feed |
|---|---|
| Grand Slams | `https://tenniscalendar.live/grand-slams.ics` |
| ATP Masters 1000 | `https://tenniscalendar.live/atp-masters-1000.ics` |
| WTA 1000 | `https://tenniscalendar.live/wta-1000.ics` |

## How it's built

- `data/tournaments.json` holds all dates and site settings, including the Buy Me a Coffee link. Edit this file to change anything.
- `src/` holds the page template, styles and static files.
- `build.py` (Python 3 standard library, no dependencies) writes the finished site to `public/`.

```bash
python3 build.py
```

`public/` is build output and isn't committed. GitHub Actions rebuilds it on every push to `main`.

### Editing dates

- `end` is the final day (inclusive). The generator handles the exclusive `DTEND`.
- `status: "provisional"` shows a TBC tag on the site and a note in the event. Set it to `"confirmed"` once the tour publishes final dates.
- Never change an event's `id`. It becomes the calendar UID, and subscribers' apps use it to update the event in place. When you change dates, bump `"sequence": 1, 2, …` on that event.
- Adding a new season: append events with new ids, such as `atp-miami-2028`.

## Deploying

The site is hosted on GitHub Pages. `.github/workflows/deploy.yml` runs `build.py` and publishes `public/` on every push to `main`, so updating dates means editing the JSON, committing and pushing.

One-time setup:
1. Repo **Settings → Pages → Source: GitHub Actions**.
2. Under **Custom domain**, enter `tenniscalendar.live`, then tick **Enforce HTTPS** once the certificate is issued.
3. At your domain registrar, add these DNS records:
   - `A` records for `@`: `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`
   - `AAAA` records for `@`: `2606:50c0:8000::153`, `2606:50c0:8001::153`, `2606:50c0:8002::153`, `2606:50c0:8003::153`
   - `CNAME` for `www`: `<your-github-username>.github.io`

GitHub Pages serves `.ics` files as `text/calendar`. `src/_headers` is only used by Netlify or Cloudflare Pages, if you ever move hosts.
