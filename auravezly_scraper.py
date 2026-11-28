"""
AuraVeZly Scraper Website
A Playwright-based scraper that mirrors a website's frontend assets
(HTML, CSS, JS, images) locally for learning and reference purposes.

License: MIT
Copyright (c) 2026 Auravezly
"""

import os
import sys
import time
import re
import threading
import requests
import jsbeautifier
import cssbeautifier
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth

# Keywords used to filter out ads, trackers, and analytics scripts/assets
# so the local mirror only keeps the assets we actually care about.
BLACKLIST_KEYWORDS = [
    'ads', 'analytics', 'tracker', 'doubleclick', 'mgid', 'fbq',
    'facebook', 'pixel', 'googleads', 'googlesyndication',
    'adservice', 'adnxs', 'shopee.co.id/m/', 'gojek.com'
]

# Used to pause the main thread while we wait for the user to solve
# a Cloudflare/captcha challenge manually through the local dashboard.
PAUSE_EVENT = threading.Event()
PAUSE_EVENT.set()
LOCAL_SERVER_INSTANCE = None


def check_is_minified(code_text):
    """Heuristic check: guesses whether a CSS/JS file is minified
    (very long lines, or a huge blob crammed into very few lines)."""
    lines = code_text.split('\n')
    for line in lines:
        if len(line) > 150:
            return True
    return len(lines) < 3 and len(code_text) > 100


def fix_js_syntax_errors(js_text):
    """Fixes line breaks that jsbeautifier sometimes introduces in the
    middle of multi-character operators/keywords (e.g. 'const\\n x' or
    '=\\n=' becoming a broken '==')."""
    js_text = re.sub(r'(const|let|var|return)\s*\n+\s*', r'\1 ', js_text)
    js_text = re.sub(r'\+\s*\n+\s*=', '+=', js_text)
    js_text = re.sub(r'=\s*\n+\s*=', '==', js_text)
    js_text = re.sub(r'=\s*\n+\s*>', '=>', js_text)
    js_text = re.sub(r'document\s*\n*\s*\.\s*\n*\s*getElementById', 'document.getElementById', js_text)
    return re.sub(r'add\s*\n*\s*EventListener', 'addEventListener', js_text)


def get_target_directory():
    """Asks the user for the local folder where the mirrored site will be
    saved, and confirms before overwriting a non-empty folder."""
    while True:
        print("\n=============================================")
        print("           AURAVEZLY SCRAPER WEBSITE           ")
        print("=============================================")
        folder_input = input("Enter target parent folder path: ").strip()

        if os.path.isdir(folder_input):
            if os.listdir(folder_input):
                print("\n⚠️ [WARNING] Target folder is not empty!")
                if input("Replace all files in this folder? (y/n): ").strip().lower() not in ['y', 'yes']:
                    sys.exit()
            return folder_input

        print("❌ [ERROR] Folder not found! Please try again.")


def print_progress(current, total, filename, file_type):
    """Prints a single-line progress indicator for the current download."""
    percent = (current / total) * 100
    sys.stdout.write(f"\r[🔄] [{percent:6.1f}%] Downloading {file_type.upper()}: {filename:<40}")
    sys.stdout.flush()


# Local dashboard page shown at http://localhost:5000 whenever the bot
# hits a Cloudflare/captcha wall and needs a human to solve it manually.
HTML_DASHBOARD_HELP = """<!DOCTYPE html>
<html>
<head>
    <title>Bot Needs Help!</title>
    <style>
        body { font-family: 'Segoe UI', Arial; background: #0f0f12; color: #e0e0e0; text-align: center; padding-top: 10%; }
        .box { width: 500px; margin: auto; background: #17171e; padding: 30px; border-radius: 16px; box-shadow: 0 10px 30px rgba(0,0,0,0.7); border: 2px solid #ff4a4a; }
        h2 { color: #ff4a4a; margin-top: 0; }
        .msg { font-size: 16px; background: #22222b; padding: 15px; border-radius: 10px; color: #ffde7d; font-style: italic; margin-bottom: 25px; line-height: 1.5; }
        .btn { display: inline-block; width: 90%; background: #00adb5; color: white; font-weight: bold; padding: 14px; border: none; border-radius: 8px; cursor: pointer; text-decoration: none; font-size: 15px; transition: 0.3s; }
        .btn:hover { background: #008c9e; box-shadow: 0 0 15px rgba(0,173,181,0.4); }
    </style>
</head>
<body>
    <div class="box">
        <h2>🤖 AURAVEZLY BOT INTERVENTION</h2>
        <div class="msg">
            "I'm stuck here, could you please solve this for me?"
        </div>
        <a href="/resume" class="btn">Issue Solved, Continue! 🚀</a>
    </div>
</body>
</html>"""


