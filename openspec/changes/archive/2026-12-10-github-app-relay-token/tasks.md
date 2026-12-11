## 1. github-app

- [x] 1.1 Finding relay identities: by the name in `inquisitor.json`,
      and by App ID
      (github-app spec: *Every identity of the answer service's GitHub
      relay App is a relay identity*; *The relay's App ID comes only from
      its stored credentials*; *An identity holding a client ID is a
      relay identity when its App is the relay's*; *A client ID's App ID
      is stored after its first lookup*; *A malformed relay
      setting makes every identity a relay identity*)
- [x] 1.2 The refusals of each command that would hand a relay
      identity's token to a program (github-app spec: *No github-app
      command hands a relay identity's token to a program*)
- [x] 1.3 The `api` command (github-app spec: *The api command makes a
      GitHub request with the installation token and prints only the
      response*; *The api command accepts only gh api's method, field and
      input options*)
- [x] 1.4 github-app's SKILL.md and README: which commands a relay
      identity can run (github-app spec: *No github-app command hands a
      relay identity's token to a program*), `api`'s options, and the
      one form of an `api` post the post hooks read, `api <endpoint> -X
      <method> --input <file>`. The answer service passes `-F body=@-`
      instead, the text on standard input, which no hook needs to read
      since the service runs its commands on the host (gh-post spec: *The reader reads the
      github-app skill's api command as gh api*; the reader itself is task
      2.1)
- [x] 1.5 Every command, `api` included, refuses an abbreviated option
      (github-app spec: *github-app refuses an abbreviated option*)
- [x] 1.6 A relay identity's token cached in the keychain; on a host
      with no keychain tool, or a failing one, minted for each command
      (github-app spec:
      *A relay identity's token is cached only in the keychain*; *A host
      with no keychain tool mints a relay identity's token for each
      command*; *A failing keychain tool falls back to minting a relay
      identity's token for each command*). Measured 2026-11-28:
      - macOS `security find-generic-password` exits 44 for a missing
        entry.
      - In Debian bookworm with libsecret-tools 0.20.5, `secret-tool
        lookup` exits 1 with nothing on standard error for a missing entry
        under a running gnome-keyring. With no secret service running it
        exits 1, printing `Cannot autolaunch D-Bus without X11 $DISPLAY`.
        So github-app takes `secret-tool`'s exit 1 with empty standard
        error as a missing entry, and any other `secret-tool` failure as a
        failing tool.
      - On macOS 26.6.2, with a throwaway keychain locked, `security
        find-generic-password -w` for an entry the keychain held and
        `security add-generic-password -U` each showed macOS's unlock
        prompt and were still waiting when killed at 20 seconds, while
        `find-generic-password` for a missing entry exited 44 in 0.01
        seconds. github-app's 10-second limit on a keychain tool sits
        between those two timings, leaving a slow host ample room.
- [x] 1.7 `store-credentials` and `check`, run for the relay or a
      sharer, warn of each sharer (github-app spec: *A sharer is
      an identity that uses the relay's App ID*; *store-credentials and
      check warn of each sharer*)
- [x] 1.8 `check`'s `relay` field (github-app spec: *check reports
      whether the identity is a relay identity, and why*)
- [x] 1.9 github-app reads `inquisitor.json` from
      `${XDG_CONFIG_HOME:-$HOME/.config}/shared-skills/` (github-app
      spec: *github-app finds inquisitor.json by the rule that finds its
      own config*)

## 2. Inquisitor

- [x] 2.1 The shared post reader reads `api` calls (gh-post spec: *The
      reader reads the github-app skill's api command as gh api*; *An
      api word is an api after a word that may name github-app*; *A command
      run by a variable may hold an api word*; *A
      skill's script clearly posts by its subcommand*; *A command
      mentions a gh post verb by one of a closed list of word sequences*)
- [x] 2.2 The answer service makes these GitHub requests as the relay
      through `api`:
      - its relay posts, edits and deletes, a post's or edit's text on
        standard input (answer-service spec: *A relay post is posted by
        a host command, unvetted*);
      - setup's read of the repositories the relay installation can
        reach, `installation/repositories`, paged with `per_page` and
        `page` in the endpoint, since `api` refuses `--paginate`
        (answer-service spec: *A posting check reads what each surface
        grants*)
- [x] 2.3 Setup shows the warnings each relay identity's check returns
      (answer-service spec: *Setup checks each relay identity before its
      channels are used*, its scenario *Setup shows the warnings a
      relay's check returns*)

## 3. prose

- [x] 3.1 Make prose's `_may_post`, in
      `.agents/skills/prose/scripts/prose.py`, count a command that may
      hold an api call as one that may post, as it counts
      `discord_bot.py`, with a test. Such a command holds `api` after
      `github_app`, or after a word starting `python` and then a later
      word holding `$` or a backtick: the shape of a command that runs a
      script whose path is in a variable.
      `_may_post` judges a call when the shared post reader is missing,
      and without this it would let an `api` call through, since such a
      call holds no `gh` word. Say in
      prose's SKILL.md that `_may_post` counts `api` calls, since prose
      has no spec

## 4. Tests

- [x] 4.1 Each test names the scenario it checks with an
      `@scenario <capability>: <Scenario name>` tag (spec-trace skill)

## 5. Archive

- [x] 5.1 Archive with `openspec archive` and no flags, so it applies the deltas
      and validates them. In the github-app decision record,
      `openspec/specs/github-app/decisions.md`, point each link that goes to
      this change's tasks.md or gh-post delta at its archived copy
