# Notes for Claude Code

Read `docs/poc-design.md` first. It explains what this repo tests and which rules the API enforces.

Code rules:
- Python, small files, plain names. No abstraction that isn't needed yet.
- Code must be easy to read for any engineer. Use simple object-oriented Python: a class for each real thing (a parcel, a store), with its behaviour as methods, one clear job per class, and type hints. Objects rather than loose dicts. Plain functions are fine where a class adds nothing, such as FastAPI endpoints.
- Code is grouped by topic, one folder each (see the map in `README.md`). New code goes in the folder of its topic, and `shared/` is only for what several topics use. Keep the map up to date.
- Business rules live in the REST API only. Never copy them into an MCP server or a prompt.
- Don't tune anything to make one setup win.
- Everything is made up: company, people, data. Nothing may point to a real company or person.
- MCP changed a lot in the 2026-07-28 spec. Check the current official Python SDK docs before writing MCP code.
- Raw benchmark output is never edited or overwritten: one new file per run.
