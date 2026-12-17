# Prompt for your banner-making agent

Copy the prompt below into your coding or image-capable AI agent. It is meant to run in **your local checkout**. No generated banners or media-library exports come with this repo.

> Make original Glance Scroll artwork for just the titles I give you. Ask whether the titles are okay to send to any external image service; otherwise work locally with generic or manually supplied references. Do not read my Plex token, environment files, server logs, watch history, account details, or full library. Do not upload files or publish changes without my separate approval.
>
> For each title, build a 192 × 32 pixel RGB PNG. Use a crisp, high-contrast title or licensed logo in the left 110 pixels. Keep any artwork on the right, with one strong silhouette or focal point that survives the resize. Keep a dark, quiet background behind text and allow a few pixels of breathing room on every side. Generate the art without lettering and render the exact title separately. If licensed title art is unavailable, use a readable text wordmark; do not invent a logo and pass it off as official.
>
> Use artwork you made, artwork I supplied and have permission to use, or artwork with reuse rights you can verify. Do not rip stills, official key art, or packs from other projects. Keep a private record of asset sources and licenses. Preserve sharp type, avoid dense detail and tiny thin text, and keep the subtitle or small status line legible at real size if you include one.
>
> Save each frame as `artwork/<kind>-<title-slug>-<year>.png`, for example `artwork/movie-example-film-2026.png`. Use `show` for series. Lowercase the title, fold accents to ASCII, and replace runs of non-alphanumeric characters with one hyphen. Omit the final hyphen and year if the year is unknown. Do not use paths, account names, server IDs, or any other personal data in filenames.
>
> Verify every file is an RGB PNG, exactly 192 × 32, with no metadata. Review the frames at 1× and 4× nearest-neighbor zoom. Show me a contact sheet locally before calling the set finished; keep the PNGs and contact sheet out of Git. If a title is ambiguous, ask before choosing its artwork.
