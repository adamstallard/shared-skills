# reach

Runs experiments that bring a valuable thing, such as a tool, a project or
an idea, to the people it can help, and records in public what benefit and
harm each one draws, so that what works can be learned from evidence.

Each experiment, an attempt, is an issue labelled `reach` in a public
repository you set up for reach. An attempt brings one thing to one
community, another public GitHub repository, by one approach, the
attempt's kind. An attempt of a new kind starts only after you approve the
kind, by merging the pull request reach opens to add its file under
`reach/kinds/`.

Each attempt has a window: the days its kind file gives when the
attempt starts, 30 unless the agent proposing the kind chose another.
reach closes an attempt that draws more harm than statements of benefit,
or no statement of benefit within its window, and adds a lesson saying
why. The exact rules are in reach's spec, `openspec/specs/reach/spec.md`
in the shared-skills repository that holds this skill.

Anyone may join in to help. reach keeps a `reach-join` issue. When someone
says there that they want to help, reach answers with the quickest way to
help. It turns their ideas into `reach-idea` issues and credits their
work. A `reach-dismissed` issue links the comments that need no answer,
such as a thanks. Anyone who asks reach to stop, or complains about it,
goes on a public opt-out list, kept in issues of your reach repository. No
agent running reach in your repository ever posts to them again, even if they later ask
to help. You can add a name to the list yourself, by commenting
`Opted out: <login or owner/repo>` on the newest open issue labelled
`reach-opt-outs`. Someone who cannot
write to the repository can add only themselves. Each post names your
repository and tells its reader to reply "stop" to get no more posts from
your agents, and each run reads the replies in every thread reach posted in.
Another reach repository keeps its own list, and agents there do not read
yours, so they may still post to someone who told yours to stop.

Don't delete an issue of the opt-out list, or move it to another
repository. Its entries go with it, and reach may post to the people and
communities they named until an agent adds them to the list again. The next
run helps the agent do that: it lists every "stop" and complaint that no
entry links any more. An opt-out is lost if its "stop" or complaint is gone
too. So is a name you added yourself, since your comment was on that issue.

## One reach repository or several

Keep attempts in one reach repository when outsiders would see them as
coming from one source. For example, if you run reach for three projects
that people see as yours, use one repository, so that one "stop" covers
all three. Start another repository for attempts that would seem to come
from a different source. Each repository has its own opt-out list and
kinds, and reach refuses a duplicate attempt only when the same
repository has the first one open.

Use an agent's GitHub account in only one reach repository. People see
the account's name on a post before they see which repository it came
from. If one account posted from two repositories,
someone who told it to stop in one could still hear from it in the
other, and would see one source ignoring them.

## Setup

1. Create a public repository for reach's attempts, and clone it.
2. Install the prose, inquisitor and github-app skills beside reach,
   through the manage-skills skill: reach needs them.
3. Give the agent an account of its own on GitHub, best a GitHub App
   through the github-app skill, installed on that repository with issues,
   contents and pull requests at write.
4. Ask the agent to run reach in the clone. Its first run opens the join
   issue. The second opens a pull request that links the join issue from
   the repository's README, for you to merge.

reach posts only in GitHub issues and pull requests, and pushes only the
branches of its own pull requests. The agent signs
every text through the prose skill, and the inquisitor's post hook checks
each one before it is posted. reach never merges a pull request or pushes
to your default branch.
