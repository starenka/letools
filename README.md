# letools

Small single-purpose CLI tools, mostly used as `awful.spawn` targets from
[my AwesomeWM config](https://github.com/starenka/awesomerc) (or wherever
else — they're plain standalone scripts). Everything here is assumed to be
on `$PATH` (see Install below) rather than invoked by absolute path.

## Install

```
just install
```

Symlinks every tool into `~/bin/<name>`. Re-run after pulling changes; it's
idempotent (`ln -sf`).

## Tools

### brightness

Screen backlight control via `brightnessctl`.

```
brightness up|u      # +3%
brightness down|d    # -3% of maximum, no change at or below 1% (rounded up)
```

Requires `brightnessctl` (`apt install brightnessctl`).

### monitor

External/builtin display switching via `xrandr`, with per-Wi-Fi-network
resolution presets for the external monitor.

```
monitor external|e     # turn on external display
monitor integrated|i   # turn on builtin display (aliases: b, d)
monitor don            # external on + builtin off, then awesome.restart()
monitor doff           # builtin on + external off, then awesome.restart()
monitor watch          # daemon: run don/doff when the external output (dock) connects/disconnects
```

`external` and `don` enable the first connected external display in `xrandr` order and leave other
external displays untouched. `doff` releases stale outputs and enables the panel before disabling
live external displays. Both switch directions verify the replacement is active before turning off
the previous display. If a configured resolution fails, `monitor` warns and tries `xrandr --auto`.

`watch` listens to udev DRM hotplug events (`udevadm monitor`), debounces them and switches when
the first connected external changes or no display is active. It retries transient failures without
treating a failed query as an unplug. It needs
`DISPLAY`, so start it from your X autostart (e.g. awesome's `run_once` list).

Override without editing the script: `BUILTIN_RES` sets the builtin panel's
`xrandr --mode` (default `1680x1050`); `MONITOR_WIFI_RES="SSID1=RES1,SSID2=RES2"`
merges into (and can override) the built-in per-SSID resolution table.

### otp

TOTP codes kept in [pass](https://www.passwordstore.org/) +
[pass-otp](https://github.com/tadfisher/pass-otp): an alternative to Google Authenticator on the
phone, not a replacement. A `uv run --script` file (`zxing-cpp` + `opencv-python` declared inline,
only loaded for QR scanning).

```
otp import              # scan the Authenticator export QR code(s) with the webcam (--camera N)
otp import IMG...       # ...or read them from photos
otp import -            # otpauth-migration:// URIs on stdin, one per line
otp import -n ...       # dry run
otp list                # OTP entries (alias: ls)
otp code NAME           # print the current code
otp setup               # one-time, interactive: dedicated GPG key for the OTP folder
```

Getting the accounts over: in Authenticator, *Transfer accounts → Export* shows one or more QR codes
(`otpauth-migration://`, every seed in one blob). Exporting keeps the accounts on the phone. The app
blocks screenshots of that screen, so scan it with the webcam: the preview window closes on its own
once every QR code of the export has been seen (`q`/Esc stops early). The preview is mirrored so aiming
works like a mirror. Or photograph it with another device.

Each account becomes `otp/ISSUER/ACCOUNT` (prefix via `OTP_PASS_PREFIX`). Existing entries are never
overwritten, so re-importing is safe. HOTP (counter) accounts are skipped, because pass would advance the
counter separately from the phone. Seeds go to `pass otp insert` over stdin, never on the command line,
and are blanked out of any error it prints. Needs `otp setup` or an already initialized store, plus `oathtool`
(`apt install pass-otp oathtool`). Emacs wrappers: `sta:otp-copy` / `sta:otp-import` in
`~/.emacs.d`.

**Encryption.** Each account is one GPG-encrypted file `~/.password-store/otp/ISSUER/ACCOUNT.gpg` holding
its `otpauth://` URI (the seed). `otp setup` runs `pass init -p otp <key>` (or your `OTP_PASS_PREFIX`)
and writes `otp/.gpg-id`, leaving the store's root key alone. The folder must be new or empty because
`pass init` would re-encrypt existing entries. If you already use the store's key, skip setup and import
as before. File names are not encrypted. Importing only needs the public key; showing a code needs the
secret key, which gpg-agent uses once it has the key's passphrase.

**Passphrase.** `otp setup` asks for name, email, expiry (Enter takes the defaults; `--uid`/`--expire` skip
them) and a passphrase, then creates a dedicated ed25519 key protected by it. When a
code is needed, gpg's pinentry dialog asks for the passphrase (from Emacs too) and gpg-agent caches it for
10 min since last use, 2 h at most (`default-cache-ttl` / `max-cache-ttl` in `~/.gnupg/gpg-agent.conf`;
`gpgconf --reload gpg-agent` forgets it now).

The seeds are as safe as that passphrase: copies of the files (backups, a stolen laptop) are useless without
it. It doesn't help against programs running as you while the agent has it cached, root, or a keylogger.
Forgetting it means re-importing from the phone. Details: the docstring at the top of `otp`.

### player

`playerctl` wrapper defaulting to a specific player (`dog.unix.cantata.Cantata`
— override with the `PLAYER` env var, e.g. `PLAYER=org.mpris.MediaPlayer2.foo
player playpause`, or edit the default in the script).

```
player playpause | next | prev | stop
player volume-up | volume-down
player current   # prints "title - artist"
```

### volume

PulseAudio volume control via `pactl`, plus player-specific volume via
`playerctl` (hardcoded to `cantata` — edit `PLAYER` in the script).

```
volume level | l      # prints e.g. "42%" or "42M" if muted
volume up | u          # +2dB (capped, won't go above ~110%)
volume down | d        # -2dB
volume mute | m         # toggle mute
volume player-up | player-down
```

### torrent

`transmission-remote` wrapper for a Transmission daemon on another machine. A `uv run --script` file
(`httpx` declared inline).

```
torrent add URL|FILE...   # magnet, http(s) URL (.torrent fetched locally first), or a .torrent path
torrent fetch URL [-o DIR] # only download the .torrent behind URL, print its path
torrent list [-n] [-i SECS] # torrents with progress (default; aliases: ls, l); on a terminal it is live
                          # (redrawn every 2 s, paused while typing) with a prompt to remove: `3 5,7` removes,
                          # `d 3 5` also wipes data (confirms); Enter/q quits; -n = just print
torrent rm [-d] ID...     # non-interactive removal, -d also deletes the data
```

`fetch` uses the `f=` query parameter, the URL's `.torrent` filename, or `download.torrent`, in that
order. It adds `-1`, `-2`, etc. before the extension rather than overwriting a file, and prints the saved path.

http(s) URLs are downloaded by the tool itself (browser-like headers, redirects followed, an HTML answer is
searched for a `.torrent`/magnet link) and the file is uploaded to the daemon. Trackers that need a login get
a per-site login (form POST; fields per host in the `SITES` table in the script, currently `sktorrent.eu`);
the session cookies are kept in `~/.cache/torrent/cookies.txt` and the request is retried once.

Configure via `TRANSMISSION_HOST` / `TRANSMISSION_AUTH` env vars, or copy `torrent.toml.example` to
`torrent.toml` (next to the script, git-ignored, chmod 600) so it works from any directory:

```toml
host = "https://host:9999"    # "/transmission" appended if missing
auth = "user:password"        # passed via TR_AUTH + -ne, never on the command line
[logins]
"sktorrent.eu" = "user:password"
```

If the daemon is served on a LAN-only HTTPS name and `torrent` times out, the name is resolving to the
public address (the router does not loop LAN traffic back, no hairpin NAT). The name must resolve to the
server's LAN address on this machine:

```
getent hosts <name>                  # must print the LAN address, not the public one
dig +short @<router> <name>          # what the router answers (split DNS entry on the router)
```

With systemd-resolved and hard-coded global DNS servers (`DNS=` in `resolved.conf`) the public answer can
win a race and get cached, so route just that name to the router on the active link, and flush:

```
nmcli con mod "<connection>" ipv4.dns <router> ipv4.dns-search '~<name>'
nmcli con up "<connection>"; resolvectl flush-caches
resolvectl domain <iface>            # lists ~<name>
```

(or one `/etc/hosts` line `<server LAN IP> <name>`). The router side and the server's TLS setup are
documented in the infra repo, `roles/transmission/README.md`.

### alarm

Schedules a `notify-send` notification for a future time via a transient
`systemd --user` timer (`systemd-run --on-calendar=...`) — the scheduling
lives in systemd, not in a sleeping process, so it survives the shell that
launched it and the machine suspending.

```
alarm TIME MESSAGE [TITLE]
```

`TIME` is one of:

```
+30m | +2h | +1d | +1w          relative offset (units: s/m/h/d/w)
"tomorrow HH:MM[:SS]"           next calendar day at that wall-clock time
2026-09-20T21:00[:00]           ISO 8601 datetime (local time)
2026-09-20T21:00Z               UTC; numeric offsets such as +02:00 also work
```

`TITLE` defaults to `"alarm"`. Requires `notify-send` and a running
`systemd --user` instance.

### repls

`fzf` menu to launch a REPL: python (`uvx ipython`), js (`bun repl`), lua,
ruby, perl, php, clojure (`bb`/babashka), java (`jshell`), elisp
(`emacs`/ielm), go (`gore`), or rust (`evcxr`). Add/remove entries via the
`REPLS` table in the script.

```
repls
```

Requires `fzf`. Each entry needs its own interpreter on `PATH` (`uv`/`uvx`
for python, `bun` for js, `bb` for clojure, etc — see `REPLS` for the exact
command each label runs).

### rae_wotd

Fetches the Real Academia Española "word of the day" and caches it at
`~/.cache/rae_wotd/wotd-<date>.html` (one network call per day, subsequent
calls that day just print the cached path).

```
rae_wotd
```

A `uv`-run script (see the shebang) — `requests` is declared inline as a
dependency, no separate install step beyond having `uv` on PATH.

### startup

X session bootstrap: clears `~/.xsession-errors`, remaps a key to Menu,
swaps caps-lock for ctrl, disables screensaver/DPMS, sets key repeat rate,
then prompts (via `cowsay`) to `ssh-add` your keys and `su -` for a root
shell kept open in a terminal. Meant to be launched once per X session (e.g.
`kitty --start-as maximized startup` from an autostart list), not run
standalone.

```
startup
```

### xtrlock-pam

`xtrlock` with fingerprint unlock. xtrlock has no PAM support (it only
checks the password via `crypt()`), so this runs it in the background and
loops on `fprintd-verify`: a match kills xtrlock, while typing your password
into xtrlock still works as usual. Exiting either way also stops the pending
`fprintd-verify`, so the sensor isn't left busy for the next lock.

```
xtrlock-pam
```

Requires `xtrlock` and `fprintd` (`apt install xtrlock fprintd`) with an
enrolled finger (`fprintd-enroll`), and bash >= 5.1. xtrlock shows no
feedback while waiting for the sensor, and anyone who can spoof a print can
unlock, so it's weaker than password-only.

### wk

A named list of project directories on top of [uv](https://docs.astral.sh/uv/) (a
virtualenvwrapper replacement): `workon NAME` (`wo`) to `cd` in and activate
`.venv` (if any, so non-Python projects work too), and
project-file templates (`.dir-locals.el`, `.envrc`). `wk` is a stdlib-only `uv run --script` file.

```
eval "$(wk setup zsh)"                       # in .zshrc: defines workon, wk wrapper, completion

wk init foo                                 # ./foo + .venv (py 3.14) + registry + .dir-locals.el/.envrc from templates, then workon
wk init ~/projects/foo                      # create missing parents and register as foo
wk init foo -p 3.12 --init --install httpx  # specific interpreter, `uv init --bare`, packages
wk init                                     # in an existing dir: register it, create .venv if missing
wk init foo . -r requirements.txt           # name != dir name; pyproject.toml => `uv sync`
wk init docs --bare                         # Git and templates, no venv or uv

workon foo | wo foo | workon | workon -    # cd + activate; fzf picker; previous project (none: just deactivate)
wk cd | wk path [NAME] | wk ls | wk show NAME | wk rename OLD NEW | wk rm NAME [--venv]
wk alias NAME NEW                           # another name for the same project (wo NEW works too)
wk template dir-locals|envrc [NAME|DIR] [--force]   # install a template into an existing project
wk doctor
```

`workon`/`wo` are shell functions (from `wk setup`) because only your shell can change its own cwd
and environment; everything else is the plain `wk` program.

`wk init DIR` creates missing directories and uses the final path component as the project name.
Use `wk init NAME DIR` to choose a different name, or `wk init` alone for the current directory.

`wk init` requires Git. It creates a normal Git repository in the project directory unless the
directory is already in a repository. Existing repositories are reused, including when registering
a subdirectory, so no nested repository is created. `--bare` skips Python setup only.

`wk rm NAME` only unregisters the project. With `--venv`, it deletes a `.venv` directory only if it
contains both `pyvenv.cfg` and `bin/activate`; otherwise it leaves the directory and registration intact.
For a `.venv` symlink it removes only the link.

Registry: `$WK_HOME` (default `~/.local/share/wk`), one symlink `NAME -> project dir`.
The name `.last` is reserved for `wk init` to tell the shell which project to activate.
`WK_PYTHON` sets the default interpreter. `wk init` also installs `dir-locals.template.el` and
`envrc.template` as `.dir-locals.el` / `.envrc` (placeholders `{{name}}`, `{{dir}}`), only if the
file is absent, and adds them to `.git/info/exclude` at a repository root (not in a parent repo);
skip with `--no-emacs` / `--no-envrc`.
Template lookup: `$WK_DIR_LOCALS` / `$WK_ENVRC`, then `~/.config/wk/{dir-locals.el,envrc}`, then the
files next to the script. `wk` never runs `direnv allow`.
Tests: `just test` (fake uv, no network).

### weather

Unobtrusive weather data fetcher for a fixed location — current temp, rain
probability/amount, and an hourly forecast — with pluggable providers
(Open-Meteo, Meteosource, ČHMÚ's ALADIN model) and on-disk caching. Prints
normalized JSON to stdout; pair it with a UI (e.g. an AwesomeWM widget) that
just calls it and reads the result.

A `uv`-run script (see the shebang) — dependencies are declared inline, no
separate install step beyond having `uv` on PATH.

```
weather                      # fetch + print current weather as JSON
weather --force              # bypass cache_interval, always fetch live
weather location             # show the currently configured location
weather location "Query"     # geocode a place name and save it
weather provider             # show the currently active provider
weather provider <name>      # switch provider (open-meteo/meteosource/aladin)
```

Config lives in `weather.toml` next to the script (copy `weather.toml.example`
to get started — see that file for the full schema, including where to get
free API keys for Mapy.com geocoding and Meteosource). `weather.toml` and
`.weather-cache/` are gitignored since they hold live API keys and
location/forecast state. Each provider caches its last successful forecast. Both fresh and offline
results require matching coordinates and timezone; older cache files without location data need a live refresh.
ALADIN returns up to 12 consecutive complete intervals starting with the current hour. If that hour
is missing, the tool falls back to the last matching forecast rather than showing past hours as current.

### trello

Fetches a single Trello card — description, labels, members, checklists,
attachments and all comments — as Markdown text (default, for reading or
pasting into an AI assistant) or structured JSON (`--json`, stable keys:
`name`, `description`, `board`, `list`, `labels`, `members`, `checklists`,
`attachments`, `comments`, ...) for tools.

A `uv`-run script (see the shebang) — `httpx` is declared inline.

```
trello card https://trello.com/c/AbCdEfGh/12-title   # Markdown to stdout
trello card AbCdEfGh --json                      # short link/id, structured JSON for tools
trello download AbCdEfGh -o /tmp/card-files      # save uploaded attachments, print paths
trello lists https://trello.com/b/XyZ/board      # open lists + ids (tab-separated)
trello post LIST_ID "Title" -d "Description"     # create a card, prints its URL
trello comment AbCdEfGh "Looks good"             # add a comment; "-" reads text from stdin
```

`post` and `comment` write to Trello: the token needs `read,write` scope
(read-only is enough for the other commands). `post` takes a list id (get it
from `lists`); `-d -` / `comment CARD -` read the body from stdin.

`download` saves only uploaded files (not link attachments) into `-o DIR`
(default `./trello-<shortlink>`), never overwrites existing files, and prints one
saved path per line so an agent can open them. The final filename appears only after the transfer
finishes; the destination filesystem must support hard links.

Credentials come from `TRELLO_KEY` / `TRELLO_TOKEN` env vars if set, otherwise
from `trello.toml` next to the script (copy `trello.toml.example`, `chmod 600`;
it warns if the file is group/world-readable). `trello.toml` is gitignored.
Get a key and token (read-only, or read,write for `post`/`comment`) at <https://trello.com/power-ups/admin>.
