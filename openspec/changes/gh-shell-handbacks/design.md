Before a hand-back runs, spec-check's hook blocks it when the pull request
it names has an unread change. A hand-back that gh-shell does not
recognise, such as `timeout 60 gh pr ready 12 -R o/r`, is not blocked,
even when it names its pull request. Issue #141 tracks this, together with
the cause: gh-shell's rules for which words of a command make a hand-back.
