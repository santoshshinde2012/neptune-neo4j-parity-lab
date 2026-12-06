# neptune-local-floci-run: recorded with VHS (charmbracelet/vhs) from the repository root; the commands below really run.
# Starts from a stopped stack and runs the neptune-local profile (Floci Neptune emulator). Re-record: vhs docs/tapes/neptune-local-floci-run.tape
Source "docs/tapes/_settings.tape"
Set Height 690
Output docs/images/neptune-local-floci-run.gif
Hide
Type "export PARITY_LOG_LEVEL=WARNING && clear" Enter
Sleep 400ms
Show
Type "make up PROFILE=neptune-local 2>&1 | tail -n 3" Enter
Wait
Sleep 800ms
Type "make seed PROFILE=neptune-local" Enter
Wait
Sleep 800ms
Type "make test PROFILE=neptune-local | tail -n 2" Enter
Wait
Sleep 800ms
Type `make report PROFILE=neptune-local | grep -E '"(questions|portable|rewrite|blocked|cases_compared|cases_matched|cases_differed)"|compared|matched'` Enter
Wait
Sleep 800ms
Type "make pivot PROFILE=neptune-local | tail -n 2" Enter
Wait
Sleep 3s
Screenshot docs/images/neptune-local-floci-run.png
Sleep 1500ms
