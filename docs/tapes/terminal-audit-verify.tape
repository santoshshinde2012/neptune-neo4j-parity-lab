# terminal-audit-verify: recorded with VHS (charmbracelet/vhs) from the repository root; the commands below really run.
# Needs the default stack up and seeded (make up && make seed) unless noted. Re-record: vhs docs/tapes/terminal-audit-verify.tape
Source "docs/tapes/_settings.tape"
Set Height 260
Output docs/images/terminal-audit-verify.gif
Hide
Type "export PARITY_LOG_LEVEL=WARNING && clear" Enter
Sleep 400ms
Show
Type "make audit-verify" Enter
Wait
Sleep 2s
Screenshot docs/images/terminal-audit-verify.png
Sleep 1500ms
