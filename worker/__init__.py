"""The censor's worker: a container of its own that downloads the sound of a
video, writes down every word with its time, and speaks the replacements.

It handles media from outside, so it gets nothing of the app's: no database, no
config and no key. The app asks it over a private network, with a token."""
