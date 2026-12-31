# Gleaner

A keyboard-first FreshRSS reader for the Linux desktop.

Gleaner is an independent client. Not affiliated with or endorsed by the FreshRSS project.

![Gleaner showing feeds, a list of articles and an open article](screenshots/light.png)

Walk the list with `j`, skip to the next unread with `h`, star what you want to keep with `f`, and open the original with Space:

![Moving through articles, starring one and opening another with the keyboard](screenshots/keys.gif)

## What it does

- Shows categories, feeds and unread counts next to your articles. Below 1,000 pixels wide it switches to one column.
- Marks articles read, stars them and marks a whole feed read, in step with your server. Articles that arrive while you mark everything read stay unread.
- Uses mostly the same keys as the FreshRSS website.
- Follows your light or dark setting and accent color, adjusted when the color would be hard to read.
- Can notify you about new articles. This is off until you turn it on.

Articles are shown as plain text with one picture. Pages, scripts and embeds never load inside the app.

## Install

Gleaner is a Flatpak and needs [Flatpak with Flathub](https://flathub.org/setup) set up. Download `gleaner.flatpak` from the [releases page](https://github.com/jtcarrasco/gleaner/releases), then:

```
flatpak install --user gleaner.flatpak
```

It is tested on Fedora 45 (GNOME and KDE Plasma) and Arch with Hyprland.

## Connect

1. In FreshRSS, turn on **Settings → Authentication → Allow API access**.
2. Set an API password under **Settings → Profile**. This is separate from your web login.
3. Start Gleaner and enter your server's address, your username and the API password.

Use an `https://` address unless the server is on a network you trust.

## Keys

| Key | Action |
|---|---|
| `j` / `k`, arrows | Next / previous article |
| `h` | Next unread article |
| `Home` / `End` | First / last article |
| `Enter` | Open the article |
| `Space` | Open in browser |
| `Page Up` / `Page Down` | Scroll the article |
| `Esc` | Back |
| `r` | Mark read / unread |
| `f` | Star / unstar |
| `m` | Load more |
| `u` | Unread only / all |
| `n` / `p` | Next / previous feed |
| `o` | Show / hide a category's feeds |
| `q` / `R` | Refresh |
| `,` / `?` | Settings / list of keys |
| `Ctrl+Q` | Quit |

Tab moves between buttons, and Enter or Space presses them.

## Your login and data

- The API password is sent once to log in and isn't saved. The login token it returns is kept in your system keyring (GNOME, KDE Wallet or any other Secret Service). There is no fallback to a file: without a keyring, Gleaner tells you and doesn't connect.
- The address, username, notification setting and window size are saved in ordinary files.
- Gleaner talks to your FreshRSS server, and loads article pictures and feed icons from wherever the feed points. There is no telemetry.
- In the Flatpak it can use the network, the display, the keyring and notifications. It has no access to your documents.

## Development

Python 3.12 or newer, PySide6 and QML.

```
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
QT_QPA_PLATFORM=offscreen .venv/bin/pytest
.venv/bin/gleaner
```

`tools/demo-server.py` is a pretend FreshRSS with made-up articles, for trying changes without a real account.

To build the Flatpak:

```
flatpak-builder --user --install --install-deps-from=flathub --force-clean build-dir flatpak/com.jtcarrasco.Gleaner.yml
```

There is an early Mac version, without a download yet. To build `dist/Gleaner.app` on an Apple Silicon Mac with macOS 13 or newer, use Python 3.12 to 3.14 for the environment above, then:

```
.venv/bin/pip install pyinstaller
./macos/build.sh
```

It isn't signed by Apple, so macOS may ask about the Keychain again after each build. Choose Always Allow.

After changing a Python dependency, update the versions in `tools/flatpak-python-deps.py` and run it.

## Built with AI help

Most of the code, tests and documentation was written with Claude, Anthropic's AI model, working from my direction. I decided what Gleaner should be and how it should behave, approved each stage, and use it on my own desktop.

## License

[MIT](LICENSE). The "g" in the icon is from Elsie Swash Caps Black, under the SIL Open Font License.
