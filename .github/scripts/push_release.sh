#!/usr/bin/env bash
# Push the tested release commit and its tag to main, with the deploy key.
#
#     TAG=v2.1.1 RELEASE_DEPLOY_KEY=... bash push_release.sh
#
# This is the only part of the release that can read the key, so it runs git and nothing that was installed.
# If main moved while the job ran, GitHub refuses the push and the release stops: a rebase here would publish
# changes that the job did not test. The push is atomic, so a refused one leaves no tag behind.
set -euo pipefail

# -- The system's git and ssh, not a command of the same name from a package installed earlier in the job.
export PATH=/usr/bin:/bin

# -- The 'main: CI must pass' ruleset lets the deploy key bypass the required checks. GitHub Actions' own token
# -- cannot bypass a repository ruleset.
if [ -z "$RELEASE_DEPLOY_KEY" ]; then
  echo "::error::Secret RELEASE_DEPLOY_KEY is empty. Add a write deploy key to the repository and store its private key in that secret."
  exit 1
fi
key="$RUNNER_TEMP/release_deploy_key"
trap 'rm -f "$key"' EXIT
(umask 077 && printf '%s\n' "$RELEASE_DEPLOY_KEY" > "$key")
export GIT_SSH_COMMAND="ssh -i $key -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"

released=$(git rev-parse HEAD)
tested=$(git rev-parse HEAD~1)
# -- No hooks: an installed package could have added one, and it would run with the key.
# -- The lease makes GitHub refuse the push unless main is still the tested commit. It overwrites nothing: the
# -- release commit is the child of that commit.
if git -c core.hooksPath=/dev/null push --atomic "--force-with-lease=main:$tested" "git@${GITHUB_SERVER_URL#https://}:${GITHUB_REPOSITORY}.git" HEAD:main "refs/tags/$TAG"; then
  exit 0
fi

# -- The connection can break after GitHub has accepted the push, so look at what is there.
if ! refs=$(git ls-remote origin refs/heads/main "refs/tags/$TAG"); then
  echo "::error::The push of $TAG failed, and GitHub did not answer. Check whether the tag $TAG is on GitHub before you start a new run."
  exit 1
fi
tip=$(awk '$2 == "refs/heads/main" {print $1}' <<< "$refs")
tagged=$(awk -v ref="refs/tags/$TAG" '$2 == ref {print $1}' <<< "$refs")
if [ "$tagged" = "$released" ]; then
  echo "::warning::git reported an error, but $TAG is on GitHub. The release goes on."
  exit 0
fi
if [ "$tip" != "$tested" ]; then
  echo "::error::main moved from $tested to $tip while this job ran, so $TAG was not tested with those changes. Nothing was pushed or published. Start a new run with 'Run workflow'. 'Re-run jobs' would test the old commit again."
else
  echo "::error::GitHub refused the push of $TAG, and main has not moved. Nothing was pushed or published. Read git's message above, then check the deploy key 'Release bump (CI)' and its bypass in the ruleset 'main: CI must pass'."
fi
exit 1
