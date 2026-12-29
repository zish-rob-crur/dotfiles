# Chrome tab management

## Setup

1. Open `chrome://extensions` in the target Chrome profile. If a copy of Sleep Group is already loaded from another folder, disable that copy to avoid running two workers.
2. Enable Developer mode, choose **Load unpacked**, and select the [sleep-group](sleep-group) directory containing `manifest.json`. On this Mac the directory is `~/GitHubRepos/dotfiles/chrome/sleep-group`.
3. For the optional 30-minute reading timer, install [Auto Tab Discard](https://chromewebstore.google.com/detail/auto-tab-discard/jhnleheckmknfcgijgkadoemagpecfol). Export existing preferences before using **Options → Import** with [auto-tab-discard.json](auto-tab-discard.json). Import replaces the extension's settings. Skip this step if this profile already has the preset.

Repeat for each computer and profile, including Chrome Beta if needed. No build, symlink, store upload or browser profile files are required. After pulling changes, reload Sleep Group from the extensions page. Import the JSON again only if the timer rules changed.

## Behavior

Auto Tab Discard checks selected reading URLs after 30 minutes in the background. The preset skips pinned tabs, media, and detected unsaved forms. It never auto-closes tabs. Chrome's own Memory Saver works independently.

Sleep Group listens for Chrome's discarded state, regardless of what triggered it. It also collects eligible tabs on installation and startup. Each normal window gets a separate grey **💤 Sleep** group when needed. Reserve that exact name for the extension. Tabs already in other groups, pinned tabs, active or selected tabs, audible tabs and split views are skipped. Waking a tab removes it from Sleep. Chrome may sync the group itself according to its own settings.

The worker requests only `tabGroups`. It has no site access, network calls or background polling. Disabling it stops future changes. To keep the tabs when removing the group, use **Ungroup**.

## Maintenance

Edit [worker.js](sleep-group/worker.js) for grouping behavior. The timer uses seconds in `period` and JavaScript regexes prefixed with `re:` in `whitelist-url`. Keep the tests aligned with intentional changes.

From the repository root, run the offline checks with Node.js. The test uses a simulated Chrome API and does not touch the browser.

```sh
node --check chrome/sleep-group/worker.js
node chrome/tests/sleep-group.cjs
```

For a browser smoke test, use a test profile with two ungrouped pages and one page in a named group. Discard the background pages via `chrome://discards`. Check that only the ungrouped ones enter Sleep. Open one of them and verify that it leaves Sleep while the other remains collapsed.

The PNGs are checked in. To rebuild them after editing [icon.svg](icon.svg), run this from the repository root with ImageMagick installed.

```sh
for size in 16 32 48 128; do
  magick -background none chrome/icon.svg -resize "${size}x${size}" -strip "PNG32:chrome/sleep-group/icon${size}.png"
done
```
