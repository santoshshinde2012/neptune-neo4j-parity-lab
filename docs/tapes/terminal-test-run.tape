# terminal-test-run: recorded with VHS (charmbracelet/vhs) from the repository root; the commands below really run.
# Needs the default stack up and seeded (make up && make seed) unless noted. Re-record: vhs docs/tapes/terminal-test-run.tape
Source "docs/tapes/_settings.tape"
Set Height 360
Output docs/images/terminal-test-run.gif
Hide
Type "export PARITY_LOG_LEVEL=WARNING && clear" Enter
Sleep 400ms
Show
Type "make lint" Enter
Wait
Sleep 1s
Type `make test | grep -E 'Required test coverage|passed'` Enter
Wait
Sleep 3s
Screenshot docs/images/terminal-test-run.png
Sleep 1500ms
