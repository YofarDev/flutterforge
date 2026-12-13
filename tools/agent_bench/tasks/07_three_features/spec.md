Add three screens, each opened from the Home screen:

- **About** (feature `about`): a static page showing the app's name and a short localized description. No data.
- **Notes** (feature `notes`): a list of notes (title and date) loaded from a remote API. There is no real backend yet: keep a placeholder remote data source that returns a few notes after a short delay. The screen shows a loading indicator, a localized error with a retry button when loading fails, and the list otherwise.
- **Settings** (feature `settings`): a "compact mode" switch. The rule lives in a domain service: compact mode can only be turned on when the text scale is at most 1.3; otherwise the switch stays off and a localized explanation is shown.

All user-facing texts are localized in every language the app supports.