class HelpBreakServer(BaseHTTPRequestHandler):
    """Tiny local HTTP server that shows the help dashboard and, once the
    user clicks 'Continue', resumes the paused scraping thread."""

    def do_GET(self):
        if self.path == '/resume':
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(
                b"<html><body><script>window.close();</script>"
                b"<h3 style='font-family:Arial;color:#a6e22e;text-align:center;margin-top:50px;'>"
                b"Message dismissed! Go back and check your terminal...</h3></body></html>"
            )

            PAUSE_EVENT.set()
            threading.Thread(target=shutdown_server).start()
            return

        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        self.wfile.write(HTML_DASHBOARD_HELP.encode('utf-8'))

    def log_message(self, format, *args):
        # Silence the default request logging in the terminal.
        return


def start_server_and_wait():
    """Starts the local help dashboard server and blocks until the user
    resolves the challenge and clicks the 'Continue' button."""
    global LOCAL_SERVER_INSTANCE
    PAUSE_EVENT.clear()
    print("\n\n========================================================")
    print("🤖 BOT: \"I'm stuck here, could you please solve this for me?\"")
    print("👉 Please open your browser manually and go to:")
    print("👉 http://localhost:5000/")
    print("========================================================\n")

    LOCAL_SERVER_INSTANCE = HTTPServer(('', 5000), HelpBreakServer)
    LOCAL_SERVER_INSTANCE.serve_forever()


def shutdown_server():
    """Stops the local help dashboard server once it's no longer needed."""
    global LOCAL_SERVER_INSTANCE
    if LOCAL_SERVER_INSTANCE:
        LOCAL_SERVER_INSTANCE.shutdown()


def build_structure_and_save(parent_folder, asset_url, raw_content, extension, current_index, total_count, is_binary=False):
    """Rebuilds the asset's original folder structure inside the target
    directory, beautifies minified CSS/JS, and writes the file to disk.
    Returns the new relative path so the HTML tag can be updated to
    point at the local copy instead of the remote URL."""
    parsed_url = urlparse(asset_url)
    original_path = os.path.dirname(parsed_url.path).lstrip('/')
    original_filename = os.path.basename(parsed_url.path)

    if not original_filename:
        if extension == 'html':
            original_filename = "index.html"
        else:
            original_filename = f"image_{current_index}.{extension}" if extension in ['jpg', 'png', 'svg'] else f"file.{extension}"

    if extension == 'html' and not original_filename.endswith('.html'):
        original_filename = original_filename + ".html"

    full_local_folder = os.path.join(parent_folder, original_path)
    os.makedirs(full_local_folder, exist_ok=True)

    print_progress(current_index, total_count, original_filename, extension)
    final_file_path = os.path.join(full_local_folder, original_filename)

    if is_binary:
        with open(final_file_path, "wb") as f:
            f.write(raw_content)
    else:
        # Auto-beautify minified CSS/JS so the downloaded copy stays readable.
        if check_is_minified(raw_content):
            if extension == "css":
                raw_content = cssbeautifier.beautify(raw_content)
            elif extension == "js":
                raw_content = jsbeautifier.beautify(raw_content)
                raw_content = fix_js_syntax_errors(raw_content)

        with open(final_file_path, "w", encoding="utf-8") as f:
            f.write(raw_content)

    return os.path.join(".", original_path, original_filename).replace('\\', '/')


