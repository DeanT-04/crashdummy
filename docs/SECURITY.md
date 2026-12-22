# Security and privacy

- **Design scripts are real Python.** `build_model` runs the script your AI client writes, with your user account's full access. There is no sandbox. Read a script before building it if you do not trust where it came from.
- **Everything stays on your computer.** Crashdummy itself sends nothing over the network. Your AI client still sends its own conversation, including tool results, to its provider.
- **The viewer is local and read-only.** It listens on `127.0.0.1` only and serves the viewer and the `builds/` folder. There is no login, so other programs on the same computer can read it.
- **File names are checked.** Design and test names may contain only lower-case letters, digits, `_` and `-`, so a tool call cannot write outside `designs/` and `builds/`. A script can, because it is ordinary Python.

Please report a security problem through the repository's private vulnerability reporting (Security tab) rather than a public issue.
