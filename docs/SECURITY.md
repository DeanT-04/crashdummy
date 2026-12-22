# Security and privacy

- **Design scripts are real Python.** `build_model` runs the script your AI client writes, with your user account's full access. There is no sandbox. Read a script before building it if you do not trust where it came from.
- **Everything stays on your computer.** Crashdummy itself sends nothing over the network. Your AI client still sends its own conversation, including tool results, to its provider.
- **The viewer is local, but it can start jobs and write files.** It listens on `127.0.0.1` only. From the page you can rebuild a design at other sizes, rerun its saved tests, and save sizes, notes and versions. It cannot change a script, a test or a limit.
- **Other websites cannot use it.** Any page open in your browser could try to send requests to the viewer, so:
  - Every request, reads included, must name `127.0.0.1` or `localhost` and the right port as its host. This stops a site that points its own name at your computer.
  - Every request that starts a job or writes a file also needs the viewer's own `Origin`, a secret token that is new each time the viewer starts, and a JSON body of at most 16 KB.
  - Only sizes the design script has are accepted, and only as numbers or yes/no. The viewer never accepts script text or a file path.
  - A note is stored and shown as plain text, never as HTML. Your assistant reads it as text too, so a note can influence it just as a chat message from you can.
  - Other sites cannot show the viewer inside their own page, and the page runs only its own code.
- **Other programs on your computer are not kept out.** There is no login. A program that can reach `127.0.0.1` can read the page, and the token in it. On a computer you share, close the viewer when you are not using it.
- **File names are checked.** Design and test names may contain only lower-case letters, digits, `_` and `-`, so a tool call cannot write outside `designs/` and `builds/`. A design script can, because it is ordinary Python.

Please report a security problem through the repository's private vulnerability reporting (Security tab) rather than a public issue.
