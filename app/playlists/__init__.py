"""Keeping playlists fresh: watched videos leave, the best new uploads go in.

- rules.py    which playlists are managed, and each one's rules
- scoring.py  which videos a person is most likely to want
- planner.py  what a refresh would change; decides, never writes
- apply.py    makes the changes on YouTube, and undoes them
- runs.py     the log of what was changed
- job.py      runs each playlist's refresh once a day
"""