def start_bot():
    """Main entry point: launches a stealth browser, loads the target
    page, downloads its assets and (optionally) linked internal pages,
    then rewrites index.html to reference the local copies."""
    parent_folder = get_target_directory()
    target_url = input("\nEnter target website URL (with https://): ").strip()

    html_raw_content = ""
    cookies_dict = {}
    # Spoofed user agent so requests look like a real Chrome browser.
    user_agent_stealth = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

    print("\n[🕵️] Launching stealth browser engine in the background...")
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True, channel="chrome")
            context = browser.new_context(user_agent=user_agent_stealth, viewport={"width": 1280, "height": 720})

            # Applies anti-fingerprinting patches so the target site is
            # less likely to detect this as an automated browser.
            stealth = Stealth()
            stealth.apply_stealth_sync(context)

            page = context.new_page()

            try:
                page.goto(target_url, wait_until="commit", timeout=20000)
            except:
                pass

            time.sleep(2)
            page_source = page.content().lower()

            # If a Cloudflare/captcha wall is detected, pause and let the
            # user solve it manually via the local help dashboard.
            if "cloudflare" in page_source or "captcha" in page_source or "checking your browser" in page_source:
                start_server_and_wait()
                PAUSE_EVENT.wait()

            try:
                page.goto(target_url, wait_until="networkidle", timeout=15000)
            except:
                pass

            time.sleep(2)

            html_raw_content = page.content()
            playwright_cookies = context.cookies()
            cookies_dict = {c['name']: c['value'] for c in playwright_cookies}
            browser.close()

        except Exception as e:
            print(f"\n❌ Failed to process the main page: {e}")
            return

    soup = BeautifulSoup(html_raw_content, 'html.parser')
    base_domain = urlparse(target_url).netloc

    # Collect CSS/JS/image tags, skipping anything matched by the blacklist.
    css_tags = [t for t in soup.find_all('link', rel='stylesheet') if t.get('href') and not any(k in t.get('href').lower() for k in BLACKLIST_KEYWORDS)]
    js_tags = [t for t in soup.find_all('script') if t.get('src') and not any(k in t.get('src').lower() for k in BLACKLIST_KEYWORDS)]
    img_tags = [t for t in soup.find_all('img') if t.get('src') and not any(k in t.get('src').lower() for k in BLACKLIST_KEYWORDS)]

    all_tags = [('css', t) for t in css_tags] + [('js', t) for t in js_tags] + [('img', t) for t in img_tags]
    total_assets = len(all_tags)

    print(f"\n[🔍] Detected {total_assets} main asset files (CSS, JS, Images).")

    while True:
        try:
            user_input = input(f"How many files do you want to download? (Min 1, Max {total_assets}): ").strip()
            limit_download = int(user_input)
            if limit_download < 1:
                print("⚠️ [Warning] Minimum download amount is 1 file! Please try again.")
                continue
            limit_download = min(limit_download, total_assets)
            break
        except ValueError:
            print("❌ [Error] Please enter a valid number!")

    print(f"\n[🔍] Downloading main assets (progress shown as percentage)...")

    session = requests.Session()
    session.headers.update({"User-Agent": user_agent_stealth})
    session.cookies.update(cookies_dict)

    for i in range(limit_download):
        tag_type, tag = all_tags[i]
        attr = 'href' if tag_type == 'css' else 'src'
        asset_url = urljoin(target_url, tag.get(attr))
        try:
            res = session.get(asset_url, stream=(tag_type == 'img'), timeout=10)
            if res.status_code == 200:
                tag[attr] = build_structure_and_save(
                    parent_folder,
                    asset_url,
                    res.content if tag_type == 'img' else res.text,
                    'png' if tag_type == 'img' else tag_type,
                    i + 1,
                    limit_download,
                    is_binary=(tag_type == 'img')
                )
            time.sleep(0.3)
        except:
            pass

    # Remove any asset tags the user chose not to download, so the saved
    # HTML doesn't reference broken/missing local files.
    for i in range(limit_download, total_assets):
        try:
            all_tags[i].decompose()
        except:
            pass

    print("\n\n[🔍] Checking internal links for related .html pages to download...")
    html_links_queue = []
    for a_tag in soup.find_all('a', href=True):
        href = a_tag.get('href')
        full_href_url = urljoin(target_url, href)
        parsed_href = urlparse(full_href_url)
        if parsed_href.netloc == base_domain and not href.startswith('#') and href != '/':
            if not any(parsed_href.path.lower().endswith(ext) for ext in ['.jpg', '.png', '.zip', '.pdf', '.css', '.js']):
                if a_tag not in [item for item in html_links_queue]:
                    html_links_queue.append((a_tag, full_href_url))
                    time.sleep(1)

    total_html_files = len(html_links_queue)

    if total_html_files > 0:
        print(f"[🔍] Found {total_html_files} internal HTML pages to choose from.")

        try:
            user_download_html = input(f"How many HTML pages do you want to download? (Max: {total_html_files}, type 0 to skip): ")
            html_choice = int(user_download_html)
        except ValueError:
            html_choice = 0

        if html_choice > 0:
            html_links_queue = html_links_queue[:html_choice]
            total_html_files = len(html_links_queue)

            print(f"[🔄] Downloading {total_html_files} internal pages...")
            for idx, (a_tag, full_href_url) in enumerate(html_links_queue):
                try:
                    res_html = session.get(full_href_url, timeout=10)
                    if res_html.status_code == 200:
                        new_html_path = build_structure_and_save(
                            parent_folder,
                            full_href_url,
                            res_html.text,
                            'html',
                            idx + 1,
                            total_html_files,
                            is_binary=False
                        )
                        a_tag['href'] = new_html_path
                    time.sleep(0.3)
                except:
                    pass
        else:
            print("[⏭️] Skipped downloading internal pages by user choice.")
    else:
        print("[🔒] No additional internal (.html) pages detected.")

    # Beautify any inline <style> blocks that look minified.
    for t in soup.find_all('style'):
        if t.string and check_is_minified(t.string):
            try:
                t.string = cssbeautifier.beautify(t.string)
            except:
                pass

    with open(os.path.join(parent_folder, "index.html"), "w", encoding="utf-8") as f:
        f.write(soup.prettify())

    print("\n=============================================")
    print("🎉 SUCCESS! Site mirrored locally without errors!")
    print("=============================================")


if __name__ == "__main__":
    start_bot()