# AuraVeZly Scraper Website

A Python-based web scraper built on top of **Playwright** + **playwright-stealth** that mirrors a website's frontend assets (HTML, CSS, JS, images) locally, for learning and reference purposes.

It runs from the terminal, uses a real headless Chrome browser with stealth patches to reduce bot detection, and can even get past a Cloudflare/captcha wall with a bit of manual help through a local dashboard.

## Features

- **Stealth browser automation** — Uses Playwright with `playwright-stealth` to launch a headless Chrome browser that's harder for sites to fingerprint as a bot.
- **Cloudflare / captcha bypass helper** — If the target site shows a Cloudflare check or captcha, the scraper pauses and spins up a local dashboard at `http://localhost:5000` so you can solve the challenge manually in your own browser, then click a button to let the bot continue.
- **Asset downloader** — Detects and downloads a site's main assets: CSS files, JS files, and images, while keeping the same folder structure as the original site.
- **Ad/tracker blacklist filter** — Automatically skips assets from ads, analytics, and tracker domains (e.g. `doubleclick`, `googlesyndication`, `facebook pixel`, etc.) so you don't download junk.
- **Auto-beautify minified code** — Detects minified CSS/JS files and automatically formats them (via `cssbeautifier` / `jsbeautifier`) so the downloaded code stays readable, including a syntax-fix pass for common line-break issues.
- **Internal page crawler** — Finds internal `.html` links on the same domain and lets you choose how many of them to download as well.
- **Local mirror rebuild** — Rewrites the saved `index.html` (and any downloaded pages) so all asset/link references point to the local copies instead of the original URLs.
- **Progress indicator** — Shows a live percentage-based progress bar in the terminal while downloading.

## Requirements

- Python 3.9+
- Google Chrome installed (used via Playwright's `channel="chrome"`)
- The following Python packages:

```bash
pip install playwright playwright-stealth requests beautifulsoup4 jsbeautifier cssbeautifier
playwright install chrome
```

## Usage

1. Run the script:

   ```bash
   python auravezly_scraper.py
   ```

2. Enter the local folder path where you want the mirrored site saved.
3. Enter the target website URL (must include `https://`).
4. If a Cloudflare/captcha wall is detected:
   - Open `http://localhost:5000` in your own browser.
   - Solve the challenge there manually.
   - Click **"Issue Solved, Continue!"** to resume the bot.
5. Choose how many CSS/JS/image assets you want to download.
6. Choose how many internal `.html` pages (if any are found) you want to download.
7. Wait for the process to finish — the mirrored site will be saved in the folder you chose, with `index.html` as the entry point.

## Notes

- This tool is intended for **learning/reference purposes only** — use it responsibly and only on sites you have permission to scrape.
- The ad/tracker blacklist can be edited in the `BLACKLIST_KEYWORDS` list near the top of the script.

## Disclaimer

Please read [DISCLAIMER.md](DISCLAIMER.md) before using this tool.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
