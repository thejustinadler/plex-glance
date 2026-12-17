# Plex for Glance Scroll

A standalone, portable edition of a Plex Now Playing display and three daily movie-pick tiles for the 192 × 32 Glance Scroll. It does not install into Plex or modify the PS5 app. This release does not contain the original home deployment, its configuration, or any banner pack.

- **Now Playing** shows a playing movie or series from a local Plex player. Optional exact player filtering makes it room-specific. If multiple sessions are running, the most recently observed one wins.
- **Movie Picks** selects up to three distinct titles from a single explicitly configured movie section, without using watch history. It keeps those choices in memory for the configured local day.
- **Artwork** is local and optional. An exact saved PNG overrides the title card; otherwise the server draws a readable marquee. You can optionally use backdrop art from your own Plex server. Use the [copy-and-paste banner agent prompt](docs/banner-agent.md) to make your own artwork.

## Try it locally

Requires Python 3.11 or later. With no configuration, it serves a generic 192 × 32 PNG without contacting Plex.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:8080/plex.png?view=plex-now`. In the Glance Setup app, add each desired feed as its own **192 px** Private App, using the image server's address reachable by the device:

| Tile | Path |
| --- | --- |
| Now Playing | `/plex.png?view=plex-now` |
| Movie Pick 1 | `/plex.png?view=plex-picks` |
| Movie Pick 2 | `/plex.png?view=plex-picks-2` |
| Movie Pick 3 | `/plex.png?view=plex-picks-3` |

The older `/ps5.png` path is accepted as an alias **on this standalone service** for the four Plex views only. It does not render PS5 content. Start with the shortest practical refresh for Now Playing and five minutes for Picks.

## Connect your server privately

Copy `.env.example` to `.env`, limit that file to your account, and set the values locally. Use a bare `PLEX_ORIGIN` (scheme, host, port, no path) and a [Plex token](https://support.plex.tv/articles/204059436-finding-an-authentication-token-x-plex-token/) allowed to read the library and active sessions. The app sends the token only as a header to the configured Plex origin. Never put it in a Glance URL.

Set `PLEX_MOVIE_SECTION_ID` to your intended movie library's numeric key; find it in your Plex server's [library sections](https://developer.plex.tv/pms/) response. Leave it empty to disable Picks. Set `TZ` to your time zone if your day should reset at local midnight. Run with these variables exported in the environment. Python does not automatically load `.env`.

Before using a physical display, set `DISPLAY_BIND` to a deliberate local listen address, allow only the device's IP in `DISPLAY_ALLOWED_CIDRS`, and restrict traffic at the host firewall. Leave the allowlist empty for generic frames only. The app uses the immediate TCP peer and does not trust proxy headers. Do **not** put it behind a public tunnel, reverse proxy or port forward. A proxy without forwarding headers can look like a local peer; this service is meant for direct connections only.

For Docker, build with `docker build -t plex-glance .` and run with `docker run --rm --env-file .env -e DISPLAY_BIND=0.0.0.0 -p 127.0.0.1:8080:8080 plex-glance` for the local demo. To serve a physical display, publish on your intended LAN interface only and add the host firewall rule. Make sure the app sees the device's IP, not an intermediary; do not add a shared gateway to the allowlist to work around address translation. Mount your own `artwork/` read-only at `/app/artwork` when using custom images.

**Privacy:** [Glance's Private Apps documentation](https://glance-led.dev/docs/private-apps/) says its service stores the image URL and the device fetches frames over plain HTTP. Treat the URL and all frames as public. Titles disclose what is playing or in your library. If those details are sensitive, leave this in generic demo mode or do not configure it as a Private App. Never commit real configuration, private titles, generated images, device identifiers, access tokens, logs, or server addresses.

## Development

```sh
python -m unittest discover -s tests -v
```

The tests use only synthetic titles and loopback. No Plex server, live data, home deployment details, or artwork files are needed.
