# terminal-parity-report: recorded with VHS (charmbracelet/vhs) from the repository root; the commands below really run.
# Needs the default stack up and seeded (make up && make seed) unless noted. Re-record: vhs docs/tapes/terminal-parity-report.tape
Source "docs/tapes/_settings.tape"
Set Height 700
Output docs/images/terminal-parity-report.gif
Hide
Type "export PARITY_LOG_LEVEL=WARNING && clear" Enter
Sleep 400ms
Show
Type "make seed" Enter
Wait
Sleep 800ms
Type "make report" Enter
Wait
Sleep 3s
Screenshot docs/images/terminal-parity-report.png
Sleep 1500ms
