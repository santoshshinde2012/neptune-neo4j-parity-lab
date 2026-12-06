# terminal-pivot-probe: recorded with VHS (charmbracelet/vhs) from the repository root; the commands below really run.
# Needs the default stack up and seeded (make up && make seed) unless noted. Re-record: vhs docs/tapes/terminal-pivot-probe.tape
Source "docs/tapes/_settings.tape"
Set Height 640
Output docs/images/terminal-pivot-probe.gif
Hide
Type "export PARITY_LOG_LEVEL=WARNING && clear" Enter
Sleep 400ms
Show
Type "make pivot" Enter
Wait
Sleep 3s
Screenshot docs/images/terminal-pivot-probe.png
Sleep 1500ms
